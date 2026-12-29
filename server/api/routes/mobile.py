"""Mount under /api; authentication is ordinary web JWT, never an MCP token."""
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from planner_core.database.models import UserAccount
from server.api.deps import get_current_user, get_db
from server.mcp.facts_v2 import McpTrainingDetail
from server.schemas.mobile import MobileActivitiesRead, MobileSeries, MobileTraining
from server.services import mobile_read_service

router = APIRouter(prefix='/mobile', tags=['mobile'])


def _read_headers(response: Response) -> None:
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Facts-Collected-At'] = datetime.now(timezone.utc).isoformat()
    response.headers['X-Facts-Collection-Basis'] = 'STORED_FACTS_READ_NOT_SYNC_PROOF'


@router.get('/training', response_model=MobileTraining)
def training(response: Response, days: int | None = Query(None, ge=1, le=28),
             start_date: date | None = None, end_date: date | None = None,
             limit: int = Query(20, ge=1, le=20), cursor: str | None = Query(None, min_length=1, max_length=2048),
             db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user)):
    _read_headers(response)
    return mobile_read_service.read_training(db, current_user.id, days=days, start_date=start_date,
                                            end_date=end_date, limit=limit, cursor=cursor)


@router.get('/training/detail', response_model=McpTrainingDetail)
def training_detail(response: Response, record_ref: str = Query(..., min_length=1, max_length=64),
                    activity_ref: str | None = Query(None, min_length=1, max_length=64),
                    db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user)):
    _read_headers(response)
    return mobile_read_service.read_training_detail(db, current_user.id, record_ref, activity_ref)


@router.get('/series', response_model=MobileSeries)
def series(response: Response, start_date: date, end_date: date,
           db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user)):
    _read_headers(response)
    return mobile_read_service.read_series(db, current_user.id, start_date, end_date)


@router.get('/activities', response_model=MobileActivitiesRead)
def activities(response: Response, days: int | None = Query(None, ge=1, le=90),
               start_date: date | None = None, end_date: date | None = None,
               limit: int = Query(100, ge=1, le=200),
               db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user)):
    _read_headers(response)
    return mobile_read_service.read_activities(
        db, current_user.id, days=days, start_date=start_date, end_date=end_date, limit=limit
    )
