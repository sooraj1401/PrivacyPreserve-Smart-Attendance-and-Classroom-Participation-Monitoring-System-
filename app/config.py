"""
Application Configuration for Privacy-Preserving Smart Attendance & Real-Time Classroom Attention Monitoring System.
Enforces 100% offline edge execution, Core i3 hardware ceilings, and zero raw-media persistence.
"""

from pathlib import Path
from typing import Dict
from pydantic_settings import BaseSettings

BASE_DIR = Path(__file__).resolve().parent.parent

class SystemSettings(BaseSettings):
    # Project Identity
    PROJECT_TITLE: str = "Privacy-Preserving Smart Attendance & Real-Time Classroom Attention Monitoring System"
    VERSION: str = "2.0.0"
    ENVIRONMENT: str = "offline_edge"
    BASE_DIR: Path = BASE_DIR

    # Hardware & Performance Ceilings (Intel Core i3 8th Gen, 8GB RAM, CPU-Only)
    TARGET_FPS: float = 4.0  # 250ms per frame budget
    FRAME_WIDTH: int = 960   # Resized classroom capture frame
    FRAME_HEIGHT: int = 540
    RAW_CAPTURE_WIDTH: int = 1920
    RAW_CAPTURE_HEIGHT: int = 1080
    MAX_STUDENTS_CAPACITY: int = 30
    MAX_STORAGE_GB: float = 5.0

    # Vision Pipeline & Biometrics
    SCRFD_MODEL_PATH: Path = BASE_DIR / "models_onnx" / "scrfd_500m_bnkps.onnx"
    MBF_MODEL_PATH: Path = BASE_DIR / "models_onnx" / "mobilefacenet.onnx"
    OBJECT_MODEL_PATH: Path = BASE_DIR / "models_pt" / "yolov8n.pt"
    DETECTION_CONF_THRESH: float = 0.50
    NMS_IOU_THRESH: float = 0.40
    OBJECT_DETECTION_CONF_THRESH: float = 0.40  # Only detect mobile phones strictly above 80% confidence
    OBJECT_NMS_IOU_THRESH: float = 0.45
    OBJECT_IMGSZ: int = 480  # Balanced CPU speed (~35ms) and small-phone recall
    OBJECT_ALERT_COOLDOWN_SEC: float = 5.0  # Deduplicate repeated DB alerts per quadrant within 5s
    TARGET_OBJECT_CLASS_IDS: Dict[int, str] = {67: "cell phone"}  # COCO class 67 = cell phone
    COSINE_SIMILARITY_THRESH: float = 0.65
    CONSECUTIVE_MATCH_REQUIRED: int = 3  # Must match 3 times to mark PROVISIONAL_PRESENT
    EMBEDDING_DIM: int = 512

    # 10-Second Head-Turn Attention Logic
    YAW_DEVIATION_THRESHOLD_DEG: float = 35.0  # Degrees from calibrated resting baseline
    ATTENTION_TIMEOUT_SEC: float = 10.0       # Alert trigger when turned away >= 10.0s
    HYSTERESIS_GRACE_SEC: float = 1.5         # Grace window to absorb quick glances / noise
    CALIBRATION_WINDOW_SEC: float = 60.0      # Baseline seating angle auto-calibration window

    # Attendance Shortage Rules Engine
    MIN_ATTENDANCE_PERCENTAGE: float = 75.0
    CONSECUTIVE_ABSENCE_ALERT_LIMIT: int = 3

    # Storage & Encryption Paths
    STORAGE_DIR: Path = BASE_DIR / "storage"
    DB_PATH: Path = BASE_DIR / "storage" / "classroom.db"
    FAISS_INDEX_PATH: Path = BASE_DIR / "storage" / "faiss_biometrics.index"
    FAISS_MAP_PATH: Path = BASE_DIR / "storage" / "faiss_id_map.json"
    AUDIT_LOG_PATH: Path = BASE_DIR / "storage" / "audit_events.log"
    
    # Secret Keys (Local Offline Deployment)
    SECRET_KEY: str = "classroom-offline-edge-secret-key-30student-ai-2026"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720  # 12-hour classroom session token
    ENCRYPTION_KEY: bytes = b"k7F-L3kP0Q2X5wW8vM4bJ9cR1tZ6sY3uO2aD8eG4iH0=" # 32-byte urlsafe Fernet key

    class Config:
        case_sensitive = True

settings = SystemSettings()

# Ensure required directories exist
settings.STORAGE_DIR.mkdir(parents=True, exist_ok=True)
(BASE_DIR / "models_onnx").mkdir(parents=True, exist_ok=True)
(BASE_DIR / "models_pt").mkdir(parents=True, exist_ok=True)
