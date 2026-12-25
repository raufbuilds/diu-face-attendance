import base64
import binascii
import io
import logging
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from flask import Blueprint, current_app, jsonify, request, session
from pymongo.errors import DuplicateKeyError

from management.face_profiles import MAX_IMAGE_BYTES
from management.routes import _object_id, teacher_required
from recognition_model import get_calibrated_threshold, get_trained_centroid

attendance_bp = Blueprint("subject_attendance", __name__, url_prefix="/api/management")
logger = logging.getLogger(__name__)
SESSION_STATES = {"active", "finalized"}


def _session_payload(attendance_session: dict[str, Any]) -> dict[str, Any]:
    return {
        "sessionId": str(attendance_session["_id"]),
        "subjectId": str(attendance_session["subjectId"]),
        "subjectName": attendance_session["subjectName"],
        "teacherId": attendance_session["teacherId"],
        "startedAt": attendance_session["startedAt"].isoformat(),
        "endedAt": (
            attendance_session["endedAt"].isoformat()
            if attendance_session.get("endedAt")
            else None
        ),
        "status": attendance_session["status"],
    }


def _student_snapshot(student: dict[str, Any]) -> dict[str, str]:
    return {
        "studentId": student["studentId"],
        "studentName": student["studentName"],
        "section": student.get("section", ""),
        "academicSession": student.get("academicSession", ""),
    }


def _attendance_payload(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "studentId": record["studentId"],
        "studentName": record["studentName"],
        "section": record["section"],
        "academicSession": record["academicSession"],
        "subjectId": str(record["subjectId"]),
        "sessionId": str(record["sessionId"]),
        "attendanceDate": record["attendanceDate"],
        "attendanceTime": record["attendanceTime"],
        "attendanceStatus": record["attendanceStatus"],
        "recognitionConfidence": record.get("recognitionConfidence"),
    }


def _enrolled_student_roster(database: Any, subject_id: ObjectId) -> list[dict[str, Any]]:
    students = database.students
    enrollment_docs = database.enrollments.find({"subjectId": subject_id}).sort("studentId", 1)
    roster = []
    for enrollment in enrollment_docs:
        student = students.find_one({"studentId": enrollment["studentId"]})
        if student and student.get("status", "active") != "inactive":
            roster.append(student)
    return roster


def _read_attendance_image(image_data: Any) -> tuple[Any, str | None]:
    import numpy as np

    from PIL import Image, UnidentifiedImageError

    if not isinstance(image_data, str):
        return None, "image must be a base64-encoded camera frame"
    encoded = image_data.split(",", 1)[1] if image_data.startswith("data:") and "," in image_data else image_data
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        return None, "Invalid image data"
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        return None, "Camera frame must be smaller than 5 MB"
    try:
        with Image.open(io.BytesIO(raw)) as source:
            if source.format not in {"JPEG", "PNG", "WEBP"}:
                return None, "Camera frame must be JPEG, PNG, or WebP"
            source.load()
            image = np.asarray(source.convert("RGB"))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return None, "Invalid camera image"
    return image, None


def _face_capture_guidance(faces: list[dict[str, Any]], image: Any) -> str | None:
    if len(faces) == 0:
        return "No face detected. Move closer and position one face inside the guide."
    if len(faces) > 1:
        return "More than one face detected. Keep only the student being scanned in view."

    x, y, width, height = faces[0]["box"]
    frame_shape = getattr(image, "shape", (480, 640, 3))
    frame_height, frame_width = frame_shape[:2]
    if width < 100 or height < 100 or width < frame_width * 0.14 or height < frame_height * 0.14:
        return "Face is too small or partially visible. Move closer and center the face."
    if x < 0 or y < 0 or x + width > frame_width or y + height > frame_height:
        return "Face is partially outside the frame. Center it and move it away from the edges."
    return None


@attendance_bp.get("/subjects/<subject_id>/attendance-roster")
@teacher_required
def attendance_roster(subject_id: str) -> Any:
    database_id = _object_id(subject_id)
    if database_id is None:
        return jsonify({"success": False, "error": "Invalid subject ID"}), 400
    database = current_app.config["DB"]
    subject = database.subjects.find_one({"_id": database_id})
    if not subject or not subject.get("active", True):
        return jsonify({"success": False, "error": "Active subject not found"}), 404

    roster = []
    for student in _enrolled_student_roster(database, database_id):
        roster.append({
            **_student_snapshot(student),
            "faceRegistered": bool(student.get("embeddings") or student.get("embedding")),
        })
    return jsonify({"success": True, "subject": {
        "subjectId": str(database_id),
        "subjectName": subject["subjectName"],
    }, "students": roster})


@attendance_bp.post("/attendance-sessions")
@teacher_required
def start_attendance_session() -> Any:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "A JSON object is required"}), 400
    subject_id = data.get("subjectId")
    database_id = _object_id(subject_id) if isinstance(subject_id, str) else None
    if database_id is None:
        return jsonify({"success": False, "error": "Valid subjectId is required"}), 400

    database = current_app.config["DB"]
    subject = database.subjects.find_one({"_id": database_id})
    if not subject or not subject.get("active", True):
        return jsonify({"success": False, "error": "Active subject not found"}), 404
    roster = _enrolled_student_roster(database, database_id)
    if not roster:
        return jsonify({"success": False, "error": "Subject has no enrolled students"}), 400

    started_at = datetime.now(timezone.utc)
    attendance_session = {
        "subjectId": database_id,
        "subjectName": subject["subjectName"],
        "teacherId": session["user_id"],
        "startedAt": started_at,
        "endedAt": None,
        "status": "active",
        "roster": [_student_snapshot(student) for student in roster],
        "createdAt": started_at,
    }
    result = database.attendance_sessions.insert_one(attendance_session)
    attendance_session["_id"] = result.inserted_id
    logger.info(
        "Attendance session %s started for subject %s by teacher %s",
        result.inserted_id,
        database_id,
        session["user_id"],
    )
    return jsonify({
        "success": True,
        "session": _session_payload(attendance_session),
        "students": [
            {
                **_student_snapshot(student),
                "faceRegistered": bool(student.get("embeddings") or student.get("embedding")),
            }
            for student in roster
        ],
    }), 201


@attendance_bp.post("/attendance-sessions/<session_id>/recognize")
@teacher_required
def recognize_attendance(session_id: str) -> Any:
    import math

    from student.registration import detect_faces_rgb, extract_embedding

    database_id = _object_id(session_id)
    if database_id is None:
        return jsonify({"success": False, "error": "Invalid session ID"}), 400
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "A JSON object is required"}), 400

    database = current_app.config["DB"]
    attendance_session = database.attendance_sessions.find_one({"_id": database_id})
    if not attendance_session:
        return jsonify({"success": False, "error": "Attendance session not found"}), 404
    if attendance_session.get("teacherId") != session["user_id"]:
        return jsonify({"success": False, "error": "Only the session teacher may modify it"}), 403
    if attendance_session.get("status") != "active":
        return jsonify({"success": False, "error": "Attendance session is not active"}), 409

    image, image_error = _read_attendance_image(data.get("image"))
    if image_error:
        return jsonify({"success": False, "error": image_error}), 400

    model_manager = current_app.config.get("MODEL_MANAGER")
    if not model_manager or not model_manager.is_ready():
        return jsonify({"success": False, "error": "Face recognition models are not ready"}), 503

    faces = detect_faces_rgb(image, model_manager.get_detector())
    face_guidance = _face_capture_guidance(faces, image)
    if face_guidance:
        return jsonify({
            "success": True,
            "faces": [{
                "student": None,
                "status": "face_not_ready",
                "box": faces[0]["box"] if len(faces) == 1 else [0, 0, 0, 0],
                "message": face_guidance,
            }],
            "message": face_guidance,
        })

    roster = {student["studentId"]: student for student in attendance_session["roster"]}
    enrolled_ids = set(roster)
    records = database.attendance_records
    threshold = get_calibrated_threshold(
        float(current_app.config.get("THRESHOLD", 0.6))
    )
    results = []
    now = datetime.now(timezone.utc)

    for face in faces:
        query_embedding = extract_embedding(face["face"])
        if query_embedding is None:
            results.append({
                "student": None,
                "status": "recognition_error",
                "message": "Unable to extract face features",
                "box": face["box"],
            })
            continue

        best_student: dict[str, Any] | None = None
        best_distance = math.inf
        for candidate in database.students.find({
            "studentId": {"$in": list(enrolled_ids)},
            "$or": [
                {"embeddings": {"$exists": True, "$ne": None}},
                {"embedding": {"$exists": True, "$ne": None}},
            ],
        }):
            stored = candidate.get("embeddings") or candidate.get("embedding")
            if not stored:
                continue
            trained_centroid = get_trained_centroid(candidate["studentId"])
            vectors = stored
            if not isinstance(vectors, (list, tuple)) or not vectors:
                logger.warning("Skipping invalid embedding for student %s", candidate.get("studentId"))
                continue
            if not isinstance(vectors[0], (list, tuple)):
                vectors = [vectors]
            if any(len(vector) != len(query_embedding) for vector in vectors):
                logger.warning("Skipping invalid embedding for student %s", candidate.get("studentId"))
                continue
            if trained_centroid is not None and len(trained_centroid) == len(query_embedding):
                mean_vector = trained_centroid
            else:
                mean_vector = [
                    sum(float(vector[index]) for vector in vectors) / len(vectors)
                    for index in range(len(query_embedding))
                ]
            query_vector = [float(value) for value in query_embedding]
            dot_product = sum(left * right for left, right in zip(query_vector, mean_vector))
            query_norm = math.sqrt(sum(value * value for value in query_vector))
            stored_norm = math.sqrt(sum(value * value for value in mean_vector))
            if query_norm == 0 or stored_norm == 0:
                continue
            distance = 1.0 - dot_product / (query_norm * stored_norm)
            if math.isfinite(distance) and distance < best_distance:
                best_distance = distance
                best_student = candidate

        confidence = round(max(0.0, min(100.0, (1.0 - best_distance) * 100.0)), 1) if best_student else None
        if best_student is None or best_distance >= threshold:
            results.append({
                "student": None,
                "status": "low_confidence" if best_student else "unknown",
                "confidence": confidence,
                "box": face["box"],
                "message": "Face confidence is below the recognition threshold" if best_student else "Unknown face",
            })
            continue

        student_id = best_student["studentId"]
        if student_id not in roster:
            results.append({
                "student": None,
                "status": "not_enrolled",
                "box": face["box"],
                "message": "Recognized student is not enrolled in this subject",
            })
            continue

        student = roster[student_id]
        attendance_date = now.date().isoformat()
        attendance_time = now.time().replace(microsecond=0).isoformat()
        record = {
            **student,
            "subjectId": attendance_session["subjectId"],
            "sessionId": database_id,
            "attendanceDate": attendance_date,
            "attendanceTime": attendance_time,
            "attendanceStatus": "Present",
            "recognitionConfidence": confidence,
            "createdAt": now,
        }
        try:
            records.insert_one(record)
            results.append({
                "student": student,
                "status": "present",
                "confidence": confidence,
                "box": face["box"],
                "message": f"{student['studentName']} marked present",
            })
        except DuplicateKeyError:
            results.append({
                "student": student,
                "status": "duplicate",
                "confidence": confidence,
                "box": face["box"],
                "message": f"{student['studentName']} is already marked present",
            })

    return jsonify({"success": True, "faces": results})


@attendance_bp.post("/attendance-sessions/<session_id>/finalize")
@teacher_required
def finalize_attendance_session(session_id: str) -> Any:
    database_id = _object_id(session_id)
    if database_id is None:
        return jsonify({"success": False, "error": "Invalid session ID"}), 400

    database = current_app.config["DB"]
    attendance_session = database.attendance_sessions.find_one({"_id": database_id})
    if not attendance_session:
        return jsonify({"success": False, "error": "Attendance session not found"}), 404
    if attendance_session.get("teacherId") != session["user_id"]:
        return jsonify({"success": False, "error": "Only the session teacher may modify it"}), 403
    if attendance_session.get("status") != "active":
        return jsonify({"success": False, "error": "Attendance session is already finalized"}), 409

    records = database.attendance_records
    now = datetime.now(timezone.utc)
    present_ids = {
        record["studentId"]
        for record in records.find({"sessionId": database_id, "attendanceStatus": "Present"})
    }
    absent_count = 0
    for student in attendance_session["roster"]:
        if student["studentId"] in present_ids:
            continue
        records.update_one(
            {"sessionId": database_id, "studentId": student["studentId"]},
            {
                "$setOnInsert": {
                    **student,
                    "subjectId": attendance_session["subjectId"],
                    "sessionId": database_id,
                    "attendanceDate": now.date().isoformat(),
                    "attendanceTime": now.time().replace(microsecond=0).isoformat(),
                    "attendanceStatus": "Absent",
                    "recognitionConfidence": None,
                    "createdAt": now,
                }
            },
            upsert=True,
        )
        absent_count += 1

    result = database.attendance_sessions.update_one(
        {"_id": database_id, "teacherId": session["user_id"], "status": "active"},
        {"$set": {"status": "finalized", "endedAt": now}},
    )
    if result.modified_count == 0:
        return jsonify({"success": False, "error": "Attendance session state changed; reload session"}), 409

    all_records = [
        _attendance_payload(record)
        for record in records.find({"sessionId": database_id}).sort("studentId", 1)
    ]
    return jsonify({
        "success": True,
        "session": _session_payload({**attendance_session, "status": "finalized", "endedAt": now}),
        "summary": {
            "totalStudents": len(attendance_session["roster"]),
            "present": len(present_ids),
            "absent": absent_count,
        },
        "records": all_records,
    })


@attendance_bp.get("/attendance-sessions/<session_id>")
@teacher_required
def get_attendance_session(session_id: str) -> Any:
    database_id = _object_id(session_id)
    if database_id is None:
        return jsonify({"success": False, "error": "Invalid session ID"}), 400
    database = current_app.config["DB"]
    attendance_session = database.attendance_sessions.find_one({"_id": database_id})
    if not attendance_session:
        return jsonify({"success": False, "error": "Attendance session not found"}), 404
    if attendance_session.get("teacherId") != session["user_id"]:
        return jsonify({"success": False, "error": "Only the session teacher may view it"}), 403
    records = [
        _attendance_payload(record)
        for record in database.attendance_records.find({"sessionId": database_id}).sort("studentId", 1)
    ]
    return jsonify({"success": True, "session": _session_payload(attendance_session), "records": records})


@attendance_bp.get("/subjects/<subject_id>/attendance-sessions")
@teacher_required
def list_subject_attendance_sessions(subject_id: str) -> Any:
    database_id = _object_id(subject_id)
    if database_id is None:
        return jsonify({"success": False, "error": "Invalid subject ID"}), 400
    database = current_app.config["DB"]
    sessions = [
        _session_payload(item)
        for item in database.attendance_sessions.find({
            "subjectId": database_id,
            "teacherId": session["user_id"],
        }).sort("startedAt", -1)
    ]
    return jsonify({"success": True, "sessions": sessions})
