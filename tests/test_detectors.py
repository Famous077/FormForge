from detectors.biceps_curl import BicepsCurlDetector
from detectors.lunges import LungesDetector
from detectors.pushup import PushUpDetector
from detectors.shoulder_press import ShoulderPressDetector
from detectors.squat import SquatDetector
from tests.helpers import pose, run


# ---------- squats ----------
def test_full_squat_counts_good_rep():
    out = run(SquatDetector(), [pose(knee=k) for k in (175, 130, 85, 130, 175)])
    assert out["reps"] == 1
    assert out["good_reps"] == 1
    assert out["depth_status"] == "GOOD DEPTH"
    assert out["form_score"] == 100


def test_shallow_squat_flagged_not_counted():
    out = run(SquatDetector(), [pose(knee=k) for k in (175, 125, 175)])
    assert out["reps"] == 0
    assert out["depth_status"] == "TOO HIGH"
    assert out["last_fault"] == SquatDetector.SHALLOW


def test_rising_from_good_rep_is_not_too_high():
    out = run(SquatDetector(), [pose(knee=k) for k in (175, 85, 120)])
    assert out["depth_status"] == "GOOD DEPTH"


def test_single_noisy_frame_does_not_count():
    d = SquatDetector()
    run(d, [pose(knee=175)])
    for k in (85, 175):  # one-frame spikes only
        d.process(pose(knee=k))
    assert d.reps == 0


def test_multiple_squats():
    out = run(SquatDetector(), [pose(knee=k) for k in (175, 85, 175) * 3])
    assert out["reps"] == 3


# ---------- push-ups ----------
def test_pushup_rep_and_form():
    out = run(PushUpDetector(), [pose(elbow=e) for e in (170, 80, 170)])
    assert out["reps"] == 1
    assert out["good_reps"] == 1


def test_pushup_sagging_hips_is_bad_rep():
    out = run(PushUpDetector(), [pose(elbow=e, hip_drop=0.22) for e in (170, 80, 170)])
    assert out["reps"] == 1
    assert out["good_reps"] == 0
    assert out["hip_status"] == "SAGGING"


# ---------- biceps curls ----------
def test_curl_rep():
    out = run(BicepsCurlDetector(), [pose(elbow=e) for e in (170, 40, 170)])
    assert out["reps"] == 1
    assert out["swing_status"] == "NO SWING"
    assert out["good_reps"] == 1


def test_curl_swing_detected():
    out = run(BicepsCurlDetector(), [pose(elbow=e, back_lean_x=0.12) for e in (170, 40, 170)])
    assert out["swing_status"] == "SWINGING"
    assert out["good_reps"] == 0


# ---------- shoulder press ----------
def test_press_rep():
    out = run(ShoulderPressDetector(), [pose(elbow=e) for e in (80, 170, 80)])
    assert out["reps"] == 1
    assert out["back_arch_status"] == "Neutral"


# ---------- lunges ----------
def test_lunge_rep():
    out = run(LungesDetector(), [pose(knee=k) for k in (175, 90, 175)])
    assert out["reps"] == 1
    assert out["balance_status"] == "BALANCED"
