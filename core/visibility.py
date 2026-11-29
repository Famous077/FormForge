"""Checks that the joints an exercise needs are in view before tracking starts."""
import math

from core.base_exercise import SIDES
from services.config.workout_config import BICEPS_CURLS, LUNGES, PUSHUPS, SHOULDER_PRESS, SQUATS

MIN_VISIBILITY = 0.6

# Joints each exercise needs, on at least one side of the body
REQUIRED_JOINTS = {
    SQUATS: ["shoulder", "hip", "knee", "ankle"],
    PUSHUPS: ["shoulder", "elbow", "wrist", "hip", "ankle"],
    # arm exercises: hips are optional (people often stand close to the camera)
    BICEPS_CURLS: ["shoulder", "elbow", "wrist"],
    SHOULDER_PRESS: ["shoulder", "elbow", "wrist"],
    LUNGES: ["shoulder", "hip", "knee", "ankle"],
}

# Friendly names for messages like "I can't see your ankles"
JOINT_NAMES = {
    "shoulder": "shoulders",
    "elbow": "elbows",
    "wrist": "hands",
    "hip": "hips",
    "knee": "knees",
    "ankle": "feet",
}


def missing_joints(landmarks, exercise):
    """Return the joints that aren't visible on the best side (empty list = good to go)."""
    needed = REQUIRED_JOINTS.get(exercise, [])
    best = None
    for side in SIDES.values():
        missing = [j for j in needed if landmarks[side[j]].visibility < MIN_VISIBILITY]
        if best is None or len(missing) < len(best):
            best = missing
    return best or []


class StartGate:
    """Holds tracking back until the user is in frame, then runs a 3-2-1 countdown.

    Phases: "positioning" -> "countdown" -> "tracking".
    """

    READY_HOLD_S = 0.8   # must stay fully visible this long before the countdown
    COUNTDOWN_S = 3

    def __init__(self):
        self.reset()

    def reset(self):
        self.phase = "positioning"
        self._ready_since = None
        self._countdown_start = None

    def update(self, missing, now):
        """Feed what's missing this frame. Returns (phase, countdown_number_or_0)."""
        if self.phase == "tracking":
            return self.phase, 0

        if missing:
            # stepped out during the countdown: start over
            self.phase = "positioning"
            self._ready_since = None
            self._countdown_start = None
            return self.phase, 0

        if self.phase == "positioning":
            if self._ready_since is None:
                self._ready_since = now
            if now - self._ready_since >= self.READY_HOLD_S:
                self.phase = "countdown"
                self._countdown_start = now

        if self.phase == "countdown":
            left = self.COUNTDOWN_S - (now - self._countdown_start)
            if left <= 0:
                self.phase = "tracking"
                return self.phase, 0
            return self.phase, math.ceil(left)

        return self.phase, 0


def missing_message(missing):
    """'I can't see your knees and feet. Step back a bit.'"""
    if not missing:
        return ""
    names = [JOINT_NAMES[j] for j in missing]
    joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return f"I can't see your {joined}. Step back a bit."
