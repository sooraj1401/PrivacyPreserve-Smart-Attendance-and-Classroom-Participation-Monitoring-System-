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
    AttentionAlert, ObjectDetectionAlert, TeacherClassAssignment, DailyAttendance, TeacherAttendance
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


VALID_TEACHER_ATTENDANCE_STATUSES = {"PRESENT", "ABSENT", "ON_LEAVE"}


def normalize_attendance_date(attendance_date: Optional[str] = None) -> str:
    """Validate and return YYYY-MM-DD date string, defaulting to local today."""
    if not attendance_date or not attendance_date.strip():
        return datetime.now().strftime("%Y-%m-%d")
    clean = attendance_date.strip()
    datetime.strptime(clean, "%Y-%m-%d")
    return clean


def serialize_teacher_attendance(record: Optional[TeacherAttendance], date_str: str) -> Dict[str, Any]:
    """Serialize a TeacherAttendance row or a NOT_MARKED placeholder."""
    if not record:
        return {
            "record_id": None,
            "attendance_date": date_str,
            "status": "NOT_MARKED",
            "check_in_time": None,
            "reason": None,
            "updated_at": None
        }
    return {
        "record_id": record.record_id,
        "attendance_date": record.attendance_date,
        "status": record.status,
        "check_in_time": record.check_in_time.strftime("%I:%M %p") if record.check_in_time else None,
        "reason": record.reason,
        "updated_at": record.updated_at.isoformat() if record.updated_at else None
    }


def upsert_teacher_attendance(
    db: Session,
    teacher_id: int,
    status_value: str,
    attendance_date: Optional[str] = None,
    marked_by: Optional[int] = None,
    reason: Optional[str] = None
) -> TeacherAttendance:
    """Create or update a teacher's daily attendance status."""
    clean_status = status_value.strip().upper()
    if clean_status not in VALID_TEACHER_ATTENDANCE_STATUSES:
        raise ValueError(f"Invalid status '{status_value}'. Must be one of {sorted(VALID_TEACHER_ATTENDANCE_STATUSES)}.")

    date_str = normalize_attendance_date(attendance_date)
    clean_reason = reason.strip() if reason and reason.strip() else None
    now = datetime.now()

    record = db.query(TeacherAttendance).filter(
        TeacherAttendance.teacher_id == teacher_id,
        TeacherAttendance.attendance_date == date_str
    ).first()

    check_in_dt = now if clean_status == "PRESENT" else None

    if not record:
        record = TeacherAttendance(
            teacher_id=teacher_id,
            attendance_date=date_str,
            status=clean_status,
            check_in_time=check_in_dt,
            marked_by=marked_by,
            reason=clean_reason,
            updated_at=now
        )
        db.add(record)
    else:
        record.status = clean_status
        record.check_in_time = (record.check_in_time or now) if clean_status == "PRESENT" else None
        record.marked_by = marked_by
        record.reason = clean_reason
        record.updated_at = now

    db.commit()
    db.refresh(record)
    return record


def get_teacher_attendance_history(db: Session, teacher_id: int, limit: int = 7) -> List[Dict[str, Any]]:
    """Return recent daily attendance records for a teacher."""
    rows = (
        db.query(TeacherAttendance)
        .filter(TeacherAttendance.teacher_id == teacher_id)
        .order_by(TeacherAttendance.attendance_date.desc())
        .limit(limit)
        .all()
    )
    return [serialize_teacher_attendance(r, r.attendance_date) for r in rows]


def get_all_teachers_attendance(db: Session, attendance_date: Optional[str] = None) -> Dict[str, Any]:
    """Return daily attendance overview across all registered teachers for a given date."""
    date_str = normalize_attendance_date(attendance_date)
    teachers = db.query(User).filter(User.role == "teacher").order_by(User.full_name.asc()).all()
    records = db.query(TeacherAttendance).filter(TeacherAttendance.attendance_date == date_str).all()
    by_teacher = {r.teacher_id: r for r in records}

    counts = {"total": len(teachers), "present": 0, "absent": 0, "on_leave": 0, "not_marked": 0}
    items = []
    for t in teachers:
        rec = by_teacher.get(t.user_id)
        serialized = serialize_teacher_attendance(rec, date_str)
        st = serialized["status"]
        if st == "PRESENT":
            counts["present"] += 1
        elif st == "ABSENT":
            counts["absent"] += 1
        elif st == "ON_LEAVE":
            counts["on_leave"] += 1
        else:
            counts["not_marked"] += 1

        assignments_count = db.query(TeacherClassAssignment).filter(
            TeacherClassAssignment.teacher_id == t.user_id
        ).count()
        items.append({
            "user_id": t.user_id,
            "username": t.username,
            "full_name": t.full_name,
            "identifier": t.identifier or t.username,
            "classes_count": assignments_count,
            **serialized
        })

    return {
        "attendance_date": date_str,
        "summary": counts,
        "teachers": items
    }


def log_object_detection_alert(
    db: Session,
    session_id: int,
    object_label: str,
    confidence: float,
    quadrant_id: Optional[str] = None,
    seat_zone: str = "Classroom",
    grid_cell_id: Optional[int] = None,
    bbox: Optional[List[float]] = None,
) -> ObjectDetectionAlert:
    """Persist metadata for a detected mobile phone / predefined object (zero image stored)."""
    alert = ObjectDetectionAlert(
        session_id=session_id,
        object_label=object_label,
        confidence=float(confidence),
        quadrant_id=quadrant_id,
        seat_zone=seat_zone,
        grid_cell_id=grid_cell_id,
        bbox_json=json.dumps([round(float(v), 1) for v in bbox]) if bbox else None,
        detected_at=datetime.utcnow(),
        teacher_acknowledged=False,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def get_object_detection_alerts(
    db: Session,
    session_id: Optional[int] = None,
    limit: int = 50,
    unacknowledged_only: bool = False,
) -> List[Dict[str, Any]]:
    """Retrieve mobile phone / object detection records joined with class session context."""
    query = (
        db.query(ObjectDetectionAlert, ClassSession)
        .join(ClassSession, ObjectDetectionAlert.session_id == ClassSession.session_id)
    )
    if session_id is not None:
        query = query.filter(ObjectDetectionAlert.session_id == session_id)
    if unacknowledged_only:
        query = query.filter(ObjectDetectionAlert.teacher_acknowledged == False)

    rows = query.order_by(ObjectDetectionAlert.detected_at.desc()).limit(limit).all()
    results = []
    for alert, sess in rows:
        bbox = []
        if alert.bbox_json:
            try:
                bbox = json.loads(alert.bbox_json)
            except Exception:
                bbox = []
        results.append({
            "detection_id": alert.detection_id,
            "session_id": alert.session_id,
            "student_class": sess.student_class,
            "section": sess.section,
            "subject_name": sess.subject_name,
            "object_label": alert.object_label,
            "confidence": round(float(alert.confidence), 3),
            "quadrant_id": alert.quadrant_id,
            "seat_zone": alert.seat_zone,
            "grid_cell_id": alert.grid_cell_id,
            "bbox": bbox,
            "detected_at": alert.detected_at.isoformat() if alert.detected_at else None,
            "timestamp": alert.detected_at.strftime("%H:%M:%S") if alert.detected_at else "",
            "teacher_acknowledged": alert.teacher_acknowledged,
        })
    return results


def acknowledge_object_alert(db: Session, detection_id: int) -> Optional[ObjectDetectionAlert]:
    """Mark a mobile phone detection alert as acknowledged."""
    alert = db.query(ObjectDetectionAlert).filter(ObjectDetectionAlert.detection_id == detection_id).first()
    if not alert:
        return None
    alert.teacher_acknowledged = True
    db.commit()
    db.refresh(alert)
    return alert

