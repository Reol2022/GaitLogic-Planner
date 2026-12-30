<template>
  <section class="gl-wb-kpi-strip" :class="{ 'is-loading': loading }" aria-label="核心训练指标">
    <template v-if="loading">
      <div v-for="n in 4" :key="n" class="gl-wb-kpi-card gl-wb-kpi-card--skel">
        <span class="gl-skeleton" style="height: 13px; width: 52%" />
        <span class="gl-skeleton" style="height: 30px; width: 64%; margin-top: 10px" />
        <span class="gl-skeleton" style="height: 12px; width: 78%; margin-top: 10px" />
      </div>
    </template>

    <template v-else>
      <component
        :is="item.to ? 'button' : 'div'"
        v-for="item in items"
        :key="item.key"
        :type="item.to ? 'button' : undefined"
        class="gl-wb-kpi-card"
        :class="[
          `tone-${item.tone || 'default'}`,
          { 'is-clickable': Boolean(item.to) },
        ]"
        @click="item.to ? navigate(item.to) : undefined"
      >
        <div class="gl-wb-kpi-head">
          <span class="gl-wb-kpi-label">{{ item.label }}</span>
          <span v-if="item.badge" class="gl-badge gl-wb-kpi-badge" :class="item.tone === 'warn' ? 'gl-badge--warn' : ''">
            {{ item.badge }}
          </span>
          <AppIcon v-else-if="item.to" name="right" :size="12" color="var(--dim)" class="gl-wb-kpi-arrow" />
        </div>

        <div class="gl-wb-kpi-value-row">
          <MetricDisplay
            :value="item.value"
            :decimals="item.decimals ?? 1"
            :unit="item.unit || ''"
            :show-sign="Boolean(item.showSign)"
            :accent="Boolean(item.accent)"
            size="md"
            placeholder="—"
            class="gl-wb-kpi-metric"
          />
        </div>

        <div v-if="item.progressPct != null" class="gl-wb-kpi-track" aria-hidden="true">
          <i class="gl-wb-kpi-fill" :style="{ width: `${Math.max(0, Math.min(100, item.progressPct))}%` }" />
        </div>

        <p class="gl-wb-kpi-sub">{{ item.subtext }}</p>
      </component>
    </template>
  </section>
</template>

<script setup lang="ts">
import { useRouter } from "vue-router";
import { AppIcon, MetricDisplay } from "@/design-system";

export interface WorkbenchKpiItem {
  key: string;
  label: string;
  badge?: string;
  value: number | string | null;
  decimals?: number;
  unit?: string;
  showSign?: boolean;
  accent?: boolean;
  subtext: string;
  tone?: "default" | "ok" | "warn" | "muted";
  progressPct?: number | null;
  to?: string;
}

defineProps<{
  items: WorkbenchKpiItem[];
  loading?: boolean;
}>();

const router = useRouter();

function navigate(path: string) {
  void router.push(path);
}
</script>

<style scoped>
.gl-wb-kpi-strip {
  display: grid;
  width: 100%;
  min-width: 0;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.gl-wb-kpi-card {
  width: 100%;
  height: 100%;
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: stretch;
  text-align: left;
  padding: 15px 17px;
  border-radius: var(--radius-lg);
  border: 1px solid var(--edge);
  background: var(--paper);
  box-shadow: inset 0 1px 0 var(--hi), var(--sh);
  transition:
    transform var(--dur-fast) var(--curve),
    border-color var(--dur-fast) ease,
    box-shadow var(--dur-fast) var(--curve),
    background-color var(--dur-theme) var(--curve);
}

.gl-wb-kpi-card.is-clickable {
  cursor: pointer;
}

.gl-wb-kpi-card.is-clickable:hover {
  transform: translateY(-1.5px);
  border-color: var(--mid);
  box-shadow: inset 0 1px 0 var(--hi), 0 8px 22px rgba(10, 18, 28, 0.075);
}

.gl-wb-kpi-card.is-clickable:active {
  transform: scale(var(--press-scale-card, 0.985));
}

.gl-wb-kpi-card.tone-warn {
  border-color: color-mix(in srgb, var(--warn) 30%, var(--edge));
}

.gl-wb-kpi-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  min-height: 20px;
}

.gl-wb-kpi-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--mut);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.gl-wb-kpi-badge {
  padding: 1px 7px;
  font-size: 10.5px;
  flex-shrink: 0;
}

.gl-wb-kpi-arrow {
  flex-shrink: 0;
  opacity: 0.7;
  transition: transform var(--dur-fast) var(--curve), opacity var(--dur-fast) ease;
}

.gl-wb-kpi-card.is-clickable:hover .gl-wb-kpi-arrow {
  transform: translateX(2px);
  opacity: 1;
}

.gl-wb-kpi-value-row {
  margin-top: 6px;
  min-width: 0;
}

.gl-wb-kpi-metric {
  font-size: clamp(22px, 2.2vw, 29px);
  line-height: 1.08;
}

.gl-wb-kpi-card.tone-warn :deep(.gl-metric__value) {
  color: var(--warn);
}

.gl-wb-kpi-card.tone-ok :deep(.gl-metric__value) {
  color: var(--ok);
}

.gl-wb-kpi-card.tone-muted :deep(.gl-metric__value) {
  color: var(--dim);
}

.gl-wb-kpi-track {
  height: 4px;
  width: 100%;
  margin-top: 8px;
  border-radius: 999px;
  background: var(--wash);
  overflow: hidden;
}

.gl-wb-kpi-fill {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: var(--vivid);
  transition: width var(--dur-slow, 340ms) var(--curve);
}

.gl-wb-kpi-sub {
  margin: 6px 0 0;
  font-size: 11.5px;
  line-height: 1.4;
  color: var(--dim);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.gl-wb-kpi-card--skel {
  min-height: 102px;
}

@media (max-width: 1199px) {
  .gl-wb-kpi-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }
}

@media (max-width: 479px) {
  .gl-wb-kpi-strip {
    gap: 10px;
  }

  .gl-wb-kpi-card {
    padding: 13px 13px;
    border-radius: var(--radius-md);
  }

  .gl-wb-kpi-metric {
    font-size: 22px;
  }

  .gl-wb-kpi-sub {
    white-space: normal;
    line-height: 1.35;
  }
}

@media (max-width: 359px) {
  .gl-wb-kpi-strip {
    gap: 8px;
  }

  .gl-wb-kpi-card {
    padding: 11px 10px;
  }

  .gl-wb-kpi-label {
    font-size: 11px;
  }

  .gl-wb-kpi-metric {
    font-size: 19px;
  }

  .gl-wb-kpi-sub {
    font-size: 10.5px;
  }
}
</style>
