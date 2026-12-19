from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from planner_core.config import Settings
from server.agent.enums import AgentIntent, AgentRiskLevel, AgentRunStatus, AgentToolStatus
from server.agent.errors import AgentErrorCode
from server.agent.orchestrator import GaitLogicCoachAgent
from server.agent.providers.errors import AgentProviderError
from server.agent.providers.openai_compatible import (
    OpenAICompatibleAgentGateway,
    redact_provider_text,
)
from server.agent.providers.schemas import (
    ProviderAgentModelOutput,
    ProviderTodayModelOutput,
)
from server.agent.registry import AgentToolRegistry
from server.agent.schemas import (
    AgentContext,
    AgentModelOutput,
    AgentRequest,
    AgentToolDefinition,
)
from server.agent.tool import AgentTool
from server.agent.today_recommendation import TodayRecommendationValidator
from server.agent.trace import AgentTrace
from tests.agent_tool_fakes import NOW
from server.provider_reliability import ProviderFailureCategory


class FakeCompletions:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeClient:
    def __init__(self, responses):
        self.completions = FakeCompletions(responses)
        self.chat = SimpleNamespace(completions=self.completions)


class ProviderFailure(Exception):
    def __init__(self, status_code: int):
        super().__init__("secret provider response")
        self.status_code = status_code


class ConnectTimeout(Exception):
    pass


class ReadTimeout(Exception):
    pass


def settings(**updates) -> Settings:
    values = {
        "COACH_AGENT_ENABLED": True,
        "COACH_AGENT_API_KEY": "fictional-key",
        "COACH_AGENT_BASE_URL": "https://api.example.com/v1",
        "COACH_AGENT_MODEL": "fictional-model",
        "COACH_AGENT_MAX_RETRIES": 1,
    }
    values.update({key.upper(): value for key, value in updates.items()})
    return Settings(_env_file=None, **values)


def context() -> AgentContext:
    return AgentContext(
        request_id="8c785ddb-a652-4fe4-a048-88350c183cc7",
        user_id=1001,
        intent=AgentIntent.EXPLAIN_RUNNER_STATE,
        current_time=NOW,
        timezone="Asia/Shanghai",
        runner_state={"overall_state": "UNKNOWN"},
    )


def today_context() -> AgentContext:
    return AgentContext(
        request_id="8c785ddb-a652-4fe4-a048-88350c183cc7",
        user_id=1001,
        intent=AgentIntent.TODAY_RECOMMENDATION,
        current_time=NOW,
        timezone="Asia/Shanghai",
        today_workout={"workout_status": "PLANNED"},
        today_evaluation={
            "data_status": "AVAILABLE",
            "decision": "passed_with_notice",
            "risk_level": "MODERATE",
            "evidence": ["distance_7d_km"],
            "warnings": [
                {
                    "code": "SERVER_REVIEW_NOTICE",
                    "message": "Review deterministic facts.",
                }
            ],
            "limitations": [
                {
                    "code": "SERVER_DATA_LIMIT",
                    "message": "One deterministic field is limited.",
                }
            ],
            "rule_hits": [
                {
                    "rule_code": "TODAY_PUBLIC_RULE",
                    "explanation": "Existing rule evidence.",
                }
            ],
        },
        data_quality={"data_status": "AVAILABLE"},
    )


def test_today_request_includes_server_owned_qualitative_constraints() -> None:
    fake = FakeClient(
        [
            response(
                content=json.dumps(
                    {
                        "answer": "Use the existing plan qualitatively.",
                        "summary": "Proceed with the plan.",
                        "key_evidence_ids": ["evidence_1"],
                        "knowledge_reference_ids": [],
                    }
                )
            )
        ]
    )
    gateway = OpenAICompatibleAgentGateway(
        settings(coach_agent_response_format_mode="json_object"),
        client_factory=lambda *_args: fake,
    )

    gateway.generate(
        system_instructions="safe",
        user_message="fictional today question",
        context=today_context(),
        tools=[],
        trace=AgentTrace(request_id=today_context().request_id),
    )

    payload = json.loads(fake.completions.calls[0]["messages"][1]["content"])
    constraints = payload["response_constraints"]
    assert constraints["narrative_style"] == "qualitative_only"
    assert constraints["forbid_new_distance_or_duration_numbers"] is True
    assert "user_id" not in payload["context"]


def test_explain_request_includes_server_owned_fact_constraints() -> None:
    fake = FakeClient(
        [
            response(
                content=json.dumps(
                    {
                        "answer": "Explain only supplied state.",
                        "intent": "EXPLAIN_RUNNER_STATE",
                    }
                )
            )
        ]
    )
    gateway = OpenAICompatibleAgentGateway(
        settings(coach_agent_response_format_mode="json_object"),
        client_factory=lambda *_args: fake,
    )

    gateway.generate(
        system_instructions="safe",
        user_message="fictional state question",
        context=context(),
        tools=[],
        trace=AgentTrace(request_id=context().request_id),
    )

    payload = json.loads(fake.completions.calls[0]["messages"][1]["content"])
    constraints = payload["response_constraints"]
    assert constraints["use_only_supplied_runner_state_facts"] is True
    assert constraints["forbid_calculated_or_inferred_training_numbers"] is True
    assert constraints["knowledge_reference_ids_must_match_available_ids"] is True


def response(
    *,
    content=None,
    tool_calls=None,
    reasoning_content=None,
    finish_reason="stop",
):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason=finish_reason,
                message=SimpleNamespace(
                    content=content,
                    tool_calls=tool_calls or [],
                    reasoning_content=reasoning_content,
                )
            )
        ],
        usage=SimpleNamespace(prompt_tokens=120, completion_tokens=30, total_tokens=150),
    )


def run_gateway(
    fake: FakeClient,
    *,
    configured: Settings | None = None,
    tools=None,
    agent_context: AgentContext | None = None,
):
    active_context = agent_context or context()
    gateway = OpenAICompatibleAgentGateway(
        configured or settings(), client_factory=lambda _settings, _url: fake
    )
    trace = AgentTrace(request_id=active_context.request_id)
    output = gateway.generate(
        system_instructions="safe fixed prompt",
        user_message="Explain fictional state",
        context=active_context,
        tools=tools or [],
        trace=trace,
    )
    return gateway, output, trace


def test_valid_structured_output_and_json_schema_request() -> None:
    payload = {
        "answer": "The state is unknown.",
        "intent": "EXPLAIN_RUNNER_STATE",
        "risk_level": "UNKNOWN",
    }
    fake = FakeClient([response(content=json.dumps(payload))])
    gateway, output, _ = run_gateway(fake)
    assert output.answer == "The state is unknown."
    call = fake.completions.calls[0]
    assert call["response_format"]["type"] == "json_schema"
    assert call["response_format"]["json_schema"]["strict"] is True
    assert "tools" not in call
    assert "tool_choice" not in call
    assert gateway.last_usage.total_tokens == 150


def test_explicit_json_schema_preserves_exact_request_contract() -> None:
    fake = FakeClient(
        [response(content=json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "safe"}))]
    )
    run_gateway(
        fake,
        configured=settings(COACH_AGENT_RESPONSE_FORMAT_MODE="json_schema"),
    )
    response_format = fake.completions.calls[0]["response_format"]
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["name"] == "agent_model_output"
    assert response_format["json_schema"]["strict"] is True
    assert (
        response_format["json_schema"]["schema"]
        == ProviderAgentModelOutput.model_json_schema()
    )
    schema_text = json.dumps(response_format["json_schema"]["schema"])
    assert "key_evidence_ids" not in schema_text
    assert '"key_evidence"' not in schema_text
    assert set(response_format["json_schema"]["schema"]["properties"]) == {
        "answer",
        "summary",
        "warnings",
        "limitations",
        "knowledge_reference_ids",
    }
    assert "intent" not in schema_text
    assert "used_tool_call_ids" not in schema_text


def test_today_json_schema_contains_only_narrative_and_evidence_ids() -> None:
    payload = {
        "answer": "Use the existing plan cautiously.",
        "summary": "Proceed cautiously.",
        "key_evidence_ids": ["evidence_1"],
    }
    fake = FakeClient([response(content=json.dumps(payload))])
    run_gateway(fake, agent_context=today_context())
    response_format = fake.completions.calls[0]["response_format"]
    assert response_format["json_schema"]["name"] == "provider_today_output"
    assert (
        response_format["json_schema"]["schema"]
        == ProviderTodayModelOutput.model_json_schema()
    )
    assert set(response_format["json_schema"]["schema"]["properties"]) == {
        "answer",
        "summary",
        "key_evidence_ids",
        "knowledge_reference_ids",
    }


def test_json_object_request_is_exact_and_ignores_unknown_provider_settings() -> None:
    fake = FakeClient(
        [response(content=json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "safe"}))]
    )
    _gateway, _output, trace = run_gateway(
        fake,
        configured=settings(
            COACH_AGENT_RESPONSE_FORMAT_MODE="json_object",
            COACH_AGENT_RESPONSE_FORMAT='{"type":"text"}',
            COACH_AGENT_EXTRA_BODY='{"unsafe":true}',
        ),
    )
    call = fake.completions.calls[0]
    assert call["response_format"] == {"type": "json_object"}
    assert call["extra_body"] == {"thinking": {"type": "enabled"}}
    assert set(call) == {
        "model",
        "messages",
        "response_format",
        "max_tokens",
        "extra_body",
        "reasoning_effort",
    }
    assert call["reasoning_effort"] == "high"
    provider_events = [
        event for event in trace.events if event.provider_alias is not None
    ]
    assert provider_events
    assert all(event.response_format_mode == "json_object" for event in provider_events)
    assert "json_schema" not in json.dumps(
        [event.model_dump(mode="json") for event in provider_events]
    )


@pytest.mark.parametrize(
    ("thinking_mode", "expected_type"),
    [("disabled", "disabled"), ("enabled", "enabled")],
)
def test_coach_analysis_honors_deployment_thinking_mode(
    thinking_mode: str,
    expected_type: str,
) -> None:
    fake = FakeClient(
        [response(content=json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "safe"}))]
    )
    gateway, _output, _trace = run_gateway(
        fake,
        configured=settings(
            COACH_AGENT_RESPONSE_FORMAT_MODE="json_object",
            COACH_AGENT_THINKING_MODE=thinking_mode,
        ),
    )

    assert fake.completions.calls[0]["extra_body"] == {
        "thinking": {"type": expected_type}
    }
    assert gateway.last_response_metadata["thinking_enabled"] == (thinking_mode == "enabled")
    if thinking_mode == "enabled":
        assert fake.completions.calls[0]["reasoning_effort"] == "high"
        assert "temperature" not in fake.completions.calls[0]
    else:
        assert fake.completions.calls[0]["temperature"] == 0.2
        assert "reasoning_effort" not in fake.completions.calls[0]


def test_today_evidence_ids_materialize_to_canonical_public_text() -> None:
    payload = {
        "answer": "Use the existing plan cautiously.",
        "summary": "Proceed cautiously.",
        "key_evidence_ids": ["evidence_3", "evidence_1"],
    }
    fake = FakeClient([response(content=json.dumps(payload))])
    _gateway, output, _trace = run_gateway(
        fake,
        configured=settings(COACH_AGENT_RESPONSE_FORMAT_MODE="json_object"),
        agent_context=today_context(),
    )
    assert output.today_recommendation is not None
    assert output.today_recommendation.key_evidence == [
        "distance_7d_km",
        "Existing rule evidence.",
    ]
    assert output.today_recommendation.decision == "PROCEED_WITH_CAUTION"
    assert output.today_recommendation.planned_workout_status == "PLANNED"
    assert output.today_recommendation.data_quality == "AVAILABLE"
    assert output.risk_level == AgentRiskLevel.MODERATE
    assert [item.code for item in output.warnings] == ["SERVER_REVIEW_NOTICE"]
    assert [item.code for item in output.limitations] == ["SERVER_DATA_LIMIT"]
    assert TodayRecommendationValidator().validate(output, today_context()) == []
    serialized = output.model_dump(mode="json")
    assert "key_evidence_ids" not in json.dumps(serialized)
    provider_payload = json.loads(fake.completions.calls[0]["messages"][1]["content"])
    assert provider_payload["context"]["available_evidence"] == [
        {"id": "evidence_1", "text": "distance_7d_km"},
        {"id": "evidence_2", "text": "TODAY_PUBLIC_RULE"},
        {"id": "evidence_3", "text": "Existing rule evidence."},
    ]


@pytest.mark.parametrize(
    "payload_update",
    [
        {"key_evidence": ["distance_7d_km"]},
        {
            "key_evidence": ["distance_7d_km"],
            "key_evidence_ids": ["evidence_1"],
        },
        {"key_evidence_ids": ["evidence_99"]},
        {"key_evidence_ids": ["Evidence_1"]},
        {"key_evidence_ids": [" evidence_1"]},
        {"key_evidence_ids": ["evidence_1", "evidence_1"]},
        {"key_evidence_ids": []},
        {"key_evidence_ids": [1]},
        {"decision": "PROCEED_WITH_CAUTION", "key_evidence_ids": ["evidence_1"]},
        {"data_quality": {"data_status": "AVAILABLE"}, "key_evidence_ids": ["evidence_1"]},
    ],
)
def test_invalid_today_evidence_protocol_is_rejected(
    payload_update: dict,
) -> None:
    payload = {
        "answer": "Use the existing plan cautiously.",
        "summary": "Proceed cautiously.",
        **payload_update,
    }
    fake = FakeClient(
        [
            response(
                content=json.dumps(payload)
            )
        ]
    )
    with pytest.raises(AgentProviderError) as exc:
        run_gateway(
            fake,
            configured=settings(COACH_AGENT_MAX_RETRIES=0),
            agent_context=today_context(),
        )
    assert exc.value.code == AgentErrorCode.AGENT_MODEL_OUTPUT_INVALID
    assert len(fake.completions.calls) == 1


def test_task_profile_enables_thinking_even_when_legacy_mode_is_unset() -> None:
    fake = FakeClient(
        [response(content=json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "safe"}))]
    )
    run_gateway(fake, configured=settings(COACH_AGENT_THINKING_MODE="unset"))
    assert fake.completions.calls[0]["extra_body"] == {"thinking": {"type": "enabled"}}


def test_analysis_task_profile_honors_explicit_disabled_mode() -> None:
    fake = FakeClient(
        [response(content=json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "safe"}))]
    )
    run_gateway(
        fake,
        configured=settings(
            COACH_AGENT_THINKING_MODE="disabled",
            COACH_AGENT_EXTRA_BODY='{"unsafe":true}',
        ),
    )
    assert fake.completions.calls[0]["extra_body"] == {"thinking": {"type": "disabled"}}


def test_json_object_and_thinking_disabled_are_combined_without_other_fields() -> None:
    fake = FakeClient(
        [response(content=json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "safe"}))]
    )
    run_gateway(
        fake,
        configured=settings(
            COACH_AGENT_RESPONSE_FORMAT_MODE="json_object",
            COACH_AGENT_THINKING_MODE="disabled",
        ),
    )
    call = fake.completions.calls[0]
    assert call["response_format"] == {"type": "json_object"}
    assert call["extra_body"] == {"thinking": {"type": "disabled"}}
    assert call["temperature"] == 0.2
    assert "reasoning_effort" not in call


def test_thinking_mode_enabled_calls_provider() -> None:
    fake = FakeClient([response(content=json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "safe"}))])
    _gateway, output, _trace = run_gateway(
        fake,
        configured=settings(COACH_AGENT_THINKING_MODE="enabled"),
    )
    assert output.answer == "safe"
    assert fake.completions.calls[0]["extra_body"] == {"thinking": {"type": "enabled"}}


def test_reasoning_content_is_not_exposed_or_replayed_in_non_thinking_mode() -> None:
    payload = {
        "answer": "The final answer is safe.",
        "intent": "EXPLAIN_RUNNER_STATE",
        "risk_level": "UNKNOWN",
    }
    fake = FakeClient(
        [
            response(
                content=json.dumps(payload),
                reasoning_content="private chain of thought",
            )
        ]
    )
    _gateway, output, trace = run_gateway(
        fake,
        configured=settings(COACH_AGENT_THINKING_MODE="disabled"),
    )
    assert output.answer == "The final answer is safe."
    assert "reasoning_content" not in output.model_dump(mode="json")
    assert "private chain of thought" not in str(trace.model_dump(mode="json"))
    assert "private chain of thought" not in json.dumps(
        fake.completions.calls[0],
        ensure_ascii=False,
    )


def test_native_single_and_multiple_tool_calls_are_structured() -> None:
    native = [
        SimpleNamespace(function=SimpleNamespace(name="get_runner_state", arguments="{}")),
        SimpleNamespace(function=SimpleNamespace(name="get_training_data_quality", arguments='{"window_days":14}')),
    ]
    _gateway, output, _ = run_gateway(FakeClient([response(tool_calls=native)]))
    assert [item.tool_name for item in output.tool_calls] == [
        "get_runner_state", "get_training_data_quality"
    ]


@pytest.mark.parametrize(
    "native",
    [
        [SimpleNamespace(function=SimpleNamespace(name="get_runner_state", arguments="[]"))],
        [SimpleNamespace(function=SimpleNamespace(name="INVALID TOOL", arguments="{}"))],
    ],
)
def test_invalid_native_tool_calls_are_model_output_errors(native) -> None:
    fake = FakeClient([response(tool_calls=native)])
    with pytest.raises(AgentProviderError) as exc:
        run_gateway(fake)
    assert exc.value.code == AgentErrorCode.AGENT_MODEL_OUTPUT_INVALID
    assert len(fake.completions.calls) == 1


@pytest.mark.parametrize(
    "content",
    [
        "",
        "not json",
        "```json\n{}\n```",
        '{"intent":"EXPLAIN_RUNNER_STATE"',
        '{"summary":"missing required answer"}',
        '{"answer":[]}',
        '{"intent":"EXPLAIN_RUNNER_STATE","answer":"x","extra":1}',
    ],
)
def test_invalid_output_is_rejected_when_format_repair_budget_is_disabled(content: str) -> None:
    fake = FakeClient([response(content=content)])
    with pytest.raises(AgentProviderError) as exc:
        run_gateway(fake, configured=settings(COACH_AGENT_MAX_RETRIES=0))
    assert exc.value.code == AgentErrorCode.AGENT_MODEL_OUTPUT_INVALID
    assert len(fake.completions.calls) == 1


def test_parsed_provider_response_is_distinct_from_valid_structured_output() -> None:
    fake = FakeClient([response(content="not json")])

    with pytest.raises(AgentProviderError):
        gateway = OpenAICompatibleAgentGateway(
            settings(COACH_AGENT_MAX_RETRIES=0), client_factory=lambda *_args: fake
        )
        gateway.generate(
            system_instructions="safe fixed prompt",
            user_message="Explain fictional state",
            context=context(),
            tools=[],
            trace=AgentTrace(request_id=context().request_id),
        )

    assert gateway.last_response_metadata["provider_response_received"] is True
    assert gateway.last_usage.status == "FAILED"


def test_invalid_json_is_regenerated_once_without_replaying_raw_output() -> None:
    valid = json.dumps(
        {"intent": "EXPLAIN_RUNNER_STATE", "answer": "Safe regenerated answer."}
    )
    fake = FakeClient([response(content="not json"), response(content=valid)])

    gateway, output, trace = run_gateway(fake)

    assert output.answer == "Safe regenerated answer."
    assert len(fake.completions.calls) == 2
    repair_messages = fake.completions.calls[1]["messages"]
    assert "not json" not in json.dumps(repair_messages)
    assert any(
        message["role"] == "system" and "strictly follows" in message["content"]
        for message in repair_messages
    )
    assert gateway.last_response_metadata["format_repair_count"] == 1
    assert trace.events[-2].failure_category == "OUTPUT_PARSE_FAILED"
    assert trace.events[-2].final_status == "FORMAT_REPAIRING"


def test_schema_invalid_output_is_regenerated_once_and_still_uses_contract() -> None:
    valid = json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "Safe regenerated answer."})
    fake = FakeClient([response(content='{"answer":[]}'), response(content=valid)])

    _gateway, output, _trace = run_gateway(fake)

    assert output.answer == "Safe regenerated answer."
    assert len(fake.completions.calls) == 2
    assert fake.completions.calls[1]["response_format"] == fake.completions.calls[0]["response_format"]


def test_non_today_parser_ignores_legacy_server_owned_fields() -> None:
    payload = {
        "answer": "Facts were read and analysed.",
        "summary": "Training analysis completed.",
        "intent": "INVALID_PROVIDER_OWNED_VALUE",
        "risk_level": "INVALID_PROVIDER_OWNED_VALUE",
        "tool_calls": [],
        "used_tool_call_ids": ["not-a-uuid"],
        "today_recommendation": None,
        "warnings": [],
        "limitations": [],
        "knowledge_reference_ids": [],
    }
    _gateway, output, _trace = run_gateway(
        FakeClient([response(content=json.dumps(payload))])
    )

    assert output.intent == AgentIntent.EXPLAIN_RUNNER_STATE
    assert output.answer == payload["answer"]
    assert output.risk_level == AgentRiskLevel.UNKNOWN
    assert output.used_tool_call_ids == []


def test_format_repair_is_bounded_to_one_regeneration() -> None:
    fake = FakeClient([response(content="not json"), response(content="still not json")])

    with pytest.raises(AgentProviderError) as exc:
        run_gateway(fake)

    assert exc.value.code == AgentErrorCode.AGENT_MODEL_OUTPUT_INVALID
    assert len(fake.completions.calls) == 2


def test_native_tool_protocol_error_is_not_sent_to_format_repair() -> None:
    invalid_tool = [SimpleNamespace(function=SimpleNamespace(name="get_runner_state", arguments="[]"))]
    fake = FakeClient([response(tool_calls=invalid_tool)])

    with pytest.raises(AgentProviderError) as exc:
        run_gateway(fake)

    assert exc.value.category == ProviderFailureCategory.PROVIDER_TOOL_PROTOCOL_ERROR
    assert len(fake.completions.calls) == 1


def test_length_finish_reason_is_classified_and_retried_once() -> None:
    fake = FakeClient(
        [
            response(
                content='{"intent":"EXPLAIN_RUNNER_STATE","answer":"truncated"}',
                finish_reason="length",
            ),
            response(content="", reasoning_content="still thinking", finish_reason="length"),
        ]
    )
    with pytest.raises(AgentProviderError) as exc:
        run_gateway(fake)
    assert exc.value.code == AgentErrorCode.AGENT_MODEL_OUTPUT_INVALID
    assert exc.value.category == ProviderFailureCategory.PROVIDER_OUTPUT_TRUNCATED
    assert len(fake.completions.calls) == 2


def test_retryable_429_and_500_retry_once() -> None:
    payload = json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "safe", "risk_level": "UNKNOWN"})
    for status_code in (429, 500):
        fake = FakeClient([ProviderFailure(status_code), response(content=payload)])
        _gateway, output, _ = run_gateway(fake)
        assert output.answer == "safe"
        assert len(fake.completions.calls) == 2


@pytest.mark.parametrize("failure", [ConnectTimeout("secret"), ReadTimeout("secret")])
def test_connection_and_read_timeouts_retry_once(failure: Exception) -> None:
    payload = json.dumps(
        {"intent": "EXPLAIN_RUNNER_STATE", "answer": "safe", "risk_level": "UNKNOWN"}
    )
    fake = FakeClient([failure, response(content=payload)])
    _gateway, output, _ = run_gateway(fake)
    assert output.answer == "safe"
    assert len(fake.completions.calls) == 2


def test_authentication_failure_is_not_retried() -> None:
    fake = FakeClient([ProviderFailure(401)])
    with pytest.raises(AgentProviderError) as exc:
        run_gateway(fake)
    assert exc.value.code == AgentErrorCode.AGENT_PROVIDER_UNAVAILABLE
    assert len(fake.completions.calls) == 1


def test_bad_request_does_not_retry_or_switch_response_format() -> None:
    fake = FakeClient([ProviderFailure(400)])
    with pytest.raises(AgentProviderError) as exc:
        run_gateway(
            fake,
            configured=settings(COACH_AGENT_RESPONSE_FORMAT_MODE="json_object"),
        )
    assert exc.value.code == AgentErrorCode.AGENT_PROVIDER_UNAVAILABLE
    assert len(fake.completions.calls) == 1
    assert fake.completions.calls[0]["response_format"] == {"type": "json_object"}


def test_overlong_output_is_rejected_without_retry() -> None:
    fake = FakeClient(
        [
            response(
                content=json.dumps(
                    {"intent": "EXPLAIN_RUNNER_STATE", "answer": "x" * 12001}
                )
            )
        ]
    )
    with pytest.raises(AgentProviderError) as exc:
        run_gateway(fake, configured=settings(COACH_AGENT_MAX_RETRIES=0))
    assert exc.value.code == AgentErrorCode.AGENT_MODEL_OUTPUT_INVALID
    assert len(fake.completions.calls) == 1


def test_tool_schema_is_read_only_bounded_and_forbids_extra_arguments() -> None:
    definition = AgentToolDefinition(
        name="get_runner_state",
        description="read state",
        input_schema={"type": "object", "properties": {}},
        output_schema={"type": "object"},
        allowed_intents=[AgentIntent.EXPLAIN_RUNNER_STATE],
    )
    fake = FakeClient([response(content=json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "safe"}))])
    run_gateway(fake, tools=[definition])
    parameters = fake.completions.calls[0]["tools"][0]["function"]["parameters"]
    assert parameters["additionalProperties"] is False
    assert "user_id" not in parameters.get("properties", {})


def test_provider_request_removes_identity_and_redacts_contact_data() -> None:
    fake = FakeClient([response(content=json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "safe"}))])
    run_gateway(fake)
    request_text = fake.completions.calls[0]["messages"][1]["content"]
    assert "1001" not in request_text
    assert "user_id" not in request_text
    assert "request_id" not in request_text


def test_provider_text_redacts_email_and_phone() -> None:
    redacted = redact_provider_text("runner@example.test 13800138000")
    assert "runner@example.test" not in redacted
    assert "13800138000" not in redacted
    assert redacted == "[REDACTED_EMAIL] [REDACTED_PHONE]"


def test_provider_error_log_omits_headers_raw_error_and_api_key(caplog) -> None:
    fake = FakeClient([ProviderFailure(500), ProviderFailure(500)])
    configured = settings(COACH_AGENT_API_KEY="fictional-secret-header")
    with caplog.at_level("WARNING"), pytest.raises(AgentProviderError):
        run_gateway(fake, configured=configured)
    logged = caplog.text
    assert "fictional-secret-header" not in logged
    assert "secret provider response" not in logged
    assert "Authorization" not in logged


def test_disabled_and_unconfigured_provider_do_not_call_client() -> None:
    fake = FakeClient([])
    for configured, code in (
        (settings(coach_agent_enabled=False), AgentErrorCode.AGENT_PROVIDER_DISABLED),
        (settings(coach_agent_api_key=None), AgentErrorCode.AGENT_PROVIDER_UNCONFIGURED),
    ):
        with pytest.raises(AgentProviderError) as exc:
            run_gateway(fake, configured=configured)
        assert exc.value.code == code
    assert fake.completions.calls == []


class MetricInput(BaseModel):
    value: int


class MetricOutput(BaseModel):
    doubled: int


class MetricTool(AgentTool):
    name = "read_metric"
    description = "Read one fictional metric."
    input_model = MetricInput
    output_model = MetricOutput
    allowed_intents = (AgentIntent.EXPLAIN_RUNNER_STATE,)

    def execute(self, arguments: MetricInput, _context: AgentContext) -> MetricOutput:
        return MetricOutput(doubled=arguments.value * 2)


class OtherMetricTool(MetricTool):
    name = "read_other_metric"


def test_json_object_tool_call_then_final_response_uses_same_safe_contract() -> None:
    native_call = SimpleNamespace(
        function=SimpleNamespace(name="read_metric", arguments='{"value":4}')
    )
    fake = FakeClient(
        [
            response(tool_calls=[native_call]),
            response(
                content=json.dumps(
                    {
                        "answer": "The fictional doubled metric is 8.",
                        "intent": "EXPLAIN_RUNNER_STATE",
                        "risk_level": "UNKNOWN",
                    }
                )
            ),
        ]
    )
    configured = settings(
        COACH_AGENT_RESPONSE_FORMAT_MODE="json_object",
        COACH_AGENT_THINKING_MODE="disabled",
    )
    gateway = OpenAICompatibleAgentGateway(
        configured,
        client_factory=lambda _settings, _url: fake,
    )
    registry = AgentToolRegistry()
    registry.register(MetricTool())
    agent = GaitLogicCoachAgent(gateway=gateway, registry=registry)

    result = agent.run(
        AgentRequest(
            user_id=1001,
            message="Explain one fictional metric.",
            intent=AgentIntent.EXPLAIN_RUNNER_STATE,
        )
    )

    assert result.status == AgentRunStatus.SUCCEEDED
    assert result.tool_calls[0].status == AgentToolStatus.SUCCEEDED
    assert len(fake.completions.calls) == 2
    assert all(
        call["response_format"] == {"type": "json_object"}
        and call["extra_body"] == {"thinking": {"type": "disabled"}}
        for call in fake.completions.calls
    )
    assert [
        [message["role"] for message in call["messages"]]
        for call in fake.completions.calls
    ] == [["system", "user"], ["system", "user", "assistant", "tool"]]
    assert '"doubled":8' in fake.completions.calls[1]["messages"][3]["content"]
    assert all(
        "reasoning_content" not in json.dumps(
            {key: value for key, value in call.items() if key != "timeout"}, ensure_ascii=False
        )
        for call in fake.completions.calls[:1]
    )


def test_thinking_tool_turn_replays_reasoning_provider_id_and_order() -> None:
    native_call = SimpleNamespace(
        id="provider-call-1",
        type="function",
        function=SimpleNamespace(name="read_metric", arguments='{"value":4}'),
    )
    fake = FakeClient(
        [
            response(tool_calls=[native_call], reasoning_content="private request-local reasoning"),
            response(content=json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "safe"})),
        ]
    )
    gateway = OpenAICompatibleAgentGateway(settings(), client_factory=lambda _settings, _url: fake)
    registry = AgentToolRegistry()
    registry.register(MetricTool())
    result = GaitLogicCoachAgent(gateway=gateway, registry=registry).run(
        AgentRequest(user_id=1001, message="fictional", intent=AgentIntent.EXPLAIN_RUNNER_STATE)
    )
    assert result.status == AgentRunStatus.SUCCEEDED
    messages = fake.completions.calls[1]["messages"]
    assert [item["role"] for item in messages] == ["system", "user", "assistant", "tool"]
    assert messages[2]["reasoning_content"] == "private request-local reasoning"
    assert messages[2]["tool_calls"][0]["id"] == "provider-call-1"
    assert messages[3]["tool_call_id"] == "provider-call-1"
    assert "reasoning_content" not in result.model_dump_json()


def test_two_tool_rounds_keep_complete_request_local_protocol() -> None:
    calls = [
        SimpleNamespace(
            id=f"provider-call-{index}",
            type="function",
            function=SimpleNamespace(
                name="read_metric" if index == 1 else "read_other_metric",
                arguments='{"value":4}',
            ),
        )
        for index in (1, 2)
    ]
    fake = FakeClient(
        [
            response(tool_calls=[calls[0]], reasoning_content="round one reasoning"),
            response(tool_calls=[calls[1]], reasoning_content="round two reasoning"),
            response(content=json.dumps({"intent": "EXPLAIN_RUNNER_STATE", "answer": "done"})),
        ]
    )
    gateway = OpenAICompatibleAgentGateway(settings(), client_factory=lambda _settings, _url: fake)
    registry = AgentToolRegistry()
    registry.register(MetricTool())
    registry.register(OtherMetricTool())
    result = GaitLogicCoachAgent(gateway=gateway, registry=registry).run(
        AgentRequest(user_id=1001, message="fictional", intent=AgentIntent.EXPLAIN_RUNNER_STATE)
    )
    assert result.status == AgentRunStatus.SUCCEEDED
    assert [item["role"] for item in fake.completions.calls[2]["messages"]] == [
        "system", "user", "assistant", "tool", "assistant", "tool"
    ]
    assert fake.completions.calls[2]["messages"][2]["reasoning_content"] == "round one reasoning"
    assert fake.completions.calls[2]["messages"][4]["reasoning_content"] == "round two reasoning"
    assert "messages" not in gateway.__dict__
    assert "reasoning_content" not in result.model_dump_json()
