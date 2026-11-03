"""
Attendance Shortage Rules Engine.
Evaluates attendance percentages and streaks against institutional thresholds (<75% or 3 consecutive absences).
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
from sqlalchemy.orm import Session
from app.config import settings
from app.database.models import Student, ClassSession, AttendanceRecord, ShortageAlert, AuditEvent

def evaluate_student_shortage(db: Session, student_id: int, course_code: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Evaluates attendance rules for a specific student:
    Rule 1: Overall attendance < 75%
    Rule 2: Consecutive absence streak >= 3
    """
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        return []

    # Query all completed or active sessions
    query = db.query(ClassSession)
    if course_code:
        query = query.filter(ClassSession.course_code == course_code)
    sessions = query.order_by(ClassSession.start_time.asc()).all()
    total_sessions = len(sessions)
    if total_sessions == 0:
        return []

    session_ids = [s.session_id for s in sessions]
    records = db.query(AttendanceRecord).filter(
        AttendanceRecord.student_id == student_id,
        AttendanceRecord.session_id.in_(session_ids)
    ).all()
    record_map = {r.session_id: r for r in records}

    present_count = 0
    consecutive_absences = 0
    max_consecutive = 0

    for sess in sessions:
        rec = record_map.get(sess.session_id)
        if rec and rec.status == "VERIFIED_PRESENT":
            present_count += 1
            consecutive_absences = 0
        else:
            consecutive_absences += 1
            max_consecutive = max(max_consecutive, consecutive_absences)

    pct = (present_count / float(total_sessions)) * 100.0
    generated_alerts = []

    # Rule 1: Below 75%
    if pct < settings.MIN_ATTENDANCE_PERCENTAGE and total_sessions >= 3:
        rule_name = f"BELOW_{int(settings.MIN_ATTENDANCE_PERCENTAGE)}_PERCENT"
        window_desc = f"{present_count}/{total_sessions} Classes ({pct:.1f}%)"
        
        # Check if already flagged
        existing = db.query(ShortageAlert).filter(
            ShortageAlert.student_id == student_id,
            ShortageAlert.rule_triggered == rule_name,
            ShortageAlert.status == "ACTIVE"
        ).first()

        if not existing:
            alert = ShortageAlert(
                student_id=student_id,
                rule_triggered=rule_name,
                attendance_pct=round(pct, 1),
                evaluated_window=window_desc,
                status="ACTIVE"
            )
            db.add(alert)
            generated_alerts.append({
                "student_id": student_id,
                "student_name": student.full_name,
                "rule": rule_name,
                "pct": pct,
                "window": window_desc
            })

    # Rule 2: Consecutive Absences >= 3
    if consecutive_absences >= settings.CONSECUTIVE_ABSENCE_ALERT_LIMIT:
        rule_name = f"CONSECUTIVE_ABSENCE_{settings.CONSECUTIVE_ABSENCE_ALERT_LIMIT}"
        window_desc = f"Absent for last {consecutive_absences} consecutive classes"

        existing = db.query(ShortageAlert).filter(
            ShortageAlert.student_id == student_id,
            ShortageAlert.rule_triggered == rule_name,
            ShortageAlert.status == "ACTIVE"
        ).first()

        if not existing:
            alert = ShortageAlert(
                student_id=student_id,
                rule_triggered=rule_name,
                attendance_pct=round(pct, 1),
                evaluated_window=window_desc,
                status="ACTIVE"
            )
            db.add(alert)
            generated_alerts.append({
                "student_id": student_id,
                "student_name": student.full_name,
                "rule": rule_name,
                "pct": pct,
                "window": window_desc
            })

    db.commit()
    return generated_alerts

def evaluate_all_students_shortage(db: Session, course_code: Optional[str] = None) -> List[Dict[str, Any]]:
    """Runs shortage evaluation across all active students."""
    students = db.query(Student).filter(Student.active_status == True).all()
    all_alerts = []
    for st in students:
        alerts = evaluate_student_shortage(db, st.student_id, course_code)
        all_alerts.extend(alerts)
    return all_alerts
