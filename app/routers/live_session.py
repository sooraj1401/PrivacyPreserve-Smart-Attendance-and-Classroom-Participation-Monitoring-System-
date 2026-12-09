"""
Live Classroom Session & Real-Time 30-Student Engagement Router.
Provides REST and WebSocket endpoints for class selection, live camera feeds,
30-cell spatial grid telemetry, one-click attendance verification, and alerts.
"""

import os
import base64
import asyncio
from typing import Dict, List, Optional, Any
from datetime import datetime
import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.database.connection import get_db, SessionLocal
from app.database import crud
from app.database.models import User, ClassSession, Student
from app.auth.rbac import require_roles, log_audit_event
from app.vision.grid_engagement_engine import ClassroomGridEngagementEngine

router = APIRouter(prefix="/api/engagement", tags=["Classroom Engagement & Attention"])

# In-memory dictionary of running engagement engines: session_id -> ClassroomGridEngagementEngine
active_engines: Dict[int, ClassroomGridEngagementEngine] = {}
# Latest telemetry cache per session for instant retrieval: session_id -> dict
latest_session_telemetry: Dict[int, Dict[str, Any]] = {}


class StartEngagementRequest(BaseModel):
    student_class: str = "10"
    section: str = "A"
    subject_name: str = "General"
    teacher_name: Optional[str] = None


class StopEngagementRequest(BaseModel):
    session_id: int


class ProcessFrameRequest(BaseModel):
    session_id: int
    frame_base64: str  # Base64-encoded JPEG from client webcam or CCTV
    student_class: str = "10"
    section: str = "A"


class VerifyAttendanceRequest(BaseModel):
    session_id: int
    student_ids: Optional[List[int]] = None


class CalibrateRequest(BaseModel):
    session_id: int
    row_weights: Optional[List[float]] = None
    baseline_yaw: Optional[List[List[float]]] = None
    freeze_current: bool = False


@router.get("/classes")
def list_classes(db: Session = Depends(get_db)):
    """
    Returns available classes and sections for teacher selection on the landing page.
    """
    classes = crud.get_available_classes(db)
    return {"status": "success", "classes": classes}


@router.post("/session/start")
def start_engagement_session(
    payload: StartEngagementRequest,
    db: Session = Depends(get_db)
):
    """
    Starts or resumes an engagement monitoring session for a class and section.
    Initializes the 30-Student Pixel Grid Engagement Engine.
    """
    # Find teacher or default to first teacher
    teacher = db.query(User).filter(User.role == "teacher").first()
    teacher_id = teacher.user_id if teacher else 1
    teacher_name = payload.teacher_name or (teacher.full_name if teacher else "Faculty")

    session = crud.start_class_session(
        db=db,
        student_class=payload.student_class,
        section=payload.section,
        teacher_id=teacher_id,
        teacher_name=teacher_name,
        subject_name=payload.subject_name
    )

    # Initialize or retrieve engine
    if session.session_id not in active_engines:
        engine = ClassroomGridEngagementEngine(dt=0.25)
        # Load calibration if previously saved
        calib = crud.get_session_calibration(db, session.session_id)
        if calib:
            engine.load_session_calibration(calib)
        active_engines[session.session_id] = engine

    engine = active_engines[session.session_id]
    grid_bounds = engine.compute_grid_cell_bounds(960, 540)

    # Attendance summary
    att_summary = crud.get_session_attendance_summary(db, session.session_id)

    return {
        "status": "active",
        "session_id": session.session_id,
        "student_class": session.student_class,
        "section": session.section,
        "subject_name": session.subject_name,
        "teacher_name": session.teacher_name,
        "start_time": session.start_time.isoformat(),
        "total_cells": engine.TOTAL_CELLS,
        "grid_bounds": grid_bounds,
        "calibration": engine.get_calibration_dict(),
        "attendance_summary": att_summary,
        "object_detector_ready": bool(engine.object_detector and engine.object_detector.model_loaded),
        "object_detector_status": engine.object_detector.status_message if engine.object_detector else "Standby"
    }


@router.post("/session/stop")
def stop_engagement_session(
    payload: StopEngagementRequest,
    db: Session = Depends(get_db)
):
    """
    Stops the active monitoring session and saves session duration.
    """
    session = crud.stop_class_session(db, payload.session_id)
    if payload.session_id in active_engines:
        del active_engines[payload.session_id]
    if payload.session_id in latest_session_telemetry:
        del latest_session_telemetry[payload.session_id]

    return {
        "status": "stopped",
        "session_id": payload.session_id,
        "message": "Classroom session successfully concluded."
    }


def _decode_base64_frame(frame_base64: str) -> np.ndarray:
    """Decode a base64 JPEG/PNG frame strictly into volatile RAM."""
    try:
        raw_b64 = frame_base64.split(",", 1)[1] if "," in frame_base64 else frame_base64
        img_bytes = base64.b64decode(raw_b64)
        nparr = np.frombuffer(img_bytes, np.uint8)
        frame_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid base64 frame: {e}")

    if frame_bgr is None:
        raise HTTPException(status_code=400, detail="Failed to decode image frame")
    return frame_bgr


@router.post("/session/frame")
def process_client_frame(
    payload: ProcessFrameRequest,
    db: Session = Depends(get_db)
):
    """
    Ingests live webcam / camera frame from client in volatile RAM, runs single-pass SCRFD,
    maps to 30 pixel cells, binds identities via FAISS, updates 5s/10s state machine,
    and returns telemetry. Zero disk persistence.
    """
    session = crud.get_session_by_id(db, payload.session_id)
    if not session or session.session_status != "ACTIVE":
        raise HTTPException(status_code=400, detail="Session is not active")

    if payload.session_id not in active_engines:
        active_engines[payload.session_id] = ClassroomGridEngagementEngine(dt=0.25)

    engine = active_engines[payload.session_id]
    frame_bgr = _decode_base64_frame(payload.frame_base64)

    # Process frame through 30-cell engine
    telemetry = engine.process_frame(
        frame_bgr=frame_bgr,
        session_id=payload.session_id,
        student_class=payload.student_class,
        section=payload.section
    )

    latest_session_telemetry[payload.session_id] = telemetry

    # Zero memory array
    frame_bgr.fill(0)

    return telemetry


@router.post("/session/calibrate")
def calibrate_session(
    payload: CalibrateRequest,
    db: Session = Depends(get_db)
):
    """
    Calibrates resting head yaw angles and/or perspective row scaling weights.
    """
    if payload.session_id not in active_engines:
        raise HTTPException(status_code=404, detail="Active engine not found for session")

    engine = active_engines[payload.session_id]

    if payload.freeze_current:
        engine.calibrate_resting_angles()

    if payload.row_weights:
        engine.load_session_calibration({"row_weights": payload.row_weights})

    if payload.baseline_yaw:
        engine.load_session_calibration({"baseline_yaw": payload.baseline_yaw})

    # Save to SQLite
    calib_dict = engine.get_calibration_dict()
    crud.save_session_calibration(db, payload.session_id, calib_dict)

    return {
        "status": "calibrated",
        "calibration": calib_dict,
        "grid_bounds": engine.compute_grid_cell_bounds(960, 540)
    }


@router.post("/session/verify-attendance")
def verify_session_attendance(
    payload: VerifyAttendanceRequest,
    db: Session = Depends(get_db)
):
    """
    One-click attendance verification: locks PROVISIONAL_PRESENT students to VERIFIED_PRESENT.
    """
    verified_count = crud.verify_provisional_attendance(
        db=db,
        session_id=payload.session_id,
        student_ids=payload.student_ids
    )

    summary = crud.get_session_attendance_summary(db, payload.session_id)

    return {
        "status": "success",
        "verified_count": verified_count,
        "summary": summary
    }


@router.get("/session/{session_id}/telemetry")
def get_session_telemetry(
    session_id: int,
    db: Session = Depends(get_db)
):
    """
    Retrieves latest telemetry snapshot and alerts for a session.
    """
    telemetry = latest_session_telemetry.get(session_id)
    if not telemetry:
        # Fallback to empty telemetry
        if session_id in active_engines:
            engine = active_engines[session_id]
            telemetry = {
                "session_id": session_id,
                "occupied_cells_count": 0,
                "attentive_count": 0,
                "distracted_count": 0,
                "not_engaged_count": 0,
                "cells": [],
                "recent_alerts": engine.recent_alerts[:15]
            }
        else:
            telemetry = {
                "session_id": session_id,
                "occupied_cells_count": 0,
                "attentive_count": 0,
                "distracted_count": 0,
                "not_engaged_count": 0,
                "cells": [],
                "recent_alerts": []
            }

    alerts_db = crud.get_session_alerts(db, session_id, limit=20)
    object_alerts_db = crud.get_object_detection_alerts(db, session_id=session_id, limit=20)
    attendance = crud.get_session_attendance_summary(db, session_id)

    return {
        "telemetry": telemetry,
        "db_alerts": alerts_db,
        "object_alerts": object_alerts_db,
        "attendance": attendance
    }


class SimulatePhoneRequest(BaseModel):
    session_id: int
    quadrant_id: Optional[str] = None  # Q1..Q4 optional override


@router.get("/objects/alerts")
def list_object_detection_alerts(
    session_id: Optional[int] = None,
    limit: int = 50,
    unacknowledged_only: bool = False,
    db: Session = Depends(get_db),
):
    """Returns persisted mobile phone / classroom object detection records."""
    alerts = crud.get_object_detection_alerts(
        db=db,
        session_id=session_id,
        limit=limit,
        unacknowledged_only=unacknowledged_only,
    )
    return {"status": "success", "total": len(alerts), "alerts": alerts}


@router.post("/objects/alerts/{detection_id}/acknowledge")
def acknowledge_object_detection(
    detection_id: int,
    current_user: User = Depends(require_roles(["teacher", "admin"])),
    db: Session = Depends(get_db),
):
    """Acknowledge a mobile phone detection alert."""
    alert = crud.acknowledge_object_alert(db, detection_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Object detection alert not found.")

    log_audit_event(
        db=db,
        actor_id=str(current_user.user_id),
        role=current_user.role,
        action_type="ACKNOWLEDGE_OBJECT_ALERT",
        target_resource=f"OBJECT_ALERT:{detection_id}",
        reason=f"Acknowledged {alert.object_label} detection in {alert.seat_zone}",
    )
    return {"status": "success", "detection_id": detection_id, "teacher_acknowledged": True}


@router.post("/objects/simulate")
def simulate_phone_detection(
    payload: SimulatePhoneRequest,
    db: Session = Depends(get_db),
):
    """
    Runs a simulated mobile phone detection through the active ClassroomGridEngagementEngine
    for demonstration/testing when offline or without a physical phone in view.
    """
    import random

    session = crud.get_session_by_id(db, payload.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Class session not found.")

    if payload.session_id not in active_engines:
        active_engines[payload.session_id] = ClassroomGridEngagementEngine(dt=0.25)

    engine = active_engines[payload.session_id]
    quad_boxes = {
        "Q1": [190.0, 110.0, 245.0, 195.0],
        "Q2": [670.0, 115.0, 725.0, 200.0],
        "Q3": [210.0, 340.0, 265.0, 425.0],
        "Q4": [685.0, 350.0, 740.0, 435.0],
    }
    q_choice = payload.quadrant_id if payload.quadrant_id in quad_boxes else random.choice(list(quad_boxes.keys()))
    mock_obj = [{
        "class_id": 67,
        "label": "cell phone",
        "confidence": round(random.uniform(0.84, 0.96), 3),
        "bbox": quad_boxes[q_choice],
    }]

    blank = np.zeros((540, 960, 3), dtype=np.uint8)
    telemetry = engine.process_frame(
        frame_bgr=blank,
        session_id=payload.session_id,
        student_class=session.student_class or "10",
        section=session.section or "A",
        mock_detections=[],
        mock_object_detections=mock_obj,
    )
    latest_session_telemetry[payload.session_id] = telemetry
    return telemetry


@router.post("/objects/scan-frame")
def fast_scan_objects_frame(
    payload: ProcessFrameRequest,
    db: Session = Depends(get_db),
):
    """
    Fast ~35ms mobile-phone-only scan endpoint called every ~1s while live webcam is open,
    so phone detections appear almost immediately without waiting for the 5s engagement cycle.
    """
    session = crud.get_session_by_id(db, payload.session_id)
    if not session or session.session_status != "ACTIVE":
        raise HTTPException(status_code=400, detail="Session is not active")

    if payload.session_id not in active_engines:
        active_engines[payload.session_id] = ClassroomGridEngagementEngine(dt=0.25)

    engine = active_engines[payload.session_id]
    frame_bgr = _decode_base64_frame(payload.frame_base64)
    result = engine.scan_objects_only(frame_bgr=frame_bgr, session_id=payload.session_id)

    if payload.session_id in latest_session_telemetry:
        latest_session_telemetry[payload.session_id]["object_detections"] = result["object_detections"]
        latest_session_telemetry[payload.session_id]["recent_object_alerts"] = result["recent_object_alerts"]
        latest_session_telemetry[payload.session_id]["phone_detections_count"] = result["phone_detections_count"]

    return result


@router.websocket("/ws/{session_id}")
async def websocket_engagement_stream(
    websocket: WebSocket,
    session_id: int
):
    """
    WebSocket channel pushing 4 FPS telemetry and live alerts to the teacher UI.
    """
    await websocket.accept()
    try:
        while True:
            telemetry = latest_session_telemetry.get(session_id)
            if telemetry:
                await websocket.send_json({
                    "type": "telemetry",
                    "data": telemetry
                })
            else:
                await websocket.send_json({
                    "type": "idle",
                    "session_id": session_id,
                    "message": "Waiting for live camera feed..."
                })
            await asyncio.sleep(0.25)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass

