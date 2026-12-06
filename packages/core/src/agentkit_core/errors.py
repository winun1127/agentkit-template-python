from typing import Literal

# Error codes every adapter (CLI, local MCP, remote MCP) can map to its own output.
# Add codes here instead of raising bare exceptions from operations.
AgentkitErrorCode = Literal[
    "MISSING_CREDENTIALS",
    "INVALID_INPUT",
    "UPSTREAM_ERROR",
    "UNEXPECTED_RESPONSE",
]


class AgentkitError(Exception):
    def __init__(self, code: AgentkitErrorCode, message: str, *, status: int | None = None):
        super().__init__(message)
        self.code: AgentkitErrorCode = code
        self.message = message
        self.status = status


def format_error(error: BaseException) -> str:
    """Human-readable message for any exception. Adapters use this for output."""
    if isinstance(error, AgentkitError):
        return f"[{error.code}] {error.message}"
    return str(error) or type(error).__name__
