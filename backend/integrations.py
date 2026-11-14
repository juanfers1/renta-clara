"""Capability boundary for later optional providers. No document ever leaves this MVP."""
from typing import Protocol


class ContextAssistant(Protocol):
    def suggest_questions(self, confirmed_context: dict) -> list[str]: ...


class UnconfiguredAssistant:
    enabled = False

    def suggest_questions(self, confirmed_context: dict) -> list[str]:
        # Disabled, not a fabricated model answer or a legal determination.
        return []


assistant: ContextAssistant = UnconfiguredAssistant()
