import math

from core.base_exercise import BaseExercise


class BicepsCurlDetector(BaseExercise):
    UP_THRESHOLD = 50
    DOWN_THRESHOLD = 160
    ELBOW_DRIFT_TOLERANCE = 0.06
    SWING_THRESHOLD = 15

    SWINGING = "Swinging torso"
    ELBOW_DRIFT = "Elbow drifting forward"

    def _process(self, landmarks):
        s = self.pick_side(landmarks, "elbow")
        elbow_angle = self.smooth("elbow", self.angle(landmarks, s["shoulder"], s["elbow"], s["wrist"]))

        elbow_drift = abs(landmarks[s["elbow"]].x - landmarks[s["shoulder"]].x)
        shoulder_status = "STABLE" if elbow_drift <= self.ELBOW_DRIFT_TOLERANCE else "ELBOW DRIFTING"

        # Swing check needs the hips. If they're out of frame (common when standing
        # close for curls), skip it instead of guessing from off-screen points.
        if self.visible(landmarks, s["shoulder"], s["hip"]):
            dx = landmarks[s["shoulder"]].x - landmarks[s["hip"]].x
            dy = landmarks[s["shoulder"]].y - landmarks[s["hip"]].y
            torso_lean = self.smooth("torso", math.degrees(math.atan2(abs(dx), abs(dy))) if dy else 0.0)
            swing_status = "NO SWING" if torso_lean <= self.SWING_THRESHOLD else "SWINGING"
        else:
            swing_status = "N/A"

        if self.visible(landmarks, s["shoulder"], s["elbow"], s["wrist"]):
            if elbow_angle < self.UP_THRESHOLD:
                candidate = "up"
            elif elbow_angle > self.DOWN_THRESHOLD:
                candidate = "down"
            else:
                candidate = None
            previous = self.stage
            if self.debounce(candidate) == "down" and previous == "up":
                self.complete_rep()

            if self.stage == "up" or candidate is None:
                self.check(self.SWINGING, swing_status == "SWINGING")
                self.check(self.ELBOW_DRIFT, shoulder_status == "ELBOW DRIFTING")

        return {
            "elbow_angle": int(elbow_angle),
            "shoulder_status": shoulder_status,
            "swing_status": swing_status,
        }
