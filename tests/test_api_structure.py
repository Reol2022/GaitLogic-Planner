from pathlib import Path
import re
import tomllib

from fastapi.testclient import TestClient

from server.main import app, create_app
from tests.openapi_assertions import get_openapi_routes


def _declared_product_version() -> str:
    pyproject = tomllib.loads(
        (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    )
    return str(pyproject["project"]["version"]).strip()


def test_app_can_be_created() -> None:
    created = create_app()
    assert created.title == "Gaitlogic Planner API"


def test_health_route_works_without_database() -> None:
    client = TestClient(app)
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_version_route_exposes_only_safe_build_fingerprint() -> None:
    declared_version = _declared_product_version()
    client = TestClient(app)
    response = client.get("/api/system/version")
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"app_version", "git_commit", "environment", "build_time"}
    assert payload["app_version"] == declared_version == app.version
    assert re.fullmatch(r"(?:unknown|[0-9a-f]{7,40})", payload["git_commit"])
    assert "Gaitlogic-planner" not in str(payload)


def test_api_docs_are_available_behind_api_prefix() -> None:
    client = TestClient(app)

    docs_response = client.get("/api/docs")
    assert docs_response.status_code == 200
    assert "/api/openapi.json" in docs_response.text

    openapi_response = client.get("/api/openapi.json")
    assert openapi_response.status_code == 200
    assert openapi_response.json()["info"]["title"] == "Gaitlogic Planner API"


def test_local_development_cors_preflight_allows_127_origin() -> None:
    client = TestClient(app)

    response = client.options(
        "/api/health",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


def test_required_routes_are_registered() -> None:
    routes = get_openapi_routes(app)
    assert "GET /api/health" in routes
    assert "POST /api/auth/register" in routes
    assert "POST /api/auth/login" in routes
    assert "GET /api/auth/me" in routes
    assert "POST /api/auth/logout" in routes
    assert "GET /api/admin/ai-settings" in routes
    assert "PUT /api/admin/ai-settings" in routes
    assert "GET /api/admin/system-settings" in routes
    assert "PUT /api/admin/system-settings" in routes
    assert "GET /api/system-settings" in routes
    assert "GET /api/admin/users" in routes
    assert "PUT /api/admin/users/{user_id}" in routes
    assert "GET /api/admin/product-metrics" in routes
    assert "GET /api/onboarding/status" in routes
    assert "POST /api/usage-events" in routes
    assert "POST /api/ai-plan/generate" in routes
    assert "GET /api/ai-plan/drafts" in routes
    assert "GET /api/ai-plan/drafts/{draft_id}" in routes
    assert "GET /api/ai-plan/drafts/{draft_id}/export" in routes
    assert "POST /api/ai-plan/drafts/{draft_id}/apply" in routes
    assert "POST /api/ai-plan/drafts/{draft_id}/reject" in routes
    assert "GET /api/ai-plan/quota" in routes
    assert "GET /api/ai-coach-preference" in routes
    assert "PUT /api/ai-coach-preference" in routes
    assert "GET /api/training-cycles" in routes
    assert "GET /api/training-cycles/active" in routes
    assert "GET /api/training-cycles/history" in routes
    assert "GET /api/training-calendar" in routes
    assert "POST /api/training-cycles" in routes
    assert "GET /api/training-cycles/{cycle_id}/activation-preview" in routes
    assert "POST /api/training-cycles/{cycle_id}/activate" in routes
    assert "POST /api/training-cycles/{cycle_id}/complete" in routes
    assert "POST /api/training-cycles/{cycle_id}/archive" in routes
    assert "GET /api/training-cycles/{cycle_id}" in routes
    assert "PUT /api/training-cycles/{cycle_id}" in routes
    assert "DELETE /api/training-cycles/{cycle_id}" in routes
    assert "GET /api/training-blocks" in routes
    assert "POST /api/training-blocks" in routes
    assert "GET /api/training-blocks/{block_id}" in routes
    assert "PUT /api/training-blocks/{block_id}" in routes
    assert "DELETE /api/training-blocks/{block_id}" in routes
    assert "GET /api/planned-workouts" in routes
    assert "POST /api/planned-workouts" in routes
    assert "GET /api/planned-workouts/{workout_id}" in routes
    assert "GET /api/planned-workouts/{workout_id}/completion-context" in routes
    assert "GET /api/workouts/{workout_id}/completion-context" in routes
    assert "PUT /api/planned-workouts/{workout_id}" in routes
    assert "DELETE /api/planned-workouts/{workout_id}" in routes
    assert "GET /api/today" in routes
    assert "GET /api/dashboard/today" in routes
    assert "GET /api/todos" in routes
    assert "PATCH /api/todos/{task_key}" in routes
    assert "GET /api/training-plan/overview" in routes
    assert "GET /api/workout-logs/{planned_workout_id}" in routes
    assert "PUT /api/workout-logs/{planned_workout_id}" in routes
    assert "GET /api/dashboard" in routes
    assert "GET /api/recovery-checkins/today" in routes
    assert "PUT /api/recovery-checkins/today" in routes
    assert "GET /api/recovery-checkins/quick" in routes
    assert "PUT /api/recovery-checkins/quick" in routes
    assert "DELETE /api/recovery-checkins/{checkin_date}" in routes
    assert "GET /api/recovery-checkins" in routes
    assert "GET /api/training-load/summary" in routes
    assert "GET /api/training-load/trend" in routes
    assert "GET /api/training-load/daily" in routes
    assert "GET /api/training-readiness/today" in routes
    assert "POST /api/training-readiness/recalculate" in routes
    assert "GET /api/training-readiness/history" in routes
    assert "GET /api/training-readiness/{assessment_date}" in routes
    assert "GET /api/training-knowledge/categories" in routes
    assert "GET /api/training-knowledge/items" in routes
    assert "GET /api/training-knowledge/items/{code}" in routes
    assert "GET /api/training-rules" in routes
    assert "GET /api/training-rules/{code}" in routes
    assert "POST /api/training-rules/evaluate" in routes
    assert "GET /api/training-rules/evaluations" in routes
    assert "GET /api/training-rules/evaluations/{evaluation_id}" in routes
    assert "PATCH /api/training-rules/{code}/enabled" in routes
    assert "POST /api/training-rules/validate-definition" in routes
    assert "POST /api/training-rules/sync" in routes
    assert "POST /api/training-rules/validate-plan" in routes
    assert "POST /api/training-plans/{cycle_id}/validate" in routes
    assert "GET /api/training-plans/{cycle_id}/latest-validation" in routes
    assert "POST /api/ai-plan-drafts/{draft_id}/validate" in routes
    assert "POST /api/plan-import-drafts/{import_id}/validate" in routes
    assert "GET /api/training-readiness/today-evaluation" in routes
    assert "POST /api/training-readiness/today-evaluation" in routes
    assert "POST /api/training-readiness/today-evaluation/recalculate" in routes
    assert "GET /api/workout-logs/{workout_log_id}/rule-review" in routes
    assert "POST /api/workout-logs/{workout_log_id}/rule-review" in routes
    assert "GET /api/weekly-reviews/{review_id}/rule-evaluation" in routes
    assert "POST /api/weekly-reviews/{review_id}/rule-evaluation" in routes
    assert "POST /api/weekly-reviews/{review_id}/adjustment-draft" in routes
    assert "GET /api/training-adjustment-drafts" in routes
    assert "GET /api/training-adjustment-drafts/{draft_id}" in routes
    assert "POST /api/training-adjustment-drafts/{draft_id}/confirm" in routes
    assert "POST /api/training-adjustment-drafts/{draft_id}/apply" in routes
    assert "POST /api/training-adjustment-drafts/{draft_id}/reject" in routes
    assert "GET /api/training-evidence/public/{code}" in routes
    assert "GET /api/admin/training-evidence" in routes
    assert "POST /api/admin/training-evidence" in routes
    assert "GET /api/admin/training-evidence/{code}" in routes
    assert "PATCH /api/admin/training-evidence/{code}" in routes
    assert "POST /api/admin/training-evidence/{code}/archive" in routes
    assert "GET /api/admin/training-rules/{code}/versions" in routes
    assert "GET /api/admin/training-rules/{code}/versions/{version}" in routes
    assert "POST /api/admin/training-rules/{code}/versions" in routes
    assert "POST /api/admin/training-rules/{code}/versions/{version}/submit-review" in routes
    assert "GET /api/admin/training-rule-reviews" in routes
    assert "POST /api/admin/training-rule-reviews/{review_id}/approve" in routes
    assert "POST /api/admin/training-rules/{code}/versions/{version}/publish" in routes
    assert "POST /api/admin/training-rules/{code}/versions/{version}/rollback" in routes
    assert "GET /api/admin/training-rule-test-cases" in routes
    assert "POST /api/admin/training-rule-tests/run" in routes
    assert "GET /api/admin/training-rules/coverage" in routes
    assert "GET /api/admin/training-rules/metrics" in routes
    assert "POST /api/admin/training-rules/impact-analysis" in routes
    assert "GET /api/admin/training-rules/conflicts" in routes
    assert "POST /api/admin/training-rule-packages/validate" in routes
    assert "POST /api/plan-imports/structured" in routes
    assert "POST /api/plan-imports/file" in routes
    assert "GET /api/plan-imports/template" in routes
    assert "GET /api/plan-imports/{import_id}" in routes
    assert "PATCH /api/plan-imports/{import_id}/items/{item_id}" in routes
    assert "POST /api/plan-imports/{import_id}/validate" in routes
    assert "POST /api/plan-imports/{import_id}/apply" in routes
    assert "POST /api/plan-imports/{import_id}/cancel" in routes
    assert "POST /api/workout-imports/structured" in routes
    assert "POST /api/workout-imports/file" in routes
    assert "GET /api/workout-imports/template" in routes
    assert "GET /api/workout-imports" in routes
    assert "GET /api/workout-imports/{batch_id}" in routes
    assert "PATCH /api/workout-imports/{batch_id}/items/{item_id}" in routes
    assert "POST /api/workout-imports/{batch_id}/validate" in routes
    assert "POST /api/workout-imports/{batch_id}/apply" in routes
    assert "POST /api/workout-imports/{batch_id}/cancel" in routes
    assert "GET /api/data-sync/providers" in routes
    assert "GET /api/data-sync/summary" in routes
    assert "GET /api/data-sync/connections" in routes
    assert "GET /api/data-sync/connections/{provider_key}" in routes
    assert "PATCH /api/data-sync/connections/{provider_key}/preferences" in routes
    assert "POST /api/data-sync/connections/{provider_key}/connect" in routes
    assert "POST /api/data-sync/connections/{provider_key}/challenge" in routes
    assert "POST /api/data-sync/connections/{provider_key}/disconnect" in routes
    assert "POST /api/data-sync/connections/{provider_key}/sync" in routes
    assert "GET /api/data-sync/sync-jobs" in routes
    assert "GET /api/data-sync/sync-jobs/{job_id}" in routes
    assert "POST /api/data-sync/sync-jobs/{job_id}/retry" in routes
    assert "GET /api/data-sync/activities" in routes
    assert "GET /api/data-sync/activities/{activity_id}" in routes
    assert "POST /api/data-sync/activities/{activity_id}/reprocess" in routes
    assert "POST /api/data-sync/activities/{activity_id}/ignore" in routes
    assert "POST /api/data-sync/activities/{activity_id}/restore" in routes
    assert "GET /api/integrations/garmin/status" in routes
    assert "POST /api/integrations/garmin/connect" in routes
    assert "POST /api/integrations/garmin/connect/mfa" in routes
    assert "POST /api/integrations/garmin/disconnect" in routes
    assert "PUT /api/integrations/garmin/settings" in routes
    assert "POST /api/integrations/garmin/sync" in routes
    assert "GET /api/integrations/garmin/sync-jobs" in routes
    assert "GET /api/integrations/garmin/sync-jobs/{job_id}" in routes
    assert "POST /api/integrations/garmin/sync-jobs/{job_id}/retry" in routes
    assert "GET /api/integrations/garmin/activities" in routes
    assert "POST /api/integrations/garmin/activities/reconcile" in routes
    assert "POST /api/integrations/garmin/activities/{activity_id}/resolve" in routes
    assert "GET /api/stats/blocks/{block_id}" in routes
    assert "GET /api/pace-rules" in routes
    assert "POST /api/pace-rules" in routes
    assert "PUT /api/pace-rules/{rule_id}" in routes
    assert "DELETE /api/pace-rules/{rule_id}" in routes
    assert "GET /api/excel/template" in routes
    assert "POST /api/excel/import" in routes
    assert "POST /api/feedback" in routes
    assert "GET /api/feedback/my" in routes
    assert "POST /api/pace-calculator/calculate" in routes
    assert "POST /api/pace-profiles" in routes
    assert "GET /api/pace-profiles" in routes
    assert "GET /api/pace-profiles/{profile_id}" in routes
    assert "DELETE /api/pace-profiles/{profile_id}" in routes
    assert "POST /api/pace-profiles/{profile_id}/apply-to-pace-rules" in routes


def test_business_routes_require_login() -> None:
    client = TestClient(app)
    response = client.get("/api/training-cycles")
    assert response.status_code == 401
    feedback_response = client.post(
        "/api/feedback",
        json={"feedback_type": "bug", "content": "需要登录"},
    )
    assert feedback_response.status_code == 401
    readiness_response = client.get("/api/training-readiness/today")
    assert readiness_response.status_code == 401
    plan_import_response = client.post("/api/plan-imports/structured", json={})
    assert plan_import_response.status_code == 401
    workout_import_response = client.post("/api/workout-imports/structured", json={})
    assert workout_import_response.status_code == 401
    data_sync_response = client.get("/api/data-sync/providers")
    assert data_sync_response.status_code == 401
    todo_response = client.get("/api/todos")
    assert todo_response.status_code == 401
    today_dashboard_response = client.get("/api/dashboard/today")
    assert today_dashboard_response.status_code == 401
    training_plan_response = client.get("/api/training-plan/overview")
    assert training_plan_response.status_code == 401
    knowledge_response = client.get("/api/training-knowledge/categories")
    assert knowledge_response.status_code == 401
    rule_response = client.post("/api/training-rules/evaluate", json={})
    assert rule_response.status_code == 401
    rule_loop_response = client.get("/api/training-readiness/today-evaluation")
    assert rule_loop_response.status_code == 401
    adjustment_response = client.get("/api/training-adjustment-drafts")
    assert adjustment_response.status_code == 401
    evidence_response = client.get("/api/admin/training-evidence")
    assert evidence_response.status_code == 401
    coverage_response = client.get("/api/admin/training-rules/coverage")
    assert coverage_response.status_code == 401
    garmin_response = client.get("/api/integrations/garmin/status")
    assert garmin_response.status_code == 401
