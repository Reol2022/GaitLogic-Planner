# Private historical recall

Web searches the selected conversation using POST /coach/conversations/{id}/history-search. The server derives owner identity from authentication, escapes LIKE wildcard syntax, supports an optional UTC time range and sequence cursor, and orders by newest stable sequence. Date filtering applies to messages with reliable application completion timestamps. GET /coach/conversations/{id}/messages/{message_id}/around opens nearby originals using the same owner and conversation scope. Earlier topics stay separately browsable.

An explicit chat command such as “回查对话：春季半马” returns bounded quotes or no match without sending them to a provider. Recorded recall replies, control messages and recognized third-person turns are excluded from routine working context and summaries. Private chat is not indexed in public RAG; no background vector or cross-session auto-recall was added.

Keywords support literal training and event names; semantic recall, relevance ranking beyond sequence, individual-message deletion and formal redaction of arbitrary older prose are not implemented. The user can clear a whole conversation. Deleting Runner Memory does not delete original chat; explicit owner-authorized viewing of originals does not recreate memory. Previously submitted external requests can't be recalled.
