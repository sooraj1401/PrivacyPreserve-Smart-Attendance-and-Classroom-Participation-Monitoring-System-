"""
RAM-Only Camera Stream Manager & Classroom Simulation Engine.
Enforces zero disk persistence (NFR-03) and 4 FPS rate-limiting for Core i3 hardware ceiling.
"""

import time
import math
from typing import Optional, Tuple, Dict, Any, List
import cv2
import numpy as np
from app.config import settings

def check_frame_usability(frame_bgr: np.ndarray) -> Dict[str, Any]:
    """
    Evaluates frame quality in volatile RAM:
    - Average luminance/brightness
    - Laplacian variance for sharpness/motion blur
    """
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    mean_brightness = float(np.mean(gray))
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())

    is_usable = True
    issues = []
    if mean_brightness < 40.0:
        is_usable = False
        issues.append("Low lighting / underexposed")
    elif mean_brightness > 220.0:
        is_usable = False
        issues.append("High glare / overexposed")

    if laplacian_var < 50.0:
        is_usable = False
        issues.append("Blurry or out-of-focus frame")

    return {
        "is_usable": is_usable,
        "brightness": round(mean_brightness, 1),
        "sharpness": round(laplacian_var, 1),
        "issues": issues
    }

class ClassroomSimulator:
    """
    Generates synthetic 960x540 classroom frames with up to 30 seated student avatars.
    Allows complete automated and visual verification of multi-student tracking,
    head poses, and 10s alerts without needing 30 people seated in front of a physical camera.
    """
    def __init__(self, num_students: int = 30):
        self.num_students = min(num_students, 30)
        self.frame_count = 0
        self.student_positions = []
        self._init_seating_grid()
        self.turn_away_student_idx = 4  # Student #5 simulates turning head away
        self.turn_away_start_frame = 30 # Starts turning at frame 30 (~7.5s in)

    def _init_seating_grid(self):
        # 5 rows x 6 columns = 30 desks
        cols = 6
        rows = 5
        x_spacing = 960 // (cols + 1)
        y_start = 180
        y_spacing = 65

        for r in range(rows):
            for c in range(cols):
                if len(self.student_positions) >= self.num_students:
                    break
                cx = (c + 1) * x_spacing + (np.random.randint(-10, 10))
                cy = y_start + r * y_spacing
                scale = 0.8 + (r * 0.12)  # Closer students appear larger
                self.student_positions.append({
                    "id": len(self.student_positions) + 1,
                    "cx": cx,
                    "cy": cy,
                    "scale": scale,
                    "name": f"Student {len(self.student_positions) + 1:02d}",
                    "baseline_yaw": (cx - 480) * 0.04  # Natural seating angle relative to board
                })

    def get_frame(self) -> np.ndarray:
        self.frame_count += 1
        t = self.frame_count * 0.25

        # Background: Modern classroom with lecture whiteboard and desks
        frame = np.full((settings.FRAME_HEIGHT, settings.FRAME_WIDTH, 3), (235, 238, 242), dtype=np.uint8)

        # Whiteboard at front
        cv2.rectangle(frame, (120, 20), (840, 110), (250, 252, 255), -1)
        cv2.rectangle(frame, (120, 20), (840, 110), (160, 175, 190), 2)
        cv2.putText(frame, "ADVANCED COMPUTER ARCHITECTURE - LECTURE 14", (220, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (40, 50, 60), 2)

        # Render each seated student desk & face
        for i, pos in enumerate(self.student_positions):
            cx = pos["cx"]
            cy = pos["cy"]
            s = pos["scale"]
            sid = pos["id"]

            # Desk surface
            desk_w = int(75 * s)
            desk_h = int(24 * s)
            cv2.rectangle(frame, (cx - desk_w // 2, cy + int(28 * s)), (cx + desk_w // 2, cy + int(28 * s) + desk_h), (190, 170, 150), -1)
            cv2.rectangle(frame, (cx - desk_w // 2, cy + int(28 * s)), (cx + desk_w // 2, cy + int(28 * s) + desk_h), (140, 120, 100), 1)

            # Torso / shoulders
            torso_w = int(50 * s)
            cv2.ellipse(frame, (cx, cy + int(32 * s)), (torso_w // 2, int(22 * s)), 0, 0, 180, (70, 90, 130), -1)

            # Head orientation
            # Check if this student is simulating turning away continuously >10 seconds
            is_turned = (i == self.turn_away_student_idx and self.frame_count >= self.turn_away_start_frame)
            yaw_offset = 55.0 if is_turned else math.sin(t * 0.5 + i) * 8.0

            head_w = int(22 * s)
            head_h = int(28 * s)
            # Head contour
            cv2.ellipse(frame, (cx, cy), (head_w, head_h), 0, 0, 360, (210, 185, 160), -1)
            cv2.ellipse(frame, (cx, cy), (head_w, head_h), 0, 0, 360, (170, 140, 120), 1)

            # Hair
            cv2.ellipse(frame, (cx, cy - int(8 * s)), (head_w + 1, int(16 * s)), 0, 180, 360, (50, 40, 35), -1)

            # Eyes and Nose shift based on yaw
            shift_x = int((yaw_offset / 45.0) * (8 * s))
            eye_y = cy - int(3 * s)
            le_x = cx - int(8 * s) + shift_x
            re_x = cx + int(8 * s) + shift_x

            # Eyes
            cv2.circle(frame, (le_x, eye_y), max(1, int(2 * s)), (40, 30, 20), -1)
            cv2.circle(frame, (re_x, eye_y), max(1, int(2 * s)), (40, 30, 20), -1)

            # Nose
            nose_x = cx + shift_x + int(1.5 * shift_x)
            nose_y = cy + int(3 * s)
            cv2.line(frame, (nose_x, nose_y - 2), (nose_x, nose_y + 2), (160, 130, 110), 1)

            # Mouth
            mouth_y = cy + int(11 * s)
            cv2.line(frame, (cx - int(5 * s) + shift_x, mouth_y), (cx + int(5 * s) + shift_x, mouth_y), (140, 80, 80), 1)

        return frame

class CameraStreamManager:
    """
    Unified camera stream interface. Supports physical webcam, IP/RTSP streams, or Simulator mode.
    Rate-limited to 4 FPS (250ms per frame).
    """
    def __init__(self, source: Any = 0, use_simulator: bool = False):
        self.source = source
        self.use_simulator = use_simulator
        self.cap: Optional[cv2.VideoCapture] = None
        self.simulator: Optional[ClassroomSimulator] = None
        self.last_frame_time = 0.0
        self.interval = 1.0 / settings.TARGET_FPS  # 0.250s

        if self.use_simulator:
            self.simulator = ClassroomSimulator(num_students=30)
        else:
            self._init_camera()

    def _init_camera(self):
        try:
            self.cap = cv2.VideoCapture(self.source)
            if self.cap.isOpened():
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.RAW_CAPTURE_WIDTH)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.RAW_CAPTURE_HEIGHT)
                self.cap.set(cv2.CAP_PROP_FPS, settings.TARGET_FPS)
            else:
                print(f"[CameraStreamManager] Physical camera '{self.source}' not accessible, falling back to Classroom Simulator.")
                self.use_simulator = True
                self.simulator = ClassroomSimulator(num_students=30)
        except Exception as e:
            print(f"[CameraStreamManager] Error opening camera: {e}, using simulator.")
            self.use_simulator = True
            self.simulator = ClassroomSimulator(num_students=30)

    def read_frame(self) -> Tuple[bool, Optional[np.ndarray], Dict[str, Any]]:
        """
        Reads frame, pacing automatically to 4 FPS.
        Returns: (success, bgr_frame_960x540, quality_stats)
        """
        now = time.time()
        elapsed = now - self.last_frame_time
        if elapsed < self.interval:
            time.sleep(self.interval - elapsed)
        self.last_frame_time = time.time()

        if self.use_simulator and self.simulator:
            frame = self.simulator.get_frame()
            quality = {"is_usable": True, "brightness": 128.0, "sharpness": 150.0, "issues": []}
            return True, frame, quality

        if self.cap and self.cap.isOpened():
            ret, raw_frame = self.cap.read()
            if not ret or raw_frame is None:
                return False, None, {"is_usable": False, "issues": ["Camera frame drop"]}
            
            # Resize directly in RAM
            frame = cv2.resize(raw_frame, (settings.FRAME_WIDTH, settings.FRAME_HEIGHT))
            # Immediately scrub raw frame
            del raw_frame

            quality = check_frame_usability(frame)
            return True, frame, quality

        return False, None, {"is_usable": False, "issues": ["No camera available"]}

    def release(self):
        if self.cap and self.cap.isOpened():
            self.cap.release()
