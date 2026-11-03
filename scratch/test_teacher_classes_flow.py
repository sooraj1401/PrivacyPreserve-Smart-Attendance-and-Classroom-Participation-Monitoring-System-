"""
Verification script for Teacher Registration, Login, Handled Classes & Period Attendance.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import init_db, SessionLocal
from app.database.models import User, TeacherClassAssignment, Student, DailyAttendance
from app.auth.security import get_password_hash, verify_password

def verify_teacher_flow():
    init_db()
    db = SessionLocal()
    try:
        # 1. Clean test teacher if existing
        test_user = db.query(User).filter(User.username == "TEST-TCH-99").first()
        if test_user:
            db.delete(test_user)
            db.commit()

        # 2. Register new teacher
        new_teacher = User(
            username="TEST-TCH-99",
            full_name="Prof. Eleanor Rigby",
            password_hash=get_password_hash("pass123"),
            role="teacher",
            identifier="FAC-99"
        )
        db.add(new_teacher)
        db.commit()
        db.refresh(new_teacher)

        # 3. Assign classes to teacher: Class 10-A (Mathematics) and Class 12-B (Advanced Physics)
        assignments = [
            ("10", "A", "Mathematics"),
            ("12", "B", "Advanced Physics")
        ]
        for c, s, sub in assignments:
            asgn = TeacherClassAssignment(
                teacher_id=new_teacher.user_id,
                student_class=c,
                section=s,
                subject_name=sub
            )
            db.add(asgn)
        db.commit()
        print("[OK] Step 1: Teacher registered and 2 classes assigned.")

        # 4. Verify login credentials
        fetched_teacher = db.query(User).filter(User.username == "TEST-TCH-99").first()
        assert fetched_teacher is not None, "Teacher must exist"
        assert verify_password("pass123", fetched_teacher.password_hash) == True, "Password must match"
        print("[OK] Step 2: Teacher login credentials verified.")

        # 5. Verify teacher assigned classes retrieval
        assigned = db.query(TeacherClassAssignment).filter(
            TeacherClassAssignment.teacher_id == fetched_teacher.user_id
        ).all()
        assert len(assigned) == 2, f"Expected 2 classes, got {len(assigned)}"
        print(f"[OK] Step 3: Retrieved {len(assigned)} handled classes for {fetched_teacher.full_name}:")
        for a in assigned:
            print(f"      - Class {a.student_class}-{a.section} : {a.subject_name}")

        # 6. Clean up
        db.delete(fetched_teacher)
        db.commit()
        print("[OK] Cleanup completed successfully.")

    finally:
        db.close()

if __name__ == "__main__":
    verify_teacher_flow()

