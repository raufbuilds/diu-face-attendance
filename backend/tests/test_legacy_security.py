import importlib
import os
import sys
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from bson import ObjectId
from flask import Flask

deepface_stub = ModuleType("deepface")
deepface_stub.DeepFace = SimpleNamespace()
scipy_stub = ModuleType("scipy")
scipy_spatial_stub = ModuleType("scipy.spatial")
scipy_distance_stub = ModuleType("scipy.spatial.distance")
scipy_distance_stub.cosine = lambda left, right: 1.0
scipy_spatial_stub.distance = scipy_distance_stub
scipy_stub.spatial = scipy_spatial_stub
flask_bcrypt_stub = ModuleType("flask_bcrypt")
flask_bcrypt_stub.Bcrypt = lambda app=None: SimpleNamespace()
sys.modules.setdefault("deepface", deepface_stub)
sys.modules.setdefault("scipy", scipy_stub)
sys.modules.setdefault("scipy.spatial", scipy_spatial_stub)
sys.modules.setdefault("scipy.spatial.distance", scipy_distance_stub)
sys.modules.setdefault("flask_bcrypt", flask_bcrypt_stub)

from auth.routes import auth_bp
from student.demo_session import demo_session_bp
from student.updatedetails import student_update_bp
from student.view_attendance import attendance_bp


class StudentCollection:
    def __init__(self, student):
        self.student = student
        self.deleted = False

    def find_one(self, query, projection=None):
        return dict(self.student) if query.get("_id") == self.student["_id"] else None

    def delete_one(self, query):
        self.deleted = True
        return SimpleNamespace(deleted_count=1)


class AuthCollection:
    def __init__(self):
        self.documents = []

    def find_one(self, query, projection=None):
        return next((dict(doc) for doc in self.documents if doc.get("email") == query.get("email")), None)

    def insert_one(self, document):
        self.documents.append(dict(document))
        return SimpleNamespace(inserted_id=ObjectId())


class LegacySecurityTests(unittest.TestCase):
    def setUp(self):
        student = {
            "_id": ObjectId(),
            "studentId": "0242310005131011",
            "studentName": "Abdur Rauf",
            "email": "owner@example.test",
        }
        self.students = StudentCollection(student)
        app = Flask(__name__)
        app.config.update(
            TESTING=True,
            SECRET_KEY="test-only-secret",
            DB=SimpleNamespace(students=self.students),
        )
        app.register_blueprint(student_update_bp)
        app.register_blueprint(demo_session_bp)
        app.register_blueprint(attendance_bp)
        app.register_blueprint(auth_bp)
        self.client = app.test_client()
        self.student_id = str(student["_id"])

    def test_legacy_student_endpoints_reject_header_only_identity(self):
        response = self.client.get(
            "/api/admin/students",
            headers={"X-User-Type": "teacher", "X-User-Email": "attacker@example.test"},
        )
        self.assertEqual(response.status_code, 401)

    def test_student_cannot_impersonate_owner_or_teacher_with_headers(self):
        with self.client.session_transaction() as user_session:
            user_session["user_id"] = "student-account"
            user_session["user_email"] = "attacker@example.test"
            user_session["user_type"] = "student"

        admin_response = self.client.get(
            "/api/admin/students",
            headers={"X-User-Type": "teacher", "X-User-Email": "owner@example.test"},
        )
        self.assertEqual(admin_response.status_code, 403)

        delete_response = self.client.delete(
            f"/api/students/{self.student_id}",
            headers={"X-User-Type": "teacher", "X-User-Email": "owner@example.test"},
        )
        self.assertEqual(delete_response.status_code, 403)
        self.assertFalse(self.students.deleted)

    def test_legacy_attendance_routes_cannot_create_or_mark_attendance(self):
        legacy_module = importlib.import_module("teacher.attendance_records")

        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="test-only-secret")
        app.register_blueprint(legacy_module.attendance_session_bp)
        client = app.test_client()
        with client.session_transaction() as user_session:
            user_session["user_id"] = "teacher-account"
            user_session["user_type"] = "teacher"

        create = client.post("/api/attendance/create_session", json={"subject": "Anything"})
        mark = client.post("/api/attendance/real-mark", json={"session_id": "anything", "image": "anything"})
        invalid_end = client.post("/api/attendance/end_session", json={"session_id": "not-an-object-id"})
        self.assertEqual(create.status_code, 410)
        self.assertEqual(mark.status_code, 410)
        self.assertEqual(invalid_end.status_code, 400)

    def test_legacy_face_registration_requires_teacher_session(self):
        registration_module = importlib.import_module("student.registration")

        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="test-only-secret", DB=SimpleNamespace(students=self.students))
        app.register_blueprint(registration_module.student_registration_bp)
        client = app.test_client()
        response = client.post(
            "/api/register-student",
            headers={"X-User-Type": "teacher"},
            json={"studentId": "0242310005131011"},
        )
        self.assertEqual(response.status_code, 401)

        with client.session_transaction() as user_session:
            user_session["user_id"] = "teacher-account"
            user_session["user_type"] = "teacher"
        invalid_id = client.post(
            "/api/register-student",
            json={"studentId": 242310005131011},
        )
        self.assertEqual(invalid_id.status_code, 400)
        invalid_department = client.post(
            "/api/register-student",
            json={
                "studentName": "Test Student",
                "studentId": "0242310005131099",
                "department": "Computer Science",
                "year": "1st Year",
                "division": "A",
                "semester": "1",
                "email": "newstudent@example.test",
                "phoneNumber": "1234567890",
                "images": ["capture"] * 5,
            },
        )
        self.assertEqual(invalid_department.status_code, 400)

    def test_legacy_recognition_and_attendance_reads_require_teacher_session(self):
        recognition = self.client.post(
            "/api/demo/recognize",
            headers={"X-User-Type": "teacher"},
            json={"image": "not-used"},
        )
        attendance = self.client.get(
            "/api/attendance",
            headers={"X-User-Type": "teacher"},
        )
        self.assertEqual(recognition.status_code, 401)
        self.assertEqual(attendance.status_code, 401)

    def test_auth_profile_and_role_switch_ignore_identity_headers(self):
        profile = self.client.get(
            "/api/user/profile",
            headers={"X-User-Type": "teacher", "X-User-Email": "owner@example.test"},
        )
        switch = self.client.post(
            "/api/switch-role",
            headers={"X-User-Type": "teacher", "X-User-Email": "owner@example.test"},
            json={"email": "owner@example.test", "targetType": "teacher"},
        )
        self.assertEqual(profile.status_code, 401)
        self.assertEqual(switch.status_code, 401)

    def test_teacher_signup_accepts_missing_employee_id_and_hashes_password(self):
        teachers = AuthCollection()
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="test-only-secret", DB=SimpleNamespace(auth_teachers=teachers))
        app.register_blueprint(auth_bp)
        client = app.test_client()
        with patch.dict(os.environ, {"ALLOW_TEACHER_SIGNUP": "true"}), patch(
            "auth.routes.bcrypt.generate_password_hash",
            return_value=b"hashed-secret",
            create=True,
        ) as hash_password:
            response = client.post(
                "/api/signup",
                json={
                    "username": "Local Teacher",
                    "email": "teacher@example.test",
                    "password": "plain-secret",
                    "userType": "teacher",
                },
            )

        self.assertEqual(response.status_code, 200)
        hash_password.assert_called_once_with("plain-secret")
        self.assertEqual(teachers.documents[0]["password"], "hashed-secret")
        self.assertEqual(teachers.documents[0]["role"], "teacher")
        self.assertNotIn("employeeId", teachers.documents[0])

    def test_teacher_signup_remains_disabled_by_default(self):
        teachers = AuthCollection()
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="test-only-secret", DB=SimpleNamespace(auth_teachers=teachers))
        app.register_blueprint(auth_bp)
        with patch.dict(os.environ, {"ALLOW_TEACHER_SIGNUP": "false"}):
            response = app.test_client().post(
                "/api/signup",
                json={
                    "username": "Local Teacher",
                    "email": "teacher@example.test",
                    "password": "plain-secret",
                    "userType": "teacher",
                },
            )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(teachers.documents, [])

    def test_signup_rejects_non_object_payload(self):
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="test-only-secret")
        app.register_blueprint(auth_bp)

        response = app.test_client().post("/api/signup", json=["not", "an", "object"])

        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
