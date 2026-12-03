from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from planner_core.config import get_settings
from planner_core.database.models import UserAccount
from server.api.deps import get_current_user, get_db
from server.common.exceptions import NotFoundError
from server.services.activity_query_service import ActivityQuery, StoredActivityPage, read_activity_page

router = APIRouter(prefix='/training-intelligence', tags=['training intelligence'])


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
