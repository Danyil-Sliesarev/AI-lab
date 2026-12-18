from contextlib import asynccontextmanager
from hmac import compare_digest
from pathlib import Path
from uuid import uuid4
import sqlite3
from fastapi import FastAPI, Request, Header
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from .models import ERRORS, ErrorBody, Issue, Result, ServiceError, Ticket
from .settings import Settings
from .provider import build
from .service import Service
from .storage import Storage
from .telemetry import Telemetry

def create_app(settings=None, store=None, provider=None):
    settings = settings or Settings()
    store = store or Storage(settings.db_path)
    log = Telemetry(settings.log_file)
    service = Service(settings, provider or build(settings), store, log)
    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            service.gateway.close()

    api = FastAPI(title="ІТ-підтримка коледжу", version="1.0", lifespan=lifespan)
    api.state.service = service
    if settings.cors_origin:
        api.add_middleware(CORSMiddleware, allow_origins=[settings.cors_origin],
                           allow_methods=["GET","POST"], allow_headers=["Content-Type","X-Access-Token"])

    def error(request, kind):
        status, message, retryable = ERRORS[kind]
        rid = request.state.request_id
        log.event(rid, "error", kind=kind, status=status)
        headers = {"X-Request-ID": rid}
        if kind in {"user_limit","busy","budget"}:
            headers["Retry-After"] = str(60 if kind=="user_limit" else 86400 if kind=="budget" else 2)
        return JSONResponse(ErrorBody(error=Issue(kind=kind, message=message, retryable=retryable,
                                  request_id=rid)).model_dump(), status, headers=headers)

    @api.middleware("http")
    async def identify(request, call_next):
        request.state.request_id = uuid4().hex
        if request.method == "POST" and len(await request.body()) > 8192:
            return error(request, "request_too_large")
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @api.exception_handler(RequestValidationError)
    async def validation(request, exc):
        return error(request, "invalid_input")

    @api.exception_handler(ServiceError)
    async def problem(request, exc):
        return error(request, exc.kind)

    @api.exception_handler(sqlite3.Error)
    async def storage_error(request, exc):
        return error(request, "storage")

    @api.exception_handler(Exception)
    async def unexpected(request, exc):
        return error(request, "internal")

    @api.get("/", include_in_schema=False)
    def frontend():
        return FileResponse(Path(__file__).parent/"static"/"index.html")

    @api.get("/api/health")
    def health():
        ok = store.healthy()
        return JSONResponse({"status":"ok" if ok else "degraded", "version":settings.app_version,
                             "mode":settings.mode, "provider":settings.provider, "model":settings.model,
                             "storage":"ok" if ok else "unavailable", "model_revision":settings.model_revision if settings.provider=="e5" else None, "template":"v1", "ai_enabled":settings.ai_enabled,
                             "extra":{"cards":"degraded" if settings.card_failure else "loaded", "breaker":service.gateway.breaker}}, 200 if ok else 503)

    @api.post("/api/triage", response_model=Result, responses={
        code: {"model":ErrorBody} for code,_,_ in ERRORS.values()
    })
    def triage(ticket: Ticket, request: Request, x_access_token: str = Header(default="")):
        if not compare_digest(x_access_token.encode(), settings.access_token.get_secret_value().encode()):
            raise ServiceError("unauthorized")
        log.event(request.state.request_id, "api", status="accepted")
        return service.triage(ticket, request.state.request_id)
    return api
