# Context v3 architecture

Conversation History is full owner-scoped stored chat, with monotonic positions and leased writes. Working Context is a bounded tail of raw messages and, only when disjoint, a compact historical summary; raw messages win an overlap. Runner Memory remains an independently authorized, revocable store. Training Facts are loaded from current owner-scoped tools; Knowledge RAG is public scientific evidence, not a store for chat.

For stored chat only, the Agent consumes validated, server-loaded history beyond the legacy direct-query contract. Authenticated direct JSON requests keep their original message and byte/character ceilings. History is serialized as quoted data with application UTC completion timestamps where available; old rows lacking a verified timestamp do not gain a fabricated date. Stable dated history is placed first inside the untrusted user envelope, before changing facts. It never becomes system instructions.

The product still uses the existing analysis engine and fact validator. Focused simple facts keep their deterministic path. Explicit owner-independent subjects receive a clarification instead of reading the signed-in user's facts. This first-pass recognition is lexical, not coverage of every possible third-person or hypothetical paraphrase.
