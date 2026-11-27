from datetime import date, datetime
from decimal import Decimal

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Column, MetaData, Table, create_engine
from sqlalchemy.orm import Session

from planner_core.database.models import ExternalActivity, UserAccount
from planner_core.enums import WorkoutStatusNormalized
from server.api.routes import training_load
from server.integrations.activity_provider.garmin import _activity_from_payload
from server.mcp.adapters import McpToolAdapter
from server.services.garmin_sync_service import _copy_activity_metrics
from server.services.native_training_load_service import read_native_activity_load
from server.services.training_load_service import session_srpe_load


def _activity(**metrics):
    return _activity_from_payload({
        "activityId": 123, "startTimeLocal": "2026-07-02 07:00:00",
        "activityType": {"typeKey": "running"}, **metrics,
    })


def test_garmin_summary_aliases_zero_and_invalid_values():
    a = _activity(
        summaryDTO={"activityTrainingLoad": 0, "aerobicTrainingEffect": 3.2},
        trainingLoad=42, anaerobicTrainingEffect="NaN",
    )
    assert a.garmin_training_load == Decimal("0")
    assert a.garmin_aerobic_training_effect == Decimal("3.2")
    assert a.garmin_anaerobic_training_effect is None
    assert _activity(activityTrainingLoad=-1, trainingLoad=21).garmin_training_load == 21
    assert _activity(aerobicTrainingEffect=6).garmin_aerobic_training_effect is None
    assert _activity().garmin_training_load is None


def test_list_sync_keeps_detail_metrics_and_per_metric_observation_time():
    row = ExternalActivity(provider="garmin")
    _copy_activity_metrics(row, _activity(activityTrainingLoad=42, aerobicTrainingEffect=2))
    before = dict(row.field_sources_json["native_load_synced_at"])
    _copy_activity_metrics(row, _activity())
    assert row.garmin_training_load == 42
    assert row.field_sources_json["native_load_synced_at"] == before
    _copy_activity_metrics(row, _activity(aerobicTrainingEffect=0))
    assert row.garmin_aerobic_training_effect == 0
    assert row.field_sources_json["native_load_synced_at"]["exercise_load"] == before["exercise_load"]


def test_native_load_queries_isolate_owner_vendor_and_dont_sum_same_day_activities():
    engine = create_engine("sqlite://")
    columns = ("id", "user_id", "provider", "source_deleted", "ignored_at", "activity_date", "start_time_local",
               "garmin_training_load", "garmin_aerobic_training_effect", "garmin_anaerobic_training_effect",
               "field_sources_json")
    original = ExternalActivity.__table__
    metadata = MetaData()
    table = Table(original.name, metadata, *(Column(name, original.c[name].type) for name in columns))
    metadata.create_all(engine)
    current = date(2026, 7, 2)
    base = dict(user_id=1, provider="garmin", source_deleted=False, activity_date=current,
                start_time_local=datetime(2026, 7, 2), garmin_training_load=0)
    with Session(engine) as session:
        for activity_id, overrides in [
            (1, {}), (2, {"garmin_training_load": 75}), (3, {"user_id": 2}),
            (4, {"provider": "coros"}), (5, {"source_deleted": True}),
            (6, {"activity_date": date(2026, 6, 30)}),
            (7, {"ignored_at": datetime(2026, 7, 2)}),
            (8, {"garmin_training_load": None, "garmin_aerobic_training_effect": 3}),
            (9, {"garmin_training_load": None}),
        ]:
            session.execute(table.insert().values(id=activity_id, **{**base, **overrides}))
        result = read_native_activity_load(session, 1, current, current)
        assert [item.activity_ref for item in result.items] == [
            "external_activity:8", "external_activity:2", "external_activity:1",
        ]
        assert [item.exercise_load for item in result.items] == [None, 75, 0]
        assert result.snapshot_status == "NOT_VERIFIED"
        assert read_native_activity_load(session, 1, current, current, limit=1).truncated
        assert read_native_activity_load(session, 999, current, current).status == "NO_DATA"
        assert read_native_activity_load(session, 1, current, current, source="coros_native").status == "NOT_ENABLED"


def test_native_endpoint_uses_trusted_user_and_bounded_window(monkeypatch):
    app = FastAPI()
    app.include_router(training_load.router)
    client = TestClient(app)
    assert client.get("/training-load/native").status_code == 401
    app.dependency_overrides[training_load.get_current_user] = lambda: UserAccount(id=71)
    app.dependency_overrides[training_load.get_db] = lambda: object()
    monkeypatch.setattr(training_load, "_assert_available", lambda *args: None)
    monkeypatch.setattr(training_load, "local_today", lambda: date(2026, 7, 2))
    seen = []

    def read(_, user_id, start, end, *, source):
        seen.append((user_id, start, end, source))
        return dict(start_date=start, end_date=end, source=source, status="NO_DATA")

    monkeypatch.setattr(training_load, "read_native_activity_load", read)
    assert client.get("/training-load/native?days=91").status_code == 422
    assert client.get("/training-load/native?end_date=2026-07-03").status_code == 422
    assert client.get("/training-load/native?days=28&user_id=999").status_code == 200
    assert seen == [(71, date(2026, 6, 5), date(2026, 7, 2), "garmin_epoc")]


def test_mcp_load_is_additive_and_not_a_substitute_for_srpe_or_risk():
    state = {
        "as_of_date": "2026-07-02", "overall_state": "NORMAL", "risk_level": "LOW",
        "data_quality": {"level": "MEDIUM", "completeness": 0.5}, "data_status": "PARTIAL",
        "metrics": {"distance_7d_km": 18},
    }
    legacy = McpToolAdapter._runner_state(state).model_dump(mode="json")
    assert "native_training_load" not in legacy
    state["native_training_load"] = {
        "source": "garmin_epoc", "status": "AVAILABLE", "start_date": "2026-06-05",
        "end_date": "2026-07-02", "items": [{
            "activity_ref": "external_activity:8", "activity_date": "2026-07-02",
            "exercise_load": 75, "completeness": "PARTIAL",
        }],
    }
    updated = McpToolAdapter._runner_state(state).model_dump(mode="json")
    extension = updated.pop("native_training_load")
    assert updated == legacy
    assert extension["items"][0]["exercise_load"] == 75
    assert extension["snapshot_status"] == "NOT_VERIFIED"
    assert session_srpe_load(3600, 3, WorkoutStatusNormalized.completed_normal) == 180
    assert session_srpe_load(3600, None, WorkoutStatusNormalized.completed_normal) is None
