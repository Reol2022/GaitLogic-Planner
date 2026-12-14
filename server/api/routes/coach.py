from datetime import date
from uuid import UUID
from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response, status
from sqlalchemy.orm import Session
from starlette.responses import StreamingResponse

from planner_core.database.models import UserAccount
from server.api.deps import get_current_user, get_db
from server.common.response import MessageResponse
from server.schemas.coach_agent import CoachQueryRequest, CoachQueryResponse
from server.schemas.coach_conversation import (
    CoachConversationCreate,
    CoachConversationMessageCreate,
    CoachConversationMessageResult,
    CoachConversationPage,
    CoachConversationRead,
    CoachConversationTurnStatusRead,
    CoachConversationUpdate,
    CoachMessagePage,
    CoachMessageCursorPage,
    CoachHistorySearch,
)
from server.observability.factory import get_configured_tracer
from server.services.coach_agent_query_service import CoachAgentQueryService
from server.services.coach_conversation_service import CoachConversationService
from server.services.coach_sse import stream_coach_turn
from server.services import gilo_automation
from server.schemas.training_plan_write import ApproveWorkoutProposal

router = APIRouter(prefix="/coach", tags=["coach agent"])


@router.get("/automation")
def automation_settings(response: Response, db: Session = Depends(get_db),
                        current_user: UserAccount = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return gilo_automation.capabilities(db, current_user.id)


@router.put("/automation")
def configure_automation(payload: gilo_automation.PermissionsInput, response: Response,
                         db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user)):
    result = gilo_automation.configure(db, current_user.id, payload)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/post-run")
def post_run_cards(response: Response, db: Session = Depends(get_db),
                   current_user: UserAccount = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return gilo_automation.post_run_cards(db, current_user.id)


@router.put("/automation/reviews")
def configure_post_run(payload: gilo_automation.ReviewPreferenceInput, response: Response,
                       db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user)):
    result = gilo_automation.configure_reviews(db, current_user.id, payload.enabled)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/plan-actions")
def plan_action(payload: gilo_automation.ActionInput, response: Response,
                db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user)):
    result = gilo_automation.actions(db, current_user.id, payload)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/plan-actions/calendar")
def plan_action_targets(day: date, response: Response, db: Session = Depends(get_db),
                        current_user: UserAccount = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return gilo_automation.targets(db, current_user.id, day)


@router.post("/plan-actions/{proposal_ref}/confirm")
def confirm_plan_action(proposal_ref: UUID, payload: ApproveWorkoutProposal, response: Response,
                        db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user)):
    result = gilo_automation.confirm(db, current_user.id, str(proposal_ref), payload.content_hash)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/plan-actions/resolve-command")
def resolve_gilo_command(payload: gilo_automation.CommandInput, response: Response,
                         db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return gilo_automation.resolve_command(db, current_user.id, payload.text)


@router.post(
    "/query",
    response_model=CoachQueryResponse,
    summary="Query the read-only GaitLogic Coach",
    description=(
        "Uses deterministic training facts and rules as authority. The Coach does not "
        "modify plans and does not provide medical diagnosis."
    ),
)
def query_coach(
    payload: CoachQueryRequest,
    response: Response,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
) -> CoachQueryResponse:
    service = CoachAgentQueryService(
        db,
        tracer=get_configured_tracer(),
    )
    result = service.reject_direct_public_intent(
        user_id=int(current_user.id), payload=payload
    ) or service.query(user_id=int(current_user.id), payload=payload)
    if result.status == "REJECTED":
        response.status_code = status.HTTP_403_FORBIDDEN
    elif result.status == "UNAVAILABLE":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result


def _conversation_service(db: Session) -> CoachConversationService:
    return CoachConversationService(db, tracer=get_configured_tracer())


@router.post("/conversations", response_model=CoachConversationRead, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: CoachConversationCreate,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
) -> CoachConversationRead:
    return _conversation_service(db).create(user_id=int(current_user.id), payload=payload)


@router.get("/conversations", response_model=CoachConversationPage)
def list_conversations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    conversation_status: str | None = Query(default=None, alias="status", pattern="^(active|archived)$"),
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
) -> CoachConversationPage:
    return _conversation_service(db).list(
        user_id=int(current_user.id), page=page, page_size=page_size, status=conversation_status
    )


@router.post("/conversations/default", response_model=CoachConversationRead)
def default_conversation(db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user)):
    return _conversation_service(db).get_or_create_default(user_id=int(current_user.id))


@router.get("/conversations/{conversation_id}", response_model=CoachConversationRead)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
) -> CoachConversationRead:
    return _conversation_service(db).get(user_id=int(current_user.id), conversation_id=conversation_id)


@router.get("/conversations/{conversation_id}/messages", response_model=CoachMessagePage)
def list_conversation_messages(
    conversation_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
) -> CoachMessagePage:
    return _conversation_service(db).list_messages(
        user_id=int(current_user.id), conversation_id=conversation_id, page=page, page_size=page_size
    )


@router.get("/conversations/{conversation_id}/timeline", response_model=CoachMessageCursorPage)
def timeline(conversation_id: str, before: int | None = Query(default=None, ge=1),
             limit: int = Query(default=40, ge=1, le=100), db: Session = Depends(get_db),
             current_user: UserAccount = Depends(get_current_user)):
    return _conversation_service(db).cursor_messages(user_id=int(current_user.id), conversation_id=conversation_id,
                                                       limit=limit, before=before)


@router.post("/conversations/{conversation_id}/history-search", response_model=CoachMessageCursorPage)
def history_search(conversation_id: str, payload: CoachHistorySearch, db: Session = Depends(get_db),
                   current_user: UserAccount = Depends(get_current_user)):
    return _conversation_service(db).search_history(user_id=int(current_user.id), conversation_id=conversation_id, payload=payload)


@router.get("/conversations/{conversation_id}/messages/{message_id}/around", response_model=CoachMessageCursorPage)
def around_message(conversation_id: str, message_id: str, db: Session = Depends(get_db),
                   current_user: UserAccount = Depends(get_current_user)):
    return _conversation_service(db).around_message(user_id=int(current_user.id), conversation_id=conversation_id, message_id=message_id)


@router.delete("/conversations/{conversation_id}/messages/{message_id}", response_model=MessageResponse)
def erase_conversation_message(conversation_id: str, message_id: str, db: Session = Depends(get_db),
                               current_user: UserAccount = Depends(get_current_user)) -> MessageResponse:
    _conversation_service(db).erase_message(user_id=int(current_user.id), conversation_id=conversation_id, message_id=message_id)
    return MessageResponse(message="Coach message erased.")


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=CoachConversationMessageResult,
)
def submit_conversation_message(
    conversation_id: str,
    payload: CoachConversationMessageCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
) -> CoachConversationMessageResult:
    return _conversation_service(db).send_message(
        user_id=int(current_user.id), conversation_id=conversation_id, payload=payload,
        schedule_summary=background_tasks.add_task,
    )


@router.post("/conversations/{conversation_id}/stream")
def submit_conversation_stream(
    conversation_id: str, payload: CoachConversationMessageCreate, background_tasks: BackgroundTasks,
    db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user),
) -> StreamingResponse:
    user_id = int(current_user.id)
    _conversation_service(db)._get_conversation(user_id=user_id, public_id=conversation_id)
    bind = db.get_bind()
    db.rollback()

    def worker(emit, disconnected):
        with Session(bind=bind) as turn_db:
            return _conversation_service(turn_db).send_message(
                user_id=user_id, conversation_id=conversation_id, payload=payload,
                schedule_summary=background_tasks.add_task, emit=emit, disconnected=disconnected,
            )

    return StreamingResponse(
        stream_coach_turn(worker), media_type="text/event-stream", background=background_tasks,
        headers={"Cache-Control": "no-cache, no-store", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/conversations/{conversation_id}/turns/{client_turn_id}/status",
    response_model=CoachConversationTurnStatusRead,
)
def get_conversation_turn_status(
    conversation_id: str,
    client_turn_id: str,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
) -> CoachConversationTurnStatusRead:
    """Read the persisted, safe execution snapshot for one client turn."""
    return _conversation_service(db).get_turn_status(
        user_id=int(current_user.id),
        conversation_id=conversation_id,
        client_turn_id=client_turn_id,
    )


@router.patch("/conversations/{conversation_id}", response_model=CoachConversationRead)
def update_conversation(
    conversation_id: str,
    payload: CoachConversationUpdate,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
) -> CoachConversationRead:
    return _conversation_service(db).update(
        user_id=int(current_user.id), conversation_id=conversation_id, payload=payload
    )


@router.post("/conversations/{conversation_id}/turns/{client_turn_id}/cancel", response_model=CoachConversationTurnStatusRead)
def cancel_turn(conversation_id: str, client_turn_id: str, db: Session = Depends(get_db),
                current_user: UserAccount = Depends(get_current_user)):
    return _conversation_service(db).cancel_turn(user_id=int(current_user.id), conversation_id=conversation_id, client_turn_id=client_turn_id)


@router.delete("/conversations/{conversation_id}", response_model=MessageResponse)
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
) -> MessageResponse:
    _conversation_service(db).delete(user_id=int(current_user.id), conversation_id=conversation_id)
    return MessageResponse(message="Coach conversation deleted.")
