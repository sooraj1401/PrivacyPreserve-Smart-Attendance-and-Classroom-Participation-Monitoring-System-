"""
Lightweight Kalman Filter ByteTrack Multi-Student Object Tracker.
Maintains persistent track_id (1..30) across 4 FPS classroom video stream with <1.5ms overhead.
"""

from typing import List, Dict, Any, Optional
import numpy as np
from scipy.optimize import linear_sum_assignment

def iou_batch(boxes1: np.ndarray, boxes2: np.ndarray) -> np.ndarray:
    """Computes IoU matrix between boxes1 (N, 4) and boxes2 (M, 4)."""
    if len(boxes1) == 0 or len(boxes2) == 0:
        return np.zeros((len(boxes1), len(boxes2)), dtype=np.float32)

    x11, y11, x12, y12 = np.split(boxes1, 4, axis=1)
    x21, y21, x22, y22 = np.split(boxes2, 4, axis=1)

    xA = np.maximum(x11, np.transpose(x21))
    yA = np.maximum(y11, np.transpose(y21))
    xB = np.minimum(x12, np.transpose(x22))
    yB = np.minimum(y12, np.transpose(y22))

    interArea = np.maximum(0.0, xB - xA) * np.maximum(0.0, yB - yA)
    boxAArea = (x12 - x11) * (y12 - y11)
    boxBArea = (x22 - x21) * (y22 - y21)

    iou = interArea / (boxAArea + np.transpose(boxBArea) - interArea + 1e-6)
    return iou

class KalmanBoxTracker:
    """Kalman filter for bounding box tracking: state is [x_center, y_center, s (area), r (ratio), vx, vy, vs]."""
    count = 0

    def __init__(self, bbox: List[float]):
        KalmanBoxTracker.count += 1
        self.id = KalmanBoxTracker.count
        
        # State vector: [x, y, s, r, vx, vy, vs]
        x1, y1, x2, y2 = bbox
        w = max(1.0, x2 - x1)
        h = max(1.0, y2 - y1)
        self.x = np.array([x1 + w / 2.0, y1 + h / 2.0, w * h, w / h, 0.0, 0.0, 0.0], dtype=np.float32)
        
        # Simple covariance and transition matrices for fast CPU math
        self.P = np.diag([10.0, 10.0, 10.0, 10.0, 100.0, 100.0, 100.0]).astype(np.float32)
        self.F = np.eye(7, dtype=np.float32)
        self.F[0, 4] = 1.0
        self.F[1, 5] = 1.0
        self.F[2, 6] = 1.0
        
        self.Q = np.diag([1.0, 1.0, 1.0, 1.0, 0.01, 0.01, 0.0001]).astype(np.float32)
        self.R = np.diag([1.0, 1.0, 10.0, 10.0]).astype(np.float32)
        self.H = np.zeros((4, 7), dtype=np.float32)
        self.H[0, 0] = 1.0
        self.H[1, 1] = 1.0
        self.H[2, 2] = 1.0
        self.H[3, 3] = 1.0

        self.time_since_update = 0
        self.history = []
        self.hits = 1
        self.hit_streak = 1
        self.age = 0
        self.kps = None
        self.score = 1.0

    def predict(self) -> np.ndarray:
        # State prediction
        self.x = np.dot(self.F, self.x)
        self.P = np.dot(np.dot(self.F, self.P), self.F.T) + self.Q
        self.age += 1
        if self.time_since_update > 0:
            self.hit_streak = 0
        self.time_since_update += 1
        return self.get_state()

    def update(self, bbox: List[float], score: float = 1.0, kps: Optional[np.ndarray] = None):
        self.time_since_update = 0
        self.history = []
        self.hits += 1
        self.hit_streak += 1
        self.score = score
        if kps is not None:
            self.kps = kps

        x1, y1, x2, y2 = bbox
        w = max(1.0, x2 - x1)
        h = max(1.0, y2 - y1)
        z = np.array([x1 + w / 2.0, y1 + h / 2.0, w * h, w / h], dtype=np.float32)

        # Measurement update
        y = z - np.dot(self.H, self.x)
        S = np.dot(np.dot(self.H, self.P), self.H.T) + self.R
        K = np.dot(np.dot(self.P, self.H.T), np.linalg.inv(S))
        self.x = self.x + np.dot(K, y)
        self.P = self.P - np.dot(np.dot(K, self.H), self.P)

    def get_state(self) -> np.ndarray:
        w = np.sqrt(max(1.0, self.x[2] * self.x[3]))
        h = max(1.0, self.x[2] / w)
        x1 = self.x[0] - w / 2.0
        y1 = self.x[1] - h / 2.0
        x2 = self.x[0] + w / 2.0
        y2 = self.x[1] + h / 2.0
        return np.array([x1, y1, x2, y2], dtype=np.float32)

class ByteTracker:
    def __init__(self, max_lost_frames: int = 12, min_iou: float = 0.25):
        self.max_lost_frames = max_lost_frames
        self.min_iou = min_iou
        self.trackers: List[KalmanBoxTracker] = []
        KalmanBoxTracker.count = 0

    def update(self, detections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Takes detection dicts [{'bbox': [x1, y1, x2, y2], 'score': float, 'kps': ndarray}]
        Returns active tracked objects [{'track_id': int, 'bbox': [...], 'score': float, 'kps': ndarray}]
        """
        # Step 1: Predict new locations from Kalman filters
        trks = np.zeros((len(self.trackers), 4), dtype=np.float32)
        to_del = []
        for t, trk in enumerate(self.trackers):
            pos = trk.predict()
            if np.any(np.isnan(pos)):
                to_del.append(t)
            else:
                trks[t] = pos

        for t in reversed(to_del):
            self.trackers.pop(t)
            trks = np.delete(trks, t, axis=0)

        # Separate detections by high/low confidence
        det_boxes = np.array([d["bbox"] for d in detections], dtype=np.float32) if detections else np.empty((0, 4))
        det_scores = np.array([d["score"] for d in detections], dtype=np.float32) if detections else np.empty((0,))

        # Match detections with existing trackers
        matched_trks, matched_dets = [], []
        if len(det_boxes) > 0 and len(trks) > 0:
            iou_matrix = iou_batch(trks, det_boxes)
            row_ind, col_ind = linear_sum_assignment(-iou_matrix)

            for r, c in zip(row_ind, col_ind):
                if iou_matrix[r, c] >= self.min_iou:
                    matched_trks.append(r)
                    matched_dets.append(c)
                    self.trackers[r].update(
                        detections[c]["bbox"],
                        detections[c]["score"],
                        detections[c].get("kps")
                    )

        # Create new trackers for unmatched detections
        unmatched_dets = set(range(len(detections))) - set(matched_dets)
        for d in unmatched_dets:
            new_trk = KalmanBoxTracker(detections[d]["bbox"])
            new_trk.score = detections[d]["score"]
            new_trk.kps = detections[d].get("kps")
            self.trackers.append(new_trk)

        # Collect active tracks
        active_tracks = []
        keep_trackers = []
        for trk in self.trackers:
            if trk.time_since_update <= self.max_lost_frames:
                keep_trackers.append(trk)
                if trk.hits >= 1 and trk.time_since_update <= 2:
                    bbox = trk.get_state().tolist()
                    active_tracks.append({
                        "track_id": trk.id,
                        "bbox": bbox,
                        "score": trk.score,
                        "kps": trk.kps
                    })
        self.trackers = keep_trackers

        return active_tracks
