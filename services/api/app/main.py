import os
import logging
import time
import json
from uuid import uuid4
import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from . import market, trade, community, safety
from .limits import RequestLimits

app = FastAPI(title="MandiMitra", version="1.0")
app.add_middleware(RequestLimits)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("WEB_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)
for router in (market.router, trade.router, community.router, safety.router):
    app.include_router(router, prefix="/api/v1")


def error(request, status, message):
    code = {
        401: "UNAUTHENTICATED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMITED",
        503: "DEPENDENCY_UNAVAILABLE",
    }.get(status, "REQUEST_ERROR")
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": message,
                "request_id": request.state.request_id,
            }
        },
        status_code=status,
    )


@app.middleware("http")
async def request_context(request: Request, call_next):
    request.state.request_id = str(uuid4())
    start = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        response = error(request, 500, "Request failed")
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["Cache-Control"] = "no-store"
    route = request.scope.get("route")
    logging.getLogger("uvicorn.error").info(
        json.dumps(
            {
                "request_id": request.state.request_id,
                "method": request.method,
                "route": getattr(route, "path", "unmatched"),
                "http_status": response.status_code,
                "duration_ms": round((time.monotonic() - start) * 1000, 2),
            }
        )
    )
    return response


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return error(request, exc.status_code, exc.detail)


@app.exception_handler(RequestValidationError)
async def validation(request, exc):
    return error(request, 422, "One or more fields are invalid")


@app.exception_handler(psycopg.Error)
async def database_error(request, exc):
    if isinstance(exc, psycopg.errors.InsufficientPrivilege):
        return error(request, 403, "Permission denied")
    if isinstance(exc, psycopg.IntegrityError):
        return error(request, 409, "Record conflicts with current data")
    return error(request, 503, "Database operation unavailable")


@app.get("/health/live")
def live():
    return {"status": "running"}
