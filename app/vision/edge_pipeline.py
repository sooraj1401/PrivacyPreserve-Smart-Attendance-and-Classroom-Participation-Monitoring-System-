"""
Edge Vision Pipeline Coordinator.
Executes the decoupled multi-rate vision pipeline (SCRFD + ByteTrack + Staggered MobileFaceNet + Attention Tracker).
Dispatches WebSocket notifications to Teacher Dashboard and records attendance in SQLite.
"""

import asyncio
import time
from typing import Dict, Any, List, Optional
import cv2
import numpy as np
from datetime import datetime

from app.config import settings
from app.vision.camera_stream import CameraStreamManager
from app.vision.scrfd_detector import SCRFDDetector
from app.vision.byte_tracker import ByteTracker
from app.vision.face_recognizer import FaceRecognizer, align_face_5pt
from app.vision.attention_tracker import AttentionTracker
from app.database.connection import SessionLocal
from app.database.models import ClassSession, AttendanceRecord, AttentionAlert, Student

class EdgeClassroomPipeline:
    def __init__(self, session_id: int, camera_source: Any = 0, use_simulator: bool = True):
        self.session_id = session_id
        self.camera_source = camera_source
        self.use_simulator = use_simulator
        
        self.is_running = False
        self.camera = CameraStreamManager(source=camera_source, use_simulator=use_simulator)
        self.detector = SCRFDDetector()
        self.tracker = ByteTracker()
        self.recognizer = FaceRecognizer()
        self.attention = AttentionTracker()

        # Staggered Biometrics & Identity Binding
        # track_id -> {'student_id': int, 'name': str, 'consecutive_matches': int, 'is_provisional': bool}
        self.bound_identities: Dict[int, Dict[str, Any]] = {}
        self.stagger_queue: List[int] = []

        # Latest metrics for WebSockets and Teacher Command Center
        self.latest_telemetry: Dict[str, Any] = {
            "session_id": session_id,
            "fps": settings.TARGET_FPS,
            "total_heads": 0,
            "provisional_count": 0,
            "students": [],
            "alerts": []
        }
        self.latest_frame_jpeg: Optional[bytes] = None
        self.alert_callbacks = []

    def register_alert_callback(self, cb):
        self.alert_callbacks.append(cb)

    def _sync_student_name(self, student_id: int) -> str:
        db = SessionLocal()
        try:
            st = db.query(Student).filter(Student.student_id == student_id).first()
            return st.full_name if st else f"Student #{student_id}"
        finally:
            db.close()

    def _record_provisional_attendance(self, student_id: int, confidence: float):
        db = SessionLocal()
        try:
            record = db.query(AttendanceRecord).filter(
                AttendanceRecord.session_id == self.session_id,
                AttendanceRecord.student_id == student_id
            ).first()

            if not record:
                record = AttendanceRecord(
                    student_id=student_id,
                    session_id=self.session_id,
                    status="PROVISIONAL",
                    confidence=confidence,
                    first_detected_at=datetime.utcnow()
                )
                db.add(record)
                db.commit()
            elif record.status == "ABSENT":
                record.status = "PROVISIONAL"
                record.confidence = max(record.confidence, confidence)
                db.commit()
        except Exception as e:
            print(f"[EdgePipeline] Error saving provisional attendance: {e}")
            db.rollback()
        finally:
            db.close()

    def _record_attention_alert(self, alert_data: Dict[str, Any]):
        student_id = alert_data.get("student_id")
        if not student_id:
            return

        db = SessionLocal()
        try:
            alert = AttentionAlert(
                session_id=self.session_id,
                student_id=student_id,
                triggered_at=datetime.utcnow(),
                duration_sec=alert_data["duration_sec"],
                max_yaw_deg=alert_data["max_yaw_deg"],
                seat_zone=alert_data["seat_zone"],
                teacher_acknowledged=False
            )
            db.add(alert)
            db.commit()
        except Exception as e:
            print(f"[EdgePipeline] Error logging attention alert: {e}")
            db.rollback()
        finally:
            db.close()

    def process_single_frame(self) -> Dict[str, Any]:
        """
        Executes one full iteration of the 4 FPS multi-rate pipeline.
        Budget: ~50ms out of 250ms on Core i3.
        """
        t0 = time.perf_counter()
        ret, frame, quality = self.camera.read_frame()
        if not ret or frame is None:
            return {"status": "frame_drop", "quality": quality}

        # Step A: SCRFD Face & 5-Keypoint Detection (~30ms)
        detections = self.detector.detect(frame)

        # Step B: ByteTrack Kalman Association (<1.5ms)
        tracks = self.tracker.update(detections)

        # Inject known identities into tracks
        for trk in tracks:
            tid = trk["track_id"]
            if tid in self.bound_identities:
                trk["student_id"] = self.bound_identities[tid]["student_id"]
                trk["student_name"] = self.bound_identities[tid]["name"]
            else:
                trk["student_id"] = None
                trk["student_name"] = f"Unidentified #{tid}"

        # Staggered Biometric Matching: Select at most 1 unverified track per frame (~12ms)
        unverified_tracks = [t for t in tracks if t["track_id"] not in self.bound_identities and t.get("kps") is not None]
        if unverified_tracks and self.recognizer.index.ntotal > 0:
            target_track = unverified_tracks[0]
            tid = target_track["track_id"]
            kps = target_track["kps"]

            # Align face crop to 112x112
            aligned_crop = align_face_5pt(frame, kps)
            search_res = self.recognizer.search(aligned_crop, top_k=1)
            # Memory safety: wipe crop
            aligned_crop.fill(0)

            if search_res:
                st_id, score = search_res[0]
                if score >= settings.COSINE_SIMILARITY_THRESH:
                    # Update binding candidate
                    entry = self.bound_identities.setdefault(tid, {
                        "student_id": st_id,
                        "name": self._sync_student_name(st_id),
                        "consecutive_matches": 0,
                        "is_provisional": False
                    })
                    if entry["student_id"] == st_id:
                        entry["consecutive_matches"] += 1
                        if entry["consecutive_matches"] >= settings.CONSECUTIVE_MATCH_REQUIRED and not entry["is_provisional"]:
                            entry["is_provisional"] = True
                            self._record_provisional_attendance(st_id, score)

        # Step C & D: 30-Student Attention Tracking & 10s Timer Matrix (<0.8ms)
        student_metrics, new_alerts = self.attention.update(tracks)

        # Persist and notify alerts
        for alert in new_alerts:
            self._record_attention_alert(alert)
            for cb in self.alert_callbacks:
                try:
                    cb(alert)
                except Exception:
                    pass

        compute_ms = (time.perf_counter() - t0) * 1000.0

        # Annotate preview frame for Teacher Live Dashboard
        annotated = frame.copy()
        for sm in student_metrics:
            box = [int(v) for v in sm["bbox"]]
            color = (0, 0, 255) if sm["is_alerted"] else ((0, 165, 255) if sm["is_turned_away"] else (0, 200, 0))
            cv2.rectangle(annotated, (box[0], box[1]), (box[2], box[3]), color, 2)
            label = f"{sm['student_name']} ({sm['delta_yaw']} deg)"
            if sm["away_duration_sec"] > 0:
                label += f" [{sm['away_duration_sec']}s]"
            cv2.putText(annotated, label, (box[0], max(15, box[1] - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)

        # Overlay system stats
        cv2.putText(annotated, f"EDGE AI: 4 FPS | Compute: {compute_ms:.1f}ms | Tracked: {len(tracks)}", (15, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (20, 20, 20), 2)

        # Encode preview to JPEG in RAM (no disk write)
        _, jpeg_buf = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 70])
        self.latest_frame_jpeg = jpeg_buf.tobytes()

        # Discard RAM arrays
        del frame
        del annotated

        provisional_count = sum(1 for m in student_metrics if m.get("student_id") is not None)
        self.latest_telemetry = {
            "session_id": self.session_id,
            "fps": settings.TARGET_FPS,
            "compute_ms": round(compute_ms, 1),
            "total_heads": len(tracks),
            "provisional_count": provisional_count,
            "students": student_metrics,
            "alerts": new_alerts
        }

        return self.latest_telemetry

    async def run_loop(self):
        """Asynchronous background worker loop running at target 4 FPS."""
        self.is_running = True
        interval = 1.0 / settings.TARGET_FPS
        while self.is_running:
            t_start = time.time()
            try:
                # Run synchronous vision compute in threadpool to keep async loop unblocked
                await asyncio.to_thread(self.process_single_frame)
            except Exception as e:
                print(f"[EdgePipeline] Error in vision loop: {e}")

            elapsed = time.time() - t_start
            sleep_time = max(0.01, interval - elapsed)
            await asyncio.sleep(sleep_time)

    def stop(self):
        self.is_running = False
        self.camera.release()
