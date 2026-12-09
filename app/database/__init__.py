"""Database package initialization."""
from app.database.connection import engine, SessionLocal, get_db, Base
from app.database.models import (
    User, TeacherClassAssignment, Student, BiometricVectorMeta, ClassSession,
    AttendanceRecord, DailyAttendance, TeacherAttendance, TeacherSubjectSkill,
    TimetableSlot, SubstitutionRecord, AttentionAlert, ObjectDetectionAlert,
    Questionnaire, QuestionnaireResponse, ShortageAlert, AuditEvent
)

def init_db():
    """Create all tables if they do not exist and ensure columns are up to date."""
    Base.metadata.create_all(bind=engine)
    
    # Auto-migration for SQLite
    with engine.connect() as conn:
        cursor = conn.connection.cursor()
        
        # Check students table
        cursor.execute("PRAGMA table_info(students)")
        s_cols = [col[1] for col in cursor.fetchall()]
        if "student_class" not in s_cols:
            cursor.execute("ALTER TABLE students ADD COLUMN student_class VARCHAR(10) DEFAULT '10'")
        if "section" not in s_cols:
            cursor.execute("ALTER TABLE students ADD COLUMN section VARCHAR(5) DEFAULT 'A'")
        cursor.execute("UPDATE students SET student_class = '10' WHERE student_class IS NULL")
        cursor.execute("UPDATE students SET section = 'A' WHERE section IS NULL")

        # Check class_sessions table
        cursor.execute("PRAGMA table_info(class_sessions)")
        cs_cols = [col[1] for col in cursor.fetchall()]
        if "student_class" not in cs_cols:
            cursor.execute("ALTER TABLE class_sessions ADD COLUMN student_class VARCHAR(10) DEFAULT '10'")
        if "section" not in cs_cols:
            cursor.execute("ALTER TABLE class_sessions ADD COLUMN section VARCHAR(5) DEFAULT 'A'")
        if "period_number" not in cs_cols:
            cursor.execute("ALTER TABLE class_sessions ADD COLUMN period_number VARCHAR(20) DEFAULT 'Period 1'")
        if "subject_name" not in cs_cols:
            cursor.execute("ALTER TABLE class_sessions ADD COLUMN subject_name VARCHAR(50) DEFAULT 'General'")
        if "session_date" not in cs_cols:
            cursor.execute("ALTER TABLE class_sessions ADD COLUMN session_date VARCHAR(10)")

        # Check attention_alerts table
        cursor.execute("PRAGMA table_info(attention_alerts)")
        aa_cols = [col[1] for col in cursor.fetchall()]
        if "grid_cell_id" not in aa_cols:
            cursor.execute("ALTER TABLE attention_alerts ADD COLUMN grid_cell_id INTEGER")
        if "alert_level" not in aa_cols:
            cursor.execute("ALTER TABLE attention_alerts ADD COLUMN alert_level VARCHAR(30) DEFAULT 'NOT_ENGAGED'")

        conn.connection.commit()
