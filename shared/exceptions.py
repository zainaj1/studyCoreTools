"""Errors safe to return to a tool caller, without storage or credential details."""


class ToolError(Exception):
    def __init__(self, code: str, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class NotFound(ToolError):
    def __init__(self):
        super().__init__("not_found", "The requested artifact does not exist")


def too_large() -> ToolError:
    return ToolError(
        "size_limit", "Content exceeds the configured size limit; nothing was truncated"
    )
