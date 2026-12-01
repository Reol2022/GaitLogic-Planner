# Continuous conversation

Apply the versioned MySQL migration in an authorized environment before serving the new backend: `python -m scripts.upgrade_gilo_context_v3`. Fresh schema and ORM have the same nullable default owner, unique per user, constrained to the same owner. Migration does not adopt or merge old sessions, rewrite message ordering or enable memory.

- POST /coach/conversations/default: recover or create the one main timeline for the current account.
- GET /coach/conversations/{id}/timeline: descending-sequence keyset request via before; response items are chronological, next_before optional.
- Existing paginated messages, idempotent sends and progress receipts remain available.
- POST /coach/conversations/{id}/stream: same authenticated turn admission and AI quota as JSON send. Browser clients consume SSE stages, provider timing/usage, then one validated, persisted final result. No provider text, tool arguments or reasoning are published before validation.
- POST /coach/conversations/{id}/turns/{turn}/cancel: revoke the named processing lease; a late reply cannot persist. It is not a guarantee that the remote request stopped or won't be billed.
- DELETE /coach/conversations/{id}/messages/{id}: erase one question/answer pair, invalidate the rolling summary and remove stored verbatim recall answers. Does not erase training facts, Runner Memory or arbitrary paraphrases from other turns.
- Conversation deletion removes its messages and summary, but not memory, structured training, secondary topics or proposals. Reopening the main timeline after clearing it creates a fresh ID.

Web opens the main timeline, offers older pages, dates, recent jump, safe limited Markdown/table display and secondary history/topics. The latest page may include `active_turn_id` to resume an in-progress turn on refresh or another browser. Failed-turn retry preserves its client turn ID; branching a completed answer into multiple versions is not implemented.

Mobile integration is pending a compatible source baseline. Use the same default conversation, timeline, search and owner-checked cancellation APIs; where SSE is unavailable, submit once to the JSON messages endpoint and poll the status receipt for that same client turn ID. Never fall back by resubmitting an ambiguous active stream. Preserve channel gates; Android and WeChat transport are not claimed verified.

See [Context v3.1 acceptance](../evaluation/GILO_CONTEXT_V31_REPORT.md).
