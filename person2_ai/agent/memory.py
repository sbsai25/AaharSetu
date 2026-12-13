
from datetime import datetime
from typing import Any


class AgentMemory:
    """Stores context and events for one AaharSetu session."""

    def __init__(self, max_events: int = 100):
        self.context: dict[str, Any] = {}
        self.events: list[dict] = []
        self.max_events = max_events

    def remember(self, key: str, value: Any) -> None:
        """Store or update a piece of session context."""

        if not key:
            raise ValueError("Memory key cannot be empty")

        self.context[key] = value

        self.add_event(
            event_type="memory_updated",
            details={"key": key},
        )

    def recall(self, key: str, default: Any = None) -> Any:
        """Retrieve a stored value."""

        return self.context.get(key, default)

    def add_event(
        self,
        event_type: str,
        details: dict | None = None,
    ) -> None:
        """Record an event in the session history."""

        event = {
            "event_type": event_type,
            "details": details or {},
            "timestamp": datetime.now().isoformat(),
        }

        self.events.append(event)

        if len(self.events) > self.max_events:
            self.events.pop(0)

    def get_events(self) -> list[dict]:
        """Return a copy of the event history."""

        return self.events.copy()

    def get_context(self) -> dict:
        """Return a copy of the current session context."""

        return self.context.copy()

    def clear(self) -> None:
        """Clear all session memory."""

        self.context.clear()
        self.events.clear()
