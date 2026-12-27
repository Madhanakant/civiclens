import logging
import time

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import admin, auth, reports
from .core import AppError, get_settings, log

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def create_app() -> FastAPI:
    settings = get_settings()  # fail fast on bad configuration
    app = FastAPI(title="CivicLens API", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                       allow_methods=["*"], allow_headers=["Authorization", "Content-Type"])

    @app.middleware("http")
    async def request_log(request: Request, call_next):
        start = time.perf_counter()
        # Reject oversized bodies before they are spooled to disk.
        limit = (settings.max_image_mb * settings.max_images_per_report + 2) * 1024 * 1024
        length = request.headers.get("content-length", "0")
        if length.isdigit() and int(length) > limit:
            return error(413, "file_too_large", "The request is too large")
        response = await call_next(request)
        log.info("%s %s %s %.0fms", request.method, request.url.path, response.status_code, (time.perf_counter() - start) * 1000)
        return response

    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError):
        return error(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        first = exc.errors()[0]
        field = str(first["loc"][-1])
        return error(422, "validation_error", f"{field}: {first['msg'].removeprefix('Value error, ')}")

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        log.exception("Unhandled error")
        return error(500, "server_error", "Something went wrong on our side")

    for router in (auth.router, reports.router, admin.router):
        app.include_router(router, prefix="/api")

    @app.get("/api/health", tags=["public"])
    def health():
        return {"status": "ok"}

    return app


app = create_app()
