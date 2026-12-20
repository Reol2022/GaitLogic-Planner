"""Measure the unique request-local facts without charging identical receipts twice."""

import json


CONTEXT_FIELD_BY_TOOL = {
    "get_workout_detail": "workout_detail",
    "get_runner_state": "runner_state",
    "get_runner_state_history": "runner_state_history",
    "get_recent_training": "recent_training",
    "get_today_workout": "today_workout",
    "get_current_training_cycle": "current_cycle",
    "get_training_plan_window": "plan_window",
    "evaluate_today_workout": "today_evaluation",
    "get_training_data_quality": "data_quality",
}


def duplicate_receipt_fields(values):
    """Keep call identity and exact fact equality; differing ranges/records remain distinct."""
    result = {}
    for index, receipt in enumerate(values.get("tool_results", [])):
        field = CONTEXT_FIELD_BY_TOOL.get(receipt["tool_name"])
        if (field and receipt["status"] == "SUCCEEDED" and receipt.get("data") is not None
                and receipt["data"] == values.get(field)):
            result[index] = field
    return result


def logical_context_chars(values):
    # Evidence and native exchanges retain the original receipts in memory.
    # The context budget counts their shared canonical value just once.
    data = dict(values)
    if data.get("stored_history"):
        data.pop("conversation_context", None)
    duplicates = duplicate_receipt_fields(data)
    if duplicates:
        data["tool_results"] = [
            {**receipt, "data": None} if index in duplicates else receipt
            for index, receipt in enumerate(data["tool_results"])
        ]
    return len(json.dumps(data, ensure_ascii=False, sort_keys=True, default=str))
