import base64
import binascii
import io
import logging
import time
from typing import Any

from flask import Blueprint, current_app, jsonify, request, session

from management.routes import _valid_student_id, teacher_required

face_profiles_bp = Blueprint("face_profiles", __name__, url_prefix="/api/management")
logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 5 * 1024 * 1024
REQUIRED_SAMPLE_COUNT = 5


def _read_capture(image_data: str) -> tuple[Any, Any] | tuple[None, str]:
    from PIL import Image, UnidentifiedImageError

    if not isinstance(image_data, str):
        return None, "Each capture must be a base64 image"
    encoded = image_data.split(",", 1)[1] if image_data.startswith("data:") and "," in image_data else image_data
    try:
        image_bytes = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        return None, "Invalid image data"
    if not image_bytes or len(image_bytes) > MAX_IMAGE_BYTES:
        return None, "Each image must be smaller than 5 MB"

    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            if source.format not in {"JPEG", "PNG", "WEBP"}:
                return None, "Capture must be a JPEG, PNG, or WebP image"
            if source.width < 320 or source.height < 240:
                return None, "Capture resolution must be at least 320 × 240"
            source.load()
            image = source.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return None, "Capture is not a valid image"
    return image, None


def extract_capture_embeddings(images: list[str], detector: Any) -> tuple[list[list[float]] | None, str | None]:
    import cv2
    import numpy as np

    from student.registration import detect_faces_rgb, extract_embedding

    if not isinstance(images, list) or len(images) != REQUIRED_SAMPLE_COUNT:
        return None, f"Exactly {REQUIRED_SAMPLE_COUNT} face samples are required"

    embeddings: list[list[float]] = []
    for index, image_data in enumerate(images):
        image, error = _read_capture(image_data)
        if error:
            return None, f"Sample {index + 1}: {error}"

        rgb_image = np.asarray(image)
        faces = detect_faces_rgb(rgb_image, detector)
        if len(faces) != 1:
            return None, f"Sample {index + 1}: ensure exactly one clear face is visible"

        face = faces[0]["face"]
        gray = cv2.cvtColor(face, cv2.COLOR_RGB2GRAY)
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        brightness = float(np.mean(gray))
        contrast = float(np.std(gray))
        if sharpness < 20 or brightness < 35 or brightness > 225 or contrast < 18:
            return None, f"Sample {index + 1}: face image is blurry or poorly lit; recapture it"

        embedding = extract_embedding(face)
        if embedding is None:
            return None, f"Sample {index + 1}: could not extract face features"
        vector = np.asarray(embedding, dtype=np.float32)
        if vector.ndim != 1 or vector.size == 0 or not np.isfinite(vector).all():
            return None, f"Sample {index + 1}: extracted face features are invalid"
        embeddings.append(vector.tolist())

    if len({len(embedding) for embedding in embeddings}) != 1:
        return None, "Face samples produced incompatible embeddings"
    return embeddings, None


@face_profiles_bp.post("/students/<student_id>/face-profile")
@teacher_required
def register_face_profile(student_id: str) -> Any:
    if not _valid_student_id(student_id):
        return jsonify({"success": False, "error": "Invalid student ID"}), 400

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "A JSON object is required"}), 400
    replace_existing = data.get("replaceExisting", False)
    if not isinstance(replace_existing, bool):
        return jsonify({"success": False, "error": "replaceExisting must be a boolean"}), 400

    database = current_app.config["DB"]
    students = database.students
    student = students.find_one({"studentId": student_id})
    if not student:
        return jsonify({"success": False, "error": "Student not found"}), 404
    existing_embeddings = student.get("embeddings") or student.get("embedding")
    if existing_embeddings and not replace_existing:
        return jsonify({
            "success": False,
            "error": "A face profile already exists. Confirm an explicit update before registering again.",
        }), 409

    model_manager = current_app.config.get("MODEL_MANAGER")
    if not model_manager or not model_manager.is_ready():
        return jsonify({"success": False, "error": "Face recognition models are not ready"}), 503

    embeddings, error = extract_capture_embeddings(data.get("images"), model_manager.get_detector())
    if error:
        return jsonify({"success": False, "error": error}), 400

    filter_query: dict[str, Any] = {"studentId": student_id}
    if not replace_existing:
        filter_query["$and"] = [
            {"$or": [
                {"embeddings": {"$exists": False}},
                {"embeddings": None},
                {"embeddings": []},
            ]},
            {"$or": [
                {"embedding": {"$exists": False}},
                {"embedding": None},
                {"embedding": []},
            ]},
        ]

    result = students.update_one(
        filter_query,
        {
            "$set": {
                "embeddings": embeddings,
                "face_registered": True,
                "face_registered_at": time.time(),
                "face_registered_by": session["user_id"],
                "face_embedding_model": "Facenet512",
            }
        },
    )
    if result.matched_count == 0:
        if not students.find_one({"studentId": student_id}):
            return jsonify({"success": False, "error": "Student not found"}), 404
        return jsonify({
            "success": False,
            "error": "A face profile was registered concurrently. Confirm an explicit update to replace it.",
        }), 409

    logger.info("Registered face profile for student %s", student_id)
    return jsonify({
        "success": True,
        "studentId": student_id,
        "samples": len(embeddings),
        "message": "Face profile registered successfully",
    })
