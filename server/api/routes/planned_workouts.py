from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from planner_core.database.models import UserAccount
from planner_core.enums import WorkoutMainTypeNormalized
from server.api.deps import get_current_user, get_db
from server.common.response import MessageResponse
from server.schemas.planned_workout import (
    PlannedWorkoutCreate,
    PlannedWorkoutRead,
    PlannedWorkoutUpdate,
    PlannedWorkoutWithLogRead,
)
from server.schemas.workout_log import WorkoutCompletionContextRead
from server.services import planned_workout_service, workout_log_service
from server.services import training_plan_write_service as plan_write
from server.schemas.training_plan_write import ApproveWorkoutProposal, WriteModeInput
from server.common.exceptions import BadRequestError, NotFoundError
from planner_core.config import get_settings

router = APIRouter(tags=["planned workouts"])


def require_plan_write_enabled():
    if not get_settings().mcp_training_plan_write_enabled:
        raise NotFoundError("PLAN_WRITE_DISABLED", error_code="PLAN_WRITE_DISABLED")


@router.get("/training-plan-write/proposals", dependencies=[Depends(require_plan_write_enabled)])
def list_local_write_proposals(response: Response, db: Session = Depends(get_db),
                               current_user: UserAccount = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return plan_write.recent_proposals(db, current_user.id)


@router.post("/training-plan-write/proposals/{proposal_ref}/approve", dependencies=[Depends(require_plan_write_enabled)])
def approve_local_write_proposal(proposal_ref: str, payload: ApproveWorkoutProposal,
                                 response: Response, db: Session = Depends(get_db),
                                 current_user: UserAccount = Depends(get_current_user)):
    # Only the existing Web JWT dependency may authorize this route. MCP JWTs
    # are rejected by decode_token even if they have the write scope.
    result = plan_write.approve(db, current_user.id, proposal_ref, payload.content_hash,
                                preview_contract=payload.preview_contract)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/training-plan-write/proposals/{proposal_ref}/reject", dependencies=[Depends(require_plan_write_enabled)])
def reject_local_write_proposal(proposal_ref: str, payload: ApproveWorkoutProposal,
                                response: Response, db: Session = Depends(get_db),
                                current_user: UserAccount = Depends(get_current_user)):
    result = plan_write.reject(db, current_user.id, proposal_ref, payload.content_hash)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/training-plan-write/policy", dependencies=[Depends(require_plan_write_enabled)])
def get_plan_write_policy(response: Response, db: Session = Depends(get_db),
                          current_user: UserAccount = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return {"mode": plan_write.policy(db, current_user.id),
            "direct_write_enabled": get_settings().mcp_training_plan_direct_write_enabled}


@router.put("/training-plan-write/policy", dependencies=[Depends(require_plan_write_enabled)])
def update_plan_write_policy(payload: WriteModeInput, response: Response, db: Session = Depends(get_db),
                             current_user: UserAccount = Depends(get_current_user)):
    if payload.mode == "DIRECT_WRITE" and not get_settings().mcp_training_plan_direct_write_enabled:
        raise NotFoundError("DIRECT_WRITE_DISABLED", error_code="DIRECT_WRITE_DISABLED")
    if payload.mode == "DIRECT_WRITE" and not payload.confirm_direct_write:
        raise BadRequestError("EXPLICIT_CONFIRMATION_REQUIRED", error_code="EXPLICIT_CONFIRMATION_REQUIRED")
    result = plan_write.set_policy(db, current_user.id, payload.mode)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {**result, "direct_write_enabled": get_settings().mcp_training_plan_direct_write_enabled}


@router.get("/planned-workouts", response_model=list[PlannedWorkoutWithLogRead])
def list_planned_workouts(
    cycle_id: int | None = Query(default=None),
    block_id: int | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    main_type_normalized: WorkoutMainTypeNormalized | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    return planned_workout_service.list_planned_workouts(
        db,
        current_user.id,
        cycle_id=cycle_id,
        block_id=block_id,
        start_date=start_date,
        end_date=end_date,
        main_type_normalized=main_type_normalized,
    )


@router.post(
    "/planned-workouts",
    response_model=PlannedWorkoutWithLogRead,
    status_code=status.HTTP_201_CREATED,
)
def create_planned_workout(
    payload: PlannedWorkoutCreate,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    return planned_workout_service.create_planned_workout(db, payload, current_user.id)


@router.get("/planned-workouts/{workout_id}", response_model=PlannedWorkoutWithLogRead)
def get_planned_workout(
    workout_id: int,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    return planned_workout_service.get_planned_workout(db, workout_id, current_user.id)


@router.get("/planned-workouts/{workout_id}/completion-context", response_model=WorkoutCompletionContextRead)
def get_completion_context(
    workout_id: int,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    return workout_log_service.get_completion_context(db, workout_id, current_user.id)


@router.get("/workouts/{workout_id}/completion-context", response_model=WorkoutCompletionContextRead)
def get_workout_completion_context(
    workout_id: int,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    return workout_log_service.get_completion_context(db, workout_id, current_user.id)


@router.put("/planned-workouts/{workout_id}", response_model=PlannedWorkoutWithLogRead)
def update_planned_workout(
    workout_id: int,
    payload: PlannedWorkoutUpdate,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    return planned_workout_service.update_planned_workout(db, workout_id, payload, current_user.id)


@router.delete("/planned-workouts/{workout_id}", response_model=MessageResponse)
def delete_planned_workout(
    workout_id: int,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    planned_workout_service.delete_planned_workout(db, workout_id, current_user.id)
    return MessageResponse(message="Planned workout deleted.")


@router.get("/today", response_model=list[PlannedWorkoutWithLogRead])
def get_today(
    date: date = Query(...),
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    return planned_workout_service.get_today_workouts(db, date, current_user.id)
