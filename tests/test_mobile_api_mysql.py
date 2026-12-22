"""Coordinator-run isolated MySQL API regressions; never infer a business DB."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from planner_core.database.models import WorkoutLog
from planner_core.enums import WorkoutStatusNormalized
from server.api.deps import get_db
from server.mcp import facts_v2
from server.services import auth_service
from tests.test_mcp_facts_v3_mysql import DAY, engine, sample  # noqa: F401
from tests.test_mobile_api import make_app

pytestmark = pytest.mark.mysql_integration


def test_password_login_to_mobile_facts_and_account_switch(sample, monkeypatch):
    from types import SimpleNamespace
    from server.api.routes import auth as auth_routes
    from server.security import admission
    db, users, log, _ = sample
    monkeypatch.setattr(auth_service, 'signing_key', lambda: b'mobile-synthetic-isolated-auth-key')
    monkeypatch.setattr(facts_v2, 'signing_key', lambda: b'mobile-synthetic-isolated-auth-key')
    # This verifies password/JWT/business reads, not rate-budget middleware.
    monkeypatch.setattr(admission, 'get_settings', lambda: SimpleNamespace(security_controls_enabled=False))
    password = 'synthetic-mobile-password-not-for-real-use'
    for user in users:
        user.password_hash = auth_service.hash_password(password)
    db.commit()
    app = make_app()
    app.include_router(auth_routes.router, prefix='/api')
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as client:
        assert client.post('/api/auth/login', json={'username': users[0].username, 'password': 'wrong'}).status_code == 401
        for index, user in enumerate(users):
            response = client.post('/api/auth/login', json={'username': user.username, 'password': password})
            assert response.status_code == 200
            headers = {'Authorization': 'Bearer ' + response.json()['access_token']}
            assert client.get('/api/auth/me', headers=headers).json()['id'] == user.id
            result = client.get('/api/mobile/training', headers=headers)
            assert result.status_code == 200
            assert result.json()['summary']['total_sessions'] == (1 if index == 0 else 0)


@pytest.fixture
def api(sample, monkeypatch):
    db, users, log, acts = sample
    key = lambda: b'mobile-synthetic-test-key-not-for-deployment'
    monkeypatch.setattr(auth_service, 'signing_key', key)
    monkeypatch.setattr(facts_v2, 'signing_key', key)
    app = make_app()
    # Only DB access is overridden. The real JWT decoder and user lookup run.
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as client:
        yield client, [{'Authorization': 'Bearer ' + auth_service.create_access_token(u)} for u in users]


def add_log(db, user_id, day, distance):
    log = WorkoutLog(user_id=user_id, activity_date=day, is_unplanned=True,
                     source_type='manual', status_normalized=WorkoutStatusNormalized.completed_normal,
                     actual_distance_km=distance, review_note='PRIVATE_SENTINEL')
    db.add(log)
    db.flush()
    return log


def test_real_jwt_users_mcp_token_rejected_and_no_identity_injection(api, sample):
    client, headers = api
    db, users, log, acts = sample
    assert client.get('/api/mobile/training', headers=headers[0]).json()['summary']['total_sessions'] == 1
    result = client.get('/api/mobile/training', headers=headers[1], params={'user_id': users[0].id})
    assert result.json()['items'] == []
    for ref in [f'workout_log:{log.id}', f'external_activity:{acts[1].id}']:
        assert client.get('/api/mobile/training/detail', headers=headers[1], params={'record_ref': ref}).status_code == 404
    mcp = auth_service.create_mcp_access_token(users[0])
    assert client.get('/api/mobile/training', headers={'Authorization': 'Bearer ' + mcp}).status_code == 401


def test_full_window_unplanned_pagination_and_user_cursor_binding(api, sample):
    client, headers = api
    db, users, log, acts = sample
    new = [add_log(db, users[0].id, DAY-timedelta(days=n % 7), 1) for n in range(24)]
    db.commit()
    seen = []
    params = {'days': 28, 'limit': 10}
    while True:
        response = client.get('/api/mobile/training', headers=headers[0], params=params)
        assert response.status_code == 200
        result = response.json()
        assert result['summary']['total_sessions'] == 25
        assert result['summary']['total_distance_km'] == 42.5
        seen.extend(item['record_ref'] for item in result['items'])
        if not result['next_cursor']:
            break
        params['cursor'] = result['next_cursor']
        assert client.get('/api/mobile/training', headers=headers[1], params=params).status_code == 400
    assert len(seen) == len(set(seen)) == 25
    assert {f'workout_log:{item.id}' for item in new}.issubset(seen)
    series = client.get('/api/mobile/series', headers=headers[0], params={
        'start_date': str(DAY-timedelta(days=27)), 'end_date': str(DAY)}).json()
    assert sum(item['session_count'] for item in series['items']) == 25
    assert sum(item['distance_km'] for item in series['items']) == 42.5
    changed = client.get('/api/mobile/training', headers=headers[0], params={'days': 28, 'limit': 10}).json()['next_cursor']
    log.actual_distance_km = 20
    db.commit()
    assert client.get('/api/mobile/training', headers=headers[0], params={'days': 28, 'limit': 10, 'cursor': changed}).status_code == 409


def test_detail_multiple_activities_and_direct_activity(api, sample):
    client, headers = api
    db, users, log, acts = sample
    params = {'record_ref': f'workout_log:{log.id}'}
    summary = client.get('/api/mobile/training/detail', headers=headers[0], params=params)
    assert summary.json()['selection_required']
    assert summary.json()['linked_activity_count'] == 3
    assert summary.json()['segments'] == []
    params['activity_ref'] = f'external_activity:{acts[1].id}'
    detail = client.get('/api/mobile/training/detail', headers=headers[0], params=params)
    assert detail.json()['record']['distance_km'] == 18.5
    assert detail.json()['selected_activity']['distance_km'] == 15
    assert len(detail.json()['segments']) == 2
    assert 'PRIVATE_SENTINEL' not in detail.text
    assert detail.headers['X-Facts-Collected-At']
    params['activity_ref'] = f'external_activity:{acts[3].id}'
    assert client.get('/api/mobile/training/detail', headers=headers[0], params=params).status_code == 404
    direct = client.get('/api/mobile/training/detail', headers=headers[0], params={'record_ref': f'external_activity:{acts[1].id}'})
    assert direct.json()['record'] is None
    assert direct.json()['selected_activity']['distance_km'] == 15


def test_series_actual_not_plan_date_missing_and_other_user(api, sample):
    client, headers = api
    db, users, log, acts = sample
    add_log(db, users[0].id, DAY, None)
    add_log(db, users[0].id, DAY-timedelta(days=1), 3)
    add_log(db, users[1].id, DAY-timedelta(days=1), 99)
    db.commit()
    params = {'start_date': str(DAY-timedelta(days=2)), 'end_date': str(DAY)}
    response = client.get('/api/mobile/series', headers=headers[0], params=params)
    assert response.status_code == 200
    result = response.json()
    assert result['as_of'] == str(DAY)
    assert [item['distance_km'] for item in result['items']] == [0, 3, None]
    assert [item['session_count'] for item in result['items']] == [0, 1, 2]
    assert result['items'][0]['status'] == 'NO_RECORDED_TRAINING'
    assert result['items'][2]['missing_distance_count'] == 1
    assert 'MISSING_RECORDED_DISTANCE' in result['gaps']
    assert 'PRIVATE_SENTINEL' not in response.text
    other = client.get('/api/mobile/series', headers=headers[1], params=params).json()
    assert [item['distance_km'] for item in other['items']] == [0, 99, 0]


def test_inclusive_training_boundaries_and_historical_as_of(api, sample):
    client, headers = api
    db, users, log, acts = sample
    add_log(db, users[0].id, DAY-timedelta(days=27), 2)
    add_log(db, users[0].id, DAY-timedelta(days=28), 10)
    db.commit()
    result = client.get('/api/mobile/training', headers=headers[0], params={
        'days': 28, 'start_date': str(DAY-timedelta(days=27)), 'end_date': str(DAY)})
    assert result.status_code == 200
    assert result.json()['summary']['total_distance_km'] == 20.5
    historical = client.get('/api/mobile/training', headers=headers[0], params={
        'start_date': str(DAY-timedelta(days=27)), 'end_date': str(DAY-timedelta(days=27))}).json()
    assert historical['as_of'] == str(DAY)
    assert historical['range_end'] == str(DAY-timedelta(days=27))


@pytest.mark.parametrize('path,params,expected', [
    ('/training', {'days': 1}, 200),
    ('/training', {'days': 28}, 200),
    ('/training', {'days': 29}, 400),
    ('/training', {'start_date': str(DAY)}, 400),
    ('/training', {'start_date': str(DAY), 'end_date': str(DAY+timedelta(days=1))}, 400),
    ('/training', {'start_date': str(DAY), 'end_date': str(DAY-timedelta(days=1))}, 400),
    ('/training', {'days': 2, 'start_date': str(DAY), 'end_date': str(DAY)}, 400),
    ('/series', {'start_date': str(DAY-timedelta(days=30)), 'end_date': str(DAY)}, 200),
    ('/series', {'start_date': str(DAY-timedelta(days=31)), 'end_date': str(DAY)}, 400),
    ('/series', {'start_date': str(DAY), 'end_date': str(DAY+timedelta(days=1))}, 400),
])
def test_real_api_range_validation(api, path, params, expected):
    client, headers = api
    assert client.get('/api/mobile'+path, headers=headers[0], params=params).status_code == expected


def test_api_executes_only_selects(api, sample, engine):
    client, headers = api
    db, users, log, acts = sample
    def only_reads(_conn, _cursor, statement, *_args):
        assert statement.lstrip().split()[0].upper() == 'SELECT'
    event.listen(engine, 'before_cursor_execute', only_reads)
    try:
        for path, params in [('/training', {'days': 28}),
                             ('/training/detail', {'record_ref': f'workout_log:{log.id}'}),
                             ('/series', {'start_date': str(DAY), 'end_date': str(DAY)})]:
            assert client.get('/api/mobile'+path, headers=headers[0], params=params).status_code == 200
        assert not db.new and not db.dirty and not db.deleted
    finally:
        event.remove(engine, 'before_cursor_execute', only_reads)
