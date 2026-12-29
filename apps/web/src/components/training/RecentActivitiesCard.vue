<template>
  <TrainingCard class="gl-recent-acts">
    <div class="gl-ra-head">
      <div class="gl-ra-title">
        <AppIcon name="pulse" :size="16" color="var(--icon-accent)" />
        <strong>最近活动</strong>
        <span v-if="rangeLabel" class="gl-ra-range">{{ rangeLabel }}</span>
      </div>
      <button type="button" class="gl-link-btn" @click="$emit('viewAll')">
        全部活动 <AppIcon name="right" :size="13" />
      </button>
    </div>

    <RefreshingBar :active="Boolean(refreshing && items.length > 0)" label="正在更新最近活动" />

    <div v-if="loading && !items.length" class="gl-ra-skel" aria-busy="true">
      <div v-for="n in 3" :key="n" class="gl-skeleton" style="height: 58px; border-radius: 12px" />
    </div>

    <div v-else-if="error && !items.length" class="gl-ra-error" role="alert">
      <span>{{ error }}</span>
      <button type="button" class="gl-btn-secondary gl-btn-sm" @click="$emit('retry')">重试</button>
    </div>

    <div v-else-if="!items.length" class="gl-ra-empty">
      <p>近期暂无已记录的独立跑步活动。</p>
      <button type="button" class="gl-link-btn gl-accent" @click="router.push('/data-management')">
        导入或手动记录 <AppIcon name="right" :size="13" />
      </button>
    </div>

    <ul v-else class="gl-ra-list" :class="{ 'is-updating': refreshing }">
      <li v-for="item in items" :key="item.id">
        <button
          type="button"
          class="gl-recent-act-row"
          @click="$emit('openActivity', item)"
        >
          <i class="gl-ra-dot" :class="{ 'is-review': item.association_status === 'needs_review' }" aria-hidden="true" />
          <div class="gl-ra-main">
            <div class="gl-ra-top-line">
              <strong class="gl-ra-name">{{ displayActivityTitle(item) }}</strong>
              <span class="gl-badge gl-ra-src">{{ activitySourceLabel(item.source) }}</span>
              <span v-if="item.association_status === 'needs_review'" class="gl-badge gl-badge--warn gl-ra-src">待核对</span>
              <span v-else-if="item.is_unplanned" class="gl-badge gl-ra-src">计划外</span>
            </div>
            <div class="gl-ra-meta">
              <span>{{ formatActivityShortDate(item.date) }}</span>
              <span v-if="formatActivityStartTime(item.start_time_local)">{{ formatActivityStartTime(item.start_time_local) }}</span>
              <span>{{ formatActivityDuration(item.duration_seconds) }}</span>
              <span>{{ formatActivityPace(item.average_pace_seconds_per_km) }}</span>
              <span v-if="item.average_heart_rate != null">{{ item.average_heart_rate }} bpm</span>
            </div>
          </div>
          <div class="gl-ra-right">
            <strong class="gl-num gl-ra-dist">{{ item.distance_km != null ? item.distance_km.toFixed(2) : '—' }}</strong>
            <span class="gl-ra-unit">km</span>
            <AppIcon name="right" :size="13" color="var(--dim)" class="gl-ra-chev" />
          </div>
        </button>
      </li>
    </ul>
  </TrainingCard>
</template>

<script setup lang="ts">
import { useRouter } from "vue-router";
import { AppIcon, RefreshingBar, TrainingCard } from "@/design-system";
import type { MobileActivityItem } from "@/api/mobileTraining";
import {
  activitySourceLabel,
  displayActivityTitle,
  formatActivityDuration,
  formatActivityPace,
  formatActivityShortDate,
  formatActivityStartTime,
} from "@/utils/activityDisplay";

defineProps<{
  items: MobileActivityItem[];
  loading: boolean;
  refreshing?: boolean;
  error: string;
  rangeLabel?: string;
}>();

defineEmits<{
  openActivity: [item: MobileActivityItem];
  retry: [];
  viewAll: [];
}>();

const router = useRouter();
</script>

<style scoped>
.gl-recent-acts {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.gl-ra-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.gl-ra-title {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 14.5px;
  color: var(--ink);
  min-width: 0;
}

.gl-ra-range {
  font-size: 11.5px;
  font-weight: 500;
  color: var(--dim);
  white-space: nowrap;
}

.gl-ra-skel {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.gl-ra-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--warn-bg);
  border: 1px solid var(--warn-border);
  color: var(--warn);
  font-size: 12.5px;
}

.gl-ra-empty {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px 0 2px;
  color: var(--mut);
  font-size: 13px;
}

.gl-ra-empty p {
  margin: 0;
}

.gl-ra-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
  transition: opacity var(--dur-fast) ease;
}

.gl-ra-list.is-updating {
  opacity: 0.72;
}

.gl-ra-list li + li {
  border-top: 1px solid var(--rule);
}

.gl-recent-act-row {
  width: calc(100% + 16px);
  margin: 0 -8px;
  padding: 10px 8px;
  border: 0;
  border-radius: 12px;
  background: transparent;
  display: flex;
  align-items: center;
  gap: 10px;
  text-align: left;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease, transform var(--dur-instant) var(--curve);
}

.gl-recent-act-row:hover {
  background: var(--wash);
}

.gl-recent-act-row:active {
  transform: scale(0.99);
}

.gl-ra-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--ok);
  flex-shrink: 0;
}

.gl-ra-dot.is-review {
  background: var(--warn);
}

.gl-ra-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.gl-ra-top-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  min-width: 0;
}

.gl-ra-name {
  font-size: 13.5px;
  font-weight: 680;
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 100%;
}

.gl-ra-src {
  padding: 1px 6px;
  font-size: 10.5px;
}

.gl-ra-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  font-size: 11.5px;
  color: var(--dim);
  font-variant-numeric: tabular-nums;
}

.gl-ra-right {
  display: inline-flex;
  align-items: baseline;
  gap: 3px;
  flex-shrink: 0;
  white-space: nowrap;
}

.gl-ra-dist {
  font-size: 18px;
  font-weight: 800;
  color: var(--ink);
}

.gl-ra-unit {
  font-size: 11px;
  color: var(--dim);
  margin-right: 2px;
}

.gl-ra-chev {
  align-self: center;
  transition: transform var(--dur-fast) var(--curve);
}

.gl-recent-act-row:hover .gl-ra-chev {
  transform: translateX(2px);
}

.gl-link-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  border: 0;
  background: transparent;
  padding: 2px 4px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--mut);
  cursor: pointer;
  white-space: nowrap;
}

.gl-link-btn:hover {
  color: var(--a);
}

.gl-accent {
  color: var(--a);
}

.gl-btn-sm {
  min-height: 30px;
  padding: 0 12px;
  font-size: 12px;
  border-radius: 9px;
}
</style>
