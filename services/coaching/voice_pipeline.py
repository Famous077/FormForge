import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from detectors.biceps_curl import BicepsCurlDetector as Curl
from detectors.lunges import LungesDetector as Lunge
from detectors.pushup import PushUpDetector as PushUp
from detectors.shoulder_press import ShoulderPressDetector as Press
from detectors.squat import SquatDetector as Squat

logger = logging.getLogger(__name__)

MAJOR_EVENTS = {"workout_started", "set_completed", "workout_completed", "workout_ended_early"}
FORM_COOLDOWN_S = 6
NO_POSE_COOLDOWN_S = 12

# Detector fault label -> description sent to the LLM
FAULT_DESCRIPTIONS = {
    # Written as spoken cues, since they're read out as-is when the AI coach is off
    Squat.SHALLOW: "Go a bit lower. Get your thighs down to about knee height.",
    Squat.LEANING: "You're leaning forward a lot. Keep your chest up.",
    PushUp.BODY_BENT: "Keep your body in one straight line, head to heels.",
    PushUp.HIPS_SAGGING: "Your hips are dropping. Squeeze your core and lift them a little.",
    PushUp.HIPS_PIKED: "Your hips are too high. Bring them down in line with your body.",
    Curl.SWINGING: "Try not to swing. Keep your body still and let your arm do the work.",
    Curl.ELBOW_DRIFT: "Keep your elbow tucked in at your side.",
    Press.BACK_ARCH: "Your lower back is arching. Tighten your core and stand tall.",
    Lunge.OFF_BALANCE: "You're tipping to one side. Keep your chest over your hips.",
}


class VoicePipeline:
    """Turns workout events into coach text + speech without blocking the UI.

    `process_event` only *schedules* work on a background thread. Call `poll()`
    on each rerun to pick up the newest finished cue as (clip_id, audio, text).
    """

    def __init__(self, llm, tts):
        self.llm = llm
        self.tts = tts
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="coach")
        self._lock = threading.Lock()
        self._pending = 0
        self._result = None
        self._clip_id = 0
        self._last_form_at = 0.0
        self._last_no_pose_at = 0.0
        self._last_rep_fault_key = None

    def find_form_issue(self, exercise, metrics):
        """Pick the issue to coach on from detector output.

        Prefers a fault happening right now; otherwise reports the fault of the
        last finished/discarded rep once (so a stale fault isn't repeated).
        """
        if "issue" in metrics:
            return metrics["issue"]

        current = metrics.get("current_faults") or []
        if current:
            return FAULT_DESCRIPTIONS.get(current[0], f"{exercise}: {current[0]}")

        last = metrics.get("last_fault")
        key = (metrics.get("reps"), last)
        if last and key != self._last_rep_fault_key:
            self._last_rep_fault_key = key
            return FAULT_DESCRIPTIONS.get(last, f"{exercise}: {last}")
        return None

    def process_event(self, event, exercise, metrics):
        """Schedule a cue if appropriate. Returns True if one was queued."""
        issue = self.find_form_issue(exercise, metrics or {})
        now = time.time()

        with self._lock:
            if event not in MAJOR_EVENTS:
                if self._pending:
                    return False
                if event == "no_pose_detected":
                    if now - self._last_no_pose_at < NO_POSE_COOLDOWN_S:
                        return False
                    self._last_no_pose_at = now
                else:
                    if not issue or now - self._last_form_at < FORM_COOLDOWN_S:
                        return False
                self._last_form_at = now
            self._pending += 1

        self._executor.submit(self._run, event, issue)
        return True

    def _run(self, event, issue):
        try:
            text = self.llm.give_feedback(event, issue)
            audio = self.tts.speak(text)
            with self._lock:
                self._clip_id += 1
                self._result = (self._clip_id, audio, text)
        except Exception:
            logger.exception("Voice pipeline failed for event %s", event)
        finally:
            with self._lock:
                self._pending -= 1

    def poll(self):
        """Return and clear the newest finished (clip_id, audio, text), or None."""
        with self._lock:
            result, self._result = self._result, None
            return result
