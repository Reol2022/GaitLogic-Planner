from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, Query, Response, status
from sqlalchemy.orm import Session

from planner_core.database.models import UserAccount
from server.api.deps import get_current_user, get_db
from server.common.response import MessageResponse
from server.schemas.ai_plan import (
    AIPlanApplyPreview,
    AIPlanApplyResponse,
    AIPlanDraftDetail,
    AIPlanDraftRead,
    AIPlanGenerateRequest,
    AIPlanGenerateResponse,
    AIPlanJobRead,
    AIPlanQuotaRead,
    AIPlanApplyRequest,
    PlanContextRead,
)
from server.services import ai_plan_service
from server.services.ai_plan_export_service import SUPPORTED_EXPORT_FORMATS, export_ai_plan_draft
from server.services.ai_plan_context_service import build_plan_context

router = APIRouter(prefix="/ai-plan", tags=["AI plan"])


@router.get('/context', response_model=PlanContextRead)
def read_plan_context(db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user)):
    return build_plan_context(db, current_user.id)


@router.post('/context/assess', response_model=PlanContextRead)
def assess_plan_context(payload: AIPlanGenerateRequest, db: Session = Depends(get_db), current_user: UserAccount = Depends(get_current_user)):
    return build_plan_context(db, current_user.id, payload)


def _draft_knowledge(draft) -> dict:
    output = draft.job.output_json if draft.job and draft.job.user_id == draft.user_id else None
    if not isinstance(output, dict):
        output = {}
    retrieval_status = output.get("knowledge_retrieval_status")
    refs = output.get("knowledge_references")
    return {
        "knowledge_retrieval_status": retrieval_status if retrieval_status in ("USED", "EMPTY", "UNAVAILABLE") else None,
        "knowledge_references": refs if isinstance(refs, list) else [],
    }


def to_generate_response(draft) -> AIPlanGenerateResponse:
    rows,validation = ai_plan_service.draft_prescriptions(draft)
    return AIPlanGenerateResponse(
        job_id=draft.job_id,
        draft_id=draft.id,
        title=draft.title,
        goal=draft.goal,
        target_race_name=draft.target_race_name,
        summary=draft.summary,
        risk_notes=draft.risk_notes or [],
        workouts=rows,
        prescription_validation=validation,
        **_draft_knowledge(draft),
    )


@router.post("/generate", response_model=AIPlanGenerateResponse, status_code=status.HTTP_201_CREATED)
def generate_ai_plan(
    payload: AIPlanGenerateRequest,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    draft = ai_plan_service.generate_ai_plan(db, current_user.id, payload)
    return to_generate_response(draft)


@router.post("/jobs", response_model=AIPlanJobRead, status_code=status.HTTP_202_ACCEPTED)
def submit_ai_plan_job(
    payload: AIPlanGenerateRequest,
    response: Response,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    job_read, cached = ai_plan_service.submit_ai_plan_job(db, current_user.id, payload)
    if cached:
        response.status_code = status.HTTP_200_OK
    return job_read


@router.get("/jobs/latest", response_model=AIPlanJobRead | None)
def get_latest_ai_plan_job(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    return ai_plan_service.get_latest_ai_plan_job(db, current_user.id)


@router.get("/jobs/{job_id}", response_model=AIPlanJobRead)
def get_ai_plan_job(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    return ai_plan_service.get_ai_plan_job(db, job_id, current_user.id)


@router.get("/drafts", response_model=list[AIPlanDraftRead])
def list_ai_plan_drafts(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    return ai_plan_service.list_drafts(db, current_user.id)


@router.post("/jobs/{job_id}/cancel", response_model=AIPlanJobRead)
def cancel_ai_plan_job(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    return ai_plan_service.cancel_ai_plan_job(db, job_id, current_user.id)


@router.get("/drafts/{draft_id}", response_model=AIPlanDraftDetail)
def get_ai_plan_draft(
    draft_id: int,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    draft = ai_plan_service.get_draft(db, draft_id, current_user.id)
    result = AIPlanDraftDetail.model_validate(draft)
    result.workouts,result.prescription_validation=ai_plan_service.draft_prescriptions(draft)
    saved_context = (draft.job.input_json or {}).get('plan_context') if draft.job and draft.job.user_id == current_user.id else None
    if saved_context:
        result.plan_context = PlanContextRead.model_validate(saved_context)
    result.versions = ai_plan_service.draft_versions(db, draft)
    result.is_current_version = bool(result.versions and result.versions[0].draft_id == draft.id)
    return result.model_copy(update=_draft_knowledge(draft))


@router.get("/drafts/{draft_id}/export")
def export_ai_plan_draft_file(
    draft_id: int,
    format: str = Query(default="xlsx", pattern="^[a-zA-Z0-9_]+$"),
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    draft = ai_plan_service.get_draft(db, draft_id, current_user.id)
    export_file = export_ai_plan_draft(draft, format)
    return Response(
        content=export_file.content,
        media_type=export_file.media_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(export_file.filename)}",
            "X-Supported-Export-Formats": ",".join(sorted(SUPPORTED_EXPORT_FORMATS)),
        },
    )


@router.post("/drafts/{draft_id}/apply", response_model=AIPlanApplyResponse)
def apply_ai_plan_draft(
    draft_id: int,
    payload: AIPlanApplyRequest = Body(default=AIPlanApplyRequest()),
    confirm_high: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    if payload.approval_token:
        return ai_plan_service.confirm_draft_application(
            db, draft_id, current_user.id, activate=payload.activate, confirm_high=confirm_high, token=payload.approval_token,
        )
    cycle = ai_plan_service.apply_draft_to_training_plan(db, draft_id, current_user.id, activate=payload.activate, confirm_high=confirm_high)
    return AIPlanApplyResponse(message='计划已保存并启用' if payload.activate else '计划已保存，暂未启用', cycle_id=cycle.id, cycle_status=cycle.status.value, activated=cycle.status.value == 'active')


@router.post("/drafts/{draft_id}/apply-preview", response_model=AIPlanApplyPreview)
def preview_ai_plan_application(
    draft_id: int,
    payload: AIPlanApplyRequest,
    response: Response,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    return ai_plan_service.preview_draft_application(db, draft_id, current_user.id, activate=payload.activate)


@router.get("/drafts/{draft_id}/apply-receipt", response_model=AIPlanApplyResponse | None)
def get_ai_plan_application_receipt(
    draft_id: int,
    response: Response,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    draft = ai_plan_service.get_draft(db, draft_id, current_user.id)
    if not draft.job or draft.job.user_id != current_user.id:
        return None
    receipt = (draft.job.input_json or {}).get("_apply_receipt")
    return receipt["response"] if receipt else None


@router.post("/drafts/{draft_id}/reject", response_model=MessageResponse)
def reject_ai_plan_draft(
    draft_id: int,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    ai_plan_service.reject_draft(db, draft_id, current_user.id)
    return MessageResponse(message="AI 课表草稿已拒绝")


@router.get("/quota", response_model=AIPlanQuotaRead)
def get_ai_plan_quota(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    return ai_plan_service.get_quota_status(db, current_user.id)
