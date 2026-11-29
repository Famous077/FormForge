import time

from detectors.squat import SquatDetector
from services.coaching.llm import LLMCoach
from services.coaching.voice_pipeline import VoicePipeline


class _FakeLLM:
    def give_feedback(self, event, issue):
        return f"cue for {event}"


class _FakeTTS:
    def speak(self, text):
        return b"mp3"


def _wait(pipeline, timeout=2):
    end = time.time() + timeout
    while time.time() < end:
        r = pipeline.poll()
        if r:
            return r
        time.sleep(0.01)
    return None


def test_pipeline_is_async_and_throttles_form_cues():
    p = VoicePipeline(_FakeLLM(), _FakeTTS())
    bad = {"current_faults": [SquatDetector.LEANING]}
    assert p.process_event("ongoing_form_check", "Squats", bad)
    assert _wait(p)[2] == "cue for ongoing_form_check"
    assert not p.process_event("ongoing_form_check", "Squats", bad)          # cooldown
    assert not p.process_event("ongoing_form_check", "Squats", {})            # good form
    assert p.process_event("set_completed", "Squats", {})                     # major event
    assert _wait(p)[2] == "cue for set_completed"


def test_last_rep_fault_reported_once():
    p = VoicePipeline(_FakeLLM(), _FakeTTS())
    m = {"reps": 2, "last_fault": SquatDetector.SHALLOW}
    assert p.find_form_issue("Squats", m)
    assert p.find_form_issue("Squats", m) is None


def test_llm_falls_back_without_client():
    coach = LLMCoach(None)
    assert "let's go" in coach.give_feedback("workout_started", None)
    assert coach.give_feedback("ongoing_form_check", "The user's hips are sagging.").startswith("Your hips")


def test_ended_early_does_not_praise():
    text = LLMCoach(None).give_feedback(
        "workout_ended_early", "You stopped early. You did 1 of 3 sets, so 2 sets are still left."
    )
    assert "2 sets are still left" in text
    assert not any(w in text.lower() for w in ("well done", "great", "excellent"))


def test_ended_early_is_always_spoken():
    p = VoicePipeline(_FakeLLM(), _FakeTTS())
    assert p.process_event("workout_ended_early", "Squats", {"issue": "2 sets still remaining."})
    assert _wait(p)[2] == "cue for workout_ended_early"


def test_llm_falls_back_on_error():
    class Boom:
        class chat:
            class completions:
                @staticmethod
                def create(**_):
                    raise RuntimeError("network down")
    assert LLMCoach(Boom()).give_feedback("set_completed", None).startswith("Set done")
