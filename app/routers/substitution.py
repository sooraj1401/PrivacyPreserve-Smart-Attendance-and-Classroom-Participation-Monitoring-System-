"""
Timetable Management & Intelligent Teacher Substitution Router.
Provides CRUD for weekly timetable slots, teacher subject skills, conflict-free
substitute suggestions, manual/auto substitution assignment, and daily schedules.
"""

from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.rbac import log_audit_event, require_roles
from app.database.connection import get_db
from app.database.crud import normalize_attendance_date
from app.database.models import (
    SubstitutionRecord,
    TeacherClassAssignment,
    TeacherSubjectSkill,
    TimetableSlot,
    User,
)
from app.services.substitution_engine import (
    DEFAULT_PERIOD_TIMES,
    VALID_DAYS,
    assign_substitute,
    auto_assign_substitutes,
    find_substitute_candidates,
    get_day_of_week,
    get_substitution_needs,
)

router = APIRouter(prefix="/api/substitution", tags=["Timetable & Substitution"])


class TimetableSlotCreateRequest(BaseModel):
    day_of_week: str
    period_number: str
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    student_class: str
    section: str = "A"
    subject_name: str
    teacher_id: int
    room_number: Optional[str] = None


class SubjectSkillRequest(BaseModel):
    teacher_id: int
    subject_name: str
    proficiency_level: str = "PRIMARY"  # PRIMARY, SECONDARY


class AssignSubstituteRequest(BaseModel):
    slot_id: int
    substitute_teacher_id: int
    substitution_date: Optional[str] = None


@router.get("/timetable")
def list_timetable_slots(
    day_of_week: Optional[str] = Query(None),
    student_class: Optional[str] = Query(None),
    section: Optional[str] = Query(None),
    teacher_id: Optional[int] = Query(None),
    current_user: User = Depends(require_roles(["admin", "teacher"])),
    db: Session = Depends(get_db),
):
    """List timetable slots with optional filtering by weekday, class, section, or teacher."""
    query = db.query(TimetableSlot)
    if day_of_week and day_of_week.strip():
        query = query.filter(TimetableSlot.day_of_week == day_of_week.strip().capitalize())
    if student_class and student_class.strip():
        query = query.filter(TimetableSlot.student_class == student_class.strip())
    if section and section.strip():
        query = query.filter(TimetableSlot.section == section.strip().upper())
    if teacher_id:
        query = query.filter(TimetableSlot.teacher_id == teacher_id)

    slots = query.order_by(
        TimetableSlot.day_of_week.asc(),
        TimetableSlot.period_number.asc(),
        TimetableSlot.student_class.asc(),
        TimetableSlot.section.asc(),
    ).all()

    return {
        "total": len(slots),
        "slots": [
            {
                "slot_id": s.slot_id,
                "day_of_week": s.day_of_week,
                "period_number": s.period_number,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "student_class": s.student_class,
                "section": s.section,
                "subject_name": s.subject_name,
                "teacher_id": s.teacher_id,
                "teacher_name": s.teacher.full_name if s.teacher else "Teacher",
                "teacher_identifier": (s.teacher.identifier or s.teacher.username) if s.teacher else "",
                "room_number": s.room_number or "",
            }
            for s in slots
        ],
    }


@router.post("/timetable")
def create_timetable_slot(
    payload: TimetableSlotCreateRequest,
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    """Create a timetable slot while enforcing zero class or teacher period conflicts."""
    clean_day = payload.day_of_week.strip().capitalize()
    if clean_day not in VALID_DAYS:
        raise HTTPException(status_code=400, detail=f"Invalid day_of_week. Choose from {VALID_DAYS}.")

    clean_period = payload.period_number.strip()
    default_start, default_end = DEFAULT_PERIOD_TIMES.get(clean_period, ("08:30", "09:15"))
    start_t = (payload.start_time or "").strip() or default_start
    end_t = (payload.end_time or "").strip() or default_end
    clean_class = str(payload.student_class).strip()
    clean_sec = str(payload.section).strip().upper()
    clean_subj = payload.subject_name.strip()
    clean_room = payload.room_number.strip() if payload.room_number and payload.room_number.strip() else None

    if not clean_class or not clean_subj:
        raise HTTPException(status_code=400, detail="Class and Subject are required.")

    teacher = db.query(User).filter(User.user_id == payload.teacher_id, User.role == "teacher").first()
    if not teacher:
        raise HTTPException(status_code=404, detail="Assigned teacher not found.")

    class_conflict = db.query(TimetableSlot).filter(
        TimetableSlot.day_of_week == clean_day,
        TimetableSlot.period_number == clean_period,
        TimetableSlot.student_class == clean_class,
        TimetableSlot.section == clean_sec,
    ).first()
    if class_conflict:
        raise HTTPException(
            status_code=400,
            detail=f"Class {clean_class}-{clean_sec} already has '{class_conflict.subject_name}' scheduled in {clean_period} on {clean_day}.",
        )

    teacher_conflict = db.query(TimetableSlot).filter(
        TimetableSlot.day_of_week == clean_day,
        TimetableSlot.period_number == clean_period,
        TimetableSlot.teacher_id == teacher.user_id,
    ).first()
    if teacher_conflict:
        raise HTTPException(
            status_code=400,
            detail=f"{teacher.full_name} is already teaching Class {teacher_conflict.student_class}-{teacher_conflict.section} in {clean_period} on {clean_day}.",
        )

    slot = TimetableSlot(
        day_of_week=clean_day,
        period_number=clean_period,
        start_time=start_t,
        end_time=end_t,
        student_class=clean_class,
        section=clean_sec,
        subject_name=clean_subj,
        teacher_id=teacher.user_id,
        room_number=clean_room,
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role="admin",
        action_type="CREATE_TIMETABLE_SLOT",
        target_resource=f"SLOT:{slot.slot_id}",
        reason=f"Added {clean_day} {clean_period}: Class {clean_class}-{clean_sec} {clean_subj} ({teacher.full_name})",
    )

    return {
        "status": "success",
        "slot_id": slot.slot_id,
        "message": f"Added {clean_day} {clean_period} for Class {clean_class}-{clean_sec} ({clean_subj}).",
    }


@router.delete("/timetable/{slot_id}")
def delete_timetable_slot(
    slot_id: int,
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    """Remove a slot from the weekly school timetable."""
    slot = db.query(TimetableSlot).filter(TimetableSlot.slot_id == slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Timetable slot not found.")

    desc = f"{slot.day_of_week} {slot.period_number} Class {slot.student_class}-{slot.section} ({slot.subject_name})"
    db.delete(slot)
    db.commit()

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role="admin",
        action_type="DELETE_TIMETABLE_SLOT",
        target_resource=f"SLOT:{slot_id}",
        reason=f"Removed timetable slot: {desc}",
    )
    return {"status": "success", "message": f"Removed slot: {desc}"}


@router.get("/skills")
def list_teacher_skills(
    current_user: User = Depends(require_roles(["admin", "teacher"])),
    db: Session = Depends(get_db),
):
    """List explicit subject skills and class assignments per teacher."""
    teachers = db.query(User).filter(User.role == "teacher").order_by(User.full_name.asc()).all()
    items = []
    for t in teachers:
        skills = db.query(TeacherSubjectSkill).filter(TeacherSubjectSkill.teacher_id == t.user_id).all()
        assignments = db.query(TeacherClassAssignment).filter(TeacherClassAssignment.teacher_id == t.user_id).all()
        items.append({
            "teacher_id": t.user_id,
            "full_name": t.full_name,
            "identifier": t.identifier or t.username,
            "skills": [
                {
                    "skill_id": sk.skill_id,
                    "subject_name": sk.subject_name,
                    "proficiency_level": sk.proficiency_level,
                }
                for sk in skills
            ],
            "assigned_subjects": sorted({a.subject_name for a in assignments}),
        })
    return {"teachers": items}


@router.post("/skills")
def add_teacher_skill(
    payload: SubjectSkillRequest,
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    """Add or update a teacher's subject knowledge qualification."""
    teacher = db.query(User).filter(User.user_id == payload.teacher_id, User.role == "teacher").first()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found.")

    clean_subj = payload.subject_name.strip()
    if not clean_subj:
        raise HTTPException(status_code=400, detail="Subject name is required.")

    clean_level = payload.proficiency_level.strip().upper()
    if clean_level not in ("PRIMARY", "SECONDARY"):
        clean_level = "PRIMARY"

    existing = db.query(TeacherSubjectSkill).filter(
        TeacherSubjectSkill.teacher_id == teacher.user_id,
        TeacherSubjectSkill.subject_name == clean_subj,
    ).first()
    if existing:
        existing.proficiency_level = clean_level
        db.commit()
        db.refresh(existing)
        skill = existing
    else:
        skill = TeacherSubjectSkill(
            teacher_id=teacher.user_id,
            subject_name=clean_subj,
            proficiency_level=clean_level,
        )
        db.add(skill)
        db.commit()
        db.refresh(skill)

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role="admin",
        action_type="ADD_TEACHER_SKILL",
        target_resource=f"TEACHER:{teacher.user_id}",
        reason=f"Added subject skill '{clean_subj}' ({clean_level}) to {teacher.full_name}",
    )

    return {"status": "success", "skill_id": skill.skill_id, "message": f"Saved skill '{clean_subj}' for {teacher.full_name}."}


@router.delete("/skills/{skill_id}")
def delete_teacher_skill(
    skill_id: int,
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    skill = db.query(TeacherSubjectSkill).filter(TeacherSubjectSkill.skill_id == skill_id).first()
    if not skill:
        raise HTTPException(status_code=404, detail="Subject skill not found.")
    db.delete(skill)
    db.commit()
    return {"status": "success"}


@router.get("/needs")
def get_daily_substitution_needs(
    date: Optional[str] = Query(None),
    day_override: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(["admin", "teacher"])),
    db: Session = Depends(get_db),
):
    """Return absent teachers' affected periods and ranked conflict-free substitute suggestions."""
    try:
        return get_substitution_needs(db, substitution_date=date, day_override=day_override)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.")


@router.get("/suggestions")
def get_slot_substitute_suggestions(
    slot_id: int = Query(...),
    date: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(["admin", "teacher"])),
    db: Session = Depends(get_db),
):
    """Return ranked conflict-free substitute teachers for a specific timetable slot and date."""
    try:
        date_str = normalize_attendance_date(date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.")

    slot = db.query(TimetableSlot).filter(TimetableSlot.slot_id == slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Timetable slot not found.")

    candidates = find_substitute_candidates(db, slot, date_str)
    return {
        "slot_id": slot.slot_id,
        "date": date_str,
        "subject_name": slot.subject_name,
        "class": f"{slot.student_class}-{slot.section}",
        "period_number": slot.period_number,
        "candidates": candidates,
    }


@router.post("/assign")
def assign_substitute_endpoint(
    payload: AssignSubstituteRequest,
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    """Assign a conflict-free substitute teacher to an affected timetable slot."""
    try:
        rec = assign_substitute(
            db=db,
            slot_id=payload.slot_id,
            substitute_teacher_id=payload.substitute_teacher_id,
            substitution_date=payload.substitution_date or datetime.now().strftime("%Y-%m-%d"),
            assigned_by=current_user.user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    sub_name = rec.substitute_teacher.full_name if rec.substitute_teacher else f"Teacher #{rec.substitute_teacher_id}"
    abs_name = rec.absent_teacher.full_name if rec.absent_teacher else f"Teacher #{rec.absent_teacher_id}"
    slot_label = f"Class {rec.slot.student_class}-{rec.slot.section} ({rec.slot.period_number} • {rec.slot.subject_name})" if rec.slot else f"Slot #{rec.slot_id}"

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role="admin",
        action_type="ASSIGN_SUBSTITUTE",
        target_resource=f"SUBSTITUTION:{rec.substitution_id}",
        reason=f"Assigned {sub_name} to cover {abs_name} for {slot_label} on {rec.substitution_date}",
    )

    return {
        "status": "success",
        "substitution_id": rec.substitution_id,
        "message": f"Assigned {sub_name} as substitute for {slot_label}.",
    }


@router.post("/auto-assign")
def auto_assign_substitutes_endpoint(
    date: Optional[str] = Query(None),
    day_override: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    """Automatically assign the top conflict-free substitutes for all uncovered periods on a date."""
    try:
        result = auto_assign_substitutes(
            db=db,
            substitution_date=date,
            assigned_by=current_user.user_id,
            day_override=day_override,
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.")

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role="admin",
        action_type="AUTO_ASSIGN_SUBSTITUTES",
        target_resource=f"DATE:{result['date']}",
        reason=f"Auto-assigned {result['assigned_count']} substitute(s); {result['unresolvable_count']} unresolved",
    )
    return {"status": "success", **result}


@router.delete("/assign/{substitution_id}")
def cancel_substitution(
    substitution_id: int,
    current_user: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    """Cancel and remove a substitution assignment."""
    rec = db.query(SubstitutionRecord).filter(SubstitutionRecord.substitution_id == substitution_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Substitution record not found.")

    db.delete(rec)
    db.commit()

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role="admin",
        action_type="CANCEL_SUBSTITUTION",
        target_resource=f"SUBSTITUTION:{substitution_id}",
        reason=f"Cancelled substitution #{substitution_id}",
    )
    return {"status": "success", "message": "Substitution assignment cancelled."}


@router.get("/schedule")
def get_daily_substitution_schedule(
    date: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(["admin", "teacher"])),
    db: Session = Depends(get_db),
):
    """Return all confirmed substitutions scheduled for a given date."""
    try:
        date_str = normalize_attendance_date(date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.")

    rows = (
        db.query(SubstitutionRecord)
        .filter(
            SubstitutionRecord.substitution_date == date_str,
            SubstitutionRecord.status != "CANCELLED",
        )
        .order_by(SubstitutionRecord.created_at.desc())
        .all()
    )

    schedule = []
    for rec in rows:
        slot = rec.slot
        schedule.append({
            "substitution_id": rec.substitution_id,
            "substitution_date": rec.substitution_date,
            "slot_id": rec.slot_id,
            "day_of_week": slot.day_of_week if slot else "",
            "period_number": slot.period_number if slot else "",
            "start_time": slot.start_time if slot else "",
            "end_time": slot.end_time if slot else "",
            "student_class": slot.student_class if slot else "",
            "section": slot.section if slot else "",
            "subject_name": slot.subject_name if slot else "",
            "room_number": slot.room_number if slot else "",
            "absent_teacher_id": rec.absent_teacher_id,
            "absent_teacher_name": rec.absent_teacher.full_name if rec.absent_teacher else "Teacher",
            "substitute_teacher_id": rec.substitute_teacher_id,
            "substitute_teacher_name": rec.substitute_teacher.full_name if rec.substitute_teacher else "Teacher",
            "status": rec.status,
            "match_score": rec.match_score,
            "match_reason": rec.match_reason or "",
        })

    return {
        "date": date_str,
        "day_of_week": get_day_of_week(date_str),
        "total": len(schedule),
        "schedule": schedule,
    }


@router.get("/my-schedule")
def get_my_teacher_schedule(
    date: Optional[str] = Query(None),
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db),
):
    """Return the signed-in teacher's regular timetable for the day plus assigned substitute duties."""
    try:
        date_str = normalize_attendance_date(date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.")

    day_name = get_day_of_week(date_str)

    regular_slots = (
        db.query(TimetableSlot)
        .filter(
            TimetableSlot.teacher_id == current_user.user_id,
            TimetableSlot.day_of_week == day_name,
        )
        .order_by(TimetableSlot.period_number.asc())
        .all()
    )

    sub_duties = (
        db.query(SubstitutionRecord)
        .filter(
            SubstitutionRecord.substitution_date == date_str,
            SubstitutionRecord.substitute_teacher_id == current_user.user_id,
            SubstitutionRecord.status != "CANCELLED",
        )
        .all()
    )

    return {
        "date": date_str,
        "day_of_week": day_name,
        "regular_slots": [
            {
                "slot_id": s.slot_id,
                "period_number": s.period_number,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "student_class": s.student_class,
                "section": s.section,
                "subject_name": s.subject_name,
                "room_number": s.room_number or "",
            }
            for s in regular_slots
        ],
        "substitute_duties": [
            {
                "substitution_id": d.substitution_id,
                "period_number": d.slot.period_number if d.slot else "",
                "start_time": d.slot.start_time if d.slot else "",
                "end_time": d.slot.end_time if d.slot else "",
                "student_class": d.slot.student_class if d.slot else "",
                "section": d.slot.section if d.slot else "",
                "subject_name": d.slot.subject_name if d.slot else "",
                "room_number": d.slot.room_number if d.slot else "",
                "covering_for": d.absent_teacher.full_name if d.absent_teacher else "Teacher",
                "match_reason": d.match_reason or "",
            }
            for d in sub_duties
        ],
    }
