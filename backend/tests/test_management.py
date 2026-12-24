import base64
import copy
import io
import sys
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from bson import ObjectId
from flask import Flask
from pymongo.errors import DuplicateKeyError

from database import initialize_database
from management.attendance import _face_capture_guidance, _read_attendance_image, attendance_bp
from management.face_profiles import face_profiles_bp
from management.routes import management_bp


class FakeCursor(list):
    def sort(self, key, direction=1):
        if isinstance(key, list):
            key, direction = key[0]
        return FakeCursor(sorted(self, key=lambda row: row.get(key, ""), reverse=direction < 0))


class FakeCollection:
    def __init__(self):
        self.documents = []
        self.indexes = []

    def create_index(self, keys, **options):
        self.indexes.append((keys, options))

    def _matches(self, document, query):
        for key, expected in query.items():
            if key == "$or":
                if not any(self._matches(document, option) for option in expected):
                    return False
                continue
            if key == "$and":
                if not all(self._matches(document, option) for option in expected):
                    return False
                continue
            actual = document.get(key)
            if isinstance(expected, dict):
                for operator, value in expected.items():
                    if operator == "$in" and actual not in value:
                        return False
                    if operator == "$ne" and actual == value:
                        return False
                    if operator == "$type" and value == "string" and not isinstance(actual, str):
                        return False
                    if operator == "$type" and value == "objectId" and not isinstance(actual, ObjectId):
                        return False
                    if operator == "$exists" and (actual is not None) != value:
                        return False
                    if operator == "$regex":
                        import re
                        flags = re.IGNORECASE if expected.get("$options") == "i" else 0
                        if not re.search(value, actual or "", flags):
                            return False
            elif actual != expected:
                return False
        return True

    def _check_unique(self, document, exclude_id=None):
        for keys, options in self.indexes:
            if not options.get("unique"):
                continue
            fields = [field for field, _ in keys]
            for existing in self.documents:
                if existing.get("_id") == exclude_id:
                    continue
                if all(existing.get(field) == document.get(field) for field in fields):
                    raise DuplicateKeyError("duplicate key")

    def find(self, query=None, projection=None):
        matches = [copy.deepcopy(row) for row in self.documents if self._matches(row, query or {})]
        if projection and projection.get("_id") == 1:
            matches = [{"_id": row["_id"]} for row in matches]
        return FakeCursor(matches)

    def find_one(self, query=None, projection=None):
        rows = self.find(query, projection)
        return rows[0] if rows else None

    def insert_one(self, document):
        record = copy.deepcopy(document)
        record.setdefault("_id", ObjectId())
        self._check_unique(record)
        self.documents.append(record)
        return SimpleNamespace(inserted_id=record["_id"])

    def update_one(self, query, update, upsert=False):
        for index, existing in enumerate(self.documents):
            if self._matches(existing, query):
                updated = copy.deepcopy(existing)
                updated.update(update.get("$set", {}))
                self._check_unique(updated, exclude_id=existing["_id"])
                self.documents[index] = updated
                return SimpleNamespace(matched_count=1, modified_count=int(updated != existing))
        if not upsert:
            return SimpleNamespace(matched_count=0, modified_count=0)
        record = {
            key: value
            for key, value in query.items()
            if not key.startswith("$") and not isinstance(value, dict)
        }
        record.update(update.get("$setOnInsert", {}))
        record.update(update.get("$set", {}))
        inserted = self.insert_one(record)
        return SimpleNamespace(matched_count=0, modified_count=0, upserted_id=inserted.inserted_id)

    def delete_one(self, query):
        for index, document in enumerate(self.documents):
            if self._matches(document, query):
                del self.documents[index]
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)

    def count_documents(self, query):
        return sum(1 for document in self.documents if self._matches(document, query))


class FakeDatabase:
    def __init__(self):
        self.students = FakeCollection()
        self.subjects = FakeCollection()
        self.enrollments = FakeCollection()
        self.attendance_sessions = FakeCollection()
        self.attendance_records = FakeCollection()


class FakeModelManager:
    def is_ready(self):
        return True

    def get_detector(self):
        return object()


class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.database = FakeDatabase()
        initialize_database(self.database)
        app = Flask(__name__)
        app.config.update(
            TESTING=True,
            SECRET_KEY="test-only-secret",
            DB=self.database,
            MODEL_MANAGER=FakeModelManager(),
            THRESHOLD=0.6,
        )
        app.register_blueprint(management_bp)
        app.register_blueprint(face_profiles_bp)
        app.register_blueprint(attendance_bp)
        self.client = app.test_client()

    def authorize_as(self, role="teacher"):
        with self.client.session_transaction() as user_session:
            user_session["user_id"] = "test-user"
            user_session["user_type"] = role

    def test_seed_is_idempotent_and_preserves_string_ids(self):
        initialize_database(self.database)
        student_ids = sorted(row["studentId"] for row in self.database.students.documents)
        self.assertEqual(
            student_ids,
            ["0242310005131011", "0242310005131023"],
        )
        self.assertTrue(all(isinstance(student_id, str) for student_id in student_ids))
        seeded_students = {
            student["studentId"]: (
                student["studentName"],
                student["section"],
                student["academicSession"],
            )
            for student in self.database.students.documents
        }
        self.assertEqual(
            seeded_students,
            {
                "0242310005131011": ("Abdur Rauf", "A", "L4-T3"),
                "0242310005131023": ("Refatul Islam", "A", "L4-T3"),
            },
        )
        self.assertEqual(len(self.database.subjects.documents), 2)
        self.assertTrue(all(subject["active"] for subject in self.database.subjects.documents))
        subject_names = {subject["subjectName"] for subject in self.database.subjects.documents}
        self.assertEqual(
            subject_names,
            {
                "Machine Learning and Artificial Neural Network",
                "Engineering Economics",
            },
        )
        self.assertEqual(len(self.database.enrollments.documents), 4)
        expected_enrollments = {
            (student_id, subject["_id"])
            for student_id in student_ids
            for subject in self.database.subjects.documents
        }
        actual_enrollments = {
            (enrollment["studentId"], enrollment["subjectId"])
            for enrollment in self.database.enrollments.documents
        }
        self.assertEqual(actual_enrollments, expected_enrollments)

        self.database.students.documents[0]["studentName"] = "Edited name"
        initialize_database(self.database)
        self.assertEqual(len(self.database.students.documents), 2)
        self.assertEqual(len(self.database.subjects.documents), 2)
        self.assertEqual(len(self.database.enrollments.documents), 4)
        self.assertEqual(self.database.students.documents[0]["studentName"], "Edited name")

    def test_management_endpoints_require_teacher_and_return_seed_data(self):
        self.assertEqual(self.client.get("/api/management/students").status_code, 401)
        self.authorize_as("student")
        self.assertEqual(self.client.get("/api/management/students").status_code, 403)
        self.authorize_as()

        students_response = self.client.get("/api/management/students")
        self.assertEqual(students_response.status_code, 200)
        students = students_response.get_json()["students"]
        self.assertEqual(students[0]["studentId"], "0242310005131011")
        self.assertEqual(students[0]["section"], "A")
        self.assertNotIn("embeddings", students[0])

        subjects = self.client.get("/api/management/subjects").get_json()["subjects"]
        self.assertEqual(len(subjects), 2)
        self.assertTrue(all(subject["active"] for subject in subjects))
        for subject in subjects:
            enrolled = self.client.get(
                f"/api/management/subjects/{subject['_id']}/enrollments"
            ).get_json()["students"]
            self.assertEqual(len(enrolled), 2)

    def test_student_and_subject_validation_and_duplicate_rejection(self):
        self.authorize_as()
        duplicate_student = self.client.post(
            "/api/management/students",
            json={
                "studentId": "0242310005131011",
                "studentName": "Duplicate",
                "section": "A",
                "academicSession": "L4-T3",
            },
        )
        self.assertEqual(duplicate_student.status_code, 409)

        invalid_student = self.client.post(
            "/api/management/students",
            json={
                "studentId": 123,
                "studentName": "Invalid",
                "section": "A",
                "academicSession": "L4-T3",
            },
        )
        self.assertEqual(invalid_student.status_code, 400)

        created_student = self.client.post(
            "/api/management/students",
            json={
                "studentId": "0242310005131099",
                "studentName": "Test Student",
                "section": "B",
                "academicSession": "L1-T1",
            },
        )
        self.assertEqual(created_student.status_code, 201)
        self.assertEqual(created_student.get_json()["student"]["studentId"], "0242310005131099")

        subject = self.database.subjects.documents[0]
        duplicate_enrollment = self.client.post(
            "/api/management/enrollments",
            json={"studentId": "0242310005131011", "subjectId": str(subject["_id"])},
        )
        self.assertEqual(duplicate_enrollment.status_code, 409)

        duplicate_subject = self.client.post(
            "/api/management/subjects",
            json={"subjectName": subject["subjectName"].swapcase(), "active": True},
        )
        self.assertEqual(duplicate_subject.status_code, 409)

    def test_csv_import_and_export_preserve_face_embeddings(self):
        self.authorize_as()
        student = self.database.students.find_one({"studentId": "0242310005131011"})
        self.database.students.update_one(
            {"_id": student["_id"]},
            {"$set": {"embeddings": [[1.0, 2.0] for _ in range(5)]}},
        )

        csv_text = (
            "studentId,studentName,section,academicSession\n"
            "0242310005131011,Updated From CSV,B,L5-T1\n"
            "0242310005131099,CSV Student,C,L1-T1\n"
        )
        response = self.client.post(
            "/api/management/students/csv/import",
            data={"file": (io.BytesIO(csv_text.encode("utf-8")), "students.csv")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["created"], 1)
        self.assertEqual(response.get_json()["updated"], 1)

        updated = self.database.students.find_one({"studentId": "0242310005131011"})
        self.assertEqual(updated["studentName"], "Updated From CSV")
        self.assertEqual(updated["section"], "B")
        self.assertEqual(updated["academicSession"], "L5-T1")
        self.assertEqual(updated["embeddings"], [[1.0, 2.0] for _ in range(5)])

        export = self.client.get("/api/management/students/csv/export")
        self.assertEqual(export.status_code, 200)
        self.assertEqual(export.mimetype, "text/csv")
        self.assertIn("0242310005131011,Updated From CSV,B,L5-T1", export.get_data(as_text=True))

    def test_student_edits_and_subject_enrollments(self):
        self.authorize_as()
        update = self.client.put(
            "/api/management/students/0242310005131011",
            json={"studentName": "Abdur Rauf Updated"},
        )
        self.assertEqual(update.status_code, 200)
        self.assertEqual(update.get_json()["student"]["studentName"], "Abdur Rauf Updated")
        student_detail = self.client.get("/api/management/students/0242310005131011")
        self.assertEqual(student_detail.status_code, 200)
        self.assertEqual(student_detail.get_json()["student"]["studentId"], "0242310005131011")

        rejected_id_change = self.client.put(
            "/api/management/students/0242310005131011",
            json={"studentId": "0242310005131023"},
        )
        self.assertEqual(rejected_id_change.status_code, 400)

        self.client.post(
            "/api/management/students",
            json={
                "studentId": "0242310005131099",
                "studentName": "Test Student",
                "section": "B",
                "academicSession": "L1-T1",
            },
        )
        subject = self.database.subjects.documents[0]
        updated_subject = self.client.put(
            f"/api/management/subjects/{subject['_id']}",
            json={"subjectName": "Updated subject name", "active": False},
        )
        self.assertEqual(updated_subject.status_code, 200)
        self.assertFalse(updated_subject.get_json()["subject"]["active"])

        enrollment = self.client.post(
            "/api/management/enrollments",
            json={"studentId": "0242310005131099", "subjectId": str(subject["_id"])},
        )
        self.assertEqual(enrollment.status_code, 201)
        removed = self.client.delete(
            f"/api/management/enrollments/0242310005131099/{subject['_id']}"
        )
        self.assertEqual(removed.status_code, 200)

    def test_face_registration_is_bound_to_student_and_requires_explicit_replace(self):
        self.authorize_as()
        sample_embeddings = [[1.0, 0.0] for _ in range(5)]
        with patch("management.face_profiles.extract_capture_embeddings", return_value=(sample_embeddings, None)):
            response = self.client.post(
                "/api/management/students/0242310005131011/face-profile",
                json={"images": ["capture"] * 5},
            )
        self.assertEqual(response.status_code, 200)
        student = self.database.students.find_one({"studentId": "0242310005131011"})
        self.assertEqual(len(student["embeddings"]), 5)
        self.assertEqual(student["face_registered_by"], "test-user")
        self.assertNotIn("embeddings", self.client.get("/api/management/students").get_json()["students"][0])

        with patch("management.face_profiles.extract_capture_embeddings") as extraction:
            duplicate = self.client.post(
                "/api/management/students/0242310005131011/face-profile",
                json={"images": ["capture"] * 5},
            )
        self.assertEqual(duplicate.status_code, 409)
        extraction.assert_not_called()

        replacement = [[0.0, 1.0] for _ in range(5)]
        with patch("management.face_profiles.extract_capture_embeddings", return_value=(replacement, None)):
            update = self.client.post(
                "/api/management/students/0242310005131011/face-profile",
                json={"images": ["capture"] * 5, "replaceExisting": True},
            )
        self.assertEqual(update.status_code, 200)
        updated_student = self.database.students.find_one({"studentId": "0242310005131011"})
        self.assertEqual(updated_student["embeddings"], replacement)

    def test_subject_attendance_rejects_low_confidence_deduplicates_and_isolates_subjects(self):
        self.authorize_as()
        first_subject = self.database.subjects.documents[0]
        second_subject = self.database.subjects.documents[1]
        registration_module = ModuleType("student.registration")
        registration_module.detect_faces_rgb = lambda image, detector: [{"box": (220, 140, 200, 220), "face": image}]
        embedding_by_image = {
            "rauf": [1.0, 0.0],
            "refatul": [0.0, 1.0],
            "uncertain": [-1.0, -1.0],
        }
        registration_module.extract_embedding = lambda face: embedding_by_image[face]

        with patch.dict(sys.modules, {"student.registration": registration_module}), patch(
            "management.attendance._read_attendance_image",
            side_effect=lambda image: (image, None),
        ):
            start = self.client.post(
                "/api/management/attendance-sessions",
                json={"subjectId": str(first_subject["_id"])},
            )
            self.assertEqual(start.status_code, 201)
            session_id = start.get_json()["session"]["sessionId"]
            self.assertEqual(len(self.database.attendance_records.documents), 0)

            unknown = self.client.post(
                f"/api/management/attendance-sessions/{session_id}/recognize",
                json={"image": "rauf"},
            )
            self.assertEqual(unknown.get_json()["faces"][0]["status"], "unknown")
            self.assertEqual(len(self.database.attendance_records.documents), 0)
            self.database.students.update_one(
                {"studentId": "0242310005131011"},
                {"$set": {"embeddings": [[1.0, 0.0]]}},
            )
            self.database.students.update_one(
                {"studentId": "0242310005131023"},
                {"$set": {"embeddings": [[0.0, 1.0]]}},
            )

            low_confidence = self.client.post(
                f"/api/management/attendance-sessions/{session_id}/recognize",
                json={"image": "uncertain"},
            )
            self.assertEqual(low_confidence.get_json()["faces"][0]["status"], "low_confidence")
            self.assertEqual(len(self.database.attendance_records.documents), 0)

            marked = self.client.post(
                f"/api/management/attendance-sessions/{session_id}/recognize",
                json={"image": "rauf"},
            )
            self.assertEqual(marked.get_json()["faces"][0]["status"], "present")
            duplicate = self.client.post(
                f"/api/management/attendance-sessions/{session_id}/recognize",
                json={"image": "rauf"},
            )
            self.assertEqual(duplicate.get_json()["faces"][0]["status"], "duplicate")
            self.assertEqual(len(self.database.attendance_records.documents), 1)

            finalized = self.client.post(
                f"/api/management/attendance-sessions/{session_id}/finalize",
            )
            self.assertEqual(finalized.status_code, 200)
            summary = finalized.get_json()["summary"]
            self.assertEqual(summary, {"totalStudents": 2, "present": 1, "absent": 1})
            subject_one_records = list(self.database.attendance_records.find({"subjectId": first_subject["_id"]}))
            self.assertEqual(
                {record["attendanceStatus"] for record in subject_one_records},
                {"Present", "Absent"},
            )
            refatul_record = next(
                record for record in subject_one_records if record["studentId"] == "0242310005131023"
            )
            self.assertEqual(refatul_record["attendanceStatus"], "Absent")

            second_start = self.client.post(
                "/api/management/attendance-sessions",
                json={"subjectId": str(second_subject["_id"])},
            )
            second_session_id = second_start.get_json()["session"]["sessionId"]
            second_mark = self.client.post(
                f"/api/management/attendance-sessions/{second_session_id}/recognize",
                json={"image": "rauf"},
            )
            self.assertEqual(second_mark.get_json()["faces"][0]["status"], "present")
            second_student_mark = self.client.post(
                f"/api/management/attendance-sessions/{second_session_id}/recognize",
                json={"image": "refatul"},
            )
            self.assertEqual(second_student_mark.get_json()["faces"][0]["status"], "present")
            second_finalize = self.client.post(
                f"/api/management/attendance-sessions/{second_session_id}/finalize",
            )
            self.assertEqual(second_finalize.get_json()["summary"]["present"], 2)

        rauf_records = list(self.database.attendance_records.find({"studentId": "0242310005131011"}))
        self.assertEqual(len(rauf_records), 2)
        self.assertEqual({record["subjectId"] for record in rauf_records}, {first_subject["_id"], second_subject["_id"]})
        self.assertEqual(len(self.database.attendance_sessions.documents), 2)
        second_subject_records = list(
            self.database.attendance_records.find({"subjectId": second_subject["_id"]})
        )
        self.assertEqual(len(second_subject_records), 2)
        self.assertTrue(all(record["attendanceStatus"] == "Present" for record in second_subject_records))

        restarted_app = Flask(__name__)
        restarted_app.config.update(SECRET_KEY="test-only-secret", DB=self.database)
        restarted_app.register_blueprint(management_bp)
        restarted_app.register_blueprint(attendance_bp)
        restarted_client = restarted_app.test_client()
        with restarted_client.session_transaction() as user_session:
            user_session["user_id"] = "test-user"
            user_session["user_type"] = "teacher"
        persisted = restarted_client.get(f"/api/management/attendance-sessions/{session_id}")
        self.assertEqual(persisted.status_code, 200)
        self.assertEqual(len(persisted.get_json()["records"]), 2)

    def test_attendance_operations_require_teacher_session(self):
        subject = self.database.subjects.documents[0]
        self.assertEqual(
            self.client.post(
                "/api/management/attendance-sessions",
                json={"subjectId": str(subject["_id"])},
            ).status_code,
            401,
        )
        self.authorize_as("student")
        self.assertEqual(
            self.client.post(
                "/api/management/attendance-sessions",
                json={"subjectId": str(subject["_id"])},
            ).status_code,
            403,
        )

    def test_attendance_camera_image_decodes_to_rgb_array(self):
        from PIL import Image

        image_buffer = io.BytesIO()
        Image.new("RGB", (320, 240), color=(40, 80, 120)).save(image_buffer, format="JPEG")

        image, error = _read_attendance_image(base64.b64encode(image_buffer.getvalue()).decode("ascii"))

        self.assertIsNone(error)
        self.assertEqual(image.shape, (240, 320, 3))

    def test_attendance_capture_guidance_requires_one_visible_face(self):
        import numpy as np

        image = np.zeros((480, 640, 3), dtype=np.uint8)
        self.assertIn("No face", _face_capture_guidance([], image))
        self.assertIn("More than one", _face_capture_guidance([
            {"box": (100, 100, 120, 160)},
            {"box": (350, 100, 120, 160)},
        ], image))
        self.assertIn("too small", _face_capture_guidance([
            {"box": (300, 200, 60, 70)},
        ], image))
        self.assertIsNone(_face_capture_guidance([
            {"box": (220, 140, 200, 220)},
        ], image))
        self.assertEqual(image.dtype.name, "uint8")


if __name__ == "__main__":
    unittest.main()
