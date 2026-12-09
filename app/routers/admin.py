"""
Administrator API Router: Biometric Enrollment, Roster Management, System Health & Audit Logs.
Enforces FR-01: Zero raw image files on disk, encrypted FAISS indexing in <5s.
"""

import hashlib
import io
from datetime import datetime
import cv2
import numpy as np
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import or_
from PIL import Image

from app.config import settings
from app.database.connection import get_db
from app.database.models import User, Student, BiometricVectorMeta, AuditEvent, TeacherClassAssignment
from app.database.crud import (
    get_all_teachers_attendance,
    normalize_attendance_date,
    serialize_teacher_attendance,
    upsert_teacher_attendance
)
from app.auth.security import get_password_hash
from app.database.retention import get_storage_stats, run_retention_and_compaction
from app.auth.rbac import require_roles, log_audit_event
from app.vision.scrfd_detector import SCRFDDetector
from app.vision.face_recognizer import FaceRecognizer, align_face_5pt

router = APIRouter(prefix="/api/admin", tags=["Administrator Console"])

# Shared singletons for admin enrollment
detector = SCRFDDetector()
recognizer = FaceRecognizer()

@router.get("/students")
def list_students(
    student_class: Optional[str] = Query(None),
    section: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Returns list of students with optional Class, Section, and Search filters."""
    query = db.query(Student)
    if student_class and student_class.upper() != "ALL":
        query = query.filter(Student.student_class == str(student_class))
    if section and section.upper() != "ALL":
        query = query.filter(Student.section == str(section).upper())
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(or_(Student.full_name.ilike(term), Student.roll_no.ilike(term)))
    
    students = query.order_by(Student.student_class.asc(), Student.section.asc(), Student.roll_no.asc()).all()
    return [
        {
            "student_id": s.student_id,
            "roll_no": s.roll_no,
            "full_name": s.full_name,
            "student_class": s.student_class or "10",
            "section": s.section or "A",
            "batch_id": s.batch_id,
            "course_id": s.course_id,
            "is_enrolled_biometric": s.faiss_vector_id is not None,
            "active_status": s.active_status,
            "created_at": s.created_at.isoformat() if s.created_at else None
        }
        for s in students
    ]

@router.get("/classes-summary")
def get_classes_summary(
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Returns summary of student count and biometric status grouped class & section wise."""
    students = db.query(Student).all()
    groups = {}
    for s in students:
        c = s.student_class or "10"
        sec = s.section or "A"
        key = f"Class {c} - {sec}"
        if key not in groups:
            groups[key] = {
                "class": c,
                "section": sec,
                "label": key,
                "total": 0,
                "enrolled": 0
            }
        groups[key]["total"] += 1
        if s.faiss_vector_id is not None:
            groups[key]["enrolled"] += 1

    return {
        "total_students": len(students),
        "total_enrolled": sum(1 for s in students if s.faiss_vector_id is not None),
        "groups": sorted(list(groups.values()), key=lambda g: (int(g["class"]) if g["class"].isdigit() else 99, g["section"]))
    }

@router.delete("/students/{student_id}")
def delete_student(
    student_id: int,
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    name = student.full_name
    roll = student.roll_no
    db.delete(student)
    db.commit()
    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role="admin",
        action_type="STUDENT_REMOVED",
        target_resource=f"STUDENT:{student_id}",
        reason=f"Removed student {name} ({roll})"
    )
    return {"status": "success", "message": f"Student {name} removed"}

@router.post("/enroll")
async def enroll_student(
    full_name: str = Form(...),
    student_class: str = Form("10"),
    section: str = Form("A"),
    roll_no: Optional[str] = Form(None),
    batch_id: str = Form("2025-2026"),
    course_id: str = Form("General"),
    consent_verified: bool = Form(True),
    files: List[UploadFile] = File(...),
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """
    Student Biometric Enrollment (Admin)
    - Saves student name, class (1 to 12), section (A, B, C), and roll number.
    - Decodes captured frame directly in RAM.
    - SCRFD locates face & 5 keypoints.
    - MobileFaceNet extracts 512-D vectors and computes centroid vector.
    - Encrypts vector payload via AES-256 and indexes in local FAISS.
    - Zero media files written to disk; RAM buffers immediately overwritten.
    """
    if not consent_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Student biometric enrollment requires institutional consent verification."
        )

    # Clean and validate inputs
    clean_name = full_name.strip()
    clean_class = str(student_class).strip()
    clean_section = str(section).strip().upper()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Student name cannot be empty.")

    # Auto-generate roll number if not provided
    if not roll_no or not roll_no.strip():
        count = db.query(Student).filter(
            Student.student_class == clean_class,
            Student.section == clean_section
        ).count()
        clean_roll = f"{clean_class}{clean_section}-{count + 1:02d}"
        # Ensure uniqueness
        suffix = 1
        while db.query(Student).filter(Student.roll_no == clean_roll).first():
            suffix += 1
            clean_roll = f"{clean_class}{clean_section}-{count + suffix:02d}"
    else:
        clean_roll = roll_no.strip()

    # Check if student roll number already registered
    existing = db.query(Student).filter(Student.roll_no == clean_roll).first()
    if existing and existing.faiss_vector_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Student with roll number '{clean_roll}' is already enrolled with biometrics."
        )

    face_crops = []
    kps_list = []

    try:
        for f in files:
            contents = await f.read()
            # Decode image purely in volatile memory
            nparr = np.frombuffer(contents, np.uint8)
            img_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            del contents
            del nparr

            if img_bgr is None:
                continue

            # Detect face & 5 landmarks in RAM
            detections = detector.detect(img_bgr)
            if not detections:
                continue

            best_det = detections[0]
            # Extract 112x112 canonical aligned face directly from the full image
            aligned = align_face_5pt(img_bgr, best_det["kps"])
            if aligned is not None and aligned.size > 0:
                face_crops.append(aligned.copy())

            # Clean original decoded image immediately
            img_bgr.fill(0)
            del img_bgr

        if not face_crops:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No clear student face could be detected in uploaded images."
            )

        if not existing:
            student = Student(
                roll_no=clean_roll,
                full_name=clean_name,
                student_class=clean_class,
                section=clean_section,
                batch_id=batch_id,
                course_id=course_id,
                active_status=True
            )
            db.add(student)
            db.commit()
            db.refresh(student)
        else:
            student = existing
            student.full_name = clean_name
            student.student_class = clean_class
            student.section = clean_section
            db.commit()

        # Extract normalized 512-D centroid vector & add to FAISS
        faiss_id, encrypted_bytes = recognizer.enroll_student(
            student_id=student.student_id,
            face_samples=face_crops,
            kps_list=None
        )

        vector_sha256 = hashlib.sha256(encrypted_bytes).hexdigest()

        # Update relational mapping
        student.faiss_vector_id = faiss_id
        meta = BiometricVectorMeta(
            faiss_vector_id=faiss_id,
            student_id=student.student_id,
            model_version="MobileFaceNet-WebFace600K-v1",
            vector_sha256=vector_sha256
        )
        db.add(meta)
        db.commit()

        # Append-only security audit log
        log_audit_event(
            db=db,
            actor_id=str(current_user.user_id),
            role="admin",
            action_type="BIOMETRIC_ENROLLMENT",
            target_resource=f"STUDENT:{student.student_id}",
            reason=f"Enrolled {student.full_name} ({roll_no}) with FAISS vector ID #{faiss_id}"
        )

        return {
            "status": "success",
            "student_id": student.student_id,
            "roll_no": student.roll_no,
            "full_name": student.full_name,
            "faiss_vector_id": faiss_id,
            "message": "Student successfully enrolled. Zero media saved to disk."
        }
    finally:
        # Guarantee all temporary RAM crops are scrubbed
        for c in face_crops:
            try:
                c.fill(0)
            except Exception:
                pass
        face_crops.clear()
        kps_list.clear()

@router.get("/system-health")
def get_system_health(current_user: User = Depends(require_roles(["admin"]))):
    """Verifies system operating parameters and 5 GB storage budget."""
    storage_info = get_storage_stats()
    return {
        "status": "healthy",
        "faiss_total_vectors": recognizer.index.ntotal,
        "storage": storage_info,
        "models": {
            "detector": "SCRFD-500M (ONNX)",
            "recognizer": "MobileFaceNet-WebFace600K (ONNX)",
            "object_detector": (
                "Ultralytics YOLOv8n (.pt Ready)"
                if settings.OBJECT_MODEL_PATH.exists()
                else f"Ultralytics YOLOv8n (.pt Standby - place model at {settings.OBJECT_MODEL_PATH.name})"
            ),
            "tracker": "ByteTrack Kalman Filter",
            "attention": "solvePnP 3D Head Pose + 10s Matrix"
        },
        "hardware_budget": {
            "target_cpu": "Intel Core i3 8th Gen (CPU-Only)",
            "target_ram": "8 GB",
            "frame_rate": "4.0 FPS (250ms per frame)",
            "storage_cap_gb": settings.MAX_STORAGE_GB
        }
    }

@router.post("/retention/compact")
def compact_storage(
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Enforces SQLite vacuum compaction and attention log cleanup."""
    res = run_retention_and_compaction(days_to_keep_alerts=60)
    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role="admin",
        action_type="STORAGE_COMPACTION",
        target_resource="SQLITE_STORAGE",
        reason="Manual storage compaction and log purge executed"
    )
    return res

@router.get("/audit-logs")
def view_audit_logs(
    limit: int = 50,
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Inspect append-only security Audit Logs (Section 2.1)."""
    logs = db.query(AuditEvent).order_by(AuditEvent.timestamp.desc()).limit(limit).all()
    return [
        {
            "event_id": l.event_id,
            "actor_id": l.actor_id,
            "role": l.role,
            "action_type": l.action_type,
            "target_resource": l.target_resource,
            "timestamp": l.timestamp.isoformat(),
            "ip_address": l.ip_address,
            "reason": l.reason
        }
        for l in logs
    ]

# ==========================================
# TEACHER REGISTRATION & MANAGEMENT (ADMIN HUB)
# ==========================================

class AdminClassAssignmentItem(BaseModel):
    student_class: str
    section: str
    subject_name: str

class AdminTeacherRegisterRequest(BaseModel):
    username: str
    full_name: str
    password: str
    identifier: Optional[str] = None
    assigned_classes: List[AdminClassAssignmentItem]

@router.get("/teachers")
def list_teachers(
    search: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """List all registered teachers and their assigned classes."""
    query = db.query(User).filter(User.role == "teacher")
    if search and isinstance(search, str) and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(or_(User.full_name.ilike(term), User.username.ilike(term), User.identifier.ilike(term)))

    teachers = query.order_by(User.full_name.asc()).all()
    results = []
    for t in teachers:
        assignments = db.query(TeacherClassAssignment).filter(
            TeacherClassAssignment.teacher_id == t.user_id
        ).all()
        results.append({
            "user_id": t.user_id,
            "username": t.username,
            "full_name": t.full_name,
            "identifier": t.identifier or t.username,
            "created_at": t.created_at.strftime("%Y-%m-%d %I:%M %p") if t.created_at else "",
            "classes": [
                {
                    "assignment_id": a.assignment_id,
                    "student_class": a.student_class,
                    "section": a.section,
                    "subject_name": a.subject_name
                }
                for a in assignments
            ]
        })
    return results

@router.post("/teachers")
def register_teacher_admin(
    payload: AdminTeacherRegisterRequest,
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Admin registers a new teacher and binds classes/subjects."""
    clean_username = payload.username.strip()
    clean_fullname = payload.full_name.strip()
    if not clean_username or not clean_fullname or not payload.password:
        raise HTTPException(status_code=400, detail="Full Name, Teacher ID, and Password are required.")

    existing = db.query(User).filter(User.username == clean_username).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Teacher ID '{clean_username}' already exists. Please choose another.")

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
        actor_id=str(current_user.user_id),
        role="admin",
        action_type="REGISTER_TEACHER",
        target_resource=f"USER:{new_teacher.user_id}",
        reason=f"Administrator registered teacher {new_teacher.full_name} ({clean_username}) with {len(payload.assigned_classes)} classes"
    )

    return {
        "status": "success",
        "message": f"Teacher '{clean_fullname}' registered successfully!",
        "teacher": {
            "user_id": new_teacher.user_id,
            "username": new_teacher.username,
            "full_name": new_teacher.full_name,
            "identifier": new_teacher.identifier,
            "classes_count": len(payload.assigned_classes)
        }
    }

@router.delete("/teachers/{user_id}")
def delete_teacher(
    user_id: int,
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Admin removes a teacher account and unassigns classes."""
    teacher = db.query(User).filter(User.user_id == user_id, User.role == "teacher").first()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found.")

    teacher_name = teacher.full_name
    db.delete(teacher)
    db.commit()

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role="admin",
        action_type="DELETE_TEACHER",
        target_resource=f"USER:{user_id}",
        reason=f"Administrator removed teacher account '{teacher_name}'"
    )
    return {"status": "success", "message": f"Teacher '{teacher_name}' removed."}


# ==========================================
# ADMIN: DAILY TEACHER ATTENDANCE & ABSENCES
# ==========================================

class AdminTeacherAttendanceRequest(BaseModel):
    teacher_id: int
    status: str  # 'PRESENT', 'ABSENT', 'ON_LEAVE'
    attendance_date: Optional[str] = None
    reason: Optional[str] = None


@router.get("/teacher-attendance")
def list_teachers_attendance(
    attendance_date: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Returns daily attendance status across all registered teachers."""
    try:
        return get_all_teachers_attendance(db, attendance_date=attendance_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid attendance_date format. Use YYYY-MM-DD.")


@router.post("/teacher-attendance")
def admin_mark_teacher_attendance(
    payload: AdminTeacherAttendanceRequest,
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db)
):
    """Allows Admin to mark or override a teacher's daily attendance status."""
    teacher = db.query(User).filter(User.user_id == payload.teacher_id, User.role == "teacher").first()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found.")

    try:
        record = upsert_teacher_attendance(
            db=db,
            teacher_id=teacher.user_id,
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
        role="admin",
        action_type="ADMIN_MARK_TEACHER_ATTENDANCE",
        target_resource=f"TEACHER:{teacher.user_id}:{record.attendance_date}",
        reason=f"Admin marked {teacher.full_name} as {record.status}" + (f" ({record.reason})" if record.reason else "")
    )

    return {
        "status": "success",
        "teacher_id": teacher.user_id,
        "full_name": teacher.full_name,
        "attendance": serialize_teacher_attendance(record, record.attendance_date)
    }
