"""Shared MongoDB connection, indexes, and idempotent DIU seed data."""

import os
from functools import lru_cache
from typing import Any

from dotenv import load_dotenv
from pymongo import ASCENDING, MongoClient

load_dotenv()


@lru_cache(maxsize=1)
def get_mongo_client() -> MongoClient:
    """Return the process-wide MongoDB client."""
    uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
    return MongoClient(uri, serverSelectionTimeoutMS=5000)


def get_database(name: str | None = None) -> Any:
    """Return the configured database, or a named database on the same client."""
    database_name = name or os.getenv("DATABASE_NAME", "facerecognition")
    return get_mongo_client()[database_name]


def initialize_database(database: Any) -> None:
    """Create uniqueness constraints and seed DIU records without overwriting edits."""
    students = database.students
    subjects = database.subjects
    enrollments = database.enrollments
    attendance_sessions = database.attendance_sessions
    attendance_records = database.attendance_records

    students.create_index(
        [("studentId", ASCENDING)],
        unique=True,
        partialFilterExpression={"studentId": {"$type": "string"}},
        name="student_id_unique",
    )

    for subject in subjects.find({"subjectName": {"$type": "string"}}):
        subject_name_key = subject["subjectName"].strip().casefold()
        if subject_name_key:
            subjects.update_one(
                {"_id": subject["_id"]},
                {"$set": {"subjectNameKey": subject_name_key}},
            )
    subjects.create_index(
        [("subjectNameKey", ASCENDING)],
        unique=True,
        partialFilterExpression={"subjectNameKey": {"$type": "string"}},
        name="subject_name_unique",
    )
    enrollments.create_index(
        [("studentId", ASCENDING), ("subjectId", ASCENDING)],
        unique=True,
        partialFilterExpression={
            "studentId": {"$type": "string"},
            "subjectId": {"$type": "objectId"},
        },
        name="student_subject_unique",
    )
    enrollments.create_index([("subjectId", ASCENDING)], name="subject_enrollments")
    attendance_sessions.create_index(
        [("teacherId", ASCENDING), ("startedAt", -1)],
        name="teacher_attendance_sessions",
    )
    attendance_sessions.create_index(
        [("subjectId", ASCENDING), ("startedAt", -1)],
        name="subject_attendance_sessions",
    )
    attendance_records.create_index(
        [("sessionId", ASCENDING), ("studentId", ASCENDING)],
        unique=True,
        partialFilterExpression={
            "sessionId": {"$type": "objectId"},
            "studentId": {"$type": "string"},
        },
        name="session_student_attendance_unique",
    )
    attendance_records.create_index(
        [("subjectId", ASCENDING), ("attendanceDate", ASCENDING)],
        name="subject_attendance_date",
    )

    student_seeds = (
        {
            "studentId": "0242310005131011",
            "studentName": "Abdur Rauf",
            "section": "A",
            "academicSession": "L4-T3",
        },
        {
            "studentId": "0242310005131023",
            "studentName": "Refatul Islam",
            "section": "A",
            "academicSession": "L4-T3",
        },
    )
    for student in student_seeds:
        students.update_one(
            {"studentId": student["studentId"]},
            {
                "$setOnInsert": {
                    **student,
                    "status": "active",
                }
            },
            upsert=True,
        )

    subject_seeds = (
        "Machine Learning and Artificial Neural Network",
        "Engineering Economics",
    )
    for subject_name in subject_seeds:
        subject_name_key = subject_name.casefold()
        subjects.update_one(
            {"subjectNameKey": subject_name_key},
            {
                "$setOnInsert": {
                    "subjectName": subject_name,
                    "subjectNameKey": subject_name_key,
                    "active": True,
                }
            },
            upsert=True,
        )

    student_ids = [student["studentId"] for student in student_seeds]
    subject_ids = [
        subject["_id"]
        for subject in subjects.find(
            {"subjectNameKey": {"$in": [name.casefold() for name in subject_seeds]}},
            {"_id": 1},
        )
    ]
    for student_id in student_ids:
        for subject_id in subject_ids:
            enrollments.update_one(
                {"studentId": student_id, "subjectId": subject_id},
                {
                    "$setOnInsert": {
                        "studentId": student_id,
                        "subjectId": subject_id,
                    }
                },
                upsert=True,
            )
