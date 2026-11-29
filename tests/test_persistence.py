import datetime as dt

import pytest

from services.persistence import exercise_repository as repo
from services.ui.dashboard import compute_streak


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("FORMFORGE_DB_PATH", str(tmp_path / "test.db"))
    repo.init_db()


def test_authenticate_creates_user_and_enforces_pin():
    user, err = repo.authenticate("alice", "1234")
    assert err is None and user["username"] == "alice"
    assert repo.authenticate("alice", "9999")[1] == "That PIN doesn't match this name. Try again?"
    assert repo.authenticate("alice", None)[1] is not None
    assert repo.authenticate("alice", "1234")[0]["id"] == user["id"]


def test_user_without_pin_can_set_one():
    user, _ = repo.authenticate("bob")
    assert repo.authenticate("bob")[1] is None
    repo.set_pin(user["id"], "42")
    assert repo.authenticate("bob")[1] is not None
    assert repo.authenticate("bob", "42")[1] is None


def test_empty_name_rejected():
    assert repo.authenticate("   ")[1] == "Type a name first."


def test_add_exercise_aggregates_per_day():
    uid = repo.authenticate("carol")[0]["id"]
    repo.add_exercise(uid, "Squats", 10, 1, 30.7)
    repo.add_exercise(uid, "Squats", 10, 1, 40)
    repo.add_exercise(uid, "Lunges", 8, 1, 25)
    rows = {r["exercise_name"]: r for r in repo.get_users_exercises(uid)}
    assert rows["Squats"]["reps"] == 20 and rows["Squats"]["sets"] == 2 and rows["Squats"]["time"] == 70
    assert rows["Lunges"]["reps"] == 8


def test_sessions_roundtrip():
    uid = repo.authenticate("dan")[0]["id"]
    repo.add_session(uid, "Push-ups", 12, 9, 1, 3, 12, 65.2, 75, "Hips sagging")
    (s,) = repo.get_user_sessions(uid)
    assert s["good_reps"] == 9 and s["duration"] == 65 and s["top_issue"] == "Hips sagging"


def test_streak():
    today = dt.date(2026, 11, 29)
    d = lambda n: today - dt.timedelta(days=n)  # noqa: E731
    assert compute_streak([], today) == 0
    assert compute_streak([d(0), d(1), d(2)], today) == 3
    assert compute_streak([d(1), d(2)], today) == 2       # haven't trained yet today
    assert compute_streak([d(0), d(2)], today) == 1
    assert compute_streak([d(3)], today) == 0
