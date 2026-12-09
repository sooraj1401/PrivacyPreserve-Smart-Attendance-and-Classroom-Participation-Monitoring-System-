"""
Offline AI-Based Classroom Object Detector (Mobile Phone Detection) using Ultralytics YOLO (.pt).
Runs PyTorch CPU inference strictly in volatile RAM, identifying predefined classroom objects
(default: COCO class 67: cell phone) above the configured confidence threshold (>80%).
Zero raw images or video crops are saved to disk.
"""

import os
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
import numpy as np

from app.config import settings


QUADRANT_LABELS = {
    "Q1": "Q1 (Top-Left)",
    "Q2": "Q2 (Top-Right)",
    "Q3": "Q3 (Bottom-Left)",
    "Q4": "Q4 (Bottom-Right)",
}


def classify_object_zone(
    bbox: List[float],
    frame_width: int = 960,
    frame_height: int = 540,
    map_point_fn: Optional[Callable[[float, float, int, int], int]] = None,
) -> Dict[str, Any]:
    """Map an object bounding box center to classroom quadrant and 30-seat pixel cell."""
    cx = (bbox[0] + bbox[2]) / 2.0
    cy = (bbox[1] + bbox[3]) / 2.0
    mid_x = frame_width / 2.0
    mid_y = frame_height / 2.0

    if cx < mid_x and cy < mid_y:
        q_id = "Q1"
    elif cx >= mid_x and cy < mid_y:
        q_id = "Q2"
    elif cx < mid_x and cy >= mid_y:
        q_id = "Q3"
    else:
        q_id = "Q4"

    q_label = QUADRANT_LABELS[q_id]
    cell_id = map_point_fn(cx, cy, frame_width, frame_height) if map_point_fn else None
    seat_zone = f"{q_label} • Seat {cell_id + 1}" if cell_id is not None else q_label
    return {
        "quadrant_id": q_id,
        "quadrant_label": q_label,
        "grid_cell_id": cell_id,
        "seat_zone": seat_zone,
    }


class ClassroomObjectDetector:
    """
    Ultralytics YOLO (.pt) CPU detector for predefined classroom objects (default: mobile phones).
    Uses fused Conv+BN layers, torch.inference_mode(), smaller CPU imgsz, and startup warmup.
    """

    def __init__(
        self,
        model_path: Optional[Path] = None,
        conf_thresh: Optional[float] = None,
        nms_thresh: Optional[float] = None,
        imgsz: Optional[int] = None,
        target_classes: Optional[Dict[int, str]] = None,
    ):
        self.model_path = Path(model_path or settings.OBJECT_MODEL_PATH)
        self.conf_thresh = float(conf_thresh if conf_thresh is not None else settings.OBJECT_DETECTION_CONF_THRESH)
        self.nms_thresh = float(nms_thresh if nms_thresh is not None else settings.OBJECT_NMS_IOU_THRESH)
        self.imgsz = int(imgsz if imgsz is not None else settings.OBJECT_IMGSZ)
        self.target_classes: Dict[int, str] = target_classes or dict(settings.TARGET_OBJECT_CLASS_IDS)

        self.model = None
        self._torch = None
        self._lock = threading.Lock()
        self.model_loaded: bool = False
        self.status_message: str = "Not initialized"

        self._load_model()

    def _load_model(self) -> None:
        if not self.model_path.exists():
            self.model_loaded = False
            self.status_message = f"YOLO .pt model not found at {self.model_path.name}"
            print(f"[ObjectDetector] {self.model_path} not found. Running in standby/simulation-ready mode.")
            return

        try:
            yolo_cfg_dir = settings.STORAGE_DIR / "ultralytics"
            yolo_cfg_dir.mkdir(parents=True, exist_ok=True)
            os.environ.setdefault("YOLO_CONFIG_DIR", str(yolo_cfg_dir))

            import torch
            from ultralytics import YOLO

            self._torch = torch
            self.model = YOLO(str(self.model_path), task="detect")
            try:
                self.model.fuse()
            except Exception:
                pass

            # Warm up PyTorch/CPU kernels once so live frames have zero cold-start latency
            dummy = np.zeros((settings.FRAME_HEIGHT, settings.FRAME_WIDTH, 3), dtype=np.uint8)
            with torch.inference_mode():
                self.model.predict(
                    source=dummy,
                    imgsz=self.imgsz,
                    conf=self.conf_thresh,
                    iou=self.nms_thresh,
                    classes=list(self.target_classes.keys()),
                    device="cpu",
                    verbose=False,
                )

            self.model_loaded = True
            self.status_message = f"Loaded Ultralytics ({self.model_path.name}, imgsz={self.imgsz})"
            print(f"[ObjectDetector] Loaded & warmed up Ultralytics YOLO model {self.model_path.name} (imgsz={self.imgsz}).")
        except Exception as exc:
            self.model = None
            self.model_loaded = False
            self.status_message = f"Failed to load Ultralytics .pt model: {exc}"
            print(f"[ObjectDetector] Error loading {self.model_path}: {exc}")

    def _filter_detections(self, candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Filter detections strictly above confidence threshold and within target classes."""
        filtered: List[Dict[str, Any]] = []
        for item in candidates:
            cid = int(item.get("class_id", -1))
            conf = float(item.get("confidence", 0.0))
            if cid in self.target_classes and conf > self.conf_thresh:
                filtered.append({
                    "class_id": cid,
                    "label": self.target_classes[cid],
                    "confidence": round(conf, 3),
                    "bbox": [round(float(v), 1) for v in item["bbox"]],
                })
        return filtered

    def detect(self, bgr_image: np.ndarray) -> List[Dict[str, Any]]:
        """Run Ultralytics YOLO .pt inference strictly in volatile RAM on a BGR classroom frame."""
        if not self.model_loaded or self.model is None or bgr_image is None or bgr_image.size == 0:
            return []

        with self._lock:
            if self._torch is not None:
                with self._torch.inference_mode():
                    results = self.model.predict(
                        source=bgr_image,
                        imgsz=self.imgsz,
                        conf=self.conf_thresh,
                        iou=self.nms_thresh,
                        classes=list(self.target_classes.keys()),
                        device="cpu",
                        verbose=False,
                    )
            else:
                results = self.model.predict(
                    source=bgr_image,
                    imgsz=self.imgsz,
                    conf=self.conf_thresh,
                    iou=self.nms_thresh,
                    classes=list(self.target_classes.keys()),
                    device="cpu",
                    verbose=False,
                )

        if not results:
            return []

        boxes = results[0].boxes
        if boxes is None or len(boxes) == 0:
            return []

        raw_candidates: List[Dict[str, Any]] = []
        xyxy_list = boxes.xyxy.cpu().numpy().tolist()
        conf_list = boxes.conf.cpu().numpy().tolist()
        cls_list = boxes.cls.cpu().numpy().tolist()

        for box, conf, cls_id in zip(xyxy_list, conf_list, cls_list):
            raw_candidates.append({
                "class_id": int(cls_id),
                "confidence": float(conf),
                "bbox": box,
            })

        return self._filter_detections(raw_candidates)


_shared_detector_lock = threading.Lock()
_shared_object_detector: Optional[ClassroomObjectDetector] = None


def get_shared_object_detector() -> ClassroomObjectDetector:
    """Return a pre-warmed shared ClassroomObjectDetector singleton across sessions."""
    global _shared_object_detector
    if _shared_object_detector is None:
        with _shared_detector_lock:
            if _shared_object_detector is None:
                _shared_object_detector = ClassroomObjectDetector()
    return _shared_object_detector
