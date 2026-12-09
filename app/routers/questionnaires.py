"""
Post-Class LAN Questionnaire Router (Authoring & Real-Time Analytics).
Enforces FR-06: Teacher questionnaire builder and automated comprehension metrics.
"""

import json
import random
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import User, ClassSession, Questionnaire, QuestionnaireResponse
from app.auth.rbac import require_roles, log_audit_event
from app.services.participation_engine import compute_academic_participation_summary

router = APIRouter(prefix="/api/quiz", tags=["Post-Class LAN Questionnaires"])

class QuestionItem(BaseModel):
    id: int
    question: str
    options: List[str]
    correct_idx: int  # 0-indexed

class CreateQuizRequest(BaseModel):
    title: str = "Post-Lecture Comprehension Quiz"
    questions: List[QuestionItem]
    duration_minutes: int = 15

@router.post("/create")
def create_questionnaire(
    payload: CreateQuizRequest,
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    session = db.query(ClassSession).filter(ClassSession.session_status == "ACTIVE").first()
    if not session:
        session = db.query(ClassSession).order_by(ClassSession.session_id.desc()).first()
        if not session:
            raise HTTPException(status_code=400, detail="No active or existing class session.")

    if len(payload.questions) < 1 or len(payload.questions) > 10:
        raise HTTPException(status_code=400, detail="Questionnaire must contain between 1 and 10 questions.")

    # Generate 6-digit PIN for classroom LAN access
    active_pin = f"{random.randint(100000, 999999)}"
    now = datetime.utcnow()
    expires_at = now + timedelta(minutes=payload.duration_minutes)

    # Deactivate previous quizzes for this session
    db.query(Questionnaire).filter(
        Questionnaire.session_id == session.session_id
    ).update({"is_active": False})

    quiz = Questionnaire(
        session_id=session.session_id,
        created_by=current_user.user_id,
        title=payload.title,
        questions_json=json.dumps([q.dict() for q in payload.questions]),
        published_at=now,
        expires_at=expires_at,
        active_pin=active_pin,
        is_active=True
    )
    db.add(quiz)
    db.commit()
    db.refresh(quiz)

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role=current_user.role,
        action_type="PUBLISH_QUIZ",
        target_resource=f"QUIZ:{quiz.quiz_id}:PIN:{active_pin}",
        reason=f"Published '{payload.title}' with PIN {active_pin} for {session.course_code}"
    )

    return {
        "status": "published",
        "quiz_id": quiz.quiz_id,
        "active_pin": active_pin,
        "title": quiz.title,
        "expires_at": expires_at.isoformat(),
        "questions_count": len(payload.questions)
    }

@router.get("/active-analytics")
def get_quiz_analytics(
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    """Aggregates post-class questionnaire responses and comprehension metrics."""
    quiz = db.query(Questionnaire).filter(Questionnaire.is_active == True).order_by(Questionnaire.quiz_id.desc()).first()
    if not quiz:
        # Check most recent
        quiz = db.query(Questionnaire).order_by(Questionnaire.quiz_id.desc()).first()
        if not quiz:
            return {"has_quiz": False}

    questions = json.loads(quiz.questions_json)
    responses = db.query(QuestionnaireResponse).filter(QuestionnaireResponse.quiz_id == quiz.quiz_id).all()

    total_submissions = len(responses)
    avg_score = float(np.mean([r.score_pct for r in responses])) if total_submissions > 0 else 0.0

    # Breakdown by question
    question_stats = []
    for q_idx, q in enumerate(questions):
        correct_count = 0
        for r in responses:
            try:
                ans = json.loads(r.answers_json)
                if ans.get(str(q["id"])) == q["correct_idx"] or ans.get(q["id"]) == q["correct_idx"]:
                    correct_count += 1
            except Exception:
                pass
        accuracy = round((correct_count / total_submissions) * 100.0, 1) if total_submissions > 0 else 0.0
        question_stats.append({
            "id": q["id"],
            "question": q["question"],
            "correct_option": q["options"][q["correct_idx"]],
            "correct_submissions": correct_count,
            "accuracy_pct": accuracy
        })

    return {
        "has_quiz": True,
        "quiz_id": quiz.quiz_id,
        "title": quiz.title,
        "active_pin": quiz.active_pin,
        "is_active": quiz.is_active,
        "expires_at": quiz.expires_at.isoformat() if quiz.expires_at else None,
        "total_submissions": total_submissions,
        "average_score_pct": round(avg_score, 1),
        "question_stats": question_stats,
        "student_responses": [
            {
                "student_id": r.student_id,
                "student_name": r.student.full_name if r.student else "Student",
                "roll_no": r.student.roll_no if r.student else "N/A",
                "score_pct": r.score_pct,
                "completion_time_sec": r.completion_time_sec,
                "submitted_at": r.submitted_at.isoformat()
            }
            for r in responses
        ]
    }


@router.get("/list")
def list_questionnaires(
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db),
):
    """List published post-class quizzes with PIN, response count, and average score."""
    quizzes = db.query(Questionnaire).order_by(Questionnaire.quiz_id.desc()).limit(25).all()
    items = []
    for q in quizzes:
        resps = db.query(QuestionnaireResponse).filter(QuestionnaireResponse.quiz_id == q.quiz_id).all()
        avg_sc = round(sum(float(r.score_pct) for r in resps) / len(resps), 1) if resps else 0.0
        try:
            q_count = len(json.loads(q.questions_json))
        except Exception:
            q_count = 0
        items.append({
            "quiz_id": q.quiz_id,
            "title": q.title,
            "active_pin": q.active_pin,
            "is_active": q.is_active,
            "questions_count": q_count,
            "submissions": len(resps),
            "average_score_pct": avg_sc,
            "published_at": q.published_at.isoformat() if q.published_at else None,
        })
    return {"quizzes": items}


@router.post("/{quiz_id}/toggle")
def toggle_questionnaire_status(
    quiz_id: int,
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db),
):
    """Activate or close a questionnaire."""
    quiz = db.query(Questionnaire).filter(Questionnaire.quiz_id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Questionnaire not found.")
    quiz.is_active = not quiz.is_active
    db.commit()
    return {"status": "success", "quiz_id": quiz.quiz_id, "is_active": quiz.is_active}


@router.get("/participation-summary")
def get_academic_participation_summary(
    student_class: Optional[str] = Query(None),
    section: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db),
):
    """Return combined attendance, classroom attention, and quiz comprehension participation summary."""
    return compute_academic_participation_summary(
        db=db,
        student_class=student_class,
        section=section,
    )
