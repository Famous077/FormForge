import io
import wave

from core.visibility import StartGate, missing_joints, missing_message
from detectors.squat import SquatDetector
from services.coaching.llm import clean_text
from services.coaching.voice_pipeline import FAULT_DESCRIPTIONS
from services.ui.sounds import SOUNDS, make_sound, pick_sound
from tests.helpers import pose, run


# ---------- "can I see you?" ----------
def test_all_joints_visible():
    assert missing_joints(pose(), "Squats") == []


def test_missing_feet_reported_in_plain_words():
    lms = pose()
    for i in (27, 28):  # both ankles out of frame
        lms[i].visibility = 0.1
    missing = missing_joints(lms, "Squats")
    assert missing == ["ankle"]
    assert missing_message(missing) == "I can't see your feet. Step back a bit."


def test_message_joins_several_parts():
    assert missing_message(["knee", "ankle"]) == "I can't see your knees and feet. Step back a bit."
    assert missing_message([]) == ""


# ---------- countdown gate ----------
def test_gate_waits_then_counts_down_then_tracks():
    g = StartGate()
    assert g.update(["ankle"], 0.0) == ("positioning", 0)
    assert g.update([], 1.0) == ("positioning", 0)    # just became visible
    assert g.update([], 1.9) == ("countdown", 3)      # held still long enough
    assert g.update([], 2.95) == ("countdown", 2)
    assert g.update([], 3.95) == ("countdown", 1)
    assert g.update([], 4.95) == ("tracking", 0)
    assert g.update(["ankle"], 6.0) == ("tracking", 0)  # once going, stays going


def test_gate_restarts_if_user_steps_out_during_countdown():
    g = StartGate()
    g.update([], 0.0)
    g.update([], 1.0)
    assert g.phase == "countdown"
    assert g.update(["knee"], 1.5) == ("positioning", 0)


# ---------- sounds ----------
def test_every_sound_is_valid_wav():
    for name in SOUNDS:
        with wave.open(io.BytesIO(make_sound(name)), "rb") as w:
            assert w.getnframes() > 0


def test_repeated_sound_gets_new_bytes():
    assert make_sound("good", 1) != make_sound("good", 2)


def test_pick_sound():
    assert pick_sound({}, {"countdown": 3}) == "tick"
    assert pick_sound({"countdown": 3}, {"countdown": 3}) is None
    assert pick_sound({"phase": "countdown"}, {"phase": "tracking"}) == "go"
    assert pick_sound({"reps": 1, "good_reps": 1}, {"reps": 2, "good_reps": 2}) == "good"
    assert pick_sound({"reps": 1, "good_reps": 1}, {"reps": 2, "good_reps": 1}) == "bad"
    assert pick_sound({"rejected_reps": 0}, {"rejected_reps": 1}) == "nope"
    assert pick_sound({"sets_completed": 0, "reps": 9}, {"sets_completed": 1, "reps": 10}) == "set"


def test_shallow_rep_counts_as_rejected():
    out = run(SquatDetector(), [pose(knee=k) for k in (175, 125, 175)])
    assert out["rejected_reps"] == 1 and out["reps"] == 0


# ---------- plain language ----------
def test_clean_text_removes_dashes():
    assert clean_text("Nice set — now rest") == "Nice set, now rest"
    assert "—" not in clean_text("a—b–c")


def test_spoken_cues_have_no_em_dashes():
    for text in FAULT_DESCRIPTIONS.values():
        assert "—" not in text and "The user" not in text


# ---------- arm exercises don't need hips ----------
def _hide_lower_body(lms):
    for i in (23, 24, 25, 26, 27, 28):  # hips, knees, ankles out of frame
        lms[i].visibility = 0.05
    return lms


def test_arm_exercises_start_without_hips():
    lms = _hide_lower_body(pose())
    assert missing_joints(lms, "Biceps Curls (Dumbbell)") == []
    assert missing_joints(lms, "Shoulder Press") == []
    assert missing_joints(lms, "Squats") != []  # legs still needed for squats


def test_curl_counts_and_skips_swing_check_without_hips():
    from detectors.biceps_curl import BicepsCurlDetector
    out = run(BicepsCurlDetector(), [_hide_lower_body(pose(elbow=e, back_lean_x=0.2)) for e in (170, 40, 170)])
    assert out["reps"] == 1 and out["good_reps"] == 1   # no swing fault from guessed hips
    assert out["swing_status"] == "N/A"


def test_press_counts_and_skips_back_check_without_hips():
    from detectors.shoulder_press import ShoulderPressDetector
    out = run(ShoulderPressDetector(), [_hide_lower_body(pose(elbow=e)) for e in (80, 170, 80)])
    assert out["reps"] == 1 and out["good_reps"] == 1
    assert out["back_arch_status"] == "N/A"
