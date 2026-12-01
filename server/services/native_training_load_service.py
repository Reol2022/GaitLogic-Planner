from datetime import date, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from planner_core.database.models import ExternalActivity
from server.schemas.native_training_load import NativeActivityLoad, NativeActivityLoadWindow, NativeLoadSource


def _observed_at(provenance: object, key: str) -> datetime | None:
    if not isinstance(provenance, dict) or not isinstance(provenance.get(key), str):
        return None
    try:
        parsed = datetime.fromisoformat(provenance[key].replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def read_native_activity_load(
    db: Session,
    user_id: int,
    start: date,
    end: date,
    *,
    source: NativeLoadSource = "garmin_epoc",
    limit: int = 500,
) -> NativeActivityLoadWindow:
    if not 0 <= (end - start).days < 90 or not 1 <= limit <= 500:
        raise ValueError("Invalid native exercise-load window or limit")
    if source != "garmin_epoc":
        return NativeActivityLoadWindow(source=source, start_date=start, end_date=end, status="NOT_ENABLED")
    a = ExternalActivity
    rows = db.execute(
        select(a.id, a.activity_date, a.garmin_training_load, a.garmin_aerobic_training_effect,
               a.garmin_anaerobic_training_effect, a.field_sources_json)
        .where(
            a.user_id == user_id,
            a.provider == "garmin",
            a.source_deleted.is_(False),
            a.ignored_at.is_(None),
            a.activity_date.between(start, end),
            or_(a.garmin_training_load >= 0, a.garmin_aerobic_training_effect.between(0, 5),
                a.garmin_anaerobic_training_effect.between(0, 5)),
        )
        .order_by(a.activity_date.desc(), a.start_time_local.desc(), a.id.desc())
        .limit(limit + 1)
    ).all()
    items = []
    for activity_id, day, load, aerobic, anaerobic, sources in rows[:limit]:
        values = {
            "exercise_load": float(load) if load is not None and load >= 0 else None,
            "aerobic_effect": float(aerobic) if aerobic is not None and 0 <= aerobic <= 5 else None,
            "anaerobic_effect": float(anaerobic) if anaerobic is not None and 0 <= anaerobic <= 5 else None,
        }
        provenance = sources.get("native_load_synced_at") if isinstance(sources, dict) else None
        items.append(NativeActivityLoad(
            activity_ref=f"external_activity:{activity_id}",
            activity_date=day,
            completeness="COMPLETE" if all(v is not None for v in values.values()) else "PARTIAL",
            metric_synced_at={key: instant for key, value in values.items()
                              if value is not None and (instant := _observed_at(provenance, key)) is not None},
            **values,
        ))
    return NativeActivityLoadWindow(
        source=source, start_date=start, end_date=end, items=items,
        status="AVAILABLE" if items else "NO_DATA", truncated=len(rows) > limit,
    )
