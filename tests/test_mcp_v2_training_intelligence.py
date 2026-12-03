import asyncio
import json
from datetime import date, datetime

import pytest
from mcp import Client
from sqlalchemy import select

from planner_core.database.models import ExternalAccountConnection, ExternalActivity, PlannedWorkout, UserAccount, WorkoutLog
from planner_core.enums import WorkoutStatusNormalized
from server.common.exceptions import BadRequestError
from server.mcp.context import McpExecutionContext, McpRequestIdentity
from server.mcp.server import create_mcp_server
from server.services.activity_query_service import ActivityQuery, read_activity_page
from server.services.training_resource_reads import read_load_trend
from tests.test_mcp_training_plan_write import lab  # noqa: F401


def test_activity_search_units_visibility_keyset_and_protocol(lab):
    _, factory, _, _, owner, _, _ = lab
    start = end = date(2026, 7, 22)
    with factory.begin() as db:
        other = db.scalar(select(UserAccount.id).where(UserAccount.id != owner))
        a = ExternalAccountConnection(user_id=owner, provider='garmin')
        b = ExternalAccountConnection(user_id=other, provider='garmin')
        db.add_all([a,b]); db.flush()
        def activity(uid, conn, ident, meters=6000, **extra):
            return ExternalActivity(user_id=uid, connection_id=conn, external_activity_id=ident, connector_version='synthetic',
                                    provider='garmin', activity_date=end, start_time_local=datetime(2026,7,22,8),
                                    activity_type='running', distance_m=meters, duration_seconds=1800,
                                    average_pace_seconds_per_km=300, activity_name='non_public_name', **extra)
        owned = [activity(owner, a.id, f'owned-{i}') for i in range(3)]
        db.add_all(owned + [activity(other,b.id,'other'), activity(owner,a.id,'deleted', source_deleted=True),
                            activity(owner,a.id,'too-short',meters=2000), activity(owner,a.id,'ignored', processing_status='ignored')])
        db.flush()
        expected = [f'external_activity:{row.id}' for row in reversed(owned)]

    query = ActivityQuery(start_date=start,end_date=end,min_distance_m=5000,max_pace_seconds_per_km=330,limit=2)
    with factory() as db:
        first = read_activity_page(db, owner, query)
        rest = read_activity_page(db, owner, query, first.next_cursor)
        assert [row.activity_ref for row in first.items+rest.items] == expected
        assert rest.next_cursor is None
        with pytest.raises(BadRequestError):
            read_activity_page(db, other, query, first.next_cursor)
        with pytest.raises(BadRequestError):
            read_activity_page(db, owner, query.model_copy(update={'min_distance_m': 5500}), first.next_cursor)

    async def protocol():
        context = McpExecutionContext(identity_provider=lambda: McpRequestIdentity(owner), session_factory=factory)
        async with Client(create_mcp_server(context, enable_training_intelligence=True)) as client:
            listing = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert listing['list_activities'].annotations.read_only_hint
            assert '$ref' not in str(listing['list_activities'].input_schema)
            resource = await client.read_resource('gaitlogic://capabilities')
            assert set(listing)==set(json.loads(resource.contents[0].text)['data']['exposed_tools'])
            result = await client.call_tool('list_activities', {'query': query.model_dump(mode='json')})
            assert not result.is_error
            assert [row['activity_ref'] for row in result.structured_content['items']] == expected[:2]
            assert 'non_public_name' not in str(result.structured_content)

    asyncio.run(protocol())


def test_protocol_reuses_workout_metrics_and_exact_vs_estimated_workout_targets(lab):
    _, factory, _, _, owner, _, _ = lab
    with factory.begin() as db:
        log = WorkoutLog(user_id=owner, activity_date=date(2026,7,22), is_unplanned=True,
                         status_normalized=WorkoutStatusNormalized.completed_normal,
                         actual_distance_km=5, actual_duration_seconds=1400)
        db.add(log); db.flush()
        ref = f'workout_log:{log.id}'

    async def protocol():
        context = McpExecutionContext(identity_provider=lambda: McpRequestIdentity(owner), session_factory=factory)
        async with Client(create_mcp_server(context, enable_training_intelligence=True)) as client:
            reply = await client.call_tool('get_workout_evaluation', {'record_ref': ref})
            assert not reply.is_error
            assert reply.structured_content['physiological_intensity'] == 'UNKNOWN'
            assert reply.structured_content['actual_structure_type'] == 'UNKNOWN'
            assert reply.structured_content['segments'] == []
            assert {m['metric_id']:m['value'] for m in reply.structured_content['metrics']}['distance_km'] == 5
            comparison = await client.call_tool('compare_activities', {'target_log_ref': ref, 'candidate_log_refs': [ref]})
            assert comparison.structured_content['sample_count']==0
            run = {'kind':'RUN', 'end':{'kind':'DISTANCE','meters':2000},
                   'target':{'kind':'PACE_RANGE','fastest_seconds_per_km':200,'slowest_seconds_per_km':202}}
            recovery = {'kind':'RECOVERY','end':{'kind':'TIME','seconds':90}}
            reply = await client.call_tool('preview_workout_specification', {'scope':'MAIN_SET_ONLY', 'workout': {
                'name':'Synthetic', 'steps':[{'kind':'REPEAT','iterations':2,'steps':[run,recovery]}, run],
            }})
            assert not reply.is_error
            assert reply.structured_content['scope']=='MAIN_SET_ONLY'
            data = reply.structured_content['summary']
            assert data['executable_steps']==5 and data['main_run_distance_target_m']==6000
            assert data['recovery_time_target_s']==180 and data['exact_distance_target_m'] is None
            assert data['pace_target_time_lower_s']==1380 and data['pace_target_time_upper_s']==1392

    asyncio.run(protocol())


def test_cycle_ownership_and_session_load_uses_actual_not_plan_date(lab):
    _, factory, _, _, owner, _, legacy = lab
    actual = date(2026, 7, 22)
    with factory.begin() as db:
        plan = db.get(PlannedWorkout, legacy)
        cycle_id = plan.cycle_id
        stranger = db.scalar(select(UserAccount.id).where(UserAccount.id != owner))
        db.add(WorkoutLog(user_id=owner, planned_workout_id=legacy, activity_date=actual,
                          actual_duration_seconds=1800, rpe=4, status_normalized=WorkoutStatusNormalized.completed_normal))
    with factory() as db:
        result = read_load_trend(db, owner, date(2026,7,21), actual)
        assert result.items[0].recorded_srpe_au is None
        assert result.items[1].recorded_srpe_au == 120
        assert result.items[1].srpe_recorded_completed_count == 1

    async def protocol():
        permitted = McpExecutionContext(identity_provider=lambda:McpRequestIdentity(owner),session_factory=factory)
        refused = McpExecutionContext(identity_provider=lambda:McpRequestIdentity(stranger),session_factory=factory)
        async with Client(create_mcp_server(permitted,enable_training_intelligence=True)) as client:
            listing = await client.call_tool('list_training_cycles', {'limit':1})
            assert listing.structured_content['cycles'][0]['cycle_id']==cycle_id
            detail = await client.call_tool('get_training_cycle', {'cycle_id': cycle_id})
            assert len(detail.structured_content['blocks'])==1
        async with Client(create_mcp_server(refused,enable_training_intelligence=True)) as client:
            detail = await client.call_tool('get_training_cycle', {'cycle_id':cycle_id})
            assert detail.is_error
            assert 'synthetic' not in str(detail.content)

    asyncio.run(protocol())
