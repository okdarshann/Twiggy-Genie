"""Streamable HTTP endpoint at exactly /mcp, with Host/Origin and bearer-token checks.

The server is stateless: no MCP session exists that one user could create and another reuse.
The verified user ID travels in the ASGI scope of its own request, never in a global.
"""
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI
from mcp.server.transport_security import TransportSecurityMiddleware, TransportSecuritySettings
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.types import Receive, Scope, Send

from app.core.config import Settings
from app.core.security import InvalidToken
from app.database.session import get_session_factory
from app.mcp_server.tools import USER_ID_KEY, build_server
from app.services.auth import authenticate_token

logger = logging.getLogger("twiggy.mcp")
MAX_BODY_BYTES = 64 * 1024
_LOCAL_HOSTS = ["localhost", "127.0.0.1", "localhost:*", "127.0.0.1:*", "[::1]:*"]
_LOCAL_ORIGINS = ["http://localhost:*", "http://127.0.0.1:*", "http://[::1]:*"]


def _split(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def security_settings(settings: Settings) -> TransportSecuritySettings:
    production = settings.app_env.strip().lower() == "production"
    public = urlsplit(settings.mcp_public_url)
    hosts = _split(settings.mcp_allowed_hosts)
    origins = _split(settings.mcp_allowed_origins)
    if any(v == "*" for v in hosts + origins):
        raise ValueError("MCP allowed hosts and origins must be explicit, not '*'")
    if production and (public.scheme != "https" or not public.netloc):
        raise ValueError("MCP_PUBLIC_URL must be an https URL in production")
    if public.netloc:
        hosts.append(public.netloc)
        origins.append(f"{public.scheme}://{public.netloc}")
    if not production:
        hosts += _LOCAL_HOSTS
        origins += _LOCAL_ORIGINS
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=hosts, allowed_origins=origins)


def _verify(token: str) -> uuid.UUID:
    with get_session_factory()() as session:
        return authenticate_token(session, token).id


def _unauthorized(code: str, message: str) -> JSONResponse:
    challenge = "Bearer" if code == "UNAUTHORIZED" else 'Bearer error="invalid_token"'
    return JSONResponse({"code": code, "detail": message}, status_code=401,
                        headers={"WWW-Authenticate": challenge})


class McpEndpoint:
    """One per application instance (the SDK session manager can only be run once)."""

    def __init__(self, settings: Settings) -> None:
        self._app: FastAPI | None = None
        security = security_settings(settings)
        self._security = TransportSecurityMiddleware(security)
        self.server = build_server(self._provide)
        self.server.streamable_http_app(  # Creates server.session_manager.
            stateless_http=True, json_response=True, transport_security=security,
            max_request_body_size=MAX_BODY_BYTES)

    def _provide(self, dependency):
        """Same clock and settings as REST, including FastAPI dependency overrides."""
        assert self._app is not None
        return self._app.dependency_overrides.get(dependency, dependency)()

    def install(self, app: FastAPI) -> None:
        self._app = app
        # A plain route, not a mount: the path stays exactly /mcp with no redirect.
        app.router.routes.append(Route("/mcp", endpoint=self, methods=["POST"]))

    @asynccontextmanager
    async def lifespan(self, app: FastAPI) -> AsyncIterator[None]:
        async with self.server.session_manager.run():
            yield

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope)
        # Host (421) and Origin (403) first; the SDK checks Content-Type afterwards.
        refusal = await self._security.validate_request(request, is_post=False)
        if refusal is None:
            refusal = await self._authenticate(request)
        if refusal is not None:
            await refusal(scope, receive, send)
            return
        await self.server.session_manager.handle_request(scope, receive, send)

    async def _authenticate(self, request: Request) -> JSONResponse | None:
        headers = request.headers.getlist("authorization")
        if not headers:
            return _unauthorized("UNAUTHORIZED", "A bearer token is required")
        scheme, _, token = headers[0].partition(" ")
        if len(headers) != 1 or scheme.lower() != "bearer" or not token.strip():
            return _unauthorized("INVALID_TOKEN", "Malformed Authorization header")
        try:
            request.scope[USER_ID_KEY] = await run_in_threadpool(_verify, token.strip())
        except InvalidToken:
            return _unauthorized("INVALID_TOKEN", "Invalid or expired token")
        except SQLAlchemyError as exc:
            logger.error("Database error during authentication: %s", type(exc).__name__)
            return JSONResponse({"detail": "Internal server error"}, status_code=500)
        return None
