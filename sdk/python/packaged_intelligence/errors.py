class PIError(Exception):
    """Base error for the PackagedIntelligence SDK."""


class HostUnavailable(PIError):
    """The local model host could not be found, installed or started."""


class RequestFailed(PIError):
    """The host answered with an error."""

    def __init__(self, status, message):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.message = message
