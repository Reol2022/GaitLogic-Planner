"""Database-free REST contract and safe-error checks."""
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient

from server.api.deps import get_current_user, get_db
from server.api.routes.mobile import router
from server.common.exceptions import (
    AppError, app_error_handler, http_exception_handler, validation_error_handler,
)
from server.mcp import facts_v2
from server.mcp.errors import McpErrorCode, McpSafeError
from server.services import mobile_read_service as service

DAY = date(2026, 7, 21)


def make_app():
    app = FastAPI()
    app.include_router(router, prefix='/api')
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    return app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(facts_v2, 'local_today', lambda: DAY)
    app = make_app()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=17)
    app.dependency_overrides[get_db] = lambda: None
    with TestClient(app) as value:
        yield value


@pytest.mark.parametrize('query', [
    'days=0', 'days=29', 'limit=0', 'limit=21', 'days=abc', 'cursor=',
    'start_date=2026-07-01', 'end_date=2026-07-21',
    'start_date=2026-07-22&end_date=2026-07-22',
    'start_date=2026-07-21&end_date=2026-07-20',
    'start_date=2026-06-23&end_date=2026-07-21',
    'days=7&start_date=2026-07-21&end_date=2026-07-21',
    'start_date=not-a-date&end_date=2026-07-21', 'cursor=bad',
])
def test_invalid_training_inputs(client, query):
    assert client.get('/api/mobile/training?' + query).status_code == 400


@pytest.mark.parametrize('code,status', [
    (McpErrorCode.INVALID_ARGUMENT, 400), (McpErrorCode.CURSOR_STALE, 409),
    (McpErrorCode.RESOURCE_NOT_FOUND, 404), (McpErrorCode.DATA_UNAVAILABLE, 503),
    (McpErrorCode.INTERNAL_SAFE_ERROR, 503), (McpErrorCode.AUTH_CONTEXT_MISSING, 401),
])
def test_projection_errors_are_standard_rest_errors(client, monkeypatch, code, status):
    def fail(*args, **kwargs):
        raise McpSafeError(code)
    monkeypatch.setattr(facts_v2, 'read_training_detail', fail)
    result = client.get('/api/mobile/training/detail?record_ref=workout_log:1')
    assert result.status_code == status
    assert result.json()['code'] == code.value
    assert set(result.json()) == {'code', 'message'}


def test_series_actual_date_missing_zero_and_unbounded_page_independence(client, monkeypatch):
    actual = DAY - timedelta(days=1)
    rows = [(SimpleNamespace(activity_date=actual, actual_distance_km=0.1,
                            status_normalized='completed_normal'),
             SimpleNamespace(workout_date=DAY-timedelta(days=80))) for _ in range(25)]
    rows.append((SimpleNamespace(activity_date=DAY, actual_distance_km=None,
                                 status_normalized='completed_normal'), None))
    rows.append((SimpleNamespace(activity_date=DAY, actual_distance_km=5,
                                 status_normalized='completed_normal'), None))
    monkeypatch.setattr(service, '_query_logs', lambda *args: rows)
    monkeypatch.setattr(service, 'count_unresolved_activities', lambda *args: 0)
    response = client.get('/api/mobile/series', params={'start_date': str(DAY-timedelta(days=2)), 'end_date': str(DAY)})
    assert response.status_code == 200
    result = response.json()
    assert result['as_of'] == str(DAY)
    assert result['items'][0]['distance_km'] == 0
    assert result['items'][0]['status'] == 'NO_RECORDED_TRAINING'
    assert result['items'][1]['distance_km'] == 2.5
    assert result['items'][1]['session_count'] == 25
    assert result['items'][2]['distance_km'] is None
    assert result['items'][2]['session_count'] == 2
    assert result['items'][2]['missing_distance_count'] == 1
    assert result['facts_collected_at'] and response.headers['cache-control'] == 'no-store'


@pytest.mark.parametrize('span,offset,expected', [(31, 0, 200), (32, 0, 400), (1, 1, 400), (0, 0, 400)])
def test_series_bounds(client, monkeypatch, span, offset, expected):
    monkeypatch.setattr(service, '_query_logs', lambda *args: [])
    monkeypatch.setattr(service, 'count_unresolved_activities', lambda *args: 0)
    result = client.get('/api/mobile/series', params={
        'start_date': str(DAY-timedelta(days=span-1)), 'end_date': str(DAY+timedelta(days=offset))})
    assert result.status_code == expected


def test_schema_does_not_accept_caller_identity_or_expose_writes():
    paths = make_app().openapi()['paths']
    assert set(paths) == {'/api/mobile/training', '/api/mobile/training/detail', '/api/mobile/series', '/api/mobile/activities'}
    for path in paths.values():
        assert set(path) == {'get'}
        assert all(p['name'] != 'user_id' for p in path['get']['parameters'])


def test_authentication_required_without_database():
    with TestClient(make_app()) as value:
        for path in ['/training', '/training/detail?record_ref=workout_log:1',
                     '/series?start_date=2026-07-21&end_date=2026-07-21']:
            assert value.get('/api/mobile' + path).status_code == 401


def test_wider_mcp_cursor_cannot_widen_mobile_window(client, monkeypatch):
    monkeypatch.setattr(facts_v2, 'decode_cursor', lambda _: {
        'start': str(DAY-timedelta(days=60)), 'end': str(DAY), 'days': 61})
    assert client.get('/api/mobile/training?cursor=synthetic').status_code == 400


def test_forwarded_window_is_inclusive_consistent_and_server_owned(client, monkeypatch):
    def capture(db, user_id, **kwargs):
        assert user_id == 17
        assert kwargs['days'] == 28
        assert kwargs['start_date'] == DAY-timedelta(days=27)
        assert kwargs['end_date'] == DAY
        raise McpSafeError(McpErrorCode.DATA_UNAVAILABLE)
    monkeypatch.setattr(facts_v2, 'read_training', capture)
    result = client.get('/api/mobile/training', params={
        'start_date': str(DAY-timedelta(days=27)), 'end_date': str(DAY), 'user_id': 999})
    assert result.status_code == 503


def test_series_zero_distance_is_known_and_non_completed_rows_excluded(client, monkeypatch):
    rows = [(SimpleNamespace(activity_date=DAY, actual_distance_km=0,
                            status_normalized='completed_normal'), None),
            (SimpleNamespace(activity_date=DAY, actual_distance_km=None,
                             status_normalized='not_started'), None)]
    monkeypatch.setattr(service, '_query_logs', lambda *args: rows)
    monkeypatch.setattr(service, 'count_unresolved_activities', lambda *args: 2)
    result = client.get('/api/mobile/series', params={'start_date': str(DAY), 'end_date': str(DAY)}).json()
    assert result['items'][0]['distance_km'] == 0
    assert result['items'][0]['session_count'] == 1
    assert result['items'][0]['status'] == 'RECORDED_TRAINING'
    assert result['unresolved_activity_count'] == 2
    assert 'UNRESOLVED_ACTIVITIES_EXCLUDED' in result['gaps']
