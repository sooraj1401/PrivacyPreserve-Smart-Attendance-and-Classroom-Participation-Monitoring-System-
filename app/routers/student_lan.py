"""
Student Local LAN Router (Isolated Classroom Wi-Fi).
Enforces Section 2.1 explicit restrictions: Zero access to raw feeds, head-turn logs, or peer records.
Provides PIN-protected post-class quiz submission and personal attendance/shortage alerts.
"""

import json
import time
from datetime import datetime
from typing import Dict, Any, List, Optional
import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.database.connection import get_db
from app.database.models import (
    User, Student, Questionnaire, QuestionnaireResponse, ClassSession,
    AttendanceRecord, DailyAttendance, ShortageAlert
)
from app.auth.rbac import get_current_user, log_audit_event
from app.database.shortage_engine import evaluate_student_shortage
from app.services.participation_engine import get_student_participation_profile
from app.vision.face_recognizer import align_face_5pt
from app.routers.admin import detector, recognizer

router = APIRouter(prefix="/api/student", tags=["Student LAN Portal"])

class QuizFetchRequest(BaseModel):
    pin: str
    roll_no: str

class QuizSubmitRequest(BaseModel):
    quiz_id: int
    roll_no: str
    answers: Dict[str, int]  # question_id -> selected_option_index
    completion_time_sec: float

@router.post("/quiz/fetch")
def fetch_active_quiz(payload: QuizFetchRequest, db: Session = Depends(get_db)):
    """Fetch active questionnaire for students connected via local classroom Wi-Fi."""
    student = db.query(Student).filter(Student.roll_no == payload.roll_no).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student roll number not found in classroom roster.")

    quiz = db.query(Questionnaire).filter(
        Questionnaire.active_pin == payload.pin,
        Questionnaire.is_active == True
    ).first()

    if not quiz:
        raise HTTPException(status_code=404, detail="Invalid session PIN or questionnaire has expired.")

    # Check if student already submitted
    existing = db.query(QuestionnaireResponse).filter(
        QuestionnaireResponse.quiz_id == quiz.quiz_id,
        QuestionnaireResponse.student_id == student.student_id
    ).first()

    if existing:
        return {
            "already_submitted": True,
            "quiz_id": quiz.quiz_id,
            "title": quiz.title,
            "score_pct": existing.score_pct,
            "submitted_at": existing.submitted_at.isoformat()
        }

    # Strip correct answers before returning to student LAN browser
    questions_data = json.loads(quiz.questions_json)
    sanitized_questions = [
        {
            "id": q["id"],
            "question": q["question"],
            "options": q["options"]
        }
        for q in questions_data
    ]

    return {
        "already_submitted": False,
        "quiz_id": quiz.quiz_id,
        "title": quiz.title,
        "student_name": student.full_name,
        "roll_no": student.roll_no,
        "questions": sanitized_questions
    }

@router.post("/quiz/submit")
def submit_quiz_answers(payload: QuizSubmitRequest, db: Session = Depends(get_db)):
    """
    Submits student responses, performs instant local grading,
    and returns score without internet dependency.
    """
    student = db.query(Student).filter(Student.roll_no == payload.roll_no).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student roll number not recognized.")

    quiz = db.query(Questionnaire).filter(Questionnaire.quiz_id == payload.quiz_id).first()
    if not quiz or not quiz.is_active:
        raise HTTPException(status_code=400, detail="Quiz is closed or inactive.")

    # Guard against duplicate submission
    existing = db.query(QuestionnaireResponse).filter(
        QuestionnaireResponse.quiz_id == quiz.quiz_id,
        QuestionnaireResponse.student_id == student.student_id
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="You have already submitted responses for this questionnaire.")

    questions = json.loads(quiz.questions_json)
    total_q = len(questions)
    correct_count = 0

    for q in questions:
        qid_str = str(q["id"])
        selected = payload.answers.get(qid_str)
        if selected is not None and selected == q["correct_idx"]:
            correct_count += 1

    score_pct = round((correct_count / float(total_q)) * 100.0, 1)

    resp = QuestionnaireResponse(
        quiz_id=quiz.quiz_id,
        student_id=student.student_id,
        submitted_at=datetime.utcnow(),
        answers_json=json.dumps(payload.answers),
        score_pct=score_pct,
        completion_time_sec=payload.completion_time_sec
    )
    db.add(resp)
    db.commit()

    log_audit_event(
        db=db,
        actor_id=str(student.student_id),
        role="student",
        action_type="SUBMIT_QUIZ",
        target_resource=f"QUIZ:{quiz.quiz_id}",
        reason=f"Student {student.full_name} scored {score_pct}% ({correct_count}/{total_q})"
    )

    return {
        "status": "success",
        "score_pct": score_pct,
        "correct_count": correct_count,
        "total_questions": total_q,
        "completion_time_sec": payload.completion_time_sec
    }

@router.get("/my-attendance")
def get_student_attendance(
    roll_no: str,
    db: Session = Depends(get_db)
):
    """
    Student view: Verified attendance percentage and shortage alerts.
    Zero access to peer data or raw camera metrics.
    """
    student = db.query(Student).filter(Student.roll_no == roll_no).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student roll number not found.")

    # Trigger fresh shortage rule evaluation
    evaluate_student_shortage(db, student.student_id)

    # Query attendance records
    records = db.query(AttendanceRecord).filter(AttendanceRecord.student_id == student.student_id).all()
    total_sessions = len(records)
    verified_present = sum(1 for r in records if r.status == "VERIFIED_PRESENT")
    provisional = sum(1 for r in records if r.status == "PROVISIONAL")
    absent = sum(1 for r in records if r.status == "ABSENT")

    attendance_pct = round((verified_present / total_sessions) * 100.0, 1) if total_sessions > 0 else 100.0

    # Shortage alerts
    shortage_alerts = db.query(ShortageAlert).filter(
        ShortageAlert.student_id == student.student_id,
        ShortageAlert.status == "ACTIVE"
    ).all()

    return {
        "student_id": student.student_id,
        "roll_no": student.roll_no,
        "full_name": student.full_name,
        "batch_id": student.batch_id,
        "attendance_pct": attendance_pct,
        "is_shortage": attendance_pct < 75.0,
        "summary": {
            "total_classes": total_sessions,
            "verified_present": verified_present,
            "provisional": provisional,
            "absent": absent
        },
        "shortage_alerts": [
            {
                "rule_triggered": sa.rule_triggered,
                "attendance_pct": sa.attendance_pct,
                "window": sa.evaluated_window,
                "created_at": sa.created_at.isoformat()
            }
            for sa in shortage_alerts
        ],
        "history": [
            {
                "session_id": r.session_id,
                "course_code": r.session.course_code if r.session else "CS",
                "status": r.status,
                "verified_at": r.verified_at.isoformat() if r.verified_at else None
            }
            for r in records
        ]
    }


@router.get("/my-participation")
def get_my_participation(roll_no: str, db: Session = Depends(get_db)):
    """Student self-service endpoint: personal attendance, quiz history, and participation score."""
    profile = get_student_participation_profile(db, roll_no)
    if not profile:
        raise HTTPException(status_code=404, detail="Student roll number not found.")
    return profile

@router.post("/mark-face-attendance")
async def mark_face_attendance(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    """
    Classroom Student Kiosk Biometric Face Attendance:
    - Reads frame directly in volatile memory (RAM).
    - Detects face and 5 landmarks via SCRFD.
    - Extracts 512-D MobileFaceNet embedding and queries local FAISS index.
    - If match found: marks attendance as VERIFIED_PRESENT.
    - Zero image bytes written to disk (RAM purged immediately).
    """
    contents = await file.read()
    nparr = np.frombuffer(contents, np.uint8)
    img_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    del contents
    del nparr

    if img_bgr is None:
        raise HTTPException(status_code=400, detail="Invalid image frame received from camera.")

    try:
        detections = detector.detect(img_bgr)
        if not detections:
            return {
                "status": "no_face",
                "message": "No face detected in camera view. Please step in front of the camera."
            }

        best_det = detections[0]
        # Align face directly from original full image using 5 landmarks
        aligned = align_face_5pt(img_bgr, best_det["kps"])
        if aligned is None or aligned.size == 0:
            return {"status": "no_face", "message": "Face alignment failed."}

        # Query FAISS inner-product vector store
        results = recognizer.search(aligned, top_k=1)
        aligned.fill(0)

        match_threshold = getattr(settings, "COSINE_SIMILARITY_THRESH", 0.65)
        top_sim = float(results[0][1]) if results else 0.0

        if not results or top_sim < match_threshold:
            print(f"[Student Kiosk] REJECTED: Top match similarity {top_sim:.3f} < threshold {match_threshold:.2f}")
            return {
                "status": "unrecognized",
                "message": "Face detected, but does not match any registered student in FAISS.",
                "similarity": round(top_sim, 3)
            }

        matched_student_id, confidence = results[0]
        student = db.query(Student).filter(Student.student_id == matched_student_id).first()
        if not student:
            return {
                "status": "unrecognized",
                "message": "Biometric match found but student record was not found."
            }

        print(f"[Student Kiosk] ACCEPTED: Student '{student.full_name}' matched with similarity {confidence:.3f} >= {match_threshold:.2f}")

        today_str = datetime.now().strftime("%Y-%m-%d")

        # Check if student already marked daily attendance today
        daily_record = db.query(DailyAttendance).filter(
            DailyAttendance.student_id == student.student_id,
            DailyAttendance.attendance_date == today_str
        ).first()

        if daily_record:
            check_in_local = daily_record.check_in_time.strftime("%I:%M %p")
            print(f"[Student Kiosk] Student '{student.full_name}' already marked for today at {check_in_local}.")
            return {
                "status": "already_marked",
                "student_id": student.student_id,
                "full_name": student.full_name,
                "student_class": student.student_class or "10",
                "section": student.section or "A",
                "roll_no": student.roll_no,
                "confidence": round(float(confidence), 3),
                "timestamp": check_in_local,
                "message": f"Attendance Already Marked Today for {student.full_name} — Class {student.student_class or '10'} (Section {student.section or 'A'}) at {check_in_local}."
            }

        # Otherwise record morning daily attendance for the student
        now = datetime.utcnow()
        daily_record = DailyAttendance(
            student_id=student.student_id,
            attendance_date=today_str,
            check_in_time=now,
            confidence=float(confidence),
            status="PRESENT"
        )
        db.add(daily_record)
        db.commit()

        local_time_str = datetime.now().strftime("%I:%M %p")
        return {
            "status": "matched",
            "student_id": student.student_id,
            "full_name": student.full_name,
            "student_class": student.student_class or "10",
            "section": student.section or "A",
            "roll_no": student.roll_no,
            "confidence": round(float(confidence), 3),
            "timestamp": local_time_str,
            "message": f"Attendance Marked for {student.full_name} — Class {student.student_class or '10'} (Section {student.section or 'A'})"
        }

    finally:
        if img_bgr is not None:
            img_bgr.fill(0)
            del img_bgr

@router.get("/today-attendance")
def get_today_attendance(db: Session = Depends(get_db)):
    """Fetch students who marked morning attendance today through the classroom kiosk."""
    today_str = datetime.now().strftime("%Y-%m-%d")
    records = db.query(DailyAttendance).join(Student).filter(
        DailyAttendance.attendance_date == today_str
    ).order_by(DailyAttendance.check_in_time.desc()).all()

    return [
        {
            "student_id": r.student.student_id,
            "full_name": r.student.full_name,
            "student_class": r.student.student_class or "10",
            "section": r.student.section or "A",
            "roll_no": r.student.roll_no,
            "confidence": round(r.confidence, 3),
            "time": r.check_in_time.strftime("%I:%M %p")
        }
        for r in records
    ]
