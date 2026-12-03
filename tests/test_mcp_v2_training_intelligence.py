import asyncio
import json
from datetime import date, datetime

import pytest
from mcp import Client
from sqlalchemy import select

from planner_core.database.models import ExternalAccountConnection, ExternalActivity, UserAccount
from server.common.exceptions import BadRequestError
from server.mcp.context import McpExecutionContext, McpRequestIdentity
from server.mcp.server import create_mcp_server
from server.services.activity_query_service import ActivityQuery, read_activity_page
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
