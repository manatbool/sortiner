from fastapi import APIRouter, Depends

from app.repositories import Repositories
from app.routes.orders import floor
from app.routes.shifts import get_repositories
from app.services import orders

router = APIRouter(prefix="/lasers", dependencies=[Depends(floor)])


@router.get("/status")
async def status(repos: Repositories = Depends(get_repositories)):
    return await orders.laser_status(repos)
