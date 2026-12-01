# Context compaction

Completed messages are selected from the latest affordable raw window. Only a disjoint summary can supplement it. Excluded older completed messages schedule an optional post-response deterministic refresh; user-facing history is never replaced. Summaries carry source range, watermark/version and persistence timestamp, and fetch at most 128 next source messages at a time.

The existing MySQL-backed summary lease controls freshness and concurrent publication. Each callback reloads the session, and final publication checks its lease; deleting the conversation leaves nothing to publish. Invalid legacy summaries fall back to originals. A failed refresh leaves the prior summary and watermark; a later eligible send can catch up.

This is best-effort FastAPI background execution, not a durable queue. There is no model summary call, vector-index job, new episode graph, asynchronous memory extraction or promise of semantic erasure. Preferences, past goals, decisions and advice in a summary remain historical language rather than verified facts or plan changes.
