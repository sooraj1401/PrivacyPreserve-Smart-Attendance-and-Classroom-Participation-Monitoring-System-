"""
Teacher Command Center Router.
Manages 2-Stage Smart Attendance (Provisional -> Teacher Approved), live session monitoring,
manual overrides with audit logging, and MJPEG preview streaming.
"""

import asyncio
from datetime import datetime
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.database.connection import get_db, SessionLocal
from app.database.models import User, Student, ClassSession, AttendanceRecord, DailyAttendance, AttentionAlert, TeacherClassAssignment, TeacherAttendance
from app.database.crud import (
    normalize_attendance_date,
    serialize_teacher_attendance,
    upsert_teacher_attendance,
    get_teacher_attendance_history
)
from app.auth.security import get_password_hash, verify_password, create_access_token
from app.auth.rbac import require_roles, log_audit_event
from app.vision.edge_pipeline import EdgeClassroomPipeline

router = APIRouter(prefix="/api/teacher", tags=["Teacher Command Center"])

# In-memory edge pipeline coordinator for active classroom session
active_edge_pipeline: Optional[EdgeClassroomPipeline] = None
active_pipeline_task: Optional[asyncio.Task] = None

class SessionStartRequest(BaseModel):
    course_code: str = "CS-401"
    use_simulator: bool = True  # Can switch to False if physical USB/RTSP camera is connected
    camera_source: Any = 0

class OverrideAttendanceRequest(BaseModel):
    student_id: int
    new_status: str  # 'VERIFIED_PRESENT' or 'ABSENT'
    reason: str      # e.g., 'Late Arrival', 'Manual Sign-in', 'Camera Blind Spot'

@router.post("/sessions/start")
async def start_session(
    payload: SessionStartRequest,
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    global active_edge_pipeline, active_pipeline_task

    # Check if existing session active
    existing = db.query(ClassSession).filter(ClassSession.session_status == "ACTIVE").first()
    if existing:
        return {
            "status": "already_active",
            "session_id": existing.session_id,
            "course_code": existing.course_code,
            "message": "Classroom session already active."
        }

    session = ClassSession(
        course_code=payload.course_code,
        teacher_id=current_user.user_id,
        teacher_name=current_user.full_name,
        start_time=datetime.utcnow(),
        session_status="ACTIVE"
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    # Initialize all enrolled students as ABSENT in attendance records
    students = db.query(Student).filter(Student.active_status == True).all()
    for st in students:
        rec = AttendanceRecord(
            student_id=st.student_id,
            session_id=session.session_id,
            status="ABSENT",
            confidence=0.0
        )
        db.add(rec)
    db.commit()

    # Launch Edge AI Vision Pipeline in background task
    active_edge_pipeline = EdgeClassroomPipeline(
        session_id=session.session_id,
        camera_source=payload.camera_source,
        use_simulator=payload.use_simulator
    )
    active_pipeline_task = asyncio.create_task(active_edge_pipeline.run_loop())

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role=current_user.role,
        action_type="START_SESSION",
        target_resource=f"SESSION:{session.session_id}",
        reason=f"Started lecture for {payload.course_code} (Simulator={payload.use_simulator})"
    )

    return {
        "status": "started",
        "session_id": session.session_id,
        "course_code": session.course_code,
        "start_time": session.start_time.isoformat(),
        "simulator_active": payload.use_simulator
    }

@router.post("/sessions/end")
async def end_session(
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    global active_edge_pipeline, active_pipeline_task

    session = db.query(ClassSession).filter(ClassSession.session_status == "ACTIVE").first()
    if not session:
        raise HTTPException(status_code=400, detail="No active session found.")

    session.session_status = "ENDED"
    session.end_time = datetime.utcnow()
    db.commit()

    if active_edge_pipeline:
        active_edge_pipeline.stop()
        active_edge_pipeline = None

    if active_pipeline_task:
        active_pipeline_task.cancel()
        active_pipeline_task = None

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role=current_user.role,
        action_type="END_SESSION",
        target_resource=f"SESSION:{session.session_id}",
        reason="Ended class session and stopped edge camera pipeline"
    )

    return {"status": "ended", "session_id": session.session_id}

@router.get("/session/active")
def get_active_session(
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    session = db.query(ClassSession).filter(ClassSession.session_status == "ACTIVE").first()
    if not session:
        return {"is_active": False}

    telemetry = active_edge_pipeline.latest_telemetry if active_edge_pipeline else {}
    return {
        "is_active": True,
        "session_id": session.session_id,
        "course_code": session.course_code,
        "teacher_name": session.teacher_name,
        "start_time": session.start_time.isoformat(),
        "telemetry": telemetry
    }

@router.get("/attendance")
def get_session_attendance(
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Workflow 2 Stage 2: Visual grid of class roster showing
    Provisional Present, Verified Present, and Absent.
    """
    session = db.query(ClassSession).filter(ClassSession.session_status == "ACTIVE").first()
    if not session:
        # Return most recent session if none currently active
        session = db.query(ClassSession).order_by(ClassSession.session_id.desc()).first()
        if not session:
            return {"records": [], "summary": {}}

    records = db.query(AttendanceRecord).filter(AttendanceRecord.session_id == session.session_id).all()
    
    total = len(records)
    provisional = sum(1 for r in records if r.status == "PROVISIONAL")
    verified = sum(1 for r in records if r.status == "VERIFIED_PRESENT")
    absent = sum(1 for r in records if r.status == "ABSENT")

    result = []
    for r in records:
        st = r.student
        result.append({
            "record_id": r.record_id,
            "student_id": r.student_id,
            "roll_no": st.roll_no if st else "N/A",
            "full_name": st.full_name if st else "N/A",
            "batch_id": st.batch_id if st else "N/A",
            "status": r.status,
            "confidence": round(r.confidence, 2),
            "first_detected_at": r.first_detected_at.isoformat() if r.first_detected_at else None,
            "verified_by": r.verified_by,
            "verified_at": r.verified_at.isoformat() if r.verified_at else None,
            "override_reason": r.override_reason
        })

    return {
        "session_id": session.session_id,
        "summary": {
            "total_enrolled": total,
            "provisional_count": provisional,
            "verified_count": verified,
            "absent_count": absent
        },
        "records": result
    }

@router.post("/attendance/approve-all")
def approve_all_provisional(
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Workflow 2 Stage 3: Teacher one-click sign-off approving all 'PROVISIONAL' records
    to lock as 'VERIFIED_PRESENT'. Writes an immutable entry to AuditEvent.
    """
    session = db.query(ClassSession).filter(ClassSession.session_status == "ACTIVE").first()
    if not session:
        session = db.query(ClassSession).order_by(ClassSession.session_id.desc()).first()
        if not session:
            raise HTTPException(status_code=400, detail="No session found to approve.")

    provisional_records = db.query(AttendanceRecord).filter(
        AttendanceRecord.session_id == session.session_id,
        AttendanceRecord.status == "PROVISIONAL"
    ).all()

    now = datetime.utcnow()
    count = 0
    for r in provisional_records:
        r.status = "VERIFIED_PRESENT"
        r.verified_by = current_user.user_id
        r.verified_at = now
        count += 1

    db.commit()

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role=current_user.role,
        action_type="APPROVE_ALL_ATTENDANCE",
        target_resource=f"SESSION:{session.session_id}",
        reason=f"Teacher signed off and approved {count} provisional attendance records"
    )

    return {
        "status": "success",
        "approved_count": count,
        "session_id": session.session_id
    }

@router.post("/attendance/override")
def override_individual_attendance(
    payload: OverrideAttendanceRequest,
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Workflow 2 Stage 3: Manual override with required reason code and audit log.
    """
    session = db.query(ClassSession).filter(ClassSession.session_status == "ACTIVE").first()
    if not session:
        session = db.query(ClassSession).order_by(ClassSession.session_id.desc()).first()
        if not session:
            raise HTTPException(status_code=400, detail="No active or recent session.")

    record = db.query(AttendanceRecord).filter(
        AttendanceRecord.session_id == session.session_id,
        AttendanceRecord.student_id == payload.student_id
    ).first()

    old_status = record.status if record else "NOT_FOUND"

    if not record:
        record = AttendanceRecord(
            session_id=session.session_id,
            student_id=payload.student_id,
            status=payload.new_status,
            verified_by=current_user.user_id,
            verified_at=datetime.utcnow(),
            override_reason=payload.reason
        )
        db.add(record)
    else:
        record.status = payload.new_status
        record.verified_by = current_user.user_id
        record.verified_at = datetime.utcnow()
        record.override_reason = payload.reason

    db.commit()

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role=current_user.role,
        action_type="ATTENDANCE_OVERRIDE",
        target_resource=f"STUDENT:{payload.student_id}:SESSION:{session.session_id}",
        reason=f"Override from '{old_status}' to '{payload.new_status}'. Reason: {payload.reason}"
    )

    return {
        "status": "success",
        "student_id": payload.student_id,
        "new_status": payload.new_status,
        "reason": payload.reason
    }

@router.post("/calibrate-seating")
def recalibrate_seating(
    current_user: User = Depends(require_roles(["teacher", "admin"]))
):
    """Step D: Forces recalibration of resting baseline yaw for all seated students."""
    if active_edge_pipeline:
        active_edge_pipeline.attention.manual_recalibrate_all()
        return {"status": "success", "message": "Baseline yaw seating recalibration initiated."}
    return {"status": "skipped", "message": "No active vision pipeline."}

@router.get("/alerts")
def get_attention_alerts(
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    """Retrieve logged >10.0s attention violation alerts for active session."""
    session = db.query(ClassSession).filter(ClassSession.session_status == "ACTIVE").first()
    if not session:
        session = db.query(ClassSession).order_by(ClassSession.session_id.desc()).first()
        if not session:
            return []

    alerts = db.query(AttentionAlert).filter(AttentionAlert.session_id == session.session_id).order_by(AttentionAlert.triggered_at.desc()).limit(50).all()
    return [
        {
            "alert_id": a.alert_id,
            "student_id": a.student_id,
            "student_name": a.student.full_name if a.student else "Student",
            "roll_no": a.student.roll_no if a.student else "N/A",
            "triggered_at": a.triggered_at.isoformat(),
            "duration_sec": a.duration_sec,
            "max_yaw_deg": a.max_yaw_deg,
            "seat_zone": a.seat_zone,
            "teacher_acknowledged": a.teacher_acknowledged
        }
        for a in alerts
    ]

@router.get("/stream/mjpeg")
async def mjpeg_stream():
    """
    Live 4 FPS MJPEG stream rendered directly from volatile memory for Teacher UI.
    """
    async def frame_generator():
        while True:
            if active_edge_pipeline and active_edge_pipeline.latest_frame_jpeg:
                frame_bytes = active_edge_pipeline.latest_frame_jpeg
                yield (b"--frame\r\n"
                       b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n")
            await asyncio.sleep(0.25)

    return StreamingResponse(frame_generator(), media_type="multipart/x-mixed-replace; boundary=frame")

# ==========================================
# TEACHER REGISTRATION, LOGIN & ASSIGNED CLASSES
# ==========================================

class ClassAssignmentItem(BaseModel):
    student_class: str
    section: str
    subject_name: str

class TeacherRegisterRequest(BaseModel):
    username: str
    full_name: str
    password: str
    identifier: Optional[str] = None
    assigned_classes: List[ClassAssignmentItem]

class TeacherLoginRequest(BaseModel):
    username: str
    password: str

@router.get("/list")
def list_registered_teachers(db: Session = Depends(get_db)):
    """List registered teachers for selection / quick switcher."""
    teachers = db.query(User).filter(User.role == "teacher").all()
    results = []
    for t in teachers:
        classes_count = db.query(TeacherClassAssignment).filter(TeacherClassAssignment.teacher_id == t.user_id).count()
        results.append({
            "user_id": t.user_id,
            "username": t.username,
            "full_name": t.full_name,
            "identifier": t.identifier or t.username,
            "classes_count": classes_count
        })
    return results

@router.post("/register")
def register_teacher(payload: TeacherRegisterRequest, db: Session = Depends(get_db)):
    """Register a new teacher account along with the list of classes, sections, and subjects she handles."""
    clean_username = payload.username.strip()
    clean_fullname = payload.full_name.strip()
    if not clean_username or not clean_fullname or not payload.password:
        raise HTTPException(status_code=400, detail="Full Name, Teacher ID, and Password are required.")

    existing = db.query(User).filter(User.username == clean_username).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Teacher ID '{clean_username}' is already registered. Please choose another or sign in.")

    new_teacher = User(
        username=clean_username,
        full_name=clean_fullname,
        password_hash=get_password_hash(payload.password),
        role="teacher",
        identifier=payload.identifier or clean_username,
        created_at=datetime.utcnow()
    )
    db.add(new_teacher)
    db.commit()
    db.refresh(new_teacher)

    # Save assigned classes
    for item in payload.assigned_classes:
        clean_c = str(item.student_class).strip()
        clean_s = str(item.section).strip().upper()
        clean_sub = str(item.subject_name).strip() or "General"
        asgn = TeacherClassAssignment(
            teacher_id=new_teacher.user_id,
            student_class=clean_c,
            section=clean_s,
            subject_name=clean_sub
        )
        db.add(asgn)
    db.commit()

    log_audit_event(
        db=db,
        actor_id=str(new_teacher.user_id),
        role="teacher",
        action_type="TEACHER_REGISTERED",
        target_resource=f"USER:{new_teacher.user_id}",
        reason=f"Registered teacher {new_teacher.full_name} with {len(payload.assigned_classes)} assigned classes"
    )

    token = create_access_token({"sub": new_teacher.username, "role": "teacher", "user_id": new_teacher.user_id})

    return {
        "status": "success",
        "message": f"Teacher '{clean_fullname}' registered successfully!",
        "access_token": token,
        "teacher": {
            "user_id": new_teacher.user_id,
            "username": new_teacher.username,
            "full_name": new_teacher.full_name,
            "identifier": new_teacher.identifier
        }
    }

@router.post("/login")
def login_teacher(payload: TeacherLoginRequest, db: Session = Depends(get_db)):
    """Teacher login via Teacher ID / username and password."""
    clean_username = payload.username.strip()
    user = db.query(User).filter(User.username == clean_username).first()
    if not user or user.role != "teacher" or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid Teacher ID or Password.")

    token = create_access_token({"sub": user.username, "role": "teacher", "user_id": user.user_id})

    log_audit_event(
        db=db,
        actor_id=str(user.user_id),
        role="teacher",
        action_type="TEACHER_LOGIN",
        target_resource=f"USER:{user.user_id}",
        reason=f"Teacher {user.full_name} logged into Command Center"
    )

    return {
        "status": "success",
        "access_token": token,
        "teacher": {
            "user_id": user.user_id,
            "username": user.username,
            "full_name": user.full_name,
            "identifier": user.identifier
        }
    }

@router.get("/my-classes")
def get_teacher_classes(
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Returns the list of classes the logged-in teacher is handling,
    including total enrolled students and today's morning kiosk check-ins.
    """
    today_str = datetime.now().strftime("%Y-%m-%d")

    assignments = db.query(TeacherClassAssignment).filter(
        TeacherClassAssignment.teacher_id == current_user.user_id
    ).all()

    classes_data = []
    if not assignments and current_user.role == "teacher":
        # Fallback to distinct classes if none explicitly assigned yet
        distinct_classes = db.query(Student.student_class, Student.section).filter(
            Student.active_status == True
        ).distinct().all()
        for c, s in distinct_classes:
            st_count = db.query(Student).filter(Student.student_class == c, Student.section == s, Student.active_status == True).count()
            morning_count = db.query(DailyAttendance).join(Student).filter(
                DailyAttendance.attendance_date == today_str,
                Student.student_class == c,
                Student.section == s
            ).count()
            classes_data.append({
                "assignment_id": None,
                "student_class": c or "10",
                "section": s or "A",
                "subject_name": "General",
                "total_students": st_count,
                "morning_present": morning_count
            })
    else:
        for a in assignments:
            st_count = db.query(Student).filter(
                Student.student_class == a.student_class,
                Student.section == a.section,
                Student.active_status == True
            ).count()

            morning_count = db.query(DailyAttendance).join(Student).filter(
                DailyAttendance.attendance_date == today_str,
                Student.student_class == a.student_class,
                Student.section == a.section
            ).count()

            classes_data.append({
                "assignment_id": a.assignment_id,
                "student_class": a.student_class,
                "section": a.section,
                "subject_name": a.subject_name,
                "total_students": st_count,
                "morning_present": morning_count
            })

    return {
        "teacher": {
            "user_id": current_user.user_id,
            "username": current_user.username,
            "full_name": current_user.full_name,
            "identifier": current_user.identifier
        },
        "classes": classes_data
    }

# ==========================================
# PERIOD-WISE CLASSROOM ATTENDANCE VERIFICATION
# ==========================================

class PeriodToggleRequest(BaseModel):
    session_id: int
    student_id: int
    status: str  # 'VERIFIED_PRESENT' or 'ABSENT'

class PeriodBulkVerifyRequest(BaseModel):
    session_id: int
    action: str  # 'verify_morning_kiosk', 'verify_all', 'mark_all_absent'

@router.get("/period-roster")
def get_period_roster(
    student_class: str = Query("10"),
    section: str = Query("A"),
    period_number: str = Query("Period 1"),
    subject_name: str = Query("General"),
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    """
    Returns the student roster for a specific period, cross-referenced with today's morning kiosk check-ins.
    """
    today_str = datetime.now().strftime("%Y-%m-%d")
    clean_class = str(student_class).strip()
    clean_sec = str(section).strip().upper()

    # Find or create a session for this specific class, section, period, and date
    session = db.query(ClassSession).filter(
        ClassSession.student_class == clean_class,
        ClassSession.section == clean_sec,
        ClassSession.period_number == period_number,
        ClassSession.session_date == today_str
    ).first()

    if not session:
        session = ClassSession(
            course_code=f"Class {clean_class}-{clean_sec} ({period_number})",
            student_class=clean_class,
            section=clean_sec,
            period_number=period_number,
            subject_name=subject_name,
            session_date=today_str,
            teacher_id=current_user.user_id,
            teacher_name=current_user.full_name,
            start_time=datetime.utcnow(),
            session_status="ACTIVE"
        )
        db.add(session)
        db.commit()
        db.refresh(session)

    # Get all students enrolled in this class & section
    students = db.query(Student).filter(
        Student.student_class == clean_class,
        Student.section == clean_sec,
        Student.active_status == True
    ).order_by(Student.roll_no.asc()).all()

    # Get today's morning kiosk daily attendance for these students
    daily_records = db.query(DailyAttendance).filter(
        DailyAttendance.attendance_date == today_str,
        DailyAttendance.student_id.in_([s.student_id for s in students]) if students else False
    ).all()
    daily_map = {d.student_id: d for d in daily_records}

    # Get existing period attendance records
    period_records = db.query(AttendanceRecord).filter(
        AttendanceRecord.session_id == session.session_id
    ).all()
    period_map = {r.student_id: r for r in period_records}

    roster = []
    morning_present_count = 0
    period_verified_count = 0
    period_absent_count = 0

    for s in students:
        d_rec = daily_map.get(s.student_id)
        is_morning_present = (d_rec is not None)
        morning_time = d_rec.check_in_time.strftime("%I:%M %p") if d_rec else None
        if is_morning_present:
            morning_present_count += 1

        p_rec = period_map.get(s.student_id)
        if p_rec:
            period_status = p_rec.status
            verified_time = p_rec.verified_at.strftime("%I:%M %p") if p_rec.verified_at else None
        else:
            # Default to morning kiosk status if not yet verified for this period
            period_status = "PENDING"
            verified_time = None

        if period_status == "VERIFIED_PRESENT":
            period_verified_count += 1
        elif period_status == "ABSENT":
            period_absent_count += 1

        roster.append({
            "student_id": s.student_id,
            "roll_no": s.roll_no,
            "full_name": s.full_name,
            "student_class": s.student_class or clean_class,
            "section": s.section or clean_sec,
            "morning_kiosk": {
                "is_present": is_morning_present,
                "time": morning_time
            },
            "period_status": period_status,
            "verified_time": verified_time
        })

    return {
        "session_id": session.session_id,
        "date": today_str,
        "student_class": clean_class,
        "section": clean_sec,
        "period_number": period_number,
        "subject_name": session.subject_name or subject_name,
        "summary": {
            "total_students": len(students),
            "morning_present": morning_present_count,
            "period_verified": period_verified_count,
            "period_absent": period_absent_count,
            "period_pending": len(students) - (period_verified_count + period_absent_count)
        },
        "roster": roster
    }

@router.post("/period-toggle-student")
def toggle_period_student(
    payload: PeriodToggleRequest,
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    session = db.query(ClassSession).filter(ClassSession.session_id == payload.session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    rec = db.query(AttendanceRecord).filter(
        AttendanceRecord.session_id == session.session_id,
        AttendanceRecord.student_id == payload.student_id
    ).first()

    now = datetime.utcnow()
    if not rec:
        rec = AttendanceRecord(
            student_id=payload.student_id,
            session_id=session.session_id,
            status=payload.status,
            confidence=1.0,
            first_detected_at=now,
            verified_by=current_user.user_id,
            verified_at=now
        )
        db.add(rec)
    else:
        rec.status = payload.status
        rec.verified_by = current_user.user_id
        rec.verified_at = now

    db.commit()
    return {"status": "success", "student_id": payload.student_id, "new_status": payload.status}

@router.post("/period-verify-bulk")
def bulk_verify_period(
    payload: PeriodBulkVerifyRequest,
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    session = db.query(ClassSession).filter(ClassSession.session_id == payload.session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    students = db.query(Student).filter(
        Student.student_class == session.student_class,
        Student.section == session.section,
        Student.active_status == True
    ).all()

    today_str = session.session_date or datetime.now().strftime("%Y-%m-%d")
    daily_records = db.query(DailyAttendance).filter(
        DailyAttendance.attendance_date == today_str,
        DailyAttendance.student_id.in_([s.student_id for s in students]) if students else False
    ).all()
    morning_present_ids = {d.student_id for d in daily_records}

    now = datetime.utcnow()
    updated_count = 0

    for s in students:
        rec = db.query(AttendanceRecord).filter(
            AttendanceRecord.session_id == session.session_id,
            AttendanceRecord.student_id == s.student_id
        ).first()

        if payload.action == "verify_morning_kiosk":
            target_status = "VERIFIED_PRESENT" if s.student_id in morning_present_ids else "ABSENT"
        elif payload.action == "verify_all":
            target_status = "VERIFIED_PRESENT"
        else:
            target_status = "ABSENT"

        if not rec:
            rec = AttendanceRecord(
                student_id=s.student_id,
                session_id=session.session_id,
                status=target_status,
                confidence=1.0,
                first_detected_at=now,
                verified_by=current_user.user_id,
                verified_at=now
            )
            db.add(rec)
        else:
            rec.status = target_status
            rec.verified_by = current_user.user_id
            rec.verified_at = now
        updated_count += 1

    db.commit()
    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role="teacher",
        action_type="PERIOD_ATTENDANCE_LOCKED",
        target_resource=f"SESSION:{session.session_id}",
        reason=f"Period {session.period_number} attendance verified for Class {session.student_class}-{session.section} ({payload.action})"
    )
    return {"status": "success", "updated_count": updated_count, "action": payload.action}


# ==========================================
# TEACHER DAILY ATTENDANCE & ABSENCE MARKING
# ==========================================

class TeacherMarkAttendanceRequest(BaseModel):
    status: str  # 'PRESENT', 'ABSENT', 'ON_LEAVE'
    attendance_date: Optional[str] = None
    reason: Optional[str] = None


@router.get("/my-attendance")
def get_my_teacher_attendance(
    attendance_date: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    """Returns the signed-in teacher's attendance status for a date and recent 7-day history."""
    try:
        date_str = normalize_attendance_date(attendance_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid attendance_date format. Use YYYY-MM-DD.")

    record = db.query(TeacherAttendance).filter(
        TeacherAttendance.teacher_id == current_user.user_id,
        TeacherAttendance.attendance_date == date_str
    ).first()

    return {
        "teacher": {
            "user_id": current_user.user_id,
            "username": current_user.username,
            "full_name": current_user.full_name,
            "identifier": current_user.identifier or current_user.username
        },
        "today": serialize_teacher_attendance(record, date_str),
        "history": get_teacher_attendance_history(db, current_user.user_id, limit=7)
    }


@router.post("/mark-attendance")
def mark_my_teacher_attendance(
    payload: TeacherMarkAttendanceRequest,
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db)
):
    """Allows a teacher to check in (PRESENT) or mark themselves ABSENT / ON_LEAVE."""
    try:
        record = upsert_teacher_attendance(
            db=db,
            teacher_id=current_user.user_id,
            status_value=payload.status,
            attendance_date=payload.attendance_date,
            marked_by=current_user.user_id,
            reason=payload.reason
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role=current_user.role,
        action_type="TEACHER_ATTENDANCE_MARKED",
        target_resource=f"TEACHER:{current_user.user_id}:{record.attendance_date}",
        reason=f"{current_user.full_name} marked {record.status}" + (f" ({record.reason})" if record.reason else "")
    )

    return {
        "status": "success",
        "attendance": serialize_teacher_attendance(record, record.attendance_date),
        "message": f"Teacher attendance marked as {record.status} for {record.attendance_date}."
    }
