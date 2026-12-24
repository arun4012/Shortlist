from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.job_application import ApplicationStatus
from app.schemas.job_application import (
    JobApplicationCreate,
    JobApplicationDetailRead,
    JobApplicationListResponse,
    JobApplicationUpdate,
)
from app.services.career_service import CareerService

router = APIRouter(prefix="/jobs", tags=["jobs"])


def get_career_service(db: Session = Depends(get_db)) -> CareerService:
    return CareerService(db)


@router.get(
    "",
    response_model=JobApplicationListResponse,
)
def list_jobs(
    search: Optional[str] = Query(default=None, max_length=200),
    status_filter: Optional[ApplicationStatus] = Query(default=None, alias="status"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    service: CareerService = Depends(get_career_service),
) -> JobApplicationListResponse:
    items, total = service.list_jobs(
        search=search,
        status=status_filter,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return JobApplicationListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "",
    response_model=JobApplicationDetailRead,
    status_code=status.HTTP_201_CREATED,
)
def create_job(
    payload: JobApplicationCreate,
    service: CareerService = Depends(get_career_service),
) -> JobApplicationDetailRead:
    return service.create_job(payload)


@router.get(
    "/{job_id}",
    response_model=JobApplicationDetailRead,
)
def get_job(
    job_id: int,
    service: CareerService = Depends(get_career_service),
) -> JobApplicationDetailRead:
    job = service.get_job(job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job application not found",
        )
    return job


@router.put(
    "/{job_id}",
    response_model=JobApplicationDetailRead,
)
def update_job(
    job_id: int,
    payload: JobApplicationUpdate,
    service: CareerService = Depends(get_career_service),
) -> JobApplicationDetailRead:
    job = service.update_job(job_id, payload)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job application not found",
        )
    return job


@router.delete(
    "/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_job(
    job_id: int,
    service: CareerService = Depends(get_career_service),
) -> Response:
    deleted = service.delete_job(job_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job application not found",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
