import math
from abc import ABC, abstractmethod
from collections import Counter

# MediaPipe pose landmark indices
L_SHOULDER, R_SHOULDER = 11, 12
L_ELBOW, R_ELBOW = 13, 14
L_WRIST, R_WRIST = 15, 16
L_HIP, R_HIP = 23, 24
L_KNEE, R_KNEE = 25, 26
L_ANKLE, R_ANKLE = 27, 28

SIDES = {
    "left": {"shoulder": L_SHOULDER, "elbow": L_ELBOW, "wrist": L_WRIST,
             "hip": L_HIP, "knee": L_KNEE, "ankle": L_ANKLE},
    "right": {"shoulder": R_SHOULDER, "elbow": R_ELBOW, "wrist": R_WRIST,
              "hip": R_HIP, "knee": R_KNEE, "ankle": R_ANKLE},
}


class BaseExercise(ABC):
    """Common rep-counting machinery for all exercise detectors.

    - EMA smoothing of angles to remove landmark jitter.
    - Debounced stage transitions: a new stage must be seen for
      MIN_STAGE_FRAMES consecutive frames before it is accepted, so a single
      noisy frame can't double-count a rep.
    - Per-rep fault tracking -> good/bad reps and a form score.
    """

    MIN_VISIBILITY = 0.6
    SMOOTHING = 0.5          # EMA weight of the newest sample (1.0 = no smoothing)
    MIN_STAGE_FRAMES = 3

    def __init__(self):
        self.reset()

    # ---------- lifecycle ----------
    def reset(self):
        self.reps = 0
        self.good_reps = 0
        self.rejected_reps = 0
        self.stage = None
        self.last_fault = None
        self._ema = {}
        self._candidate = None
        self._candidate_frames = 0
        self._rep_faults = set()
        self._fault_counts = Counter()
        self._current_faults = []

    # ---------- geometry ----------
    @staticmethod
    def calculate_angle(a, b, c):
        ax, ay = a[0] - b[0], a[1] - b[1]
        cx, cy = c[0] - b[0], c[1] - b[1]
        mag = math.hypot(ax, ay) * math.hypot(cx, cy)
        if mag == 0:
            return 0.0
        cos_angle = max(-1.0, min(1.0, (ax * cx + ay * cy) / mag))
        return math.degrees(math.acos(cos_angle))

    @staticmethod
    def get_point(landmarks, idx):
        p = landmarks[idx]
        return (p.x, p.y)

    def angle(self, landmarks, a, b, c):
        return self.calculate_angle(*(self.get_point(landmarks, i) for i in (a, b, c)))

    def visible(self, landmarks, *idxs):
        return all(landmarks[i].visibility >= self.MIN_VISIBILITY for i in idxs)

    @staticmethod
    def pick_side(landmarks, joint="elbow"):
        """Return the joint-index map of the side facing the camera."""
        left = landmarks[SIDES["left"][joint]].visibility
        right = landmarks[SIDES["right"][joint]].visibility
        return SIDES["left"] if left >= right else SIDES["right"]

    def smooth(self, name, value):
        prev = self._ema.get(name)
        value = value if prev is None else prev + self.SMOOTHING * (value - prev)
        self._ema[name] = value
        return value

    # ---------- state machine ----------
    def debounce(self, candidate):
        """Feed this frame's candidate stage; returns the new stage when a
        transition is confirmed, else None."""
        if candidate is None or candidate == self.stage:
            self._candidate, self._candidate_frames = None, 0
            return None
        if candidate == self._candidate:
            self._candidate_frames += 1
        else:
            self._candidate, self._candidate_frames = candidate, 1
        if self._candidate_frames >= self.MIN_STAGE_FRAMES:
            self.stage = candidate
            self._candidate, self._candidate_frames = None, 0
            return candidate
        return None

    # ---------- form tracking ----------
    def check(self, fault, condition):
        """Record `fault` for the current frame/rep when `condition` is true."""
        if condition:
            self._current_faults.append(fault)
            self._rep_faults.add(fault)

    def complete_rep(self):
        self.reps += 1
        if self._rep_faults:
            self.last_fault = sorted(self._rep_faults)[0]
            self._fault_counts.update(self._rep_faults)
        else:
            self.good_reps += 1
            self.last_fault = None
        self._rep_faults = set()

    def discard_rep(self, fault):
        """A movement that didn't qualify as a rep (e.g. too shallow)."""
        self.rejected_reps += 1
        self.last_fault = fault
        self._fault_counts[fault] += 1
        self._rep_faults = set()

    @property
    def form_score(self):
        return round(100 * self.good_reps / self.reps) if self.reps else 100

    @property
    def top_fault(self):
        return self._fault_counts.most_common(1)[0][0] if self._fault_counts else None

    def base_metrics(self):
        return {
            "reps": self.reps,
            "good_reps": self.good_reps,
            "rejected_reps": self.rejected_reps,
            "form_score": self.form_score,
            "last_fault": self.last_fault,
            "top_fault": self.top_fault,
            "current_faults": list(self._current_faults),
            "stage": self.stage,
        }

    def process(self, landmarks):
        self._current_faults = []
        metrics = self._process(landmarks)
        return {**self.base_metrics(), **metrics}

    @abstractmethod
    def _process(self, landmarks) -> dict:
        """Exercise-specific logic; return exercise metric fields."""
