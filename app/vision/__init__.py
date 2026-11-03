"""Vision package initialization."""
from app.vision.camera_stream import CameraStreamManager, ClassroomSimulator, check_frame_usability
from app.vision.scrfd_detector import SCRFDDetector
from app.vision.byte_tracker import ByteTracker
from app.vision.face_recognizer import FaceRecognizer, align_face_5pt
from app.vision.attention_tracker import AttentionTracker, estimate_head_pose_5pt
