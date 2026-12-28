import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import close_database
from app.routes import health, shifts

logger = logging.getLogger("sortiner")
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    close_database()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

api = APIRouter(prefix="/api")
api.include_router(health.router)
api.include_router(shifts.router)
app.include_router(api)


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, __: RequestValidationError):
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
    allow_methods=["GET"],
    allow_headers=["*"],
)
