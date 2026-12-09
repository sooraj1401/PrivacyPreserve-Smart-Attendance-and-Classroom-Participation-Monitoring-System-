"""
Intelligent Timetable & Teacher Substitution Matching Engine.
Identifies available teachers and ranks conflict-free substitutes based on:
  1. Daily attendance readiness (excludes ABSENT / ON_LEAVE teachers)
  2. Zero timetable conflicts (no regular class & no existing substitution in that period)
  3. Subject knowledge (explicit TeacherSubjectSkill + TeacherClassAssignment + keyword match)
  4. Class familiarity and daily workload balance
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy.orm import Session

from app.database.crud import normalize_attendance_date
from app.database.models import (
    SubstitutionRecord,
    TeacherAttendance,
    TeacherClassAssignment,
    TeacherSubjectSkill,
    TimetableSlot,
    User,
)

VALID_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")

DEFAULT_PERIOD_TIMES: Dict[str, Tuple[str, str]] = {
    "Period 1": ("08:30", "09:15"),
    "Period 2": ("09:15", "10:00"),
    "Period 3": ("10:15", "11:00"),
    "Period 4": ("11:00", "11:45"),
    "Period 5": ("12:30", "13:15"),
    "Period 6": ("13:15", "14:00"),
    "Period 7": ("14:00", "14:45"),
    "Period 8": ("14:45", "15:30"),
}


def get_day_of_week(date_str: str) -> str:
    """Return full weekday name (e.g. 'Monday') for YYYY-MM-DD."""
    return datetime.strptime(date_str, "%Y-%m-%d").strftime("%A")


def _subject_tokens(subject_name: str) -> Set[str]:
    """Tokenize subject name for partial subject-knowledge matching."""
    stop_words = {"and", "of", "the", "general", "basic", "advanced", "studies"}
    tokens = {
        tok.strip().lower()
        for tok in subject_name.replace("-", " ").replace("/", " ").split()
        if len(tok.strip()) >= 3
    }
    return tokens - stop_words


def _score_subject_knowledge(
    target_subject: str,
    skills: List[TeacherSubjectSkill],
    assignments: List[TeacherClassAssignment],
) -> Tuple[float, bool, str]:
    """Return (score_bonus, has_match, description) for a teacher's subject knowledge."""
    target_lower = target_subject.strip().lower()
    target_tokens = _subject_tokens(target_subject)

    for sk in skills:
        if sk.subject_name.strip().lower() == target_lower:
            bonus = 45.0 if sk.proficiency_level.upper() == "PRIMARY" else 35.0
            return bonus, True, f"Subject specialist ({sk.subject_name})"

    for asgn in assignments:
        if asgn.subject_name.strip().lower() == target_lower:
            return 40.0, True, f"Teaches {asgn.subject_name}"

    # Check token overlap across skills and class assignments
    known_subjects = [sk.subject_name for sk in skills] + [a.subject_name for a in assignments]
    for subj in known_subjects:
        if target_tokens and (_subject_tokens(subj) & target_tokens):
            return 22.0, True, f"Related subject ({subj})"

    return 0.0, False, "Cross-subject cover"


def find_substitute_candidates(
    db: Session,
    slot: TimetableSlot,
    substitution_date: str,
) -> List[Dict[str, Any]]:
    """
    Find and rank all conflict-free teachers eligible to substitute `slot` on `substitution_date`.
    Teachers who are ABSENT / ON_LEAVE, teaching another class in that period, or already
    assigned a substitution in that period are strictly excluded.
    """
    date_str = normalize_attendance_date(substitution_date)

    teachers = (
        db.query(User)
        .filter(User.role == "teacher", User.user_id != slot.teacher_id)
        .order_by(User.full_name.asc())
        .all()
    )
    if not teachers:
        return []

    # Daily attendance status map
    att_rows = db.query(TeacherAttendance).filter(TeacherAttendance.attendance_date == date_str).all()
    att_map = {r.teacher_id: r.status for r in att_rows}

    # Regular timetable slots for this weekday
    day_slots = db.query(TimetableSlot).filter(TimetableSlot.day_of_week == slot.day_of_week).all()
    busy_regular_ids = {
        s.teacher_id for s in day_slots if s.period_number == slot.period_number
    }
    regular_load_by_teacher: Dict[int, int] = {}
    for s in day_slots:
        regular_load_by_teacher[s.teacher_id] = regular_load_by_teacher.get(s.teacher_id, 0) + 1

    # Active substitution assignments on this date
    day_subs = (
        db.query(SubstitutionRecord, TimetableSlot)
        .join(TimetableSlot, SubstitutionRecord.slot_id == TimetableSlot.slot_id)
        .filter(
            SubstitutionRecord.substitution_date == date_str,
            SubstitutionRecord.status != "CANCELLED",
        )
        .all()
    )
    busy_sub_ids = {
        sub.substitute_teacher_id
        for sub, sub_slot in day_subs
        if sub_slot.period_number == slot.period_number and sub.slot_id != slot.slot_id
    }
    sub_load_by_teacher: Dict[int, int] = {}
    for sub, _ in day_subs:
        sub_load_by_teacher[sub.substitute_teacher_id] = (
            sub_load_by_teacher.get(sub.substitute_teacher_id, 0) + 1
        )

    candidates: List[Dict[str, Any]] = []
    for teacher in teachers:
        att_status = att_map.get(teacher.user_id, "NOT_MARKED")
        if att_status in ("ABSENT", "ON_LEAVE"):
            continue
        if teacher.user_id in busy_regular_ids:
            continue
        if teacher.user_id in busy_sub_ids:
            continue

        skills = (
            db.query(TeacherSubjectSkill)
            .filter(TeacherSubjectSkill.teacher_id == teacher.user_id)
            .all()
        )
        assignments = (
            db.query(TeacherClassAssignment)
            .filter(TeacherClassAssignment.teacher_id == teacher.user_id)
            .all()
        )

        subj_score, subj_match, subj_reason = _score_subject_knowledge(
            slot.subject_name, skills, assignments
        )

        # Class familiarity bonus
        class_score = 0.0
        familiar_class = any(
            a.student_class == slot.student_class and a.section == slot.section
            for a in assignments
        )
        familiar_grade = any(a.student_class == slot.student_class for a in assignments)
        if familiar_class:
            class_score = 15.0
        elif familiar_grade:
            class_score = 8.0

        # Attendance readiness bonus
        att_score = 20.0 if att_status == "PRESENT" else 5.0

        # Workload balance bonus (favor lighter-loaded free teachers)
        total_load = (
            regular_load_by_teacher.get(teacher.user_id, 0)
            + sub_load_by_teacher.get(teacher.user_id, 0)
        )
        load_score = max(0.0, 15.0 - (total_load * 2.5))

        total_score = round(subj_score + class_score + att_score + load_score, 1)

        reasons = [subj_reason, f"Free in {slot.period_number}"]
        if att_status == "PRESENT":
            reasons.append("Checked in PRESENT")
        else:
            reasons.append("Attendance not yet marked")
        if familiar_class:
            reasons.append(f"Knows Class {slot.student_class}-{slot.section}")
        reasons.append(f"Daily load: {total_load} period(s)")

        candidates.append({
            "teacher_id": teacher.user_id,
            "username": teacher.username,
            "full_name": teacher.full_name,
            "identifier": teacher.identifier or teacher.username,
            "attendance_status": att_status,
            "subject_match": subj_match,
            "daily_load": total_load,
            "score": total_score,
            "reason": " • ".join(reasons),
        })

    candidates.sort(key=lambda c: (-c["score"], c["daily_load"], c["full_name"]))
    return candidates


def assign_substitute(
    db: Session,
    slot_id: int,
    substitute_teacher_id: int,
    substitution_date: str,
    assigned_by: Optional[int] = None,
) -> SubstitutionRecord:
    """
    Validate conflict-free eligibility and assign/update a substitute teacher for a slot on a date.
    Raises ValueError if slot/teacher invalid or a timetable/absence conflict exists.
    """
    date_str = normalize_attendance_date(substitution_date)
    slot = db.query(TimetableSlot).filter(TimetableSlot.slot_id == slot_id).first()
    if not slot:
        raise ValueError("Timetable slot not found.")

    if substitute_teacher_id == slot.teacher_id:
        raise ValueError("Cannot assign the regular slot teacher as their own substitute.")

    candidates = find_substitute_candidates(db, slot, date_str)
    matched = next((c for c in candidates if c["teacher_id"] == substitute_teacher_id), None)
    if not matched:
        raise ValueError(
            "Selected teacher is unavailable (absent/on leave or has a timetable conflict in this period)."
        )

    existing = db.query(SubstitutionRecord).filter(
        SubstitutionRecord.substitution_date == date_str,
        SubstitutionRecord.slot_id == slot.slot_id,
    ).first()

    if existing:
        existing.absent_teacher_id = slot.teacher_id
        existing.substitute_teacher_id = substitute_teacher_id
        existing.status = "ASSIGNED"
        existing.match_score = matched["score"]
        existing.match_reason = matched["reason"]
        existing.assigned_by = assigned_by
        db.commit()
        db.refresh(existing)
        return existing

    record = SubstitutionRecord(
        substitution_date=date_str,
        slot_id=slot.slot_id,
        absent_teacher_id=slot.teacher_id,
        substitute_teacher_id=substitute_teacher_id,
        status="ASSIGNED",
        match_score=matched["score"],
        match_reason=matched["reason"],
        assigned_by=assigned_by,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def get_substitution_needs(
    db: Session,
    substitution_date: Optional[str] = None,
    day_override: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Return absent/on-leave teachers for `substitution_date`, their affected timetable slots
    for that weekday, current substitution status, and ranked conflict-free candidate lists.
    """
    date_str = normalize_attendance_date(substitution_date)
    day_name = day_override.strip().capitalize() if day_override and day_override.strip() else get_day_of_week(date_str)

    absent_rows = (
        db.query(TeacherAttendance, User)
        .join(User, TeacherAttendance.teacher_id == User.user_id)
        .filter(
            TeacherAttendance.attendance_date == date_str,
            TeacherAttendance.status.in_(["ABSENT", "ON_LEAVE"]),
            User.role == "teacher",
        )
        .all()
    )
    absent_ids = [att.teacher_id for att, _ in absent_rows]

    slots_needing_cover: List[Dict[str, Any]] = []
    covered_count = 0
    uncovered_count = 0

    if absent_ids:
        affected_slots = (
            db.query(TimetableSlot)
            .filter(
                TimetableSlot.teacher_id.in_(absent_ids),
                TimetableSlot.day_of_week == day_name,
            )
            .order_by(TimetableSlot.period_number.asc(), TimetableSlot.student_class.asc())
            .all()
        )

        existing_subs = (
            db.query(SubstitutionRecord)
            .filter(
                SubstitutionRecord.substitution_date == date_str,
                SubstitutionRecord.status != "CANCELLED",
            )
            .all()
        )
        sub_by_slot = {s.slot_id: s for s in existing_subs}
        absent_reason_map = {att.teacher_id: (att.status, att.reason) for att, _ in absent_rows}

        for slot in affected_slots:
            sub_rec = sub_by_slot.get(slot.slot_id)
            candidates = find_substitute_candidates(db, slot, date_str)
            abs_status, abs_reason = absent_reason_map.get(slot.teacher_id, ("ABSENT", None))

            assigned_info = None
            if sub_rec:
                covered_count += 1
                assigned_info = {
                    "substitution_id": sub_rec.substitution_id,
                    "substitute_teacher_id": sub_rec.substitute_teacher_id,
                    "substitute_name": sub_rec.substitute_teacher.full_name if sub_rec.substitute_teacher else "Teacher",
                    "substitute_identifier": (
                        sub_rec.substitute_teacher.identifier or sub_rec.substitute_teacher.username
                    ) if sub_rec.substitute_teacher else "",
                    "match_score": sub_rec.match_score,
                    "match_reason": sub_rec.match_reason,
                    "status": sub_rec.status,
                }
            else:
                uncovered_count += 1

            slots_needing_cover.append({
                "slot_id": slot.slot_id,
                "day_of_week": slot.day_of_week,
                "period_number": slot.period_number,
                "start_time": slot.start_time,
                "end_time": slot.end_time,
                "student_class": slot.student_class,
                "section": slot.section,
                "subject_name": slot.subject_name,
                "room_number": slot.room_number,
                "absent_teacher_id": slot.teacher_id,
                "absent_teacher_name": slot.teacher.full_name if slot.teacher else "Teacher",
                "absent_status": abs_status,
                "absent_reason": abs_reason,
                "is_covered": sub_rec is not None,
                "assigned_substitution": assigned_info,
                "candidates": candidates,
            })

    return {
        "date": date_str,
        "day_of_week": day_name,
        "absent_teachers": [
            {
                "teacher_id": u.user_id,
                "full_name": u.full_name,
                "identifier": u.identifier or u.username,
                "status": att.status,
                "reason": att.reason,
            }
            for att, u in absent_rows
        ],
        "summary": {
            "absent_teachers_count": len(absent_rows),
            "affected_slots": len(slots_needing_cover),
            "covered": covered_count,
            "uncovered": uncovered_count,
        },
        "needs": slots_needing_cover,
    }


def auto_assign_substitutes(
    db: Session,
    substitution_date: Optional[str] = None,
    assigned_by: Optional[int] = None,
    day_override: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Automatically assign the highest-ranked conflict-free substitute for every
    uncovered period of absent/on-leave teachers on `substitution_date`.
    """
    needs_payload = get_substitution_needs(db, substitution_date=substitution_date, day_override=day_override)
    date_str = needs_payload["date"]
    assigned_results = []
    unresolvable = []

    for item in needs_payload["needs"]:
        if item["is_covered"]:
            continue
        # Recompute live candidates after each prior assignment to guarantee zero conflicts
        slot = db.query(TimetableSlot).filter(TimetableSlot.slot_id == item["slot_id"]).first()
        if not slot:
            continue
        fresh_candidates = find_substitute_candidates(db, slot, date_str)
        if not fresh_candidates:
            unresolvable.append({
                "slot_id": item["slot_id"],
                "period_number": item["period_number"],
                "class": f"{item['student_class']}-{item['section']}",
                "subject_name": item["subject_name"],
                "reason": "No conflict-free present/available teacher found for this period.",
            })
            continue

        best = fresh_candidates[0]
        rec = assign_substitute(
            db=db,
            slot_id=slot.slot_id,
            substitute_teacher_id=best["teacher_id"],
            substitution_date=date_str,
            assigned_by=assigned_by,
        )
        assigned_results.append({
            "substitution_id": rec.substitution_id,
            "slot_id": slot.slot_id,
            "period_number": slot.period_number,
            "class": f"{slot.student_class}-{slot.section}",
            "subject_name": slot.subject_name,
            "absent_teacher": item["absent_teacher_name"],
            "substitute_teacher": best["full_name"],
            "match_score": rec.match_score,
        })

    return {
        "date": date_str,
        "day_of_week": needs_payload["day_of_week"],
        "assigned_count": len(assigned_results),
        "unresolvable_count": len(unresolvable),
        "assigned": assigned_results,
        "unresolvable": unresolvable,
    }
