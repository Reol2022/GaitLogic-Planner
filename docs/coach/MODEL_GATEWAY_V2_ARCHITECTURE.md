# Model Gateway v2

Coach Domain Core continues to use the existing Agent request, context, tool invocation/result and response schemas. The OpenAI-compatible Gateway validates a transport-neutral transcript before the wire request: only system/user/assistant/tool, stable unique call IDs, and matching results before continuation. A server-generated repair instruction can finish a complete transcript. Wire-only reasoning and native call IDs are scoped to the live execution state and do not enter stored chat, summaries or usage logs.

The same HTTP client serves the existing DeepSeek and generic OpenAI-compatible dialects. The generic dialect omits DeepSeek-specific thinking parameters; model-declared restrictions remove tool definitions or JSON-mode parameters, but never bypass the parser or evidence Validator. Unsupported tool responses and incomplete exchanges fail before execution/continuation. No automatic provider switch, alternate credential or cross-model fallback exists.

Timeout, retry and request cancellation are distinct: the existing bounded transport retries remain; Web cancellation invalidates the application turn lease, not the remote HTTP request. No new token streaming protocol or independently verified Anthropic/Gemini adapter is included.
