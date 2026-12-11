from functools import wraps
import re
from typing import Any, Callable

from bson import ObjectId
from flask import Blueprint, current_app, jsonify, request, session
from pymongo.errors import DuplicateKeyError

management_bp = Blueprint("management", __name__, url_prefix="/api/management")

STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,31}$")


def teacher_required(function: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(function)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if not session.get("user_id"):
            return jsonify({"success": False, "error": "Authentication required"}), 401
        if session.get("user_type") not in {"teacher", "admin"}:
            return jsonify({"success": False, "error": "Teacher access required"}), 403
        return function(*args, **kwargs)

    return wrapped


def _collections() -> tuple[Any, Any, Any]:
    database = current_app.config["DB"]
    return database.students, database.subjects, database.enrollments


def _student_response(student: dict[str, Any]) -> dict[str, Any]:
    student.pop("embeddings", None)
    student.pop("embedding", None)
    student["_id"] = str(student["_id"])
    return student


def _subject_response(subject: dict[str, Any]) -> dict[str, Any]:
    subject.pop("subjectNameKey", None)
    subject["_id"] = str(subject["_id"])
    return subject


def _valid_student_id(value: Any) -> bool:
    return isinstance(value, str) and STUDENT_ID_PATTERN.fullmatch(value) is not None


def _student_fields(data: Any, existing: dict[str, Any] | None = None) -> tuple[dict[str, str] | None, str | None]:
    if not isinstance(data, dict):
        return None, "A JSON object is required"

    fields = {
        "studentId": ("studentId", 32, _valid_student_id),
        "studentName": ("studentName", 100, lambda value: isinstance(value, str) and bool(value.strip())),
        "section": ("section", 32, lambda value: isinstance(value, str) and bool(value.strip())),
        "academicSession": ("academicSession", 40, lambda value: isinstance(value, str) and bool(value.strip())),
    }
    values: dict[str, str] = {}
    for field, (label, max_length, validator) in fields.items():
        value = data.get(field, existing.get(field) if existing else None)
        if not validator(value):
            return None, f"{label} is required and must be valid"
        value = value.strip()
        if len(value) > max_length:
            return None, f"{label} must be {max_length} characters or fewer"
        values[field] = value
    return values, None


def _subject_fields(data: Any, existing: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str | None]:
    if not isinstance(data, dict):
        return None, "A JSON object is required"

    name = data.get("subjectName", existing.get("subjectName") if existing else None)
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 160:
        return None, "subjectName is required and must be 160 characters or fewer"

    active = data.get("active", existing.get("active", True) if existing else True)
    if not isinstance(active, bool):
        return None, "active must be a boolean"
    cleaned_name = name.strip()
    return {
        "subjectName": cleaned_name,
        "subjectNameKey": cleaned_name.casefold(),
        "active": active,
    }, None


def _object_id(value: str) -> ObjectId | None:
    return ObjectId(value) if ObjectId.is_valid(value) else None


@management_bp.get("/students")
@teacher_required
def list_students() -> Any:
    students, _, _ = _collections()
    search = request.args.get("search", "").strip()
    query: dict[str, Any] = {}
    if search:
        escaped = re.escape(search)
        query["$or"] = [
            {"studentId": {"$regex": escaped, "$options": "i"}},
            {"studentName": {"$regex": escaped, "$options": "i"}},
        ]
    records = [_student_response(record) for record in students.find(query).sort("studentName", 1)]
    return jsonify({"success": True, "students": records})


@management_bp.route("/students/<student_id>", methods=["GET", "PUT"])
@teacher_required
def student_detail(student_id: str) -> Any:
    students, _, _ = _collections()
    if not _valid_student_id(student_id):
        return jsonify({"success": False, "error": "Invalid student ID"}), 400

    existing = students.find_one({"studentId": student_id})
    if request.method == "GET":
        if not existing:
            return jsonify({"success": False, "error": "Student not found"}), 404
        return jsonify({"success": True, "student": _student_response(existing)})
    if not existing:
        return jsonify({"success": False, "error": "Student not found"}), 404

    fields, error = _student_fields(request.get_json(silent=True), existing)
    if error:
        return jsonify({"success": False, "error": error}), 400
    if fields["studentId"] != student_id:
        return jsonify({"success": False, "error": "Student ID cannot be changed after creation"}), 400

    try:
        students.update_one({"_id": existing["_id"]}, {"$set": fields})
    except DuplicateKeyError:
        return jsonify({"success": False, "error": "Student ID already exists"}), 409
    updated = students.find_one({"_id": existing["_id"]})
    return jsonify({"success": True, "student": _student_response(updated)})


@management_bp.post("/students")
@teacher_required
def create_student() -> Any:
    students, _, _ = _collections()
    fields, error = _student_fields(request.get_json(silent=True))
    if error:
        return jsonify({"success": False, "error": error}), 400
    if students.find_one({"studentId": fields["studentId"]}):
        return jsonify({"success": False, "error": "Student ID already exists"}), 409

    fields["status"] = "active"
    try:
        result = students.insert_one(fields)
    except DuplicateKeyError:
        return jsonify({"success": False, "error": "Student ID already exists"}), 409
    student = students.find_one({"_id": result.inserted_id})
    return jsonify({"success": True, "student": _student_response(student)}), 201


@management_bp.get("/subjects")
@teacher_required
def list_subjects() -> Any:
    _, subjects, enrollments = _collections()
    records = []
    for subject in subjects.find().sort("subjectName", 1):
        subject["enrollmentCount"] = enrollments.count_documents({"subjectId": subject["_id"]})
        records.append(_subject_response(subject))
    return jsonify({"success": True, "subjects": records})


@management_bp.route("/subjects/<subject_id>", methods=["PUT"])
@teacher_required
def update_subject(subject_id: str) -> Any:
    _, subjects, _ = _collections()
    database_id = _object_id(subject_id)
    if database_id is None:
        return jsonify({"success": False, "error": "Invalid subject ID"}), 400
    existing = subjects.find_one({"_id": database_id})
    if not existing:
        return jsonify({"success": False, "error": "Subject not found"}), 404

    fields, error = _subject_fields(request.get_json(silent=True), existing)
    if error:
        return jsonify({"success": False, "error": error}), 400
    duplicate = subjects.find_one(
        {"subjectNameKey": fields["subjectNameKey"], "_id": {"$ne": database_id}}
    )
    if duplicate:
        return jsonify({"success": False, "error": "Subject name already exists"}), 409
    try:
        subjects.update_one({"_id": database_id}, {"$set": fields})
    except DuplicateKeyError:
        return jsonify({"success": False, "error": "Subject name already exists"}), 409
    updated = subjects.find_one({"_id": database_id})
    return jsonify({"success": True, "subject": _subject_response(updated)})


@management_bp.post("/subjects")
@teacher_required
def create_subject() -> Any:
    _, subjects, _ = _collections()
    fields, error = _subject_fields(request.get_json(silent=True))
    if error:
        return jsonify({"success": False, "error": error}), 400
    if subjects.find_one({"subjectNameKey": fields["subjectNameKey"]}):
        return jsonify({"success": False, "error": "Subject name already exists"}), 409
    try:
        result = subjects.insert_one(fields)
    except DuplicateKeyError:
        return jsonify({"success": False, "error": "Subject name already exists"}), 409
    subject = subjects.find_one({"_id": result.inserted_id})
    return jsonify({"success": True, "subject": _subject_response(subject)}), 201


@management_bp.get("/students/<student_id>/enrollments")
@teacher_required
def list_student_enrollments(student_id: str) -> Any:
    students, subjects, enrollments = _collections()
    if not _valid_student_id(student_id):
        return jsonify({"success": False, "error": "Invalid student ID"}), 400
    if not students.find_one({"studentId": student_id}):
        return jsonify({"success": False, "error": "Student not found"}), 404
    records = []
    for enrollment in enrollments.find({"studentId": student_id}):
        subject = subjects.find_one({"_id": enrollment["subjectId"]})
        if subject:
            records.append(_subject_response(subject))
    return jsonify({"success": True, "enrollments": records})


@management_bp.get("/subjects/<subject_id>/enrollments")
@teacher_required
def list_subject_enrollments(subject_id: str) -> Any:
    students, subjects, enrollments = _collections()
    database_id = _object_id(subject_id)
    if database_id is None:
        return jsonify({"success": False, "error": "Invalid subject ID"}), 400
    if not subjects.find_one({"_id": database_id}):
        return jsonify({"success": False, "error": "Subject not found"}), 404
    records = []
    for enrollment in enrollments.find({"subjectId": database_id}).sort("studentId", 1):
        student = students.find_one({"studentId": enrollment["studentId"]})
        if student:
            records.append(_student_response(student))
    return jsonify({"success": True, "students": records})


@management_bp.post("/enrollments")
@teacher_required
def create_enrollment() -> Any:
    students, subjects, enrollments = _collections()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "A JSON object is required"}), 400
    student_id = data.get("studentId")
    subject_id = data.get("subjectId")
    database_id = _object_id(subject_id) if isinstance(subject_id, str) else None
    if not _valid_student_id(student_id) or database_id is None:
        return jsonify({"success": False, "error": "Valid studentId and subjectId are required"}), 400
    if not students.find_one({"studentId": student_id}):
        return jsonify({"success": False, "error": "Student not found"}), 404
    if not subjects.find_one({"_id": database_id}):
        return jsonify({"success": False, "error": "Subject not found"}), 404
    try:
        result = enrollments.insert_one({"studentId": student_id, "subjectId": database_id})
    except DuplicateKeyError:
        return jsonify({"success": False, "error": "Student is already enrolled in this subject"}), 409
    return jsonify({"success": True, "enrollmentId": str(result.inserted_id)}), 201


@management_bp.delete("/enrollments/<student_id>/<subject_id>")
@teacher_required
def delete_enrollment(student_id: str, subject_id: str) -> Any:
    _, _, enrollments = _collections()
    database_id = _object_id(subject_id)
    if not _valid_student_id(student_id) or database_id is None:
        return jsonify({"success": False, "error": "Valid studentId and subjectId are required"}), 400
    result = enrollments.delete_one({"studentId": student_id, "subjectId": database_id})
    if result.deleted_count == 0:
        return jsonify({"success": False, "error": "Enrollment not found"}), 404
    return jsonify({"success": True, "message": "Enrollment removed"})
