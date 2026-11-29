import time

import streamlit as st

from services.config.workout_config import COMMON_FIELDS, METRICS_FIELDS
from services.persistence.exercise_repository import add_exercise, add_session


def _coach(event, exercise, metrics):
    pipeline = st.session_state.get("voice_pipeline")
    if pipeline:
        pipeline.process_event(event=event, exercise=exercise, metrics=metrics)


def sync_metrics_update(context):
    if not context or not hasattr(context, "state") or not context.state.playing:
        return

    processor = getattr(context, "video_processor", None)
    if not processor:
        return

    exercise = st.session_state.get("exercise_type")
    if not exercise:
        return

    processor.set_exercise(exercise)
    latest_metrics = processor.get_latest_metrics()
    if not latest_metrics:
        return

    ss = st.session_state
    ss.metrics_seen = True
    ss.pose_detected = latest_metrics.get("pose_detected", True)
    ss.phase = latest_metrics.get("phase", ss.get("phase", "positioning"))
    ss.countdown = latest_metrics.get("countdown", 0)
    ss.missing_message = latest_metrics.get("missing_message", "")

    if not ss.pose_detected:
        _coach("no_pose_detected", exercise, {"issue": "The user stepped out of the camera view."})
        return

    if ss.phase != "tracking":
        # still getting into position or counting down: don't count or coach yet
        ss.set_cycle_started_at = time.time()
        return

    reps = latest_metrics.get("reps") or 0
    st.session_state.reps = reps

    for key, default in {**COMMON_FIELDS, **METRICS_FIELDS.get(exercise, {})}.items():
        st.session_state[key] = latest_metrics.get(key, default)

    reps_per_set = st.session_state.get("reps_per_set", 0)
    target_sets = st.session_state.get("target_sets", 0)

    if reps_per_set > 0 and target_sets > 0:
        sets_completed = min(reps // reps_per_set, target_sets)
        current_set_reps = reps - sets_completed * reps_per_set
        workout_completed = sets_completed >= target_sets
    else:
        sets_completed, current_set_reps, workout_completed = 0, reps, False

    st.session_state.sets_completed = sets_completed
    st.session_state.current_set_reps = current_set_reps
    st.session_state.workout_completed = workout_completed

    last_saved_sets = st.session_state.get("last_saved_sets_completed", 0)
    if sets_completed > last_saved_sets:
        newly_completed = sets_completed - last_saved_sets
        now_ts = time.time()
        started_at = st.session_state.get("set_cycle_started_at", now_ts)
        add_exercise(
            st.session_state.get("user_id", 0),
            exercise,
            newly_completed * reps_per_set,
            newly_completed,
            int(now_ts - started_at),
        )
        st.session_state.set_cycle_started_at = now_ts
        st.session_state.last_saved_sets_completed = sets_completed

        if workout_completed and not st.session_state.get("last_notified_workout_complete"):
            st.session_state.last_notified_workout_complete = True
            _coach("workout_completed", exercise, latest_metrics)
        else:
            st.session_state.rest_until = now_ts + st.session_state.get("rest_seconds", 0)
            _coach("set_completed", exercise, latest_metrics)
        return

    if time.time() < st.session_state.get("rest_until", 0):
        return  # no nagging about form while resting
    _coach("ongoing_form_check", exercise, latest_metrics)


def rest_remaining():
    return max(0, int(st.session_state.get("rest_until", 0) - time.time()))


def save_partial_set():
    """Persist reps of an unfinished set when the user ends the workout early."""
    exercise = st.session_state.get("exercise_type")
    reps = st.session_state.get("reps", 0)
    saved_reps = st.session_state.get("last_saved_sets_completed", 0) * st.session_state.get("reps_per_set", 0)
    leftover = reps - saved_reps
    if not exercise or leftover <= 0:
        return
    started_at = st.session_state.get("set_cycle_started_at") or time.time()
    add_exercise(st.session_state.get("user_id", 0), exercise, leftover, 0, int(time.time() - started_at))


def finish_workout():
    """Save leftover reps + a session record; returns the session summary dict."""
    ss = st.session_state
    save_partial_set()
    summary = {
        "exercise": ss.get("exercise_type"),
        "reps": ss.get("reps", 0),
        "good_reps": ss.get("good_reps", 0),
        "sets": ss.get("sets_completed", 0),
        "target_sets": ss.get("target_sets", 0),
        "reps_per_set": ss.get("reps_per_set", 0),
        "duration": int(time.time() - (ss.get("workout_started_at") or time.time())),
        "form_score": ss.get("form_score", 100),
        "top_issue": ss.get("top_fault"),
    }
    if summary["exercise"] and summary["reps"] > 0:
        add_session(ss.get("user_id", 0), summary["exercise"], summary["reps"], summary["good_reps"],
                    summary["sets"], summary["target_sets"], summary["reps_per_set"],
                    summary["duration"], summary["form_score"], summary["top_issue"])
    return summary
