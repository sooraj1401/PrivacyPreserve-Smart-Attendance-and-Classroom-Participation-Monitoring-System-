"""Routers package initialization."""
from app.routers.auth_router import router as auth_router
from app.routers.admin import router as admin_router
from app.routers.teacher import router as teacher_router
from app.routers.questionnaires import router as quiz_router
from app.routers.student_lan import router as student_router
from app.routers.live_session import router as live_session_router
from app.routers.substitution import router as substitution_router
