import datetime as dt

import altair as alt
import pandas as pd
import streamlit as st

from services.persistence.exercise_repository import get_user_sessions, get_users_exercises


def compute_streak(dates, today=None):
    """Consecutive active days ending today (or yesterday, so a streak survives until you train)."""
    today = today or dt.date.today()
    days = set(dates)
    start = today if today in days else today - dt.timedelta(days=1)
    streak = 0
    while start - dt.timedelta(days=streak) in days:
        streak += 1
    return streak


def _daily_df(user_id):
    rows = get_users_exercises(user_id)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame([dict(r) for r in rows])
    df["Date"] = pd.to_datetime(df["created_at"]).dt.date
    return df.rename(columns={"exercise_name": "Exercise", "reps": "Reps", "sets": "Sets", "time": "Time (sec)"})


def _sessions_df(user_id):
    rows = get_user_sessions(user_id)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame([dict(r) for r in rows])
    df["created_at"] = pd.to_datetime(df["created_at"])
    return df


def render_dashboard(user_id):
    daily = _daily_df(user_id)
    sessions = _sessions_df(user_id)

    if daily.empty:
        st.info("Nothing here yet. Finish your first set and your progress shows up here.")
        return

    total_reps = int(daily["Reps"].sum())
    total_minutes = int(daily["Time (sec)"].sum() // 60)
    avg_form = int(sessions["form_score"].mean()) if not sessions.empty else None
    streak = compute_streak(daily["Date"].tolist())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total reps", f"{total_reps:,}")
    c2.metric("Time trained", f"{total_minutes} min")
    c3.metric("Avg form", f"{avg_form}%" if avg_form is not None else "-")
    c4.metric("Streak", f"{streak} day{'s' if streak != 1 else ''}")
    if streak >= 2:
        st.caption(f"🔥 {streak} days in a row. Don't break the chain!")

    exercises = sorted(daily["Exercise"].unique())
    chosen = st.multiselect("Show", exercises, default=exercises, key="dash_filter")
    daily = daily[daily["Exercise"].isin(chosen)]

    last_30 = dt.date.today() - dt.timedelta(days=30)
    recent = daily[daily["Date"] >= last_30].groupby(["Date", "Exercise"], as_index=False)["Reps"].sum()
    if not recent.empty:
        st.markdown("##### Reps per day")
        st.caption("Last 30 days")
        chart = (
            alt.Chart(recent)
            .mark_bar()
            .encode(
                x=alt.X("Date:T", title=None),
                y=alt.Y("Reps:Q", title="Reps"),
                color=alt.Color("Exercise:N", legend=alt.Legend(orient="bottom", title=None)),
                tooltip=["Date:T", "Exercise:N", "Reps:Q"],
            )
            .properties(height=260)
        )
        st.altair_chart(chart, use_container_width=True)

    if not sessions.empty:
        s = sessions[sessions["exercise_name"].isin(chosen)]
        if not s.empty:
            st.markdown("##### How your form is going")
            st.caption("Form score for each workout. Higher is cleaner.")
            line = (
                alt.Chart(s)
                .mark_line(point=True)
                .encode(
                    x=alt.X("created_at:T", title=None),
                    y=alt.Y("form_score:Q", title="Form %", scale=alt.Scale(domain=[0, 100])),
                    color=alt.Color("exercise_name:N", legend=alt.Legend(orient="bottom", title=None)),
                    tooltip=[alt.Tooltip("created_at:T", title="When"), alt.Tooltip("exercise_name:N", title="Exercise"),
                             "reps:Q", "good_reps:Q", "form_score:Q", "top_issue:N"],
                )
                .properties(height=220)
            )
            st.altair_chart(line, use_container_width=True)

    with st.expander("See daily totals"):
        table = (
            daily.groupby(["Date", "Exercise"], as_index=False)[["Reps", "Sets", "Time (sec)"]].sum()
            .sort_values("Date", ascending=False)
        )
        st.dataframe(table, hide_index=True, use_container_width=True)


def render_session_summary(summary):
    if not summary or not summary.get("reps"):
        return
    with st.container(border=True):
        st.markdown(f"### 🏁 {summary['exercise']}: how it went")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Reps", summary["reps"])
        c2.metric("Sets", f"{summary['sets']} / {summary['target_sets']}")
        mins, secs = divmod(summary["duration"], 60)
        c3.metric("Time", f"{mins}:{secs:02d}")
        c4.metric("Form", f"{summary['form_score']}%")
        left = summary["target_sets"] - summary["sets"]
        if left > 0:
            st.info(f"You stopped early. **{left} set{'s' if left != 1 else ''} still left** "
                    f"out of {summary['target_sets']}.")
        if summary.get("top_issue"):
            st.warning(f"Work on this next time: **{summary['top_issue']}**")
        elif left <= 0:
            st.success("Clean form on every rep. Nice job!")
        else:
            st.success("Clean form on every rep you did.")
