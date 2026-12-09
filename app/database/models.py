"""
Relational Database Models adhering to Section 6.1 and Section 2.1 of the Master Blueprint.
"""

from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime,
    ForeignKey, Text, UniqueConstraint, Index
)
from sqlalchemy.orm import relationship
from app.database.connection import Base

class User(Base):
    """Local user account for Role-Based Access Control (Admin, Teacher, Student)."""
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False)  # 'admin', 'teacher', 'student'
    full_name = Column(String(100), nullable=False)
    identifier = Column(String(50), nullable=True)  # Roll number if student, Employee ID if teacher
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    attendance_overrides = relationship("AttendanceRecord", back_populates="verifier")
    quizzes = relationship("Questionnaire", back_populates="creator")
    assigned_classes = relationship("TeacherClassAssignment", back_populates="teacher", cascade="all, delete-orphan")
    teacher_attendances = relationship(
        "TeacherAttendance",
        foreign_keys="[TeacherAttendance.teacher_id]",
        back_populates="teacher",
        cascade="all, delete-orphan"
    )
    subject_skills = relationship("TeacherSubjectSkill", back_populates="teacher", cascade="all, delete-orphan")
    timetable_slots = relationship("TimetableSlot", back_populates="teacher", cascade="all, delete-orphan")

class TeacherClassAssignment(Base):
    """Classes, sections, and subjects assigned to a teacher."""
    __tablename__ = "teacher_classes"
    __table_args__ = (
        UniqueConstraint("teacher_id", "student_class", "section", "subject_name", name="uq_teacher_class_subject"),
    )

    assignment_id = Column(Integer, primary_key=True, index=True)
    teacher_id = Column(Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    student_class = Column(String(10), nullable=False)  # "1" to "12"
    section = Column(String(5), nullable=False)        # "A", "B", "C"
    subject_name = Column(String(100), nullable=False, default="General")

    teacher = relationship("User", back_populates="assigned_classes")

class Student(Base):
    """Enrolled student record. Biometric vectors are mapped to FAISS and encrypted."""
    __tablename__ = "students"

    student_id = Column(Integer, primary_key=True, index=True)
    roll_no = Column(String(50), unique=True, nullable=False, index=True)
    full_name = Column(String(100), nullable=False)
    student_class = Column(String(10), nullable=True, default="10", index=True)  # 1 to 12
    section = Column(String(5), nullable=True, default="A", index=True)          # A, B, C
    batch_id = Column(String(50), nullable=False, default="2024-2028")
    course_id = Column(String(50), nullable=False, default="CS101")
    faiss_vector_id = Column(Integer, unique=True, nullable=True)
    active_status = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    attendance_records = relationship("AttendanceRecord", back_populates="student", cascade="all, delete-orphan")
    daily_attendances = relationship("DailyAttendance", back_populates="student", cascade="all, delete-orphan")
    attention_alerts = relationship("AttentionAlert", back_populates="student", cascade="all, delete-orphan")
    quiz_responses = relationship("QuestionnaireResponse", back_populates="student", cascade="all, delete-orphan")
    shortage_alerts = relationship("ShortageAlert", back_populates="student", cascade="all, delete-orphan")

class BiometricVectorMeta(Base):
    """Metadata for encrypted 512-D vectors stored in FAISS flat inner-product index."""
    __tablename__ = "biometric_vectors"

    faiss_vector_id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.student_id", ondelete="CASCADE"), nullable=False)
    model_version = Column(String(50), default="MobileFaceNet-WebFace600K-v1", nullable=False)
    vector_sha256 = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class ClassSession(Base):
    """Active or archived classroom lecture session."""
    __tablename__ = "class_sessions"

    session_id = Column(Integer, primary_key=True, index=True)
    course_code = Column(String(50), nullable=False, default="Period-1")
    student_class = Column(String(10), nullable=True, default="10")
    section = Column(String(5), nullable=True, default="A")
    period_number = Column(String(20), nullable=True, default="Period 1")
    subject_name = Column(String(50), nullable=True, default="General")
    session_date = Column(String(10), nullable=True)  # YYYY-MM-DD
    teacher_id = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    teacher_name = Column(String(100), nullable=False)
    start_time = Column(DateTime, default=datetime.utcnow, nullable=False)
    end_time = Column(DateTime, nullable=True)
    calibration_json = Column(Text, nullable=True)  # Baseline yaw seating calibration
    session_status = Column(String(20), default="ACTIVE", nullable=False)  # ACTIVE, PAUSED, ENDED

    attendance_records = relationship("AttendanceRecord", back_populates="session", cascade="all, delete-orphan")
    attention_alerts = relationship("AttentionAlert", back_populates="session", cascade="all, delete-orphan")
    object_alerts = relationship("ObjectDetectionAlert", back_populates="session", cascade="all, delete-orphan")
    questionnaires = relationship("Questionnaire", back_populates="session", cascade="all, delete-orphan")

class DailyAttendance(Base):
    """Daily Morning Kiosk Attendance: marked once per day per student."""
    __tablename__ = "daily_attendance"
    __table_args__ = (
        UniqueConstraint("student_id", "attendance_date", name="uq_student_daily_attendance"),
    )

    daily_id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.student_id", ondelete="CASCADE"), nullable=False)
    attendance_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    check_in_time = Column(DateTime, default=datetime.utcnow, nullable=False)
    confidence = Column(Float, default=0.0, nullable=False)
    status = Column(String(20), default="PRESENT", nullable=False)

    student = relationship("Student", back_populates="daily_attendances")

class TeacherAttendance(Base):
    """Daily Teacher Attendance & Absence / Leave status (feeds Substitution Engine)."""
    __tablename__ = "teacher_attendance"
    __table_args__ = (
        UniqueConstraint("teacher_id", "attendance_date", name="uq_teacher_daily_attendance"),
    )

    record_id = Column(Integer, primary_key=True, index=True)
    teacher_id = Column(Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    attendance_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    status = Column(String(20), default="PRESENT", nullable=False)  # PRESENT, ABSENT, ON_LEAVE
    check_in_time = Column(DateTime, nullable=True)
    marked_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    reason = Column(String(255), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    teacher = relationship("User", foreign_keys=[teacher_id], back_populates="teacher_attendances")
    marker = relationship("User", foreign_keys=[marked_by])

class TeacherSubjectSkill(Base):
    """Explicit subject qualifications/knowledge for a teacher used by the Substitution Engine."""
    __tablename__ = "teacher_subject_skills"
    __table_args__ = (
        UniqueConstraint("teacher_id", "subject_name", name="uq_teacher_subject_skill"),
    )

    skill_id = Column(Integer, primary_key=True, index=True)
    teacher_id = Column(Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    subject_name = Column(String(100), nullable=False)
    proficiency_level = Column(String(20), default="PRIMARY", nullable=False)  # PRIMARY, SECONDARY

    teacher = relationship("User", back_populates="subject_skills")

class TimetableSlot(Base):
    """Weekly school timetable period slot with conflict-prevention unique constraints."""
    __tablename__ = "timetable_slots"
    __table_args__ = (
        UniqueConstraint("day_of_week", "period_number", "student_class", "section", name="uq_timetable_class_period"),
        UniqueConstraint("day_of_week", "period_number", "teacher_id", name="uq_timetable_teacher_period"),
    )

    slot_id = Column(Integer, primary_key=True, index=True)
    day_of_week = Column(String(15), nullable=False, index=True)  # Monday .. Saturday
    period_number = Column(String(20), nullable=False)            # Period 1 .. Period 8
    start_time = Column(String(10), nullable=False, default="08:30")
    end_time = Column(String(10), nullable=False, default="09:15")
    student_class = Column(String(10), nullable=False, index=True)
    section = Column(String(5), nullable=False, index=True)
    subject_name = Column(String(100), nullable=False)
    teacher_id = Column(Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    room_number = Column(String(30), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    teacher = relationship("User", back_populates="timetable_slots")
    substitutions = relationship("SubstitutionRecord", back_populates="slot", cascade="all, delete-orphan")

class SubstitutionRecord(Base):
    """Assigned substitute teacher for a timetable slot on a specific date."""
    __tablename__ = "substitution_records"
    __table_args__ = (
        UniqueConstraint("substitution_date", "slot_id", name="uq_substitution_date_slot"),
    )

    substitution_id = Column(Integer, primary_key=True, index=True)
    substitution_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    slot_id = Column(Integer, ForeignKey("timetable_slots.slot_id", ondelete="CASCADE"), nullable=False, index=True)
    absent_teacher_id = Column(Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    substitute_teacher_id = Column(Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(20), default="ASSIGNED", nullable=False)  # ASSIGNED, COMPLETED, CANCELLED
    match_score = Column(Float, default=0.0, nullable=False)
    match_reason = Column(String(255), nullable=True)
    assigned_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    slot = relationship("TimetableSlot", back_populates="substitutions")
    absent_teacher = relationship("User", foreign_keys=[absent_teacher_id])
    substitute_teacher = relationship("User", foreign_keys=[substitute_teacher_id])
    assigner = relationship("User", foreign_keys=[assigned_by])

class AttendanceRecord(Base):
    """2-Stage Smart Attendance: PROVISIONAL -> Teacher Approved VERIFIED_PRESENT."""
    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("student_id", "session_id", name="uq_student_session"),
    )

    record_id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.student_id", ondelete="CASCADE"), nullable=False)
    session_id = Column(Integer, ForeignKey("class_sessions.session_id", ondelete="CASCADE"), nullable=False)
    status = Column(String(30), default="PROVISIONAL", nullable=False)  # PROVISIONAL, VERIFIED_PRESENT, ABSENT
    confidence = Column(Float, default=0.0, nullable=False)
    first_detected_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    verified_by = Column(Integer, ForeignKey("users.user_id"), nullable=True)
    verified_at = Column(DateTime, nullable=True)
    override_reason = Column(String(255), nullable=True)

    student = relationship("Student", back_populates="attendance_records")
    session = relationship("ClassSession", back_populates="attendance_records")
    verifier = relationship("User", back_populates="attendance_overrides")

class AttentionAlert(Base):
    """Logs student turning away (Amber warning >5s, Red critical alert >=10s)."""
    __tablename__ = "attention_alerts"

    alert_id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("class_sessions.session_id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.student_id", ondelete="CASCADE"), nullable=False)
    grid_cell_id = Column(Integer, nullable=True)  # 0 to 29
    alert_level = Column(String(30), default="NOT_ENGAGED", nullable=False)  # GETTING_DISTRACTED, NOT_ENGAGED
    triggered_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    duration_sec = Column(Float, nullable=False)
    max_yaw_deg = Column(Float, nullable=False)
    seat_zone = Column(String(50), default="Seat-Unknown", nullable=False)
    teacher_acknowledged = Column(Boolean, default=False, nullable=False)

    student = relationship("Student", back_populates="attention_alerts")
    session = relationship("ClassSession", back_populates="attention_alerts")

class ObjectDetectionAlert(Base):
    """Logs AI-detected prohibited/predefined objects (e.g., mobile phones) in classroom zones."""
    __tablename__ = "object_detection_alerts"

    detection_id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("class_sessions.session_id", ondelete="CASCADE"), nullable=False, index=True)
    object_label = Column(String(50), default="cell phone", nullable=False)
    confidence = Column(Float, default=0.0, nullable=False)
    quadrant_id = Column(String(10), nullable=True)  # Q1..Q4
    seat_zone = Column(String(60), default="Classroom", nullable=False)
    grid_cell_id = Column(Integer, nullable=True)  # 0..29
    bbox_json = Column(Text, nullable=True)  # [x1, y1, x2, y2] metadata only, zero raw image stored
    detected_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    teacher_acknowledged = Column(Boolean, default=False, nullable=False)

    session = relationship("ClassSession", back_populates="object_alerts")

class Questionnaire(Base):
    """Post-class LAN questionnaire authored by teacher."""
    __tablename__ = "questionnaires"

    quiz_id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("class_sessions.session_id", ondelete="CASCADE"), nullable=False)
    created_by = Column(Integer, ForeignKey("users.user_id"), nullable=False)
    title = Column(String(150), nullable=False)
    questions_json = Column(Text, nullable=False)  # JSON string of 3-5 MCQs with options and correct keys
    published_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=True)
    active_pin = Column(String(6), nullable=False)  # 6-digit session PIN
    is_active = Column(Boolean, default=True, nullable=False)

    session = relationship("ClassSession", back_populates="questionnaires")
    creator = relationship("User", back_populates="quizzes")
    responses = relationship("QuestionnaireResponse", back_populates="quiz", cascade="all, delete-orphan")

class QuestionnaireResponse(Base):
    """Student submission to post-class LAN questionnaire."""
    __tablename__ = "questionnaire_responses"
    __table_args__ = (
        UniqueConstraint("quiz_id", "student_id", name="uq_quiz_student"),
    )

    resp_id = Column(Integer, primary_key=True, index=True)
    quiz_id = Column(Integer, ForeignKey("questionnaires.quiz_id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.student_id", ondelete="CASCADE"), nullable=False)
    submitted_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    answers_json = Column(Text, nullable=False)
    score_pct = Column(Float, default=0.0, nullable=False)
    completion_time_sec = Column(Float, default=0.0, nullable=False)

    quiz = relationship("Questionnaire", back_populates="responses")
    student = relationship("Student", back_populates="quiz_responses")

class ShortageAlert(Base):
    """Flags attendance percentages < 75% or consecutive absence streaks."""
    __tablename__ = "shortage_alerts"

    shortage_id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.student_id", ondelete="CASCADE"), nullable=False)
    rule_triggered = Column(String(100), nullable=False)  # 'BELOW_75_PERCENT', 'CONSECUTIVE_ABSENCE_3'
    attendance_pct = Column(Float, nullable=False)
    evaluated_window = Column(String(100), nullable=False)  # e.g., '12/18 Classes (66.7%)'
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    status = Column(String(20), default="ACTIVE", nullable=False)

    student = relationship("Student", back_populates="shortage_alerts")

class AuditEvent(Base):
    """Immutable, append-only security and operational audit trail."""
    __tablename__ = "audit_events"

    event_id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(String(50), nullable=False)  # User ID or 'SYSTEM_EDGE_WORKER'
    role = Column(String(30), nullable=False)
    action_type = Column(String(50), nullable=False)  # 'ATTENDANCE_OVERRIDE', 'ENROLL_STUDENT', etc.
    target_resource = Column(String(100), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    ip_address = Column(String(50), default="127.0.0.1", nullable=False)
    reason = Column(Text, nullable=True)

# Performance Indexes
Index("idx_att_sess_stat", AttendanceRecord.session_id, AttendanceRecord.status)
Index("idx_alert_sess", AttentionAlert.session_id)
Index("idx_audit_timestamp", AuditEvent.timestamp)
