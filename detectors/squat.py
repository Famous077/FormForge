from core.base_exercise import BaseExercise


class SquatDetector(BaseExercise):
    DOWN_THRESHOLD = 100     # knee angle at/below = full depth
    DESCENT_THRESHOLD = 140  # knee angle below = squat started
    UP_THRESHOLD = 160       # knee angle above = standing
    LEAN_THRESHOLD = 130     # shoulder-hip-knee angle below = leaning too far

    SHALLOW = "Squat not deep enough"
    LEANING = "Leaning too far forward"

    def reset(self):
        super().reset()
        self.depth_status = "N/A"

    def _process(self, landmarks):
        s = self.pick_side(landmarks, "knee")
        knee_angle = self.smooth("knee", self.angle(landmarks, s["hip"], s["knee"], s["ankle"]))
        back_angle = self.smooth("back", self.angle(landmarks, s["shoulder"], s["hip"], s["knee"]))

        if self.visible(landmarks, s["hip"], s["knee"], s["ankle"]):
            if knee_angle < self.DOWN_THRESHOLD:
                candidate = "down"
            elif knee_angle < self.DESCENT_THRESHOLD and self.stage in (None, "up"):
                candidate = "descending"
            elif knee_angle >= self.UP_THRESHOLD:
                candidate = "up"
            else:
                candidate = None

            previous = self.stage
            new_stage = self.debounce(candidate)
            if new_stage == "down":
                self.depth_status = "GOOD DEPTH"
            elif new_stage == "descending":
                self.depth_status = "GOING DOWN"
            elif new_stage == "up":
                if previous == "down":
                    self.complete_rep()
                    self.depth_status = "GOOD DEPTH"
                elif previous == "descending":
                    self.discard_rep(self.SHALLOW)
                    self.depth_status = "TOO HIGH"
                else:
                    self.depth_status = "STANDING"

            if self.stage in ("descending", "down"):
                self.check(self.LEANING, back_angle < self.LEAN_THRESHOLD)

        return {
            "knee_angle": int(knee_angle),
            "back_angle": int(back_angle),
            "depth_status": self.depth_status,
        }
