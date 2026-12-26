import logging
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from sqlalchemy.exc import SQLAlchemyError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api import agent, auth, cart, orders, profile, restaurants
from app.api.dependencies import DbSession
from app.core.config import get_commerce_settings, get_settings
from app.database.session import check_database
from app.mcp_server.transport import McpEndpoint
from app.services.errors import ServiceError

logger = logging.getLogger("twiggy")


def create_app() -> FastAPI:
    settings = get_settings()  # Fail at startup if configuration is missing.
    get_commerce_settings()
    mcp = McpEndpoint(settings)
    app = FastAPI(title="Twiggy Commerce API", version="0.5.0", lifespan=mcp.lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list,
                       allow_methods=["*"], allow_headers=["Authorization", "Content-Type", "Mcp-Protocol-Version",
                                      "Mcp-Method", "Mcp-Name"])

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # The default handler echoes the input, which may include a password.
        errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)

    @app.exception_handler(ServiceError)
    async def service_error(request: Request, exc: ServiceError) -> JSONResponse:
        body = {"detail": exc.detail}
        if exc.code:
            body["code"] = exc.code
        if exc.context:
            body["context"] = exc.context
        return JSONResponse(body, status_code=exc.status_code)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.error("Database error: %s", type(exc).__name__)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    @app.get("/health")
    def health(session: DbSession) -> dict[str, str]:
        check_database(session)
        return {"status": "ok"}

    app.include_router(auth.router)
    app.include_router(profile.router)
    app.include_router(restaurants.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    app.include_router(agent.router)
    mcp.install(app)  # POST /mcp

    web = Path(__file__).resolve().parents[2] / "apps/web/dist"
    app.mount("/assets", StaticFiles(directory=web / "assets", check_dir=False), name="assets")

    @app.get("/", include_in_schema=False)
    @app.get("/genie", include_in_schema=False)
    def storefront() -> FileResponse:
        if not (web / "index.html").is_file():
            raise HTTPException(503, "Frontend not built: run npm run build in apps/web")
        return FileResponse(web / "index.html", headers={"Content-Security-Policy":
                            "default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                            "font-src 'self' https://fonts.gstatic.com; frame-ancestors 'none'"})

    @app.get("/mcp", include_in_schema=False)
    def mcp_get_not_allowed() -> Response:
        return Response(status_code=405, headers={"Allow": "POST"})

    @app.api_route("/mcp/{rest:path}", methods=["GET", "POST"], include_in_schema=False)
    def no_mcp_subpath(rest: str) -> None:
        raise HTTPException(404)

    @app.get("/{path:path}", include_in_schema=False)
    async def static_or_spa(path: str):
        root = web.resolve()
        file_path = (root / path).resolve()
        if file_path.is_relative_to(root) and file_path.is_file():
            return FileResponse(file_path)
        return FileResponse(web / "index.html", headers={"Content-Security-Policy":
                            "default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                            "font-src 'self' https://fonts.gstatic.com; frame-ancestors 'none'"})
    return app


app = create_app()
