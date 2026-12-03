"""Single source for public MCP discovery metadata and accepted arguments."""
PRODUCT_VERSION = '0.16.8'
MCP_SERVER_VERSION = PRODUCT_VERSION + '-facts-v3.4-quality'
TOOL_ARGUMENTS = {
    'get_today_plan': frozenset(),
    'get_recent_training': frozenset({'days', 'limit', 'cursor', 'start_date', 'end_date'}),
    'get_runner_state': frozenset(),
    'retrieve_training_knowledge': frozenset({'query', 'top_k', 'categories', 'tags', 'language'}),
    'get_training_detail': frozenset({'record_ref', 'activity_ref'}),
    'get_recovery_trend': frozenset({'days', 'start_date', 'end_date'}),
}
PLAN_WRITE_SCOPE = "mcp:training_plan:write"
PLAN_DIRECT_SCOPE = "mcp:training_plan:direct_write"
MANAGEMENT_SCOPE = 'mcp:training_management:write'
CHANGESET_SCOPE = 'mcp:training_plan:changeset'
CHANGESET_ARGUMENTS = {'propose_training_plan_changes': frozenset({'request'})}
EXPLICIT_SYNC_SCOPE = 'mcp:training_sync:request'
EXPLICIT_SYNC_ARGUMENTS = {'request_training_sync': frozenset({'provider', 'scope', 'start_date', 'end_date', 'client_request_id'})}
MANAGEMENT_READ_ARGUMENTS = {
    'list_workout_templates': frozenset({'limit','before_id','archived'}),
    'get_workout_template': frozenset({'template_id'}),
    'get_scheduled_workout': frozenset({'workout_id'}),
}
MANAGEMENT_WRITE_ARGUMENTS = {'propose_training_management': frozenset({'change'})}
PLAN_WRITE_ARGUMENTS = {
    "get_training_plan": frozenset({"start_date", "end_date", "cycle_id"}),
    "propose_training_plan": frozenset({"operations", "client_request_id"}),
    "apply_training_plan": frozenset({"proposal_ref", "content_hash"}),
    "get_training_plan_proposal_status": frozenset({"proposal_ref"}),
    "get_training_plan_write_capabilities": frozenset(),
    "write_training_plan": frozenset({"operations", "client_request_id", "dry_run"}),
}
PLAN_WRITE_SCOPED = frozenset(PLAN_WRITE_ARGUMENTS) - {"get_training_plan", "get_training_plan_write_capabilities", "write_training_plan"}

INTELLIGENCE_ARGUMENTS = {
    'list_activities': frozenset({'query', 'cursor'}),
    'get_activity_segments': frozenset({'activity_ref'}),
    'get_sync_status': frozenset(),
    'get_workout_evaluation': frozenset({'record_ref', 'activity_ref'}),
    'compare_activities': frozenset({'target_log_ref', 'candidate_log_refs'}),
    'preview_workout_specification': frozenset({'workout', 'scope'}),
    'list_training_cycles': frozenset({'limit', 'before_id'}),
    'get_training_cycle': frozenset({'cycle_id'}),
    'get_provider_capabilities': frozenset(),
    'get_training_load_trend': frozenset({'start_date', 'end_date'}),
    'get_fitness_assessment': frozenset(),
    'get_runner_intelligence': frozenset({'as_of'}),
}
