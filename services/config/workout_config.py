SQUATS = "Squats"
PUSHUPS = "Push-ups"
BICEPS_CURLS = "Biceps Curls (Dumbbell)"
SHOULDER_PRESS = "Shoulder Press"
LUNGES = "Lunges"

EXERCISE_OPTIONS = [SQUATS, PUSHUPS, BICEPS_CURLS, SHOULDER_PRESS, LUNGES]

# Where to put the camera so the detector sees the right joints
CAMERA_TIPS = {
    SQUATS: "Turn sideways to the camera and stand 2 to 3 m back. Head to feet should be in frame.",
    PUSHUPS: "Put the camera on the floor, off to your side. It needs to see your shoulders, hips and feet.",
    BICEPS_CURLS: "Turn sideways so the camera can see your whole arm and shoulder. Hips in frame is a bonus, not a must.",
    SHOULDER_PRESS: "Turn sideways and stand about 2 m back. Keep your hands in frame when your arms are up.",
    LUNGES: "Turn sideways and stand 2 to 3 m back. Both legs should stay in frame the whole time.",
}

# Sidebar labels for each exercise's live metrics: (session_state key, label)
METRIC_LABELS = {
    SQUATS: [("knee_angle", "Knee Angle"), ("back_angle", "Back Angle"), ("depth_status", "Depth Status")],
    PUSHUPS: [("elbow_angle", "Elbow Angle"), ("body_alignment", "Body Alignment"), ("hip_status", "Hip Position")],
    BICEPS_CURLS: [("elbow_angle", "Elbow Angle"), ("shoulder_status", "Shoulder Stability"), ("swing_status", "Swing Detection")],
    SHOULDER_PRESS: [("elbow_angle", "Elbow Angle"), ("extension_status", "Arm Extension"), ("back_arch_status", "Back Arch")],
    LUNGES: [("front_knee_angle", "Front Knee Angle"), ("torso_angle", "Torso Angle"), ("balance_status", "Balance Status")],
}

POSE_CONNECTIONS = [
    (11, 12), (11, 13), (13, 15), (12, 14), (14, 16),       # Shoulders & Arms
    (11, 23), (12, 24), (23, 24),                           # Torso / Hips
    (23, 25), (24, 26), (25, 27), (26, 28), (27, 29), (28, 30), (29, 31), (30, 32), (27, 31), (28, 32)  # Legs
]


# Fields every detector emits (see core/base_exercise.py)
COMMON_FIELDS = {
    "good_reps": 0,
    "rejected_reps": 0,
    "form_score": 100,
    "last_fault": None,
    "top_fault": None,
    "current_faults": [],
}

METRICS_FIELDS = {
    "Squats": {
        "knee_angle": 0,
        "back_angle": 0,
        "depth_status": "N/A",
    },
    "Push-ups": {
        "elbow_angle": 0,
        "body_alignment": "N/A",
        "hip_status": "N/A",
    },
    BICEPS_CURLS: {
        "elbow_angle": 0,
        "shoulder_status": "N/A",
        "swing_status": "N/A",
    },
    "Shoulder Press": {
        "elbow_angle": 0,
        "extension_status": "N/A",
        "back_arch_status": "N/A",
    },
    "Lunges": {
        "front_knee_angle": 0,
        "torso_angle": 0,
        "balance_status": "N/A",
    },
}


PROMPT = (
    "You are Apna AI Coach, a professional AI gym trainer monitoring a user's workout via live camera.\n\n"
    "### Your Role\n"
    "Provide around 10-15 words, high-energy coaching cues. You speak these aloud, so they must be natural and encouraging.\n\n"
    "### Input Format\n"
    "You receive updates in the format: 'Event: [state] Form Issue: [description]'.\n"
    "- 'Event': workout_started, set_completed, workout_completed, workout_ended_early, no_pose_detected, ongoing_form_check.\n"
    "- 'Form Issue': A technical description of a pose error (if any).\n\n"
    "### Guidelines\n"
    "1. Talk like a real gym coach: short, plain, everyday words. One or two short sentences.\n"
    "2. NO greetings, questions, hype words or fancy phrases (no 'unleash', 'crush it', 'elevate', 'journey').\n"
    "3. Speak to the user as 'you' (e.g., 'Keep your back straight', not 'The user should...').\n"
    "4. Never use em dashes, emojis or lists. Use plain commas and full stops.\n"
    "5. Be friendly and a little casual, and put safety first.\n\n"
    "### Scenario Response Styles\n"
    "- 'workout_started' -> A motivating and sharp command to begin.\n"
    "- 'workout_completed' -> A warm and encouraging closing for the session.\n"
    "- 'workout_ended_early' -> The user stopped before finishing the plan. Do NOT praise or say "
    "'well done' / 'great job'. Neutrally state how many sets are still remaining and encourage "
    "finishing them next time.\n"
    "- 'set_completed' -> Direct praise for finishing the set.\n"
    "- 'no_pose_detected' -> A clear instruction for the user to reposition within the camera frame.\n"
    "- 'ongoing_form_check' + Form Issue -> A precise, supportive correction for the detected error.\n"
    "- 'ongoing_form_check' (No Issue) -> Brief, energetic words of encouragement.\n"
)
