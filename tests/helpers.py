"""Synthetic MediaPipe-like landmarks for detector tests."""
import math
from types import SimpleNamespace

# Each pose is held this many frames (~0.3 s at 25 fps) so EMA smoothing settles
# and debouncing (BaseExercise.MIN_STAGE_FRAMES) accepts the stage change.
FRAMES_PER_POSE = 8


def _lm(x, y, vis=0.99):
    return SimpleNamespace(x=x, y=y, visibility=vis)


def _bend(origin, parent_dir_len, angle_deg):
    """Point making `angle_deg` at `origin` with a segment pointing straight up."""
    t = math.radians(angle_deg)
    return origin[0] + parent_dir_len * math.sin(t), origin[1] - parent_dir_len * math.cos(t)


def pose(knee=175.0, elbow=175.0, back_lean_x=0.0, hip_drop=0.0, elbow_drift=0.0):
    """Upright body facing the camera with its left side most visible.

    knee / elbow: joint angles of the left leg / arm in degrees.
    back_lean_x: horizontal shift of both shoulders (simulates lean / swing).
    hip_drop: vertical shift of the hips (simulates sagging).
    elbow_drift: horizontal offset of the left elbow from the shoulder.
    """
    lms = [_lm(0.5, 0.5) for _ in range(33)]
    # torso
    lms[11] = _lm(0.45 + back_lean_x, 0.30)
    lms[12] = _lm(0.55 + back_lean_x, 0.30, vis=0.3)
    lms[23] = _lm(0.45, 0.55 + hip_drop)
    lms[24] = _lm(0.55, 0.55 + hip_drop, vis=0.3)
    # left leg (bent), right leg (straight)
    knee_pt = (0.45, 0.75)
    lms[25] = _lm(*knee_pt)
    lms[27] = _lm(*_bend(knee_pt, 0.2, knee))
    lms[26] = _lm(0.55, 0.75, vis=0.3)
    lms[28] = _lm(0.55, 0.95, vis=0.3)
    # left arm (bent), right arm (straight)
    elbow_pt = (0.45 + back_lean_x + elbow_drift, 0.45)
    lms[13] = _lm(*elbow_pt)
    lms[15] = _lm(*_bend(elbow_pt, 0.15, elbow))
    lms[14] = _lm(0.55 + back_lean_x, 0.45, vis=0.3)
    lms[16] = _lm(0.55 + back_lean_x, 0.60, vis=0.3)
    return lms


def run(detector, poses):
    out = None
    for p in poses:
        for _ in range(FRAMES_PER_POSE):
            out = detector.process(p)
    return out
