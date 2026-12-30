<template>
  <div class="gl-acts-tab">
    <div class="gl-acts-bar">
      <div class="gl-acts-bar__left">
        <span class="gl-acts-range">{{ rangeStart || `近${days}天` }}{{ rangeEnd ? ` — ${rangeEnd}` : '' }}</span>
        <span v-if="items.length" class="gl-badge gl-acts-count">{{ items.length }} 条活动 · {{ groups.length }} 天</span>
      </div>
      <div class="gl-acts-seg" role="tablist" :style="{ '--seg-i': days === 28 ? '1' : '0' }">
        <span class="gl-acts-seg__thumb" aria-hidden="true" />
        <button type="button" :class="{ 'is-active': days === 7 }" @click="$emit('changeDays', 7)">7天</button>
        <button type="button" :class="{ 'is-active': days === 28 }" @click="$emit('changeDays', 28)">28天</button>
      </div>
    </div>

    <RefreshingBar :active="loading && groups.length > 0" label="正在更新活动列表" />

    <div v-if="loading && !groups.length" class="gl-skel-stack" aria-busy="true">
      <div class="gl-skeleton" style="height: 82px; border-radius: 14px" />
      <div class="gl-skeleton" style="height: 82px; border-radius: 14px" />
    </div>
    <div v-else-if="error" class="gl-acts-error" role="alert">
      <span>{{ error }}</span>
      <button type="button" class="gl-btn-secondary gl-btn-sm" @click="$emit('retry')">重试</button>
    </div>
    <el-empty v-else-if="!groups.length" description="所选周期内暂无跑步活动记录" />

    <!-- Desktop Compact Table View (>= 1024px) -->
    <div v-else-if="isDesktop" class="gl-act-table gl-content-fade" :class="{ 'is-updating': loading }">
      <div class="gl-act-thead" aria-hidden="true">
        <span>活动 / 来源</span>
        <span class="is-right">距离</span>
        <span class="is-right">计时用时</span>
        <span class="is-right">平均配速</span>
        <span class="is-right">平均心率</span>
        <span>关联状态</span>
        <span />
      </div>

      <section v-for="group in groups" :key="group.date" class="gl-act-tgroup">
        <header class="gl-act-tgroup-head">
          <strong>{{ group.date }}</strong>
          <span v-if="group.items.length > 1" class="gl-num">
            {{ group.items.length }} 条活动<template v-if="group.totalKm != null"> · 合计 {{ group.totalKm.toFixed(2) }} km</template>
          </span>
        </header>

        <button
          v-for="item in group.items"
          :key="item.id"
          type="button"
          class="gl-act-row-pc"
          @click="$emit('openActivity', item)"
        >
          <span class="gl-act-pc-title">
            <i class="gl-act-dot" :class="{ 'is-review': item.association_status === 'needs_review' }" />
            <strong class="gl-act-pc-name">{{ displayTitle(item) }}</strong>
            <span v-if="startTime(item.start_time_local)" class="gl-act-time">{{ startTime(item.start_time_local) }}</span>
            <span class="gl-badge gl-badge-xs">{{ srcLabel(item.source) }}</span>
            <span v-if="item.association_status === 'needs_review'" class="gl-badge gl-badge--warn gl-badge-xs">待核对</span>
          </span>
          <span class="gl-num is-right gl-act-pc-dist">{{ item.distance_km != null ? `${item.distance_km.toFixed(2)} km` : '—' }}</span>
          <span class="gl-num is-right">{{ fmtDuration(item.duration_seconds) }}</span>
          <span class="gl-num is-right">{{ fmtPace(item.average_pace_seconds_per_km) }}</span>
          <span class="gl-num is-right">{{ item.average_heart_rate != null ? `${item.average_heart_rate} bpm` : '—' }}</span>
          <span class="gl-act-pc-assoc">{{ assocLabel(item.association_status) }}</span>
          <AppIcon name="right" :size="14" color="var(--dim)" />
        </button>
      </section>
    </div>

    <!-- Mobile & Tablet Touch-Friendly Cards (< 1024px) -->
    <template v-else>
      <section v-for="group in groups" :key="group.date" class="gl-act-group gl-content-fade" :class="{ 'is-updating': loading }">
        <header class="gl-act-group-head">
          <strong>{{ group.date }}</strong>
          <span v-if="group.items.length > 1">
            {{ group.items.length }} 条活动<template v-if="group.totalKm != null"> · 合计 {{ group.totalKm.toFixed(2) }} km</template>
          </span>
        </header>

        <div class="gl-act-cards">
          <button
            v-for="item in group.items"
            :key="item.id"
            type="button"
            class="gl-act-card"
            @click="$emit('openActivity', item)"
          >
            <div class="gl-act-card-top">
              <div class="gl-act-left">
                <i class="gl-act-dot" :class="{ 'is-review': item.association_status === 'needs_review' }" />
                <strong>{{ displayTitle(item) }}</strong>
                <span v-if="startTime(item.start_time_local)" class="gl-act-time">{{ startTime(item.start_time_local) }}</span>
                <span class="gl-badge">{{ srcLabel(item.source) }}</span>
                <span v-if="item.association_status === 'needs_review'" class="gl-badge gl-badge--warn">待核对</span>
              </div>
              <div class="gl-act-dist">
                <strong class="gl-num">{{ item.distance_km != null ? item.distance_km.toFixed(2) : '—' }}</strong>
                <span>km</span>
              </div>
            </div>

            <div class="gl-act-metrics">
              <div><small>计时用时</small><strong class="gl-num">{{ fmtDuration(item.duration_seconds) }}</strong></div>
              <div><small>均配</small><strong class="gl-num">{{ fmtPace(item.average_pace_seconds_per_km) }}</strong></div>
              <div><small>均心率</small><strong class="gl-num">{{ item.average_heart_rate != null ? `${item.average_heart_rate} bpm` : '—' }}</strong></div>
              <div><small>关联状态</small><strong>{{ assocLabel(item.association_status) }}</strong></div>
            </div>
          </button>
        </div>
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { AppIcon, RefreshingBar, useBreakpoints } from "@/design-system";
import type { MobileActivityItem } from "@/api/mobileTraining";
import {
  activityAssocLabel as assocLabel,
  activitySourceLabel as srcLabel,
  displayActivityTitle as displayTitle,
  formatActivityDuration as fmtDuration,
  formatActivityPace as fmtPace,
  formatActivityStartTime as startTime,
} from "@/utils/activityDisplay";

const props = defineProps<{
  days: number;
  rangeStart: string;
  rangeEnd: string;
  items: MobileActivityItem[];
  loading: boolean;
  error: string;
}>();

defineEmits<{
  changeDays: [days: number];
  retry: [];
  openActivity: [item: MobileActivityItem];
}>();

const { isDesktop } = useBreakpoints();

const groups = computed(() => {
  const out: Array<{ date: string; items: MobileActivityItem[]; totalKm: number | null }> = [];
  for (const item of props.items) {
    let g = out.find((x) => x.date === item.date);
    if (!g) {
      g = { date: item.date, items: [], totalKm: null };
      out.push(g);
    }
    g.items.push(item);
    if (typeof item.distance_km === "number" && Number.isFinite(item.distance_km)) {
      g.totalKm = (g.totalKm ?? 0) + item.distance_km;
    }
  }
  return out;
});
</script>

<style scoped>
.gl-acts-tab { display: flex; flex-direction: column; gap: 14px; }
.gl-acts-bar { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px 12px; }
.gl-acts-bar__left { display: inline-flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.gl-acts-range { font-size: 13px; color: var(--mut); }
.gl-acts-count { padding: 2px 9px; font-size: 11.5px; }
.gl-acts-seg {
  position: relative;
  display: inline-grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  padding: 3px;
  border-radius: 10px;
  background: var(--wash);
  border: 1px solid var(--rule);
  --seg-i: 0;
}
.gl-acts-seg__thumb {
  position: absolute;
  top: 3px;
  bottom: 3px;
  left: 3px;
  width: calc((100% - 6px) / 2);
  border-radius: 7px;
  background: var(--paper);
  box-shadow: 0 1px 4px rgba(0,0,0,0.08);
  transform: translateX(calc(var(--seg-i, 0) * 100%));
  transition: transform var(--dur-base) var(--spring-snappy);
  pointer-events: none;
  z-index: 0;
}
.gl-acts-seg button {
  position: relative;
  z-index: 1;
  padding: 0 12px; height: 28px; border: 0; border-radius: 7px; background: transparent;
  font-size: 12.5px; font-weight: 600; color: var(--mut); cursor: pointer;
  transition: color var(--dur-fast) ease;
}
.gl-acts-seg button.is-active { color: var(--ink); }
.gl-acts-error {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 12px 16px; border-radius: var(--radius-md);
  background: var(--warn-bg); border: 1px solid var(--warn-border); color: var(--warn); font-size: 13px;
}
.gl-btn-sm { min-height: 30px; padding: 0 12px; font-size: 12px; }
.gl-skel-stack { display: flex; flex-direction: column; gap: 10px; }

/* Desktop Compact Table */
.gl-act-table {
  width: 100%;
  background: var(--paper);
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  box-shadow: var(--sh);
  overflow: hidden;
  transition: opacity var(--dur-fast) ease;
}
.gl-act-table.is-updating { opacity: 0.72; }
.gl-act-thead,
.gl-act-row-pc {
  display: grid;
  grid-template-columns: minmax(220px, 2.2fr) 96px 88px 98px 90px 104px 18px;
  align-items: center;
  gap: 12px;
}
.gl-act-thead {
  padding: 10px 16px;
  background: var(--wash);
  border-bottom: 1px solid var(--rule);
  font-size: 11.5px;
  font-weight: 650;
  color: var(--dim);
}
.gl-act-tgroup-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding: 8px 16px;
  background: var(--subtle);
  border-bottom: 1px solid var(--rule);
  font-size: 12px;
  color: var(--dim);
}
.gl-act-tgroup-head strong { color: var(--ink); font-weight: 700; }
.gl-act-row-pc {
  width: 100%;
  padding: 11px 16px;
  border: 0;
  border-bottom: 1px solid var(--rule);
  background: transparent;
  text-align: left;
  font-size: 13px;
  color: var(--ink);
  cursor: pointer;
  transition: background-color var(--dur-fast) ease;
}
.gl-act-tgroup:last-child .gl-act-row-pc:last-child { border-bottom: 0; }
.gl-act-row-pc:hover { background: var(--soft); }
.gl-act-row-pc:active { opacity: 0.88; }
.gl-act-pc-title {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}
.gl-act-pc-name {
  font-weight: 680;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.gl-act-pc-dist { font-weight: 780; color: var(--ink); }
.gl-act-pc-assoc { font-size: 12px; color: var(--mut); white-space: nowrap; }
.is-right { text-align: right; }
.gl-badge-xs { padding: 1px 6px; font-size: 10.5px; }

/* Mobile & Tablet Cards */
.gl-act-group { display: flex; flex-direction: column; gap: 8px; transition: opacity var(--dur-fast) ease; }
.gl-act-group.is-updating { opacity: 0.72; }
.gl-act-group-head { display: flex; align-items: baseline; justify-content: space-between; font-size: 12.5px; color: var(--dim); padding: 0 2px; }
.gl-act-group-head strong { color: var(--ink); font-weight: 700; }
.gl-act-cards { display: flex; flex-direction: column; gap: 10px; }
.gl-act-card {
  width: 100%; background: var(--paper); border: 1px solid var(--edge); border-radius: var(--radius-md);
  padding: 15px; text-align: left; cursor: pointer; box-shadow: var(--sh);
  transition: border-color 160ms ease, transform 140ms var(--curve);
}
.gl-act-card:hover { border-color: var(--mid); }
.gl-act-card:active { transform: scale(var(--press-scale-card, 0.985)); }
.gl-act-card-top { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; margin-bottom: 10px; }
.gl-act-left { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; min-width: 0; }
.gl-act-left strong { font-size: 14.5px; font-weight: 700; color: var(--ink); }
.gl-act-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--ok); flex-shrink: 0; }
.gl-act-dot.is-review { background: var(--warn); }
.gl-act-time { padding: 2px 7px; border-radius: 999px; background: var(--wash); font-size: 11px; font-weight: 600; color: var(--mut); flex-shrink: 0; }
.gl-act-dist { white-space: nowrap; }
.gl-act-dist strong { font-size: 21px; font-weight: 800; color: var(--ink); }
.gl-act-dist span { font-size: 12px; color: var(--dim); margin-left: 3px; }
.gl-act-metrics {
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px;
  padding-top: 10px; border-top: 1px solid var(--rule);
}
@media (max-width: 479px) { .gl-act-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.gl-act-metrics small { display: block; font-size: 11px; color: var(--dim); }
.gl-act-metrics strong { display: block; margin-top: 2px; font-size: 13.5px; color: var(--ink); }
</style>
