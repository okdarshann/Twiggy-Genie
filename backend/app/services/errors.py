"""Domain errors. REST maps them to status codes; MCP tools can reuse them later."""
from typing import Any


class ServiceError(Exception):
    status_code = 400

    def __init__(self, detail: str, *, code: str | None = None,
                 context: dict[str, Any] | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.context = context


class Forbidden(ServiceError):
    status_code = 403


class NotFound(ServiceError):
    status_code = 404


class Conflict(ServiceError):
    status_code = 409


class InvalidRequest(ServiceError):
    status_code = 422
