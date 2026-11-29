"""Tiny WAV sound effects built in code (no audio files needed).

Every sound gets a unique `nonce` of trailing silence so the browser sees new
audio and plays it again, even when the same sound repeats.
"""
import io
import math
import struct
import wave

RATE = 16000

# (frequency Hz, duration ms) segments for each sound
SOUNDS = {
    "tick": [(660, 120)],                         # countdown 3, 2, 1
    "go": [(880, 120), (0, 40), (1175, 260)],     # countdown done
    "good": [(988, 90), (0, 25), (1319, 120)],    # clean rep
    "bad": [(330, 110), (0, 35), (262, 180)],     # rep with a form fault
    "nope": [(196, 280)],                         # rep not counted (too shallow)
    "set": [(784, 120), (988, 120), (1175, 120), (1568, 260)],  # set finished
}


def _tone(freq, ms, volume=0.45):
    n = int(RATE * ms / 1000)
    if freq == 0:
        return [0] * n
    fade = max(1, int(RATE * 0.008))  # 8 ms fade in/out to avoid clicks
    out = []
    for i in range(n):
        env = min(1.0, i / fade, (n - i) / fade)
        out.append(int(32767 * volume * env * math.sin(2 * math.pi * freq * i / RATE)))
    return out


def make_sound(name, nonce=0):
    samples = []
    for freq, ms in SOUNDS[name]:
        samples += _tone(freq, ms)
    samples += [0] * (40 + nonce % 400)  # unique tail so repeats replay
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buf.getvalue()


def pick_sound(prev, cur):
    """Decide which sound to play from the change between two metric snapshots."""
    if cur.get("countdown") and cur["countdown"] != prev.get("countdown"):
        return "tick"
    if cur.get("phase") == "tracking" and prev.get("phase") == "countdown":
        return "go"
    if cur.get("sets_completed", 0) > prev.get("sets_completed", 0):
        return "set"
    if cur.get("rejected_reps", 0) > prev.get("rejected_reps", 0):
        return "nope"
    if cur.get("reps", 0) > prev.get("reps", 0):
        return "good" if cur.get("good_reps", 0) > prev.get("good_reps", 0) else "bad"
    return None
