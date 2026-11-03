"""
Single-Pass Multi-Face and 5-Keypoint ONNX Detector using SCRFD-500M.
Processes up to 30 students in ~30ms on Intel Core i3 (CPU-Only).
"""

from typing import List, Tuple, Dict, Any, Optional
import numpy as np
import cv2
import onnxruntime as ort
from app.config import settings

def nms(bboxes: np.ndarray, scores: np.ndarray, iou_thresh: float) -> List[int]:
    """Fast vectorized Non-Maximum Suppression."""
    if len(bboxes) == 0:
        return []

    x1 = bboxes[:, 0]
    y1 = bboxes[:, 1]
    x2 = bboxes[:, 2]
    y2 = bboxes[:, 3]
    areas = (x2 - x1) * (y2 - y1)
    order = scores.argsort()[::-1]

    keep = []
    while order.size > 0:
        i = order[0]
        keep.append(i)
        if order.size == 1:
            break

        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])

        w = np.maximum(0.0, xx2 - xx1)
        h = np.maximum(0.0, yy2 - yy1)
        inter = w * h

        ovr = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)
        inds = np.where(ovr <= iou_thresh)[0]
        order = order[inds + 1]

    return keep

class SCRFDDetector:
    def __init__(self, model_path: Optional[str] = None, conf_thresh: float = 0.5, nms_thresh: float = 0.4):
        self.model_path = str(model_path or settings.SCRFD_MODEL_PATH)
        self.conf_thresh = conf_thresh
        self.nms_thresh = nms_thresh
        
        # CPU Execution Provider with 2 threads for Core i3 efficiency
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        
        self.session = ort.InferenceSession(
            self.model_path,
            sess_options=opts,
            providers=["CPUExecutionProvider"]
        )
        self.input_name = self.session.get_inputs()[0].name
        self.strides = [8, 16, 32]
        self._anchor_cache = {}

    def _generate_anchors(self, height: int, width: int, stride: int) -> np.ndarray:
        key = (height, width, stride)
        if key in self._anchor_cache:
            return self._anchor_cache[key]

        feat_h = int(np.ceil(height / stride))
        feat_w = int(np.ceil(width / stride))
        
        grid_y, grid_x = np.mgrid[0:feat_h, 0:feat_w]
        grid = np.stack((grid_x, grid_y), axis=-1).astype(np.float32)
        grid = grid * stride
        
        # 2 anchors per location for SCRFD-500M
        grid = np.repeat(grid[:, :, np.newaxis, :], 2, axis=2)
        grid = grid.reshape(-1, 2)
        
        self._anchor_cache[key] = grid
        return grid

    def detect(self, bgr_image: np.ndarray) -> List[Dict[str, Any]]:
        """
        Run single forward pass on resized classroom frame.
        Returns list of dicts: {'bbox': [x1, y1, x2, y2], 'score': float, 'kps': (5, 2) ndarray}
        """
        orig_h, orig_w = bgr_image.shape[:2]
        target_w, target_h = settings.FRAME_WIDTH, settings.FRAME_HEIGHT

        # Resize if necessary
        if (orig_w, orig_h) != (target_w, target_h):
            im = cv2.resize(bgr_image, (target_w, target_h))
            scale_x = orig_w / float(target_w)
            scale_y = orig_h / float(target_h)
        else:
            im = bgr_image
            scale_x, scale_y = 1.0, 1.0

        # Preprocess: RGB, normalize ((im - 127.5) / 128.0), NCHW format
        rgb = cv2.cvtColor(im, cv2.COLOR_BGR2RGB)
        input_tensor = ((rgb.astype(np.float32) - 127.5) / 128.0).transpose(2, 0, 1)[np.newaxis, ...]

        # Single-pass ONNX Inference
        outputs = self.session.run(None, {self.input_name: input_tensor})

        # Parse outputs (order: score_8, score_16, score_32, bbox_8, bbox_16, bbox_32, kps_8, kps_16, kps_32)
        all_bboxes = []
        all_scores = []
        all_kps = []

        for idx, stride in enumerate(self.strides):
            scores = outputs[idx][0, :, 0]
            bbox_preds = outputs[idx + 3][0] * stride
            kps_preds = outputs[idx + 6][0] * stride

            pos_inds = np.where(scores >= self.conf_thresh)[0]
            if len(pos_inds) == 0:
                continue

            anchors = self._generate_anchors(target_h, target_w, stride)
            pos_anchors = anchors[pos_inds]
            pos_scores = scores[pos_inds]
            pos_bbox = bbox_preds[pos_inds]
            pos_kps = kps_preds[pos_inds]

            # Decode bounding boxes: [l, t, r, b]
            x1 = pos_anchors[:, 0] - pos_bbox[:, 0]
            y1 = pos_anchors[:, 1] - pos_bbox[:, 1]
            x2 = pos_anchors[:, 0] + pos_bbox[:, 2]
            y2 = pos_anchors[:, 1] + pos_bbox[:, 3]
            bboxes = np.stack([x1, y1, x2, y2], axis=-1)

            # Decode 5 landmarks: (5, 2)
            kps = np.zeros((len(pos_inds), 5, 2), dtype=np.float32)
            for k in range(5):
                kps[:, k, 0] = pos_anchors[:, 0] + pos_kps[:, k * 2]
                kps[:, k, 1] = pos_anchors[:, 1] + pos_kps[:, k * 2 + 1]

            all_bboxes.append(bboxes)
            all_scores.append(pos_scores)
            all_kps.append(kps)

        if not all_bboxes:
            return []

        all_bboxes = np.vstack(all_bboxes)
        all_scores = np.concatenate(all_scores)
        all_kps = np.vstack(all_kps)

        # Apply NMS
        keep = nms(all_bboxes, all_scores, self.nms_thresh)

        results = []
        for i in keep:
            box = all_bboxes[i]
            kp = all_kps[i]
            # Rescale to original input coordinates if resized
            scaled_box = [
                float(np.clip(box[0] * scale_x, 0, orig_w)),
                float(np.clip(box[1] * scale_y, 0, orig_h)),
                float(np.clip(box[2] * scale_x, 0, orig_w)),
                float(np.clip(box[3] * scale_y, 0, orig_h))
            ]
            scaled_kp = kp.copy()
            scaled_kp[:, 0] = np.clip(scaled_kp[:, 0] * scale_x, 0, orig_w)
            scaled_kp[:, 1] = np.clip(scaled_kp[:, 1] * scale_y, 0, orig_h)

            results.append({
                "bbox": scaled_box,
                "score": float(all_scores[i]),
                "kps": scaled_kp
            })

        # Cap at MAX_STUDENTS_CAPACITY (sorted by score descending)
        results = sorted(results, key=lambda x: x["score"], reverse=True)[:settings.MAX_STUDENTS_CAPACITY]
        return results
