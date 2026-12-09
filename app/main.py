"""
FastAPI Entry Point, WebSocket Telemetry Stream, and Local Dashboard Server.
Privacy-Preserving Smart Attendance & Real-Time Classroom Attention Monitoring System.
"""

import os
import json
import asyncio
from typing import List
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db, SessionLocal
from app.database.models import User, Student, TeacherClassAssignment, TeacherSubjectSkill, TimetableSlot
from app.auth.security import get_password_hash
from app.routers import auth_router, admin_router, teacher_router, quiz_router, student_router, live_session_router, substitution_router
from app.routers.teacher import active_edge_pipeline

app = FastAPI(
    title=settings.PROJECT_TITLE,
    version=settings.VERSION,
    description="100% Offline Edge AI System for Attendance & 10s Head-Turn Attention Tracking"
)

# Enable CORS for local classroom LAN access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API Routers
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(teacher_router)
app.include_router(quiz_router)
app.include_router(student_router)
app.include_router(live_session_router)
app.include_router(substitution_router)

# Static files directory
STATIC_DIR = settings.BASE_DIR / "app" / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# WebSocket Connection Manager for Real-Time Teacher Command Center Telemetry
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast_json(self, message: dict):
        dead_connections = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                dead_connections.append(connection)
        for dc in dead_connections:
            self.disconnect(dc)

manager = ConnectionManager()

@app.websocket("/ws/teacher")
async def websocket_teacher_telemetry(websocket: WebSocket):
    """
    FR-04: Real-time WebSocket connection to Teacher Dashboard.
    Pushes live student metrics, yaw angles, and immediate >10s head-turn toast notifications.
    """
    await manager.connect(websocket)
    try:
        while True:
            # Send live telemetry every 250ms (4 FPS)
            from app.routers.teacher import active_edge_pipeline
            if active_edge_pipeline:
                telemetry = active_edge_pipeline.latest_telemetry
                await websocket.send_json({
                    "type": "telemetry",
                    "data": telemetry
                })
            else:
                await websocket.send_json({
                    "type": "idle",
                    "message": "No active classroom session"
                })
            await asyncio.sleep(0.25)
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)

def seed_default_accounts():
    """Seed initial administrator, teacher, and sample classroom students on first run."""
    db = SessionLocal()
    try:
        # Seed Admin
        admin = db.query(User).filter(User.username == "admin").first()
        if not admin:
            admin = User(
                username="admin",
                password_hash=get_password_hash("1234"),
                role="admin",
                full_name="System Administrator",
                identifier="ADM-001"
            )
            db.add(admin)

        # Seed Teacher
        teacher = db.query(User).filter(User.username == "teacher").first()
        if not teacher:
            teacher = User(
                username="teacher",
                password_hash=get_password_hash("1234"),
                role="teacher",
                full_name="Dr. Marcus Vance",
                identifier="FAC-789"
            )
            db.add(teacher)
            db.commit()
            db.refresh(teacher)

        # Seed default class assignments for teacher
        from app.database.models import TeacherClassAssignment
        existing_assignments = db.query(TeacherClassAssignment).filter(TeacherClassAssignment.teacher_id == teacher.user_id).count()
        if existing_assignments == 0:
            defaults = [
                ("10", "A", "Mathematics"),
                ("10", "B", "Mathematics"),
                ("9", "A", "General Science")
            ]
            for c, s, sub in defaults:
                asgn = TeacherClassAssignment(
                    teacher_id=teacher.user_id,
                    student_class=c,
                    section=s,
                    subject_name=sub
                )
                db.add(asgn)
            db.commit()

        # Seed sample co-teachers & weekly timetable if not yet populated
        if db.query(User).filter(User.role == "teacher").count() <= 1:
            sample_faculty = [
                (
                    "teacher2",
                    "Prof. Elena Brooks",
                    "FAC-790",
                    [("10", "B", "Physics"), ("11", "A", "Mathematics")],
                    [("Mathematics", "PRIMARY"), ("Physics", "PRIMARY")],
                ),
                (
                    "teacher3",
                    "Mr. David Chen",
                    "FAC-791",
                    [("9", "A", "Computer Science"), ("10", "A", "General Science")],
                    [("General Science", "PRIMARY"), ("Computer Science", "PRIMARY"), ("Mathematics", "SECONDARY")],
                ),
            ]
            for uname, fname, ident, cls_list, skill_list in sample_faculty:
                if not db.query(User).filter(User.username == uname).first():
                    fac = User(
                        username=uname,
                        password_hash=get_password_hash("1234"),
                        role="teacher",
                        full_name=fname,
                        identifier=ident,
                    )
                    db.add(fac)
                    db.commit()
                    db.refresh(fac)
                    for c, s, sub in cls_list:
                        db.add(TeacherClassAssignment(
                            teacher_id=fac.user_id,
                            student_class=c,
                            section=s,
                            subject_name=sub,
                        ))
                    for sub, lvl in skill_list:
                        db.add(TeacherSubjectSkill(
                            teacher_id=fac.user_id,
                            subject_name=sub,
                            proficiency_level=lvl,
                        ))
                    db.commit()

        if db.query(TimetableSlot).count() == 0:
            all_teachers = {u.username: u for u in db.query(User).filter(User.role == "teacher").all()}
            t1 = all_teachers.get("teacher")
            t2 = all_teachers.get("teacher2") or t1
            t3 = all_teachers.get("teacher3") or t1
            if t1:
                from app.services.substitution_engine import DEFAULT_PERIOD_TIMES, VALID_DAYS
                for day in VALID_DAYS:
                    day_plan = [
                        ("Period 1", "10", "A", "Mathematics", t1.user_id, "Room 101"),
                        ("Period 2", "10", "B", "Mathematics", t1.user_id, "Room 102"),
                        ("Period 3", "9", "A", "General Science", t1.user_id, "Lab 1"),
                        ("Period 1", "11", "A", "Physics", t2.user_id, "Room 201"),
                        ("Period 3", "10", "B", "Physics", t2.user_id, "Room 102"),
                        ("Period 2", "9", "A", "Computer Science", t3.user_id, "CS Lab"),
                    ]
                    seen_teacher_period = set()
                    seen_class_period = set()
                    for p, c, s, sub, tid, rm in day_plan:
                        if (day, p, tid) in seen_teacher_period or (day, p, c, s) in seen_class_period:
                            continue
                        seen_teacher_period.add((day, p, tid))
                        seen_class_period.add((day, p, c, s))
                        st_t, en_t = DEFAULT_PERIOD_TIMES.get(p, ("08:30", "09:15"))
                        db.add(TimetableSlot(
                            day_of_week=day,
                            period_number=p,
                            start_time=st_t,
                            end_time=en_t,
                            student_class=c,
                            section=s,
                            subject_name=sub,
                            teacher_id=tid,
                            room_number=rm,
                        ))
                db.commit()

        # Seed sample classroom students (up to 30) for simulation and testing
        existing_students = db.query(Student).count()
        if existing_students == 0:
            sample_names = [
                "Emma Watson", "James Miller", "Sophia Taylor", "Liam Davis",
                "Olivia Wilson", "Noah Brown", "Ava Martinez", "Ethan Anderson",
                "Isabella Thomas", "Lucas Jackson", "Mia White", "Mason Harris",
                "Charlotte Martin", "Logan Thompson", "Amelia Garcia", "Alexander Robinson",
                "Harper Clark", "Elijah Rodriguez", "Evelyn Lewis", "Benjamin Lee",
                "Abigail Walker", "Henry Hall", "Emily Allen", "Sebastian Young",
                "Elizabeth Hernandez", "Jack King", "Mila Wright", "Owen Lopez",
                "Ella Hill", "William Scott"
            ]
            classes_list = ["9", "10", "11", "12"]
            sections_list = ["A", "B", "C"]
            for i, name in enumerate(sample_names, start=1):
                c = classes_list[(i - 1) % len(classes_list)]
                sec = sections_list[((i - 1) // len(classes_list)) % len(sections_list)]
                roll = f"{c}{sec}-{(i - 1) % 4 + 1:02d}"
                st = Student(
                    roll_no=roll,
                    full_name=name,
                    student_class=c,
                    section=sec,
                    batch_id="2025-2026",
                    course_id=f"Class-{c}",
                    active_status=True
                )
                db.add(st)
            db.commit()

        # Seed initial class session and default questionnaire if none active
        from app.database.models import ClassSession, AttendanceRecord, Questionnaire
        active_sess = db.query(ClassSession).filter(ClassSession.session_status == "ACTIVE").first()
        if not active_sess:
            active_sess = ClassSession(
                course_code="CS-401",
                teacher_id=teacher.user_id,
                teacher_name=teacher.full_name,
                session_status="ACTIVE"
            )
            db.add(active_sess)
            db.commit()
            db.refresh(active_sess)

            # Initialize attendance records for active session
            students = db.query(Student).filter(Student.active_status == True).all()
            for st in students:
                rec = AttendanceRecord(
                    student_id=st.student_id,
                    session_id=active_sess.session_id,
                    status="ABSENT",
                    confidence=0.0
                )
                db.add(rec)
            db.commit()

        # Seed quiz if no active quiz
        active_quiz = db.query(Questionnaire).filter(Questionnaire.is_active == True).first()
        if not active_quiz:
            sample_quiz = Questionnaire(
                session_id=active_sess.session_id,
                created_by=teacher.user_id,
                title="Lecture 14: Computer Architecture & Pipelining",
                questions_json=json.dumps([
                    {
                        "id": 1,
                        "question": "What primary hazard occurs when an instruction depends on the result of an earlier instruction not yet completed?",
                        "options": ["Structural Hazard", "Data Hazard", "Control Hazard", "Branch Hazard"],
                        "correct_idx": 1
                    },
                    {
                        "id": 2,
                        "question": "Which component predicts branch outcomes to minimize pipeline stalls?",
                        "options": ["ALU", "Branch Predictor", "Instruction Decoder", "Cache Controller"],
                        "correct_idx": 1
                    },
                    {
                        "id": 3,
                        "question": "In a decoupled edge vision pipeline, why is staggered face recognition superior to per-frame recognition?",
                        "options": ["It increases model size", "It amortizes CPU inference latency while maintaining Kalman tracking", "It reduces camera resolution", "It requires a cloud GPU"],
                        "correct_idx": 1
                    }
                ]),
                active_pin="482910",
                is_active=True
            )
            db.add(sample_quiz)
            db.commit()
    finally:
        db.close()

@app.on_event("startup")
async def on_startup():
    print("[Startup] Initializing SQLite database schema...")
    init_db()
    print("[Startup] Seeding default accounts and roster...")
    seed_default_accounts()
    try:
        from app.vision.object_detector import get_shared_object_detector
        get_shared_object_detector()
    except Exception as exc:
        print(f"[Startup] Object detector pre-warm skipped: {exc}")
    print("[Startup] Edge AI Classroom Monitoring System is online and ready.")

# Serve Front-End SPA Dashboard
@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        response = FileResponse(str(index_file))
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response
    return HTMLResponse("<h2>Classroom Edge AI System is running. Front-end loading...</h2>")
