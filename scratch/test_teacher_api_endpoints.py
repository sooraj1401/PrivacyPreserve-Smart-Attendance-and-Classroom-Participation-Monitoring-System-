"""
Direct verification of Teacher Router functions.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import init_db, SessionLocal
from app.database.models import User
from app.routers.teacher import (
    register_teacher, login_teacher, get_teacher_classes, get_period_roster,
    TeacherRegisterRequest, ClassAssignmentItem, TeacherLoginRequest
)

def test_router_functions():
    init_db()
    db = SessionLocal()
    try:
        # Clean any old test user
        existing = db.query(User).filter(User.username == "DIRECT-TCH-01").first()
        if existing:
            db.delete(existing)
            db.commit()

        # 1. Test register_teacher
        reg_req = TeacherRegisterRequest(
            username="DIRECT-TCH-01",
            full_name="Dr. Sunita Rao",
            password="raopassword",
            identifier="FAC-RAO",
            assigned_classes=[
                ClassAssignmentItem(student_class="10", section="A", subject_name="Biology"),
                ClassAssignmentItem(student_class="11", section="B", subject_name="Biotechnology")
            ]
        )
        res_reg = register_teacher(reg_req, db)
        assert res_reg["status"] == "success"
        teacher_id = res_reg["teacher"]["user_id"]
        print(f"[OK] 1. register_teacher: Registered {res_reg['teacher']['full_name']} (ID: {teacher_id})")

        # 2. Test login_teacher
        login_req = TeacherLoginRequest(username="DIRECT-TCH-01", password="raopassword")
        res_login = login_teacher(login_req, db)
        assert res_login["status"] == "success"
        assert res_login["access_token"] is not None
        print(f"[OK] 2. login_teacher: Successfully authenticated {res_login['teacher']['username']}")

        # 3. Test get_teacher_classes
        teacher_user = db.query(User).filter(User.user_id == teacher_id).first()
        res_classes = get_teacher_classes(current_user=teacher_user, db=db)
        classes = res_classes["classes"]
        assert len(classes) == 2, f"Expected 2 classes, got {len(classes)}"
        print(f"[OK] 3. get_teacher_classes: Found {len(classes)} classes:")
        for c in classes:
            print(f"      - Class {c['student_class']}-{c['section']} ({c['subject_name']}) | Enrolled: {c['total_students']}, Morning Present: {c['morning_present']}")

        # 4. Test get_period_roster for Class 10-A (Biology)
        res_roster = get_period_roster(
            student_class="10",
            section="A",
            period_number="Period 1",
            subject_name="Biology",
            current_user=teacher_user,
            db=db
        )
        assert "roster" in res_roster
        assert res_roster["student_class"] == "10"
        assert res_roster["section"] == "A"
        print(f"[OK] 4. get_period_roster: Session #{res_roster['session_id']} created for Period 1 Biology with {len(res_roster['roster'])} students in roster.")

        # Cleanup
        db.delete(teacher_user)
        db.commit()
        print("[OK] All tests passed and cleaned up!")

    finally:
        db.close()

if __name__ == "__main__":
    test_router_functions()
