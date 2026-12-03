from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from planner_core.config import get_settings
from planner_core.database.models import UserAccount
from server.api.deps import get_current_user, get_db
from server.common.exceptions import BadRequestError, NotFoundError
from server.mcp.errors import McpErrorCode, McpSafeError
from server.mcp.facts_v2 import read_training_detail
from server.schemas.workout_intelligence import WorkoutEvaluation
from server.services.activity_query_service import ActivityQuery, StoredActivityPage, read_activity_page
from server.services.workout_intelligence_service import evaluate_detail
from server.services import workout_library_service as library
from server.schemas.workout_library import TemplatePage, TemplateRead
from server.services.runner_intelligence_service import RunnerIntelligence, runner_intelligence

router = APIRouter(prefix='/training-intelligence', tags=['training intelligence'])


def require_library():
    if not get_settings().mcp_training_management_enabled:
        raise NotFoundError('Workout library is disabled.', error_code='NOT_FOUND')


@router.get('/workout-templates', response_model=TemplatePage, dependencies=[Depends(require_library)])
def workout_templates(response: Response, limit: int = Query(20, ge=1, le=30),
                      before_id: int | None = Query(None, gt=0), archived: bool = False,
                      db: Session = Depends(get_db), user: UserAccount = Depends(get_current_user)):
    response.headers['Cache-Control'] = 'no-store'
    return library.list_templates(db, user.id, limit, before_id, archived)


@router.get('/workout-templates/{template_id}', response_model=TemplateRead, dependencies=[Depends(require_library)])
def workout_template(template_id: int, response: Response, db: Session = Depends(get_db), user: UserAccount = Depends(get_current_user)):
    response.headers['Cache-Control'] = 'no-store'
    return library.read_template(db, user.id, template_id)


@router.get('/scheduled-workouts/{workout_id}', dependencies=[Depends(require_library)])
def scheduled_workout(workout_id: int, response: Response, db: Session = Depends(get_db), user: UserAccount = Depends(get_current_user)):
    response.headers['Cache-Control'] = 'no-store'
    return library.read_scheduled_workout(db, user.id, workout_id)


@router.get('/runner', response_model=RunnerIntelligence)
def runner(response: Response, as_of: date | None = None,
           db: Session = Depends(get_db), user: UserAccount = Depends(get_current_user)):
    if not get_settings().mcp_training_intelligence_enabled:
        raise NotFoundError('Training intelligence is disabled.', error_code='NOT_FOUND')
    response.headers['Cache-Control'] = 'no-store'
    return runner_intelligence(db, user.id, as_of=as_of, recovery_authorized=True)


class ActivitySearch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    query: ActivityQuery
    cursor: Annotated[str | None, Field(max_length=1024)] = None


@router.post('/activities/query', response_model=StoredActivityPage)
def query_activities(payload: ActivitySearch, response: Response, db: Session = Depends(get_db),
                     user: UserAccount = Depends(get_current_user)):
    """Complex authenticated search via POST; this request does not enqueue work or write."""
    if not get_settings().mcp_training_intelligence_enabled:
        raise NotFoundError('Training intelligence is disabled.', error_code='NOT_FOUND')
    response.headers['Cache-Control'] = 'no-store'
    return read_activity_page(db, user.id, payload.query, payload.cursor)


@router.get('/workout-evaluation', response_model=WorkoutEvaluation)
def workout_evaluation(record_ref: str, response: Response, activity_ref: str | None = None,
                       db: Session = Depends(get_db), user: UserAccount = Depends(get_current_user)):
    if not get_settings().mcp_training_intelligence_enabled:
        raise NotFoundError('Training intelligence is disabled.', error_code='NOT_FOUND')
    response.headers['Cache-Control'] = 'no-store'
    try:
        return evaluate_detail(read_training_detail(db, user.id, record_ref, activity_ref).model_dump(mode='json'))
    except McpSafeError as exc:
        if exc.code == McpErrorCode.RESOURCE_NOT_FOUND:
            raise NotFoundError('Workout evidence was not found.', error_code=exc.code.value) from None
        raise BadRequestError('Workout evidence is unavailable or invalid.', error_code=exc.code.value) from None
