# FormForge

[![CI](https://github.com/Famous077/FormForge/actions/workflows/ci.yml/badge.svg)](https://github.com/Famous077/FormForge/actions/workflows/ci.yml)

**Your AI-Powered Form Builder.** FormForge is a real-time fitness coaching app. It watches your form through your webcam, counts your reps and gives you spoken feedback as you train, a bit like having a personal trainer in the room.

## Features

- **Real-time pose tracking** with MediaPipe Pose Landmarker. The skeleton overlay turns red when your form breaks.
- **Reliable rep counting.** Angles are smoothed (EMA) and stage changes are debounced, so landmark jitter doesn't double-count reps. Shallow reps are flagged and not counted.
- **Per-rep form scoring.** Each rep is marked good or bad, and you get a running form % and your most common fault.
- **Non-blocking AI voice coach.** It uses the Groq LLM and gTTS on a background thread with cooldowns. Built-in cues take over when no API key is set or the API fails.
- **Workout planning.** Set the number of sets and reps and the rest time between sets. The app shows a rest countdown and gives you camera-placement tips for each exercise.
- **Session summary** after each workout: reps, sets, duration, form score and the issue to work on.
- **Progress dashboard.** Shows total reps, active time, average form and your daily streak. It also has a reps-per-day chart and a form-score trend, with an exercise filter.
- **Accounts.** Sign in with a name, protected by a required PIN (hashed with PBKDF2).

Supported exercises: **Squats, Push-ups, Biceps Curls, Shoulder Press, Lunges.**

| Exercise | Form checks |
|---|---|
| Squats | depth (shallow reps), forward lean |
| Push-ups | body alignment, hip sag / pike |
| Biceps curls | torso swing, elbow drift |
| Shoulder press | lockout, excessive back arch |
| Lunges | front-knee depth, balance |

## Architecture

```
Browser webcam ──WebRTC──▶ VideoProcessorClass.recv()        (worker thread)
                              │ MediaPipe pose landmarks
                              ▼
                           detectors/*  (BaseExercise: smoothing, debounce, faults)
                              │ metrics dict (thread-safe)
                              ▼
 Streamlit fragment (0.5 s) ─ sync_metrics_update() ─▶ SQLite (daily totals, sessions)
                              │ events: set_completed / form faults / no pose
                              ▼
                           VoicePipeline (background thread) ─▶ Groq LLM ─▶ gTTS
                              │
 Streamlit fragment (1 s)  ◀── poll() ── coach text + autoplay audio
```

```
FormForge/
├── core/base_exercise.py        # shared rep-counting state machine + geometry
├── detectors/                   # one detector per exercise
├── ml_models/                   # MediaPipe pose model
├── services/
│   ├── auth/                    # login wall, PIN, logout
│   ├── coaching/                # LLM coach, TTS, async voice pipeline
│   ├── config/                  # exercise constants, prompts, camera tips
│   ├── persistence/             # SQLite repository
│   ├── state/                   # session defaults
│   ├── tracking/metrics.py      # syncs video metrics → UI / DB / coach
│   ├── ui/                      # dashboard, styles
│   └── vision/                  # WebRTC video processor + overlays
├── tests/                       # pytest suite (detectors, coach, persistence)
└── main.py                      # Streamlit entry point
```

## Getting started

**Prerequisites:** Python 3.10+, a webcam, and optionally a [Groq API key](https://console.groq.com/keys).

```bash
git clone https://github.com/Famous077/FormForge.git
cd FormForge
pip install -r requirements.txt
cp .env.example .env          # then add your GROQ_API_KEY
streamlit run main.py
```

Without a key, the app still works and uses built-in coaching cues.

### Configuration

| Setting | Where | Purpose |
|---|---|---|
| `GROQ_API_KEY` | `.env`, environment, or `.streamlit/secrets.toml` | Turns on the AI coach |
| `ICE_SERVERS` | `.streamlit/secrets.toml` (see `secrets.toml.example`) | TURN servers for WebRTC on cloud and mobile networks |
| `FORMFORGE_DB_PATH` | environment | Where the SQLite file is stored (default `./data.db`) |

### Deploying to Streamlit Community Cloud

1. Point the app at `main.py`. `packages.txt` installs the system libraries MediaPipe needs.
2. Under **App settings → Secrets**, paste `GROQ_API_KEY` and an `[[ICE_SERVERS]]` block with TURN credentials. You can get free ones from Metered or Twilio. Without TURN, video often fails to connect on mobile or corporate networks.
3. Note: Streamlit Cloud's filesystem is ephemeral, so SQLite history resets when the app redeploys.

## Development

```bash
pip install -r requirements-dev.txt
pytest            # unit tests, no camera or mediapipe needed
ruff check .      # lint
pre-commit install
```

The detector tests use synthetic landmark sequences (`tests/helpers.py`), so you can tune thresholds and check rep counting without a camera. CI runs lint and tests on every push.

## Why I built this

I wanted to combine my interest in computer vision and AI to build something genuinely useful: a tool that gives people the kind of real-time form correction you'd normally only get from a personal trainer, but from a laptop webcam.

## License

This project is open for learning and personal use. Feel free to explore the code and adapt it for your own projects.
