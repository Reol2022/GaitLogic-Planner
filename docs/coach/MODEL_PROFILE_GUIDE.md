# Static model profiles

Existing task roles still derive from task_model_profile and coach_intent_model_profile: fast chat, factual questions, analysis, plans and weekly review. New static slots expose intent, summary, extraction and deep-analysis configuration without activating model calls for the currently deterministic intent and summary paths or enabling memory by default.

Use COACH_PROVIDER_DIALECT=openai_generic for a configured compatible server that must not receive vendor-specific thinking fields. Keep the legacy value for existing deployments. One configured gateway serves a task; a pending tool transaction is never migrated to another dialect. Model-specific behavior cannot relax Gilo's core system instructions or user ownership.

Native configured schema, known Flash JSON object mode and configured text-only JSON all feed the same structured parser and factual Validator. A compatibility profile or passing Mock contract does not certify a real model. Future benchmarks should pin provider/model, capability/config revisions, evaluation fixtures and output criteria before sending any synthetic requests.
