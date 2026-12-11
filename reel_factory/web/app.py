import mimetypes
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .service import APP_ID, DashboardError, DashboardService

STATIC = Path(__file__).parent / "static"


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    submission_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    topic: str = Field(min_length=1, max_length=240)
    notes: str = Field(default="", max_length=4000)
    urls: list[str] = Field(default_factory=list, max_length=6)

    @field_validator("topic", "notes", mode="before")
    @classmethod
    def trimmed(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("urls")
    @classmethod
    def clean_urls(cls, values):
        if any(len(value) > 2048 for value in values):
            raise ValueError("Source links are too long")
        return list(dict.fromkeys(value.strip() for value in values if value.strip()))


class RetryChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")
    notes: str | None = Field(default=None, max_length=4000)
    urls: list[str] | None = Field(default=None, max_length=6)


def create_app(service=None, port=8766):
    service = service or DashboardService()
    csrf = secrets.token_urlsafe(32)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {f"http://{host}" for host in hosts}

    @asynccontextmanager
    async def lifespan(app):
        service.refresh()
        yield
        service.close()

    app = FastAPI(title="Backbench Bytes", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.service = service

    @app.middleware("http")
    async def local_requests(request: Request, call_next):
        if request.headers.get("host") not in hosts:
            return JSONResponse({"detail": "Open the local Backbench Bytes dashboard."}, status_code=403)
        origin = request.headers.get("origin")
        if origin and origin not in origins:
            return JSONResponse({"detail": "Request origin is not allowed."}, status_code=403)
        if request.method not in {"GET", "HEAD"}:
            if origin not in origins or not secrets.compare_digest(
                request.headers.get("x-csrf-token", ""), csrf
            ):
                return JSONResponse({"detail": "Refresh the dashboard before trying again."}, status_code=403)
            try:
                if int(request.headers.get("content-length", "0")) > 32768:
                    return JSONResponse(
                        {"detail": "Please shorten the topic notes and sources."}, status_code=413
                    )
            except ValueError:
                return JSONResponse({"detail": "Invalid request."}, status_code=400)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if "Cache-Control" not in response.headers:
            response.headers["Cache-Control"] = (
                "no-store" if request.url.path.startswith("/api/") else "no-cache"
            )
        return response

    @app.exception_handler(DashboardError)
    async def domain_error(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Validation errors must never echo submitted notes or credential-shaped content.
        fields = sorted({str(error["loc"][-1]) for error in exc.errors() if error["loc"]})
        return JSONResponse({"detail": "Check these fields: " + ", ".join(fields) + "."}, status_code=422)

    @app.exception_handler(Exception)
    async def unexpected_error(request, exc):
        return JSONResponse(
            {"detail": "The dashboard could not complete that action. Refresh and try again."},
            status_code=503,
        )

    @app.get("/api/health")
    def health():
        return {"app": APP_ID, "status": "ok"}

    @app.get("/api/overview")
    def overview():
        result = service.snapshot()
        result["csrf_token"] = csrf
        return result

    @app.get("/api/batches")
    def batches():
        return service.snapshot()["batches"]

    @app.get("/api/batches/{input_id}")
    def batch(input_id: str):
        item = next((b for b in service.snapshot()["batches"] if b["id"] == input_id), None)
        if item is None:
            raise HTTPException(404, "Batch not found.")
        return item

    @app.post("/api/batches", status_code=202)
    def submit(body: Submission):
        return service.submit(body)

    @app.post("/api/batches/{input_id}/retry", status_code=202)
    def retry(input_id: str, body: RetryChanges):
        return service.retry(input_id, body.model_dump(exclude_none=True))

    @app.post("/api/worker/run", status_code=202)
    def run_worker():
        service.refresh(force=True)
        return service.controller.kick()

    @app.post("/api/google/reconnect", status_code=202)
    def reconnect():
        return service.controller.reconnect()

    @app.api_route("/api/reels/{job_id}/files/{name}", methods=["GET", "HEAD"])
    def asset(job_id: str, name: str, download: bool = False):
        path, filename = service.asset(job_id, name)
        headers = (
            {"Cache-Control": "private, max-age=60"} if name == "thumbnail.png" and not download else None
        )
        return FileResponse(
            path,
            filename=filename,
            media_type=mimetypes.guess_type(name)[0],
            content_disposition_type="attachment" if download else "inline",
            headers=headers,
        )

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
