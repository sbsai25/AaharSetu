"""Pretend outside services. Every response includes "mock": True so the screen shows a MOCK badge."""


class ConnectorError(Exception):
    """The outside service failed. `status` is the HTTP-style code it 'returned'."""

    def __init__(self, status: int, message: str):
        super().__init__(f"{status}: {message}")
        self.status = status
        self.message = message
