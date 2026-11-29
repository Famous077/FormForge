import logging

from services.config.workout_config import PROMPT

logger = logging.getLogger(__name__)

MODEL = "llama-3.3-70b-versatile"
MAX_HISTORY = 10

# Used when the LLM is unavailable (no API key, network error, rate limit).
FALLBACK_CUES = {
    "workout_started": "Alright, let's go. Nice and controlled.",
    "set_completed": "Set done. Grab a breather before the next one.",
    "workout_completed": "That's the whole workout. Nice job today.",
    "no_pose_detected": "I can't see you. Step back into the frame.",
}


def clean_text(text):
    """Keep spoken cues plain: swap dashes for commas and tidy spaces."""
    for dash in ("—", "–", " - "):
        text = text.replace(dash, ", ")
    return " ".join(text.replace(" ,", ",").replace(",,", ",").split())


class LLMCoach:
    def __init__(self, groq_client):
        self.client = groq_client
        self.history = []
        self.system_prompt = PROMPT

    @staticmethod
    def fallback(event, issue):
        if event == "workout_ended_early":
            return f"{issue} Finish them next time." if issue else "You stopped early. Some sets are still left."
        if issue and event == "ongoing_form_check":
            return issue.replace("The user's", "Your").replace("The user is", "You are").replace("the user", "you")
        return FALLBACK_CUES.get(event, "Looking good, keep going.")

    def give_feedback(self, event, issue):
        prompt = f"Event: {event}"
        if issue:
            prompt += f" Form Issue: {issue}"

        if self.client is None:
            return self.fallback(event, issue)

        user_msg = {"role": "user", "content": prompt}
        messages = [
            {"role": "system", "content": self.system_prompt},
            *self.history[-MAX_HISTORY:],
            user_msg,
        ]

        try:
            response = self.client.chat.completions.create(
                model=MODEL,
                messages=messages,
                temperature=0.4,
                max_tokens=60,
                timeout=8,
            )
            text = clean_text(response.choices[0].message.content.strip().strip('"'))
        except Exception:
            logger.exception("LLM coach request failed; using fallback cue")
            return self.fallback(event, issue)

        self.history.extend([user_msg, {"role": "assistant", "content": text}])
        self.history = self.history[-MAX_HISTORY:]
        return text
