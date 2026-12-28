import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import close_database
from app.routes import areas, auth, health, roles, shifts, staff
from app.services.auth import signing_secret
from app.services.directory import InvalidFilter

logger = logging.getLogger("sortiner")
settings = get_settings()
# Refuses to start outside development without a strong secret.
signing_secret(settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    close_database()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

api = APIRouter(prefix="/api")
api.include_router(health.router)
api.include_router(shifts.router)
api.include_router(auth.router)
api.include_router(areas.router)
api.include_router(roles.router)
api.include_router(staff.router)
app.include_router(api)


@app.exception_handler(RequestValidationError)
@app.exception_handler(InvalidFilter)
async def invalid_request(_: Request, __: Exception):
    return JSONResponse({"detail": "Invalid request"}, status_code=422)


@app.middleware("http")
async def generic_errors(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception as exc:
        # Only the type is logged: messages can carry connection details.
        logger.error("Unhandled error: %s", type(exc).__name__)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)


# Added last so it also wraps error responses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.is_development else [o for o in settings.cors_origins if o != "*"],
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["*"],
)
