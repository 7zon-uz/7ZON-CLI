"""Provayderlar uchun umumiy narsalar."""

COMMAND_SCHEMA = {
    "type": "object",
    "properties": {
        "command": {"type": "string"},
        "explanation": {"type": "string"},
        "risk": {"type": "string", "enum": ["safe", "caution", "danger"]},
    },
    "required": ["command", "explanation", "risk"],
    "additionalProperties": False,
}


class AIError(Exception):
    """Foydalanuvchiga ko'rsatiladigan tushunarli xato."""
