from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.dashboard import DashboardStatsResponse, FollowUpsResponse
from app.services.career_service import CareerService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def get_career_service(db: Session = Depends(get_db)) -> CareerService:
    return CareerService(db)


@router.get("/stats", response_model=DashboardStatsResponse)
def get_dashboard_stats(
    service: CareerService = Depends(get_career_service),
) -> DashboardStatsResponse:
    return service.get_dashboard_stats()


@router.get("/follow-ups", response_model=FollowUpsResponse)
def get_follow_ups(
    service: CareerService = Depends(get_career_service),
) -> FollowUpsResponse:
    return service.get_follow_ups()
