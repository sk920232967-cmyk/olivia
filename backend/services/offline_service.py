"""
Offline fallback conversation generator.
"""

from datetime import datetime
import re
from backend.core.math_eval import try_evaluate_math

def generate_offline_reply(message: str, history: list) -> str:
    """Generate intelligent offline responses based on queries and math."""
    lower = message.lower().strip()

    math_result = try_evaluate_math(message)
    if math_result is not None:
        return f"The result is **{math_result}**."

    if re.search(r"\b(hi|hello|hey|good morning|good evening)\b", lower):
        return "Hello! I'm **Olivia AI**. How can I help you today?"

    if re.search(r"\b(who are you|your name|what are you)\b", lower):
        return "I'm **Olivia AI**, your AI assistant. Currently, I'm running in offline mode."

    if re.search(r"\b(help|what can you do|commands)\b", lower):
        return (
            "I can help with basic mathematics, greetings "
            "and date/time information in offline mode. "
            "Configure your Gemini API key to unlock AI conversations."
        )

    if re.search(r"\b(time|date|day today)\b", lower):
        now = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
        return f"It is currently **{now}**."

    if re.search(r"\b(thank|thanks|thx)\b", lower):
        return "You're welcome! Let me know if you need anything else."

    if re.search(r"\b(bye|goodbye|see you)\b", lower):
        return "Goodbye! Have a great day."

    return (
        "**Olivia AI is currently in offline mode.**\n\n"
        "Please configure your GEMINI_API_KEY in the .env file "
        "to enable full AI conversations."
    )
