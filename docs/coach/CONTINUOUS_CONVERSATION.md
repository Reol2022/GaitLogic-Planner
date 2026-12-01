# Continuous conversation

Apply the versioned MySQL migration in an authorized environment before serving the new backend: `python -m scripts.upgrade_gilo_context_v3`. Fresh schema and ORM have the same nullable default owner, unique per user, constrained to the same owner. Migration does not adopt or merge old sessions, rewrite message ordering or enable memory.

- POST /coach/conversations/default: recover or create the one main timeline for the current account.
- GET /coach/conversations/{id}/timeline: descending-sequence keyset request via before; response items are chronological, next_before optional.
- Existing paginated messages, idempotent sends and progress receipts remain available.
- POST /coach/conversations/{id}/turns/{turn}/cancel: revoke the named processing lease; a late reply cannot persist. It is not a guarantee that the remote request stopped or won't be billed.
- Conversation deletion removes its messages and summary, but not memory, structured training, secondary topics or proposals. Reopening the main timeline after clearing it creates a fresh ID.

Web opens the main timeline, offers older pages, dates, recent jump, safe limited Markdown/table display and secondary history/topics. Native Mobile's compatible baseline is not present on this branch; it can consume the same authenticated contract without moving source code across worktrees. Existing channel gates continue to apply.
