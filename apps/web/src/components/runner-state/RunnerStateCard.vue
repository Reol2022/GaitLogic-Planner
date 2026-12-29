<template>
  <article class="state-card" :class="`tone-${display.tone}`">
    <div class="state-card__head">
      <div class="state-card__icon"><el-icon><component :is="icon" /></el-icon></div>
      <div>
        <span>{{ title }}</span>
        <h3>{{ display.label }}</h3>
      </div>
    </div>
    <p class="state-card__note">{{ display.note }}</p>
    <dl v-if="details.length" class="state-card__metrics">
      <div v-for="item in details" :key="item.label">
        <dt>{{ item.label }}</dt>
        <dd>{{ item.value }}</dd>
      </div>
    </dl>
    <RunnerStateEvidence
      :evidence="evidence"
      :skipped-signals="skippedSignals"
      :reason-codes="reasonCodes"
      :ruleset-version="rulesetVersion"
      :evidence-coverage="evidenceCoverage"
    />
  </article>
</template>

<script setup lang="ts">
import type { Component } from "vue";
import type { RunnerStateEvidence as RunnerStateEvidenceItem } from "@/types/runnerState";
import type { StateDisplay } from "@/utils/runnerStateDisplay";
import RunnerStateEvidence from "./RunnerStateEvidence.vue";

withDefaults(defineProps<{
  title: string;
  icon: Component;
  display: StateDisplay;
  details?: Array<{ label: string; value: string }>;
  evidence?: RunnerStateEvidenceItem[];
  skippedSignals?: string[];
  reasonCodes?: string[];
  rulesetVersion?: string | null;
  evidenceCoverage?: number | null;
}>(), {
  details: () => [],
  evidence: () => [],
  skippedSignals: () => [],
  reasonCodes: () => [],
  rulesetVersion: null,
  evidenceCoverage: null,
});
</script>

<style scoped>
.state-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
  padding: 18px 20px;
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  background: var(--paper);
  box-shadow: var(--sh);
}

.state-card.tone-positive {
  border-color: color-mix(in srgb, var(--ok) 32%, var(--edge));
}

.state-card.tone-notice {
  border-color: color-mix(in srgb, var(--warn) 34%, var(--edge));
}

.state-card.tone-attention {
  border-color: color-mix(in srgb, var(--err) 32%, var(--edge));
}

.state-card__head {
  display: flex;
  align-items: center;
  gap: 12px;
}

.state-card__icon {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  flex: 0 0 auto;
  border-radius: var(--gl-radius-sm);
  color: var(--gl-brand-strong);
  background: var(--gl-brand-soft);
  font-size: 19px;
}

.state-card__head span {
  color: var(--gl-text-muted);
  font-size: 12px;
  font-weight: 500;
}

h3 {
  margin: 2px 0 0;
  overflow-wrap: anywhere;
  color: var(--gl-text-primary);
  font-size: 17px;
  font-weight: 700;
  line-height: 1.3;
}

.state-card__note {
  margin: 12px 0 14px;
  color: var(--gl-text-secondary);
  font-size: 13px;
  line-height: 1.6;
}

.state-card__metrics {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 8px;
  margin: 0;
}

.state-card__metrics div {
  min-width: 0;
  padding: 10px 12px;
  border: 1px solid var(--gl-border-subtle);
  border-radius: var(--gl-radius-sm);
  background: var(--gl-bg-subtle);
}

dt {
  color: var(--gl-text-muted);
  font-size: 11px;
  font-weight: 600;
}

dd {
  margin: 4px 0 0;
  overflow-wrap: anywhere;
  color: var(--gl-text-primary);
  font-size: 14px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

@media (max-width: 520px) {
  .state-card {
    padding: 14px;
  }
}
</style>
