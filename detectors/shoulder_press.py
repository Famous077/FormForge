from core.base_exercise import BaseExercise


class ShoulderPressDetector(BaseExercise):
    UP_THRESHOLD = 160
    DOWN_THRESHOLD = 90

    BACK_ARCH = "Excessive back arch"

    def _process(self, landmarks):
        s = self.pick_side(landmarks, "elbow")
        elbow_angle = self.smooth("elbow", self.angle(landmarks, s["shoulder"], s["elbow"], s["wrist"]))

        if elbow_angle >= self.UP_THRESHOLD:
            extension_status = "FULL EXTENSION"
        elif elbow_angle >= 130:
            extension_status = "NEARLY EXTENDED"
        elif elbow_angle >= self.DOWN_THRESHOLD:
            extension_status = "PRESSING"
        else:
            extension_status = "START POSITION"

        # Back-arch check needs hips and knees. Skip it if they're out of frame
        # rather than judging posture from guessed, off-screen points.
        if self.visible(landmarks, s["shoulder"], s["hip"], s["knee"]):
            back_angle = self.smooth("back", self.angle(landmarks, s["shoulder"], s["hip"], s["knee"]))
            if back_angle >= 160:
                back_arch_status = "Neutral"
            elif back_angle >= 140:
                back_arch_status = "Slight Arch"
            else:
                back_arch_status = "Excessive Arch"
        else:
            back_arch_status = "N/A"

        if self.visible(landmarks, s["shoulder"], s["elbow"], s["wrist"]):
            if elbow_angle > self.UP_THRESHOLD:
                candidate = "up"
            elif elbow_angle < self.DOWN_THRESHOLD:
                candidate = "down"
            else:
                candidate = None
            previous = self.stage
            # a rep = press up to lockout then return to the start position
            if self.debounce(candidate) == "down" and previous == "up":
                self.complete_rep()

            if self.stage == "up" or candidate is None:
                self.check(self.BACK_ARCH, back_arch_status == "Excessive Arch")

        return {
            "elbow_angle": int(elbow_angle),
            "extension_status": extension_status,
            "back_arch_status": back_arch_status,
        }
