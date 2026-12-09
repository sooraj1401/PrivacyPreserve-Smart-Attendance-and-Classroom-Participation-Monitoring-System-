"""
Academic Participation Analysis Engine.
Combines verified attendance, classroom attention/engagement logs, and post-class LAN
quiz comprehension scores into per-student and per-class participation summaries.
"""

from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import (
    AttendanceRecord,
    AttentionAlert,
    DailyAttendance,
    Questionnaire,
    QuestionnaireResponse,
    ShortageAlert,
    Student,
)
from app.database.shortage_engine import evaluate_student_shortage


def _participation_band(score: float, is_shortage: bool, has_sessions: bool) -> str:
    if is_shortage and has_sessions:
        return "AT_RISK"
    if score >= 85.0:
        return "EXCELLENT"
    if score >= 70.0:
        return "GOOD"
    if score >= 50.0:
        return "MODERATE"
    return "AT_RISK"


def _compute_student_metrics(
    db: Session,
    student: Student,
    total_active_quizzes: int,
) -> Dict[str, Any]:
    """Compute attendance, attention, quiz comprehension, and composite participation score."""
    evaluate_student_shortage(db, student.student_id)

    att_records = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.student_id == student.student_id)
        .all()
    )
    total_sessions = len(att_records)
    present_sessions = sum(
        1 for r in att_records if r.status in ("VERIFIED_PRESENT", "PROVISIONAL", "PROVISIONAL_PRESENT")
    )
    verified_sessions = sum(1 for r in att_records if r.status == "VERIFIED_PRESENT")

    if total_sessions > 0:
        attendance_pct = round((present_sessions / float(total_sessions)) * 100.0, 1)
    else:
        # Check daily morning kiosk attendance if no period sessions recorded yet
        daily_count = (
            db.query(DailyAttendance)
            .filter(DailyAttendance.student_id == student.student_id)
            .count()
        )
        attendance_pct = 100.0 if daily_count > 0 else 0.0

    # Attention alerts penalty (only counted when student has attended at least 1 session/day)
    alerts = (
        db.query(AttentionAlert)
        .filter(AttentionAlert.student_id == student.student_id)
        .all()
    )
    not_engaged_alerts = sum(1 for a in alerts if a.alert_level == "NOT_ENGAGED")
    total_alerts = len(alerts)
    if attendance_pct > 0.0:
        attention_score_pct = round(max(0.0, 100.0 - (not_engaged_alerts * 10.0) - ((total_alerts - not_engaged_alerts) * 5.0)), 1)
    else:
        attention_score_pct = 0.0

    # Post-class quiz responses
    quiz_responses = (
        db.query(QuestionnaireResponse)
        .filter(QuestionnaireResponse.student_id == student.student_id)
        .all()
    )
    quizzes_completed = len(quiz_responses)
    if quizzes_completed > 0:
        avg_quiz_score_pct = round(
            sum(float(r.score_pct) for r in quiz_responses) / float(quizzes_completed), 1
        )
    else:
        avg_quiz_score_pct = 0.0

    quiz_participation_pct = (
        round(min(100.0, (quizzes_completed / float(total_active_quizzes)) * 100.0), 1)
        if total_active_quizzes > 0
        else 0.0
    )

    # Composite Academic Participation Index:
    # 40% Attendance + 30% Classroom Attention + 30% Post-Class Quiz Comprehension
    participation_score = round(
        (0.40 * attendance_pct) + (0.30 * attention_score_pct) + (0.30 * avg_quiz_score_pct),
        1,
    )

    is_shortage = total_sessions > 0 and attendance_pct < settings.MIN_ATTENDANCE_PERCENTAGE
    active_shortage_alerts = (
        db.query(ShortageAlert)
        .filter(
            ShortageAlert.student_id == student.student_id,
            ShortageAlert.status == "ACTIVE",
        )
        .count()
    )
    band = _participation_band(participation_score, is_shortage, total_sessions > 0)

    return {
        "student_id": student.student_id,
        "roll_no": student.roll_no,
        "full_name": student.full_name,
        "student_class": student.student_class or "10",
        "section": student.section or "A",
        "total_sessions": total_sessions,
        "verified_sessions": verified_sessions,
        "present_sessions": present_sessions,
        "attendance_pct": attendance_pct,
        "attention_alerts_count": total_alerts,
        "not_engaged_alerts": not_engaged_alerts,
        "attention_score_pct": attention_score_pct,
        "quizzes_completed": quizzes_completed,
        "total_quizzes": total_active_quizzes,
        "quiz_participation_pct": quiz_participation_pct,
        "avg_quiz_score_pct": avg_quiz_score_pct,
        "participation_score": participation_score,
        "band": band,
        "is_shortage": is_shortage,
        "active_shortage_alerts": active_shortage_alerts,
    }


def compute_academic_participation_summary(
    db: Session,
    student_class: Optional[str] = None,
    section: Optional[str] = None,
) -> Dict[str, Any]:
    """Build class-level and per-student Academic Participation Summary."""
    query = db.query(Student).filter(Student.active_status == True)
    if student_class and student_class.strip():
        query = query.filter(Student.student_class == student_class.strip())
    if section and section.strip():
        query = query.filter(Student.section == section.strip().upper())

    students = query.order_by(Student.student_class.asc(), Student.section.asc(), Student.roll_no.asc()).all()
    total_quizzes = db.query(Questionnaire).count()

    rows = [_compute_student_metrics(db, st, total_quizzes) for st in students]
    total = len(rows)

    if total > 0:
        avg_att = round(sum(r["attendance_pct"] for r in rows) / total, 1)
        avg_att_score = round(sum(r["attention_score_pct"] for r in rows) / total, 1)
        avg_quiz = round(sum(r["avg_quiz_score_pct"] for r in rows) / total, 1)
        avg_part = round(sum(r["participation_score"] for r in rows) / total, 1)
        quiz_completion_rate = round(
            (sum(1 for r in rows if r["quizzes_completed"] > 0) / float(total)) * 100.0, 1
        )
    else:
        avg_att = avg_att_score = avg_quiz = avg_part = quiz_completion_rate = 0.0

    at_risk_count = sum(1 for r in rows if r["band"] == "AT_RISK")
    shortage_count = sum(1 for r in rows if r["is_shortage"])

    return {
        "filters": {
            "student_class": student_class.strip() if student_class and student_class.strip() else "ALL",
            "section": section.strip().upper() if section and section.strip() else "ALL",
        },
        "summary": {
            "total_students": total,
            "total_quizzes": total_quizzes,
            "avg_attendance_pct": avg_att,
            "avg_attention_score_pct": avg_att_score,
            "avg_quiz_score_pct": avg_quiz,
            "avg_participation_score": avg_part,
            "quiz_completion_rate_pct": quiz_completion_rate,
            "at_risk_count": at_risk_count,
            "shortage_count": shortage_count,
        },
        "students": rows,
    }


def get_student_participation_profile(db: Session, roll_no: str) -> Optional[Dict[str, Any]]:
    """Return single-student participation profile (zero peer data)."""
    student = db.query(Student).filter(Student.roll_no == roll_no.strip()).first()
    if not student:
        return None
    total_quizzes = db.query(Questionnaire).count()
    metrics = _compute_student_metrics(db, student, total_quizzes)

    responses = (
        db.query(QuestionnaireResponse, Questionnaire)
        .join(Questionnaire, QuestionnaireResponse.quiz_id == Questionnaire.quiz_id)
        .filter(QuestionnaireResponse.student_id == student.student_id)
        .order_by(QuestionnaireResponse.submitted_at.desc())
        .all()
    )
    metrics["quiz_history"] = [
        {
            "quiz_id": q.quiz_id,
            "title": q.title,
            "score_pct": r.score_pct,
            "completion_time_sec": r.completion_time_sec,
            "submitted_at": r.submitted_at.isoformat() if r.submitted_at else None,
        }
        for r, q in responses
    ]
    return metrics
