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
    assert repo.authenticate("alice", "1234")[0]["id"] == user["id"]


def test_pin_is_required():
    assert repo.authenticate("zoe", None) == (None, "Enter a PIN to continue.")
    assert repo.authenticate("zoe", "   ") == (None, "Enter a PIN to continue.")
    assert repo.authenticate("zoe", "123") == (None, "Your PIN needs at least 4 characters.")
    assert repo.get_user("zoe") is None  # nothing created without a valid PIN


def test_existing_user_cannot_get_in_without_pin():
    repo.authenticate("alice", "1234")
    assert repo.authenticate("alice", None)[0] is None
    assert repo.authenticate("alice", "")[0] is None


def test_old_account_without_pin_claims_it_on_next_login():
    old = repo.create_user("bob")          # account from before PINs were required
    assert old["pin_hash"] is None
    user, err = repo.authenticate("bob", "4242")
    assert err is None and user["id"] == old["id"] and user["pin_hash"]
    assert repo.authenticate("bob", "0000")[0] is None   # now locked to 4242
    assert repo.authenticate("bob", "4242")[1] is None


def test_empty_name_rejected():
    assert repo.authenticate("   ", "1234")[1] == "Type a name first."


def test_add_exercise_aggregates_per_day():
    uid = repo.authenticate("carol", "1111")[0]["id"]
    repo.add_exercise(uid, "Squats", 10, 1, 30.7)
    repo.add_exercise(uid, "Squats", 10, 1, 40)
    repo.add_exercise(uid, "Lunges", 8, 1, 25)
    rows = {r["exercise_name"]: r for r in repo.get_users_exercises(uid)}
    assert rows["Squats"]["reps"] == 20 and rows["Squats"]["sets"] == 2 and rows["Squats"]["time"] == 70
    assert rows["Lunges"]["reps"] == 8


def test_sessions_roundtrip():
    uid = repo.authenticate("dan", "2222")[0]["id"]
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
