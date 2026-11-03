"""
End-to-End Verification: Admin Teacher Registration -> Teacher Login -> Class Handled List.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import init_db, SessionLocal
from app.database.models import User
from app.routers.admin import list_teachers, register_teacher_admin, delete_teacher, AdminTeacherRegisterRequest, AdminClassAssignmentItem
from app.routers.teacher import login_teacher, get_teacher_classes, TeacherLoginRequest

def verify_full_flow():
    init_db()
    db = SessionLocal()
    try:
        admin_user = db.query(User).filter(User.role == "admin").first()
        assert admin_user is not None, "Admin user must exist"

        # 1. Clean test teacher if existing
        old = db.query(User).filter(User.username == "ADMIN-FLOW-TCH").first()
        if old:
            db.delete(old)
            db.commit()

        # 2. Administrator registers a teacher with classes
        reg_payload = AdminTeacherRegisterRequest(
            username="ADMIN-FLOW-TCH",
            full_name="Dr. Shweta Menon",
            password="menonpassword123",
            identifier="FAC-SM-01",
            assigned_classes=[
                AdminClassAssignmentItem(student_class="10", section="A", subject_name="Physics"),
                AdminClassAssignmentItem(student_class="12", section="C", subject_name="Applied Mathematics")
            ]
        )
        res_reg = register_teacher_admin(payload=reg_payload, current_user=admin_user, db=db)
        assert res_reg["status"] == "success"
        teacher_id = res_reg["teacher"]["user_id"]
        print(f"[OK] 1. Admin successfully registered teacher: {res_reg['teacher']['full_name']} (ID: {res_reg['teacher']['username']})")

        # 3. Administrator lists teachers in Admin Directory
        teachers_list = list_teachers(current_user=admin_user, db=db)
        registered_tch = next((t for t in teachers_list if t["username"] == "ADMIN-FLOW-TCH"), None)
        assert registered_tch is not None, "Registered teacher must appear in Admin directory"
        assert len(registered_tch["classes"]) == 2, "Must have 2 assigned classes"
        print(f"[OK] 2. Admin Teacher Directory lists {len(teachers_list)} teachers. Dr. Shweta Menon has 2 assigned classes.")

        # 4. Teacher logs into Teacher Portal using ID and password
        login_req = TeacherLoginRequest(username="ADMIN-FLOW-TCH", password="menonpassword123")
        res_login = login_teacher(payload=login_req, db=db)
        assert res_login["status"] == "success"
        print(f"[OK] 3. Teacher Dr. Shweta Menon successfully logged into Teacher Portal.")

        # 5. Teacher views her handled classes
        tch_user = db.query(User).filter(User.user_id == teacher_id).first()
        my_classes_res = get_teacher_classes(current_user=tch_user, db=db)
        classes = my_classes_res["classes"]
        assert len(classes) == 2, f"Expected 2 classes, got {len(classes)}"
        print(f"[OK] 4. Teacher Portal /my-classes retrieved {len(classes)} classes:")
        for c in classes:
            print(f"      - Class {c['student_class']}-{c['section']} • {c['subject_name']} (Enrolled: {c['total_students']}, Morning Kiosk: {c['morning_present']})")

        # 6. Admin deletes the test teacher
        del_res = delete_teacher(user_id=teacher_id, current_user=admin_user, db=db)
        assert del_res["status"] == "success"
        print("[OK] 5. Admin successfully removed test teacher and unassigned classes.")
        print("[OK] Complete E2E Flow Verified Successfully!")

    finally:
        db.close()

if __name__ == "__main__":
    verify_full_flow()

