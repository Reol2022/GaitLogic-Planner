"""Private, versioned templates. Scheduling copies a revision, never a live pointer."""
from datetime import timedelta

from sqlalchemy import select

from planner_core.config import get_settings
from planner_core.database.models import PlannedWorkout, ScheduledTemplateSource, TrainingPlanWriteProposal, WorkoutTemplate
from server.common.exceptions import NotFoundError
from server.schemas.training_plan_write import SingleWorkoutOperation
from server.schemas.workout_library import TemplateChange, TemplatePage, TemplateRead, TemplateSummary
from server.services import training_plan_write_service as plan


def ensure_writes_enabled():
    s = get_settings()
    if not (s.mcp_training_plan_write_enabled and s.mcp_training_management_enabled and s.mcp_training_management_write_enabled):
        raise plan.conflict('TRAINING_MANAGEMENT_DISABLED')


def get_template(db, uid, template_id, *, lock=False):
    query = select(WorkoutTemplate).where(WorkoutTemplate.user_id == uid, WorkoutTemplate.id == template_id)
    item = db.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
    if item is None:
        raise NotFoundError('Template not found.', error_code='TEMPLATE_NOT_FOUND')
    return item


def _summary(item):
    return TemplateSummary(template_id=item.id, revision=item.revision, archived=item.archived, name=item.name,
                           training_type=item.training_type, scope=item.scope, tags=item.tags,
                           created_at=item.created_at, updated_at=item.updated_at)


def read_template(db, uid, template_id):
    item = get_template(db, uid, template_id)
    return TemplateRead(**_summary(item).model_dump(), purpose=item.purpose, specification=item.specification)


def list_templates(db, uid, limit=20, before_id=None, archived=False):
    if type(limit) is not int or not 1 <= limit <= 30 or before_id is not None and (type(before_id) is not int or before_id < 1):
        raise plan.conflict('INVALID_ARGUMENT')
    query = select(WorkoutTemplate).where(WorkoutTemplate.user_id == uid, WorkoutTemplate.archived.is_(archived))
    if before_id is not None:
        query = query.where(WorkoutTemplate.id < before_id)
    rows = list(db.scalars(query.order_by(WorkoutTemplate.id.desc()).limit(limit + 1)))
    return TemplatePage(items=[_summary(item) for item in rows[:limit]], next_before_id=rows[limit-1].id if len(rows)>limit else None)


def scheduled_provenance(db, uid, workout_id):
    src = db.scalar(select(ScheduledTemplateSource).join(PlannedWorkout, PlannedWorkout.id == ScheduledTemplateSource.workout_id)
                    .where(PlannedWorkout.user_id == uid, ScheduledTemplateSource.workout_id == workout_id))
    return {'template_id': src.template_id, 'revision': src.template_revision} if src else None


def read_scheduled_workout(db, uid, workout_id):
    w = db.scalar(select(PlannedWorkout).where(PlannedWorkout.id == workout_id, PlannedWorkout.user_id == uid,
                                                PlannedWorkout.workout_date.is_not(None)))
    if w is None:
        raise NotFoundError('Workout not found.', error_code='WORKOUT_NOT_FOUND')
    logs, protected = plan._load_workout_evidence(db, [w])
    log = logs.get(w.id)
    return {**plan.display_snapshot(w), 'template_source': scheduled_provenance(db, uid, w.id),
            'lifecycle_status': w.lifecycle_status.value, 'has_execution_evidence': w.id in protected,
            'completion_status': log.status_normalized.value if log and log.user_id == uid else None}


def _resolve(db, uid, change):
    item = get_template(db, uid, change.template_id, lock=True) if change.template_id else None
    if item is not None:
        if item.revision != change.expected_revision:
            raise plan.conflict('TEMPLATE_VERSION_CONFLICT')
        if item.archived:
            raise plan.conflict('TEMPLATE_ARCHIVED')
    return item


def propose(db, uid, change: TemplateChange):
    ensure_writes_enabled()
    plan._lock_user(db, uid)
    plan._read_write_mode(db, uid)
    request = change.model_dump(mode='json')
    key = plan.digest(['training-library-v1', change.client_request_id])
    prior = db.scalar(select(TrainingPlanWriteProposal).where(TrainingPlanWriteProposal.user_id == uid,
                      TrainingPlanWriteProposal.request_hash == key).with_for_update())
    if prior:
        if prior.payload.get('library_change') != request:
            raise plan.conflict('REQUEST_ID_REUSED')
        return plan.proposal_view(prior)
    item = _resolve(db, uid, change)
    previous = read_template(db, uid, item.id).model_dump(mode='json') if item else None
    library_preview = {'operation': change.operation, 'before': previous,
                       'after': change.content.model_dump(mode='json') if change.content is not None else None}
    payload = {'version': 3, 'authorization_mode':'USER_APPROVAL', 'library_change': request,
               'library_preview': library_preview}
    if change.operation == 'SCHEDULE_TEMPLATE':
        op = SingleWorkoutOperation(operation='CREATE', date=change.date, session_index=change.session_index,
                                    title=item.name, training_type=item.training_type, structured_workout=item.specification,
                                    training_purpose=item.purpose)
        entries = plan._plan_batch(db, uid, [op])
        payload.update(version=2, entries=entries, impact=plan._preview_impact(entries), **entries[0])
    p = TrainingPlanWriteProposal(user_id=uid, request_hash=key, content_hash=plan.digest(payload), payload=payload,
                                  expires_at=plan.now().replace(microsecond=0)+timedelta(hours=24))
    db.add(p)
    db.flush()
    return plan.proposal_view(p)


def validate_proposal(db, uid, payload):
    ensure_writes_enabled()
    change = TemplateChange.model_validate(payload['library_change'])
    return change, _resolve(db, uid, change)


def apply_library_change(db, uid, change, item):
    if change.operation == 'ARCHIVE_TEMPLATE':
        item.archived = True
    else:
        content = change.content
        values = {'name':content.specification.name, 'training_type':content.training_type.value, 'scope':content.scope,
                  'purpose':content.purpose, 'tags':list(content.tags),
                  'specification':content.specification.model_dump(mode='json')}
        if item is None:
            item = WorkoutTemplate(user_id=uid, **values, revision=0, archived=False)
            db.add(item)
        else:
            for key, value in values.items():
                setattr(item, key, value)
    item.revision += 1
    db.flush()
    db.refresh(item)
    if item.user_id != uid or item.revision != (change.expected_revision or 0)+1:
        raise plan.conflict('READBACK_MISMATCH')
    if change.operation == 'ARCHIVE_TEMPLATE':
        if not item.archived:
            raise plan.conflict('READBACK_MISMATCH')
    elif any(getattr(item, key) != value for key, value in values.items()):
        raise plan.conflict('READBACK_MISMATCH')
    return {'verified':True, 'authorization_mode':'USER_APPROVAL', 'template':read_template(db, uid, item.id).model_dump(mode='json')}
