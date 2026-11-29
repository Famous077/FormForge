import html
import logging
import os
import time

import streamlit as st
from dotenv import load_dotenv
from streamlit_webrtc import WebRtcMode, webrtc_streamer

from services.auth.login_wall import render_account_controls, render_login_wall
from services.coaching.llm import LLMCoach
from services.coaching.tts import TextToSpeech
from services.coaching.voice_pipeline import VoicePipeline
from services.config.workout_config import CAMERA_TIPS, EXERCISE_OPTIONS, METRIC_LABELS
from services.persistence.exercise_repository import init_db
from services.state.session_defaults import initialize_session_defaults
from services.tracking.metrics import finish_workout, rest_remaining, sync_metrics_update
from services.ui.dashboard import render_dashboard, render_session_summary
from services.ui.sounds import make_sound, pick_sound
from services.ui.style_loader import inject_local_font, inject_webrtc_styles, load_css
from services.vision.exercise_video_processor import VideoProcessorClass

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

DEFAULT_ICE_SERVERS = [{"urls": ["stun:stun.l.google.com:19302"]}]
CONNECT_TIMEOUT_S = 12

SOUND_MODES = {
    "voice": "Voice + beeps",
    "beeps": "Beeps only",
    "silent": "Silent",
}


# ---------------------------------------------------------------- setup helpers
def _secret(name, default=None):
    value = os.environ.get(name)
    if value:
        return value
    try:
        return st.secrets.get(name, default)
    except Exception:  # no secrets.toml present
        return default


def get_ice_servers():
    """ICE servers from secrets (`[[ICE_SERVERS]]` entries in secrets.toml) or STUN only."""
    servers = _secret("ICE_SERVERS")
    servers = [dict(s) for s in servers] if servers else DEFAULT_ICE_SERVERS
    if not st.session_state.get("_ice_logged"):
        urls = [u for s in servers for u in ([s["urls"]] if isinstance(s.get("urls"), str) else s.get("urls", []))]
        has_turn = any(u.startswith(("turn:", "turns:")) for u in urls)
        logging.info("WebRTC: %d ICE server group(s), TURN configured: %s", len(servers), has_turn)
        st.session_state._ice_logged = True
    return servers


def init_voice_pipeline():
    if "voice_pipeline" in st.session_state:
        return
    client = None
    api_key = _secret("GROQ_API_KEY", "")
    if api_key:
        try:
            from groq import Groq
            client = Groq(api_key=api_key)
        except Exception:
            logging.exception("Could not initialise Groq client")
    st.session_state.coach_online = client is not None
    st.session_state.voice_pipeline = VoicePipeline(LLMCoach(client), TextToSpeech())


def coach_event(event, exercise, metrics=None):
    st.session_state.voice_pipeline.process_event(event=event, exercise=exercise, metrics=metrics or {})


def end_workout_event(summary):
    """Pick the right closing cue: praise only if every planned set was finished."""
    ss = st.session_state
    done, target = summary.get("sets", 0), summary.get("target_sets", 0)
    if done >= target > 0:
        if not ss.get("last_notified_workout_complete"):  # avoid praising twice
            coach_event("workout_completed", ss.exercise_type)
        return
    left = target - done
    if done == 0:
        issue = f"You stopped before finishing a set, so all {target} sets are still left."
    else:
        issue = (f"You stopped early. You did {done} of {target} sets, "
                 f"so {left} set{'s are' if left != 1 else ' is'} still left.")
    coach_event("workout_ended_early", ss.exercise_type, {"issue": issue})


def start_workout(exercise, sets, reps, rest):
    now = time.time()
    st.session_state.update(
        exercise_type=exercise,
        target_sets=int(sets),
        reps_per_set=int(reps),
        rest_seconds=int(rest),
        reps=0, good_reps=0, rejected_reps=0, form_score=100,
        top_fault=None, last_fault=None, current_faults=[],
        sets_completed=0, current_set_reps=0, workout_completed=False,
        phase="positioning", countdown=0, missing_message="", pose_detected=True, metrics_seen=False,
        workout_started=True,
        workout_started_at=now,
        set_cycle_started_at=now,
        rest_until=0,
        last_saved_sets_completed=0,
        last_notified_workout_complete=False,
        last_summary=None,
        coach_clip=None,
        fx_sound=None, fx_nonce=0, fx_prev={},
        connect_started=None,
    )
    coach_event("workout_started", exercise)


def sound_mode():
    return st.session_state.get("sound_mode", "voice")


# ---------------------------------------------------------------- small UI bits
def header():
    st.markdown(
        """
        <div class="ff-header">
          <div class="ff-brand">FORM<span>FORGE</span></div>
          <div class="ff-tagline">Your camera counts the reps. Your coach keeps your form honest.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def stat_row(items):
    """Big readable numbers. items = [(label, value, extra_css_class)]"""
    cells = "".join(
        f'<div class="ff-stat {cls}"><div class="ff-stat-label">{html.escape(label)}</div>'
        f'<div class="ff-stat-value">{html.escape(str(value))}</div></div>'
        for label, value, cls in items
    )
    st.markdown(f'<div class="ff-stats">{cells}</div>', unsafe_allow_html=True)


def status_banner(kind, title, text=""):
    """kind: info | ok | warn | bad"""
    st.markdown(
        f'<div class="ff-banner ff-{kind}"><strong>{html.escape(title)}</strong>'
        f'{"<span>" + html.escape(text) + "</span>" if text else ""}</div>',
        unsafe_allow_html=True,
    )


def play_hidden(key, audio, fmt):
    """Autoplay audio without showing a player (container is hidden by CSS)."""
    with st.container(key=key):
        st.audio(audio, format=fmt, autoplay=True)


# ---------------------------------------------------------------- sidebar
def render_sidebar(workout_started):
    with st.sidebar:
        st.markdown('<div class="ff-side-brand">FORM<span>FORGE</span></div>', unsafe_allow_html=True)
        if st.session_state.get("username"):
            st.caption(f"Hey **{st.session_state.username}** 👋")
        if not st.session_state.get("coach_online"):
            st.caption("AI coach is off (no API key), so you'll get the built-in tips.")

        if not workout_started:
            st.markdown("#### Plan your workout")
            exercise = st.selectbox("Exercise", options=EXERCISE_OPTIONS, key="plan_exercise")
            c1, c2 = st.columns(2)
            sets = c1.number_input("Sets", min_value=1, max_value=10, step=1, key="plan_sets")
            reps = c2.number_input("Reps", min_value=1, max_value=100, step=1, key="plan_reps_per_set")
            rest = st.slider("Rest between sets", 0, 180, step=15, key="plan_rest_seconds", format="%d sec")
            st.markdown(f'<div class="ff-tip">📷 {html.escape(CAMERA_TIPS[exercise])}</div>', unsafe_allow_html=True)
            if st.button("Start workout", key="start_workout_button", type="primary", use_container_width=True):
                start_workout(exercise, sets, reps, rest)
                st.rerun()
        else:
            ss = st.session_state
            st.markdown("#### Right now")
            st.markdown(
                f'<div class="ff-plan"><div>{html.escape(ss.exercise_type)}</div>'
                f'<span>{ss.target_sets} sets of {ss.reps_per_set}</span></div>',
                unsafe_allow_html=True,
            )
            if st.button("End workout", key="end_workout_button", type="primary", use_container_width=True):
                ss.last_summary = finish_workout()
                ss.workout_started = False
                end_workout_event(ss.last_summary)
                st.rerun()

        st.markdown("#### Sound")
        st.radio(
            "Sound", options=list(SOUND_MODES), format_func=SOUND_MODES.get,
            key="sound_mode", label_visibility="collapsed",
            help="Beeps play on each rep. Voice is the coach talking.",
        )

        st.divider()
        render_account_controls()


# ---------------------------------------------------------------- fragments
@st.fragment(run_every=1.0)
def coach_panel():
    """Polls the background coach and shows the latest tip (plus voice if it's on)."""
    pipeline = st.session_state.get("voice_pipeline")
    result = pipeline.poll() if pipeline else None
    if result:
        st.session_state.coach_clip = result

    clip = st.session_state.get("coach_clip")
    if clip:
        _, audio, text = clip
        st.markdown(
            f'<div class="ff-coach"><div class="ff-coach-tag">COACH</div><div>{html.escape(text)}</div></div>',
            unsafe_allow_html=True,
        )
        if audio and sound_mode() == "voice":
            # same clip keeps rendering so it isn't cut off; a new clip has new bytes and autoplays
            play_hidden("ff_audio_coach", audio, "audio/mp3")


@st.fragment(run_every=0.4)
def live_metrics_panel(ctx):
    ss = st.session_state
    sync_metrics_update(ctx)

    if not (ctx and ctx.state.playing):
        render_connect_help(ctx)
        return
    ss.connect_started = None

    play_effects()

    phase = ss.get("phase", "positioning")
    if not ss.get("metrics_seen"):
        status_banner("info", "Waiting for the video...", "Give it a second to warm up.")
    elif not ss.get("pose_detected", True):
        status_banner("bad", "I can't see you", "Step back into the frame.")
    elif phase == "positioning":
        msg = ss.get("missing_message")
        if msg:
            status_banner("warn", "Almost there", msg)
        else:
            status_banner("ok", "Looking good", "Hold still for a sec, the countdown starts soon.")
    elif phase == "countdown":
        status_banner("info", f"Starting in {ss.get('countdown', 3)}", "Get into your start position.")
    elif ss.get("workout_completed"):
        status_banner("ok", "All sets done! 🎉", "Hit End workout in the sidebar to save it.")
    elif (rest := rest_remaining()) > 0:
        status_banner("info", f"Rest: {rest}s", "Shake it out. Next set starts when you do.")
    elif ss.get("current_faults"):
        status_banner("bad", ss.current_faults[0], "Fix this and keep going.")
    else:
        status_banner("ok", "Tracking", "Reps are counting. Keep it smooth.")

    form = ss.get("form_score", 100)
    stat_row([
        ("Reps this set", f"{ss.current_set_reps}/{ss.reps_per_set}", "ff-hero-stat"),
        ("Set", f"{min(ss.sets_completed + 1, ss.target_sets)}/{ss.target_sets}", ""),
        ("Total reps", ss.reps, ""),
        ("Form", f"{form}%", "ff-good" if form >= 70 else "ff-bad"),
    ])
    st.progress(min(ss.sets_completed / max(ss.target_sets, 1), 1.0))

    details = METRIC_LABELS.get(ss.exercise_type, [])
    if details and phase == "tracking":
        st.markdown(
            '<div class="ff-details">' + "".join(
                f"<div><span>{html.escape(label)}</span>{html.escape(str(ss.get(key)))}</div>"
                for key, label in details
            ) + "</div>",
            unsafe_allow_html=True,
        )


def play_effects():
    """Beep on reps, sets and the countdown (unless sound is set to Silent)."""
    ss = st.session_state
    keys = ("reps", "good_reps", "rejected_reps", "sets_completed", "countdown", "phase")
    cur = {k: ss.get(k) for k in keys}
    name = pick_sound(ss.get("fx_prev") or {}, cur)
    ss.fx_prev = cur
    if name and sound_mode() != "silent":
        ss.fx_nonce = ss.get("fx_nonce", 0) + 1
        ss.fx_sound = make_sound(name, ss.fx_nonce)
    if ss.get("fx_sound") and sound_mode() != "silent":
        play_hidden("ff_audio_fx", ss.fx_sound, "audio/wav")


def render_connect_help(ctx):
    """Explain what to do when the camera doesn't start."""
    ss = st.session_state
    connecting = bool(ctx and ctx.state.signalling)
    if connecting:
        ss.connect_started = ss.get("connect_started") or time.time()
        waited = time.time() - ss.connect_started
        if waited > CONNECT_TIMEOUT_S:
            status_banner("bad", "The camera is taking too long",
                          "Your network might be blocking the video. Check the tips below.")
        else:
            status_banner("info", "Connecting to your camera...", "This usually takes a few seconds.")
    else:
        ss.connect_started = None
        status_banner("info", "Press START above the video", "Then allow camera access when your browser asks.")

    with st.expander("Camera is not working?", expanded=connecting and ss.connect_started is not None
                     and time.time() - ss.connect_started > CONNECT_TIMEOUT_S):
        st.markdown(
            """
**Blocked the camera by mistake?**
Click the camera or lock icon in your browser's address bar, set Camera to *Allow*, then reload the page.

**Another app is using it?**
Close Zoom, Teams, Meet or any other app that might be using your camera, then press START again.

**Stuck on connecting?**
Some office, school or public Wi-Fi blocks live video. Try your phone's hotspot or home Wi-Fi.

**Still nothing?**
Use Chrome or Edge, and make sure the site address starts with `https://` (or `localhost`).
            """
        )


# ---------------------------------------------------------------- pages
def render_welcome():
    st.markdown(
        """
        <div class="ff-welcome">
          <h3>Ready when you are</h3>
          <p>Set up your workout in the sidebar and hit <b>Start workout</b>.</p>
          <ol>
            <li><b>Pick a move</b><span>Choose the exercise, sets, reps and rest time.</span></li>
            <li><b>Get in frame</b><span>Stand where the camera can see you. We'll count down from 3.</span></li>
            <li><b>Just move</b><span>Reps count on their own. You'll hear a beep for each one.</span></li>
          </ol>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_workout_tab(workout_started):
    coach_panel()
    if not workout_started:
        render_session_summary(st.session_state.get("last_summary"))
        render_welcome()
        return

    ctx = webrtc_streamer(
        key="exercise-analysis",
        mode=WebRtcMode.SENDRECV,
        video_processor_factory=VideoProcessorClass,
        # TURN must reach both sides: the browser AND the server (Streamlit Cloud sits behind NAT)
        frontend_rtc_configuration={"iceServers": get_ice_servers()},
        server_rtc_configuration={"iceServers": get_ice_servers()},
        media_stream_constraints={"video": True, "audio": False},
        async_processing=True,
    )
    live_metrics_panel(ctx)
    inject_webrtc_styles()


def main():
    st.set_page_config(
        page_icon="🏋️‍♀️",
        page_title="FormForge",
        initial_sidebar_state="expanded",
        layout="centered",
    )
    load_css(os.path.join(os.getcwd(), "static", "style.css"))
    inject_local_font(os.path.join(os.getcwd(), "static", "AdobeClean.otf"), "AdobeClean")
    init_db()

    if not render_login_wall():
        return

    initialize_session_defaults()
    init_voice_pipeline()

    workout_started = st.session_state.get("workout_started", False)
    render_sidebar(workout_started)

    header()
    workout_tab, progress_tab = st.tabs(["Workout", "Progress"])
    with workout_tab:
        render_workout_tab(workout_started)
    with progress_tab:
        render_dashboard(st.session_state.user_id)


if __name__ == "__main__":
    main()
