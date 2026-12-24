MAX_LISTED_PROBLEMS = 20


class TwiggyError(Exception):
    """A rule was broken. The code is stable, the message is safe to show to users."""

    def __init__(self, code: str, message: str, status: int = 400, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details or {}


def error_body(code: str, message: str, details: dict | list) -> dict:
    """The one error shape shared by REST and MCP."""
    return {"error": {"code": code, "message": message, "details": details}}


def invalid_input_body(problems: list[dict], message: str = "Some fields are invalid.") -> dict:
    """Name the bad fields without echoing their values, which may include a password."""
    fields = []
    for problem in problems[:MAX_LISTED_PROBLEMS]:
        location = ".".join(str(part) for part in problem["loc"])
        fields.append({"field": location, "message": problem["msg"]})
    return error_body("INVALID_INPUT", message, fields)
