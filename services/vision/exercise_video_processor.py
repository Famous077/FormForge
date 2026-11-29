import logging
import os
import threading
import time

try:
    import cv2
except ImportError as exc:
    raise ImportError(
        "OpenCV could not be imported. Install `opencv-python-headless` and ensure the Streamlit Cloud "
        "apt packages `libgl1`, `libglib2.0-0`, `libsm6`, `libxrender1`, and `libxext6` are available."
    ) from exc

import av
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
from streamlit_webrtc import VideoProcessorBase

from core.visibility import StartGate, missing_joints, missing_message
from detectors.biceps_curl import BicepsCurlDetector
from detectors.lunges import LungesDetector
from detectors.pushup import PushUpDetector
from detectors.shoulder_press import ShoulderPressDetector
from detectors.squat import SquatDetector
from services.config.workout_config import (
    BICEPS_CURLS,
    LUNGES,
    POSE_CONNECTIONS,
    PUSHUPS,
    SHOULDER_PRESS,
    SQUATS,
)

logger = logging.getLogger(__name__)

MODEL_PATH = os.path.join(os.getcwd(), "ml_models", "pose_landmarker_full.task")
LANDMARK_VIS = 0.6

# BGR colours
GREEN = (80, 220, 100)
RED = (60, 60, 235)
WHITE = (255, 255, 255)
JOINT = (255, 180, 60)
PANEL = (20, 20, 20)

# Which status fields to show on the frame per exercise
OVERLAY_FIELDS = {
    SQUATS: [("DEPTH", "depth_status")],
    PUSHUPS: [("BODY", "body_alignment"), ("HIP", "hip_status")],
    BICEPS_CURLS: [("SWING", "swing_status"), ("ELBOW", "shoulder_status")],
    SHOULDER_PRESS: [("EXT", "extension_status"), ("BACK", "back_arch_status")],
    LUNGES: [("BALANCE", "balance_status")],
}


def make_detectors():
    return {
        SQUATS: SquatDetector(),
        PUSHUPS: PushUpDetector(),
        BICEPS_CURLS: BicepsCurlDetector(),
        SHOULDER_PRESS: ShoulderPressDetector(),
        LUNGES: LungesDetector(),
    }


class VideoProcessorClass(VideoProcessorBase):
    def __init__(self):
        self._lock = threading.Lock()
        self._latest_metrics = None
        self._exercise_type = SQUATS

        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError(f"Required model file not found: {MODEL_PATH}")

        options = vision.PoseLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=MODEL_PATH),
            running_mode=vision.RunningMode.VIDEO,
            min_pose_detection_confidence=0.6,
            min_pose_presence_confidence=0.6,
            min_tracking_confidence=0.6,
            output_segmentation_masks=False,
        )
        self._landmarker = vision.PoseLandmarker.create_from_options(options)
        self._detectors = make_detectors()
        self._gate = StartGate()
        self._frame_timestamps_ms = 0
        self._t0 = time.monotonic()

    # ---------- thread-safe accessors (called from the Streamlit thread) ----------
    def set_latest_metrics(self, metrics):
        with self._lock:
            self._latest_metrics = dict(metrics)

    def get_latest_metrics(self):
        with self._lock:
            return None if self._latest_metrics is None else dict(self._latest_metrics)

    def set_exercise(self, exercise_type):
        with self._lock:
            if exercise_type != self._exercise_type and exercise_type in self._detectors:
                self._detectors[exercise_type].reset()
                self._gate.reset()
            self._exercise_type = exercise_type

    def get_exercise(self):
        with self._lock:
            return self._exercise_type

    def reset(self):
        with self._lock:
            for d in self._detectors.values():
                d.reset()
            self._gate.reset()
            self._latest_metrics = None

    # ---------- drawing ----------
    @staticmethod
    def _draw_skeleton(img, landmarks, color):
        h, w = img.shape[:2]
        for a, b in POSE_CONNECTIONS:
            p1, p2 = landmarks[a], landmarks[b]
            if p1.visibility > LANDMARK_VIS and p2.visibility > LANDMARK_VIS:
                cv2.line(img, (int(p1.x * w), int(p1.y * h)), (int(p2.x * w), int(p2.y * h)), color, 4, cv2.LINE_AA)
        for i, lm in enumerate(landmarks):
            if i >= 11 and lm.visibility > LANDMARK_VIS:
                cv2.circle(img, (int(lm.x * w), int(lm.y * h)), 6, JOINT, -1, cv2.LINE_AA)

    @staticmethod
    def _panel(img, x, y, w, h, alpha=0.55):
        overlay = img.copy()
        cv2.rectangle(overlay, (x, y), (x + w, y + h), PANEL, -1)
        cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0, img)

    def _draw_hud(self, img, metrics, ex_type):
        h, w = img.shape[:2]
        ok = not metrics.get("current_faults")

        # top-left: reps + form score
        self._panel(img, 10, 10, 230, 80)
        cv2.putText(img, f"REPS {metrics.get('reps', 0)}", (22, 45), cv2.FONT_HERSHEY_SIMPLEX, 1.0, WHITE, 2, cv2.LINE_AA)
        cv2.putText(img, f"FORM {metrics.get('form_score', 100)}%", (22, 78), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                    GREEN if metrics.get("form_score", 100) >= 70 else RED, 2, cv2.LINE_AA)

        # bottom: status line, coloured by whether a fault is active right now
        text = " | ".join(f"{label}: {metrics.get(key, 'N/A')}" for label, key in OVERLAY_FIELDS.get(ex_type, []))
        faults = metrics.get("current_faults") or []
        if faults:
            text = faults[0].upper()
        self._panel(img, 0, h - 50, w, 50)
        cv2.putText(img, text, (16, h - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.75, GREEN if ok else RED, 2, cv2.LINE_AA)

    def _draw_banner(self, img, title, line, color):
        _, w = img.shape[:2]
        self._panel(img, 0, 0, w, 100, alpha=0.65)
        cv2.putText(img, title, (24, 44), cv2.FONT_HERSHEY_SIMPLEX, 1.0, color, 2, cv2.LINE_AA)
        cv2.putText(img, line, (24, 82), cv2.FONT_HERSHEY_SIMPLEX, 0.65, WHITE, 2, cv2.LINE_AA)

    def _draw_no_pose_warning(self, img):
        self._draw_banner(img, "I CAN'T SEE YOU", "Step into the frame so I can see your whole body", RED)

    def _draw_countdown(self, img, number):
        h, w = img.shape[:2]
        self._panel(img, 0, 0, w, h, alpha=0.35)
        text = str(number)
        size, _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_DUPLEX, 6, 10)
        cv2.putText(img, text, ((w - size[0]) // 2, (h + size[1]) // 2),
                    cv2.FONT_HERSHEY_DUPLEX, 6, WHITE, 10, cv2.LINE_AA)
        cv2.putText(img, "Get ready", ((w - 150) // 2, (h + size[1]) // 2 + 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, WHITE, 2, cv2.LINE_AA)

    # ---------- frame callback (runs in the WebRTC worker thread) ----------
    def recv(self, frame):
        image = cv2.flip(frame.to_ndarray(format="bgr24"), 1)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(image, cv2.COLOR_BGR2RGB))

        # MediaPipe VIDEO mode needs strictly increasing, real timestamps
        self._frame_timestamps_ms = max(self._frame_timestamps_ms + 1, int((time.monotonic() - self._t0) * 1000))

        try:
            result = self._landmarker.detect_for_video(mp_image, self._frame_timestamps_ms)
        except Exception:
            logger.exception("Pose detection failed")
            return av.VideoFrame.from_ndarray(image, format="bgr24")

        if result.pose_landmarks:
            landmarks = result.pose_landmarks[0]
            ex_type = self.get_exercise()
            detector = self._detectors.get(ex_type)
            missing = missing_joints(landmarks, ex_type)
            phase, countdown = self._gate.update(missing, time.monotonic())

            if phase != "tracking":
                # Not counting yet: help the user get in position, then count down
                self._draw_skeleton(image, landmarks, WHITE)
                if phase == "positioning":
                    if missing:
                        self._draw_banner(image, "ALMOST THERE", missing_message(missing), JOINT)
                    else:
                        self._draw_banner(image, "LOOKING GOOD", "Hold still for a sec...", GREEN)
                else:
                    self._draw_countdown(image, countdown)
                self.set_latest_metrics({
                    "pose_detected": True, "phase": phase, "countdown": countdown,
                    "missing_message": missing_message(missing),
                })
            elif detector:
                metrics = detector.process(landmarks)
                metrics.update(pose_detected=True, phase="tracking", countdown=0, missing_message="")
                self._draw_skeleton(image, landmarks, RED if metrics.get("current_faults") else GREEN)
                self._draw_hud(image, metrics, ex_type)
                self.set_latest_metrics(metrics)
        else:
            self._draw_no_pose_warning(image)
            with self._lock:
                self._latest_metrics = {**(self._latest_metrics or {}), "pose_detected": False}

        return av.VideoFrame.from_ndarray(image, format="bgr24")
