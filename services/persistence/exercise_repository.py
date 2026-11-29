"""SQLite persistence for users, daily exercise totals and workout sessions.

Set FORMFORGE_DB_PATH to store the database elsewhere (e.g. a mounted volume;
Streamlit Cloud's filesystem is wiped on redeploy).
"""
import hashlib
import hmac
import os
import secrets
import sqlite3
import threading
from pathlib import Path

DEFAULT_DB_PATH = str(Path(__file__).resolve().parent.parent.parent / "data.db")

_lock = threading.Lock()
_conn = None
_conn_path = None


def _db_path():
    return os.environ.get("FORMFORGE_DB_PATH", DEFAULT_DB_PATH)


def _get_connection():
    """One shared connection per process (recreated if the DB path changes)."""
    global _conn, _conn_path
    with _lock:
        path = _db_path()
        if _conn is None or _conn_path != path:
            conn = sqlite3.connect(path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            _create_schema(conn)
            _conn, _conn_path = conn, path
        return _conn


def _columns(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _create_schema(conn):
    with conn:
        conn.execute("""
          CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            pin_hash TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )""")
        if "pin_hash" not in _columns(conn, "users"):
            conn.execute("ALTER TABLE users ADD COLUMN pin_hash TEXT")

        existing = _columns(conn, "exercises")
        if existing and "user_id" not in existing:  # legacy schema without users
            conn.execute("DROP TABLE exercises")
        conn.execute("""
          CREATE TABLE IF NOT EXISTS exercises (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            exercise_name TEXT NOT NULL,
            reps INTEGER NOT NULL DEFAULT 0,
            sets INTEGER NOT NULL DEFAULT 0,
            time INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )""")

        conn.execute("""
          CREATE TABLE IF NOT EXISTS workout_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            exercise_name TEXT NOT NULL,
            reps INTEGER NOT NULL DEFAULT 0,
            good_reps INTEGER NOT NULL DEFAULT 0,
            sets INTEGER NOT NULL DEFAULT 0,
            target_sets INTEGER NOT NULL DEFAULT 0,
            reps_per_set INTEGER NOT NULL DEFAULT 0,
            duration INTEGER NOT NULL DEFAULT 0,
            form_score INTEGER NOT NULL DEFAULT 100,
            top_issue TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )""")


def init_db():
    _get_connection()


# ---------- users ----------
def _hash_pin(pin, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 200_000).hex()
    return f"{salt}${digest}"


def _verify_pin(pin, stored):
    salt, _ = stored.split("$", 1)
    return hmac.compare_digest(_hash_pin(pin, salt), stored)


def get_user(username):
    return _get_connection().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()


def create_user(username, pin=None):
    conn = _get_connection()
    with conn:
        conn.execute(
            "INSERT INTO users (username, pin_hash) VALUES (?, ?)",
            (username, _hash_pin(pin) if pin else None),
        )
    return get_user(username)


def get_or_create_user(username):
    return get_user(username) or create_user(username)


MIN_PIN_LENGTH = 4


def authenticate(username, pin):
    """Return (user, error). A PIN is always required.

    - New name: the account is created with this PIN.
    - Existing name with a PIN: the PIN must match.
    - Older account made before PINs were required: this PIN gets saved to it.
    """
    username = (username or "").strip()
    pin = (pin or "").strip()
    if not username:
        return None, "Type a name first."
    if not pin:
        return None, "Enter a PIN to continue."
    if len(pin) < MIN_PIN_LENGTH:
        return None, f"Your PIN needs at least {MIN_PIN_LENGTH} characters."

    user = get_user(username)
    if user is None:
        return create_user(username, pin), None
    if not user["pin_hash"]:
        set_pin(user["id"], pin)
        return get_user(username), None
    if not _verify_pin(pin, user["pin_hash"]):
        return None, "That PIN doesn't match this name. Try again?"
    return user, None


def set_pin(user_id, pin):
    conn = _get_connection()
    with conn:
        conn.execute("UPDATE users SET pin_hash = ? WHERE id = ?", (_hash_pin(pin), user_id))


# ---------- exercise totals ----------
def add_exercise(user_id, exercise_name, reps, sets, time):
    """Add reps/sets/time to today's total for this exercise."""
    conn = _get_connection()
    with conn:
        existing = conn.execute(
            "SELECT id FROM exercises WHERE user_id = ? AND exercise_name = ? AND DATE(created_at) = DATE('now')",
            (user_id, exercise_name),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE exercises SET reps = reps + ?, sets = sets + ?, time = time + ? WHERE id = ?",
                (reps, sets, int(time), existing["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO exercises (user_id, exercise_name, reps, sets, time) VALUES (?, ?, ?, ?, ?)",
                (user_id, exercise_name, reps, sets, int(time)),
            )


def get_users_exercises(user_id):
    return _get_connection().execute(
        "SELECT * FROM exercises WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
    ).fetchall()


# ---------- sessions ----------
def add_session(user_id, exercise_name, reps, good_reps, sets, target_sets, reps_per_set,
                duration, form_score, top_issue):
    conn = _get_connection()
    with conn:
        conn.execute(
            """INSERT INTO workout_sessions
               (user_id, exercise_name, reps, good_reps, sets, target_sets, reps_per_set,
                duration, form_score, top_issue)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, exercise_name, reps, good_reps, sets, target_sets, reps_per_set,
             int(duration), int(form_score), top_issue),
        )


def get_user_sessions(user_id):
    return _get_connection().execute(
        "SELECT * FROM workout_sessions WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
    ).fetchall()
