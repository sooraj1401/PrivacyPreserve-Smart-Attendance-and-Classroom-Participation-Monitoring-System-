"""
Database CRUD Operations for Classroom Engagement, Attendance, and Session Management.
100% Offline execution with zero external network dependencies.
"""

import json
from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from app.database.models import (
    User, Student, ClassSession, AttendanceRecord,
    AttentionAlert, TeacherClassAssignment, DailyAttendance
)


def get_available_classes(db: Session) -> List[Dict[str, Any]]:
    """
    Returns unique classes and sections with total enrolled students and active session state.
    """
    # Group students by class and section
    class_groups = (
        db.query(
            Student.student_class,
            Student.section,
            func.count(Student.student_id).label("student_count")
        )
        .filter(Student.active_status == True)
        .group_by(Student.student_class, Student.section)
        .order_by(Student.student_class, Student.section)
        .all()
    )

    results = []
    # If no groups exist in DB, default to 10-A, 10-B, 9-A
    if not class_groups:
        default_pairs = [("10", "A"), ("10", "B"), ("9", "A"), ("11", "A"), ("12", "A")]
        for c, s in default_pairs:
            results.append({
                "student_class": c,
                "section": s,
                "display_name": f"Class {c}-{s}",
                "student_count": 0,
                "has_active_session": False,
                "active_session_id": None
            })
        return results

    for cg in class_groups:
        c = cg.student_class or "10"
        s = cg.section or "A"
        
        # Check active session for this class
        active_sess = (
            db.query(ClassSession)
            .filter(
                ClassSession.student_class == c,
                ClassSession.section == s,
                ClassSession.session_status == "ACTIVE"
            )
            .first()
        )

        results.append({
            "student_class": c,
            "section": s,
            "display_name": f"Class {c}-{s}",
            "student_count": cg.student_count,
            "has_active_session": active_sess is not None,
            "active_session_id": active_sess.session_id if active_sess else None
        })

    return results


def get_class_roster(db: Session, student_class: str, section: str) -> List[Student]:
    """Returns all enrolled active students in a particular class and section."""
    return (
        db.query(Student)
        .filter(
            Student.student_class == student_class,
            Student.section == section,
            Student.active_status == True
        )
        .order_by(Student.roll_no)
        .all()
    )


def get_all_active_students(db: Session) -> List[Student]:
    """Returns all active students across all classes."""
    return db.query(Student).filter(Student.active_status == True).order_by(Student.roll_no).all()


def get_active_session_for_class(db: Session, student_class: str, section: str) -> Optional[ClassSession]:
    """Retrieves current running session for a class and section."""
    return (
        db.query(ClassSession)
        .filter(
            ClassSession.student_class == student_class,
            ClassSession.section == section,
            ClassSession.session_status == "ACTIVE"
        )
        .first()
    )


def get_session_by_id(db: Session, session_id: int) -> Optional[ClassSession]:
    """Retrieves a class session by its primary ID."""
    return db.query(ClassSession).filter(ClassSession.session_id == session_id).first()


def start_class_session(
    db: Session,
    student_class: str,
    section: str,
    teacher_id: int,
    teacher_name: str,
    subject_name: str = "General",
    course_code: Optional[str] = None
) -> ClassSession:
    """
    Starts a new class session or returns existing active session.
    Initializes absent attendance records for the class roster.
    """
    existing = get_active_session_for_class(db, student_class, section)
    if existing:
        return existing

    if not course_code:
        course_code = f"CLS-{student_class}{section}"

    session = ClassSession(
        course_code=course_code,
        student_class=student_class,
        section=section,
        period_number="Period 1",
        subject_name=subject_name,
        session_date=datetime.utcnow().strftime("%Y-%m-%d"),
        teacher_id=teacher_id,
        teacher_name=teacher_name,
        start_time=datetime.utcnow(),
        session_status="ACTIVE"
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    # Initialize attendance records for all enrolled students in this class
    roster = get_class_roster(db, student_class, section)
    if not roster:
        # Fallback to general students if specific class roster is empty
        roster = get_all_active_students(db)[:30]

    for student in roster:
        rec = AttendanceRecord(
            student_id=student.student_id,
            session_id=session.session_id,
            status="ABSENT",
            confidence=0.0,
            first_detected_at=datetime.utcnow()
        )
        db.add(rec)
    db.commit()

    return session


def stop_class_session(db: Session, session_id: int) -> Optional[ClassSession]:
    """Ends an active class session and logs completion timestamp."""
    session = get_session_by_id(db, session_id)
    if session and session.session_status == "ACTIVE":
        session.session_status = "ENDED"
        session.end_time = datetime.utcnow()
        db.commit()
        db.refresh(session)
    return session


def save_session_calibration(db: Session, session_id: int, calibration_data: Dict[str, Any]) -> bool:
    """Persists perspective grid and baseline yaw angle calibration in the session."""
    session = get_session_by_id(db, session_id)
    if not session:
        return False
    session.calibration_json = json.dumps(calibration_data)
    db.commit()
    return True


def get_session_calibration(db: Session, session_id: int) -> Optional[Dict[str, Any]]:
    """Loads stored calibration data for a session."""
    session = get_session_by_id(db, session_id)
    if session and session.calibration_json:
        try:
            return json.loads(session.calibration_json)
        except Exception:
            return None
    return None


def mark_provisional_attendance(
    db: Session,
    session_id: int,
    student_id: int,
    confidence: float = 0.90
) -> AttendanceRecord:
    """
    Binds a recognized student to PROVISIONAL attendance status in the session.
    Does not overwrite if already VERIFIED_PRESENT.
    """
    record = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.session_id == session_id,
            AttendanceRecord.student_id == student_id
        )
        .first()
    )

    if not record:
        record = AttendanceRecord(
            student_id=student_id,
            session_id=session_id,
            status="PROVISIONAL_PRESENT",
            confidence=confidence,
            first_detected_at=datetime.utcnow()
        )
        db.add(record)
        db.commit()
        db.refresh(record)
    elif record.status == "ABSENT":
        record.status = "PROVISIONAL_PRESENT"
        record.confidence = max(record.confidence, confidence)
        db.commit()
        db.refresh(record)

    return record


def verify_provisional_attendance(
    db: Session,
    session_id: int,
    student_ids: Optional[List[int]] = None,
    verifier_id: Optional[int] = None
) -> int:
    """
    Teacher one-click attendance approval.
    Transitions specified (or all) PROVISIONAL_PRESENT students to VERIFIED_PRESENT.
    """
    query = db.query(AttendanceRecord).filter(
        AttendanceRecord.session_id == session_id,
        or_(
            AttendanceRecord.status == "PROVISIONAL",
            AttendanceRecord.status == "PROVISIONAL_PRESENT"
        )
    )

    if student_ids:
        query = query.filter(AttendanceRecord.student_id.in_(student_ids))

    records = query.all()
    now = datetime.utcnow()
    for rec in records:
        rec.status = "VERIFIED_PRESENT"
        rec.verified_at = now
        if verifier_id:
            rec.verified_by = verifier_id

    db.commit()
    return len(records)


def log_attention_alert(
    db: Session,
    session_id: int,
    student_id: int,
    grid_cell_id: Optional[int],
    alert_level: str,
    duration_sec: float,
    max_yaw_deg: float,
    seat_zone: str = "Seat-Unknown"
) -> AttentionAlert:
    """
    Records an attention alert (GETTING_DISTRACTED or NOT_ENGAGED) to the database.
    """
    alert = AttentionAlert(
        session_id=session_id,
        student_id=student_id,
        grid_cell_id=grid_cell_id,
        alert_level=alert_level,
        duration_sec=float(duration_sec),
        max_yaw_deg=float(max_yaw_deg),
        seat_zone=seat_zone,
        triggered_at=datetime.utcnow(),
        teacher_acknowledged=False
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def get_session_alerts(db: Session, session_id: int, limit: int = 50) -> List[Dict[str, Any]]:
    """Retrieves recent attention alerts for a session, joining student roll number and full name."""
    alerts = (
        db.query(AttentionAlert, Student.full_name, Student.roll_no)
        .join(Student, AttentionAlert.student_id == Student.student_id)
        .filter(AttentionAlert.session_id == session_id)
        .order_by(AttentionAlert.triggered_at.desc())
        .limit(limit)
        .all()
    )

    result = []
    for alert, full_name, roll_no in alerts:
        result.append({
            "alert_id": alert.alert_id,
            "session_id": alert.session_id,
            "student_id": alert.student_id,
            "full_name": full_name,
            "roll_no": roll_no,
            "grid_cell_id": alert.grid_cell_id,
            "alert_level": alert.alert_level,
            "duration_sec": alert.duration_sec,
            "max_yaw_deg": alert.max_yaw_deg,
            "seat_zone": alert.seat_zone,
            "triggered_at": alert.triggered_at.isoformat(),
            "teacher_acknowledged": alert.teacher_acknowledged
        })
    return result


def get_session_attendance_summary(db: Session, session_id: int) -> Dict[str, Any]:
    """Generates a real-time summary of attendance counts in the session."""
    records = (
        db.query(AttendanceRecord, Student.full_name, Student.roll_no)
        .join(Student, AttendanceRecord.student_id == Student.student_id)
        .filter(AttendanceRecord.session_id == session_id)
        .all()
    )

    total = len(records)
    verified = 0
    provisional = 0
    absent = 0
    students_list = []

    for rec, name, roll in records:
        if rec.status == "VERIFIED_PRESENT":
            verified += 1
        elif rec.status in ("PROVISIONAL", "PROVISIONAL_PRESENT"):
            provisional += 1
        else:
            absent += 1

        students_list.append({
            "student_id": rec.student_id,
            "full_name": name,
            "roll_no": roll,
            "status": rec.status,
            "confidence": round(rec.confidence, 2),
            "first_detected_at": rec.first_detected_at.isoformat() if rec.first_detected_at else None,
            "verified_at": rec.verified_at.isoformat() if rec.verified_at else None
        })

    return {
        "session_id": session_id,
        "total": total,
        "verified_present": verified,
        "provisional_present": provisional,
        "absent": absent,
        "records": students_list
    }

