from core.base_exercise import BaseExercise


class PushUpDetector(BaseExercise):
    DOWN_THRESHOLD = 90
    UP_THRESHOLD = 160
    HIP_SAG_TOLERANCE = 0.08

    BODY_BENT = "Body not straight"
    HIPS_SAGGING = "Hips sagging"
    HIPS_PIKED = "Hips piked up"

    def _process(self, landmarks):
        s = self.pick_side(landmarks, "elbow")
        elbow_angle = self.smooth("elbow", self.angle(landmarks, s["shoulder"], s["elbow"], s["wrist"]))
        body_angle = self.smooth("body", self.angle(landmarks, s["shoulder"], s["hip"], s["ankle"]))

        expected_hip_y = (landmarks[s["shoulder"]].y + landmarks[s["ankle"]].y) / 2
        hip_deviation = landmarks[s["hip"]].y - expected_hip_y

        if body_angle > 160:
            body_alignment = "Straight"
        elif body_angle > 140:
            body_alignment = "Slight Bend"
        else:
            body_alignment = "Poor Form"

        if abs(hip_deviation) <= self.HIP_SAG_TOLERANCE:
            hip_status = "LEVEL"
        elif hip_deviation > 0:
            hip_status = "SAGGING"
        else:
            hip_status = "PIKED UP"

        if self.visible(landmarks, s["shoulder"], s["elbow"], s["wrist"], s["hip"]):
            if elbow_angle < self.DOWN_THRESHOLD:
                candidate = "down"
            elif elbow_angle > self.UP_THRESHOLD:
                candidate = "up"
            else:
                candidate = None
            previous = self.stage
            if self.debounce(candidate) == "up" and previous == "down":
                self.complete_rep()

            if self.stage == "down" or candidate is None:
                self.check(self.BODY_BENT, body_alignment == "Poor Form")
                self.check(self.HIPS_SAGGING, hip_status == "SAGGING")
                self.check(self.HIPS_PIKED, hip_status == "PIKED UP")

        return {
            "elbow_angle": int(elbow_angle),
            "body_alignment": body_alignment,
            "hip_status": hip_status,
        }
