from core.base_exercise import L_HIP, L_SHOULDER, R_HIP, R_SHOULDER, SIDES, BaseExercise


class LungesDetector(BaseExercise):
    DOWN_THRESHOLD = 100
    UP_THRESHOLD = 160
    BALANCE_TOLERANCE = 0.10

    OFF_BALANCE = "Losing balance"

    def _process(self, landmarks):
        knee = {
            side: self.angle(landmarks, j["hip"], j["knee"], j["ankle"])
            for side, j in SIDES.items()
        }
        # the front leg is the one bending more
        s = SIDES["left"] if knee["left"] <= knee["right"] else SIDES["right"]
        front_knee_angle = self.smooth("knee", min(knee.values()))
        torso_angle = self.smooth("torso", self.angle(landmarks, s["shoulder"], s["hip"], s["knee"]))

        shoulder_mid_x = (landmarks[L_SHOULDER].x + landmarks[R_SHOULDER].x) / 2
        hip_mid_x = (landmarks[L_HIP].x + landmarks[R_HIP].x) / 2
        balance_status = "BALANCED" if abs(shoulder_mid_x - hip_mid_x) <= self.BALANCE_TOLERANCE else "OFF BALANCE"

        if self.visible(landmarks, s["hip"], s["knee"], s["ankle"]):
            if front_knee_angle < self.DOWN_THRESHOLD:
                candidate = "down"
            elif front_knee_angle > self.UP_THRESHOLD:
                candidate = "up"
            else:
                candidate = None
            previous = self.stage
            if self.debounce(candidate) == "up" and previous == "down":
                self.complete_rep()

            if self.stage == "down" or candidate is None:
                self.check(self.OFF_BALANCE, balance_status == "OFF BALANCE")

        return {
            "front_knee_angle": int(front_knee_angle),
            "torso_angle": int(torso_angle),
            "balance_status": balance_status,
        }
