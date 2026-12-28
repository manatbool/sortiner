from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.config import Settings, get_settings
from app.repositories import Repositories
from app.routes.deps import signed_in
from app.routes.shifts import get_repositories
from app.services import auth

router = APIRouter(prefix="/auth")


class LoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    pin: str = Field(pattern=auth.PIN_PATTERN)
    employeeNo: str | None = Field(None, min_length=1, max_length=32)
    terminalGroup: str | None = Field(None, min_length=1, max_length=32)

    @model_validator(mode="after")
    def one_identifier(self):
        if (self.employeeNo is None) == (self.terminalGroup is None):
            raise ValueError("Send employeeNo or terminalGroup")
        return self


def client_address(request: Request, trusted_proxies: int) -> str:
    if trusted_proxies > 0:
        forwarded = ",".join(request.headers.getlist("x-forwarded-for"))
        hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
        # Only entries added by our own proxies can be trusted: count from the right.
        if len(hops) >= trusted_proxies:
            return hops[-trusted_proxies]
    return request.client.host if request.client else "unknown"


@router.post("/login")
async def login(
    body: LoginBody,
    request: Request,
    repos: Repositories = Depends(get_repositories),
    settings: Settings = Depends(get_settings),
):
    try:
        return await auth.login(
            repos,
            settings,
            body.pin,
            client_address(request, settings.trusted_proxy_count),
            employee_no=body.employeeNo,
            terminal_group=body.terminalGroup,
        )
    except auth.InvalidCredentials:
        raise HTTPException(status_code=401, detail="Invalid credentials")


@router.get("/me")
async def me(member: dict = Depends(signed_in)):
    return auth.public_staff(member)
