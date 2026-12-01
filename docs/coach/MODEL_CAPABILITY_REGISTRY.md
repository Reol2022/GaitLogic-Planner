# Model capability registry

The only documented positive profile in this round is the exact Flash alias family hosted at api.deepseek.com. [Official model and pricing docs](https://api-docs.deepseek.com/quick_start/pricing/) identify the current alias, a 1M window and a 384K maximum output. This is a provider capability, not an application allocation or a verified 1M test. DeepSeek Flash JSON mode and cache usage were exercised; parallel calls, raw streaming and native schema support were not verified by this release.

Unknown models have unknown flags and a configurable 32,000 operating ceiling by default; it is not a claim about their physical window. Registry keys use exact model IDs and the trusted configured host. An operator may tighten known limits or set an explicit ceiling for a separately verified custom deployment, disable tool calls, and opt a model into text-only JSON. No credential changes are required.

Settings: COACH_MODEL_UNVERIFIED_WINDOW, COACH_MODEL_WINDOW_OVERRIDES, COACH_MODEL_DISABLED_TOOLS, COACH_MODEL_TEXT_JSON_ONLY. Complex settings are JSON objects/arrays. Logical defaults are conservative and model tests do not promote every compatible endpoint to production support.
