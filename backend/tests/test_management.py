import copy
import unittest
from types import SimpleNamespace

from bson import ObjectId
from flask import Flask
from pymongo.errors import DuplicateKeyError

from database import initialize_database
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
            actual = document.get(key)
            if isinstance(expected, dict):
                for operator, value in expected.items():
                    if operator == "$in" and actual not in value:
                        return False
                    if operator == "$ne" and actual == value:
                        return False
                    if operator == "$type" and value == "string" and not isinstance(actual, str):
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


class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.database = FakeDatabase()
        initialize_database(self.database)
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="test-only-secret", DB=self.database)
        app.register_blueprint(management_bp)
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
        self.assertEqual(len(self.database.subjects.documents), 2)
        self.assertTrue(all(subject["active"] for subject in self.database.subjects.documents))
        self.assertEqual(len(self.database.enrollments.documents), 4)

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


if __name__ == "__main__":
    unittest.main()
