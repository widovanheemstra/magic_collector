"""Errors services raise for a request that cannot be done; the blueprint answers with ``status``."""


class ServiceError(Exception):
    """A request that cannot be done, with the HTTP status to answer and a message to show."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
