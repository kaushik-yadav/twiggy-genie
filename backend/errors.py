class TwiggyError(Exception):
    """A rule was broken. The code is stable, the message is safe to show to users."""

    def __init__(self, code: str, message: str, status: int = 400, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details or {}
