import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import close_database, get_database
from app.repositories import Repositories
from app.routes import areas, auth, health, lasers, orders, roles, roll_call, shifts, staff
from app.services.auth import signing_secret
from app.services.directory import InvalidFilter

logger = logging.getLogger("sortiner")
settings = get_settings()
# Refuses to start outside development without a strong secret.
signing_secret(settings)


async def prepare_database() -> None:
    """Safe to repeat. A failed step is logged and does not stop the app."""
    steps = (
        ("attendance", "ensure_indexes"),
        ("login_attempts", "ensure_indexes"),
        ("login_attempts", "backfill_expiry"),
        ("orders", "ensure_indexes"),
    )
    for name, action in steps:
        try:
            repos = Repositories.from_db(get_database())
            await getattr(getattr(repos, name), action)()
        except Exception as exc:
            logger.error("Database setup step failed: %s", type(exc).__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await prepare_database()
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
api.include_router(roll_call.router)
api.include_router(orders.router)
api.include_router(orders.skid_router)
api.include_router(lasers.router)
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
