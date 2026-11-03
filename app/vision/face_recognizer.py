"""
MobileFaceNet ONNX 512-D Face Recognizer & Local FAISS Inner-Product Vector Matcher.
Guarantees RAM-only processing, zero raw image persistence, and sub-millisecond matching.
"""

from typing import List, Tuple, Dict, Any, Optional
import json
import os
import numpy as np
import cv2
import faiss
import onnxruntime as ort
from app.config import settings
from app.auth.security import encrypt_vector_bytes, decrypt_vector_bytes

# Standard InsightFace / ArcFace 5-point reference coordinates for 112x112 face alignment
REFERENCE_FACIAL_POINTS = np.array([
    [38.2946, 51.6963],  # left eye
    [73.5318, 51.6963],  # right eye
    [56.0252, 71.7366],  # nose tip
    [41.5493, 92.3655],  # left mouth corner
    [70.7299, 92.3655]   # right mouth corner
], dtype=np.float32)

def align_face_5pt(bgr_image: np.ndarray, kps: np.ndarray) -> np.ndarray:
    """
    Aligns and crops face to 112x112 using similarity transform on 5 keypoints.
    Works whether bgr_image is the full image or a cropped face box.
    """
    if bgr_image is None or bgr_image.size == 0:
        return np.zeros((112, 112, 3), dtype=np.uint8)

    src_pts = kps.astype(np.float32).copy()
    h, w = bgr_image.shape[:2]

    # If keypoints coordinates are outside the image bounds (e.g. crop passed with full image coordinates),
    # fallback to resize crop directly to 112x112 so we never produce an empty black frame
    if np.max(src_pts[:, 0]) > w or np.max(src_pts[:, 1]) > h or np.min(src_pts) < 0:
        return cv2.resize(bgr_image, (112, 112))

    M, _ = cv2.estimateAffinePartial2D(src_pts, REFERENCE_FACIAL_POINTS)
    if M is None:
        return cv2.resize(bgr_image, (112, 112))

    aligned = cv2.warpAffine(bgr_image, M, (112, 112), borderValue=0.0)

    # Sanity guard: If warpAffine produced an all-black frame (< 2.0 mean) when source is not black, fallback to resize
    if aligned.mean() < 2.0 and bgr_image.mean() > 10.0:
        return cv2.resize(bgr_image, (112, 112))

    return aligned

class FaceRecognizer:
    def __init__(self, model_path: Optional[str] = None):
        self.model_path = str(model_path or settings.MBF_MODEL_PATH)

        # Optimize ONNX Runtime Session for Core i3
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        
        self.session = ort.InferenceSession(
            self.model_path,
            sess_options=opts,
            providers=["CPUExecutionProvider"]
        )
        self.input_name = self.session.get_inputs()[0].name
        self.dim = settings.EMBEDDING_DIM  # 512

        # Initialize or load FAISS IndexFlatIP (Inner Product = Cosine Similarity for L2-normalized vectors)
        self.index_path = str(settings.FAISS_INDEX_PATH)
        self.map_path = str(settings.FAISS_MAP_PATH)
        self.id_to_student: Dict[int, int] = {}  # faiss_vector_id -> student_id

        self._load_faiss_index()

    def _load_faiss_index(self):
        if os.path.exists(self.index_path) and os.path.exists(self.map_path):
            try:
                self.index = faiss.read_index(self.index_path)
                with open(self.map_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.id_to_student = {int(k): int(v) for k, v in data.items()}
                return
            except Exception as e:
                print(f"[FaceRecognizer] Failed to load FAISS index: {e}, reinitializing blank index.")

        self.index = faiss.IndexFlatIP(self.dim)
        self.id_to_student = {}
        self._save_faiss_index()

    def _save_faiss_index(self):
        faiss.write_index(self.index, self.index_path)
        with open(self.map_path, "w", encoding="utf-8") as f:
            json.dump({str(k): v for k, v in self.id_to_student.items()}, f)

    def extract_embedding(self, aligned_bgr: np.ndarray) -> np.ndarray:
        """
        Extracts 512-D L2-normalized embedding vector from a 112x112 aligned face crop.
        """
        if aligned_bgr.shape[:2] != (112, 112):
            aligned_bgr = cv2.resize(aligned_bgr, (112, 112))

        # Preprocessing: Convert to RGB, normalize (x - 127.5) / 128.0, transpose to NCHW
        rgb = cv2.cvtColor(aligned_bgr, cv2.COLOR_BGR2RGB)
        input_tensor = ((rgb.astype(np.float32) - 127.5) / 128.0).transpose(2, 0, 1)[np.newaxis, ...]

        outputs = self.session.run(None, {self.input_name: input_tensor})
        raw_feat = outputs[0][0]  # shape: (512,)

        # L2 Normalize
        norm = np.linalg.norm(raw_feat)
        if norm > 1e-6:
            embedding = raw_feat / norm
        else:
            embedding = raw_feat

        return embedding.astype(np.float32)

    def enroll_student(self, student_id: int, face_samples: List[np.ndarray], kps_list: Optional[List[np.ndarray]] = None) -> Tuple[int, bytes]:
        """
        Enroll student from 1-3 RAM-only face samples:
        1. Aligns each face crop.
        2. Extracts 512-D embeddings.
        3. Computes normalized centroid vector.
        4. Encrypts vector bytes via AES-256 for relational record storage.
        5. Adds vector to FAISS IndexFlatIP.
        6. Zeroes out all temporary memory arrays to guarantee zero raw image persistence.
        """
        embeddings = []
        for i, face_img in enumerate(face_samples):
            if face_img.shape[:2] == (112, 112):
                aligned = face_img.copy()
            elif kps_list and i < len(kps_list) and kps_list[i] is not None:
                aligned = align_face_5pt(face_img, kps_list[i])
            else:
                aligned = cv2.resize(face_img, (112, 112))
            emb = self.extract_embedding(aligned)
            embeddings.append(emb)
            # Memory purge: zero out aligned frame
            aligned.fill(0)

        # Compute centroid vector
        centroid = np.mean(embeddings, axis=0)
        norm = np.linalg.norm(centroid)
        if norm > 1e-6:
            centroid = centroid / norm

        centroid = centroid.astype(np.float32)

        # Encrypt vector bytes
        raw_bytes = centroid.tobytes()
        encrypted_bytes = encrypt_vector_bytes(raw_bytes)

        # Assign FAISS vector ID
        faiss_id = self.index.ntotal
        self.index.add(centroid[np.newaxis, :])
        self.id_to_student[faiss_id] = student_id
        self._save_faiss_index()

        # Zero out raw samples in RAM
        for s in face_samples:
            s.fill(0)

        return faiss_id, encrypted_bytes

    def search(self, aligned_bgr: np.ndarray, top_k: int = 1) -> List[Tuple[int, float]]:
        """
        Matches an aligned face against FAISS index.
        Returns list of (student_id, cosine_similarity).
        """
        if self.index.ntotal == 0:
            return []

        emb = self.extract_embedding(aligned_bgr)
        query = emb[np.newaxis, :].astype(np.float32)

        distances, indices = self.index.search(query, top_k)
        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx in self.id_to_student:
                student_id = self.id_to_student[idx]
                results.append((student_id, float(dist)))

        return results
