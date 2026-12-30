<template>
  <el-drawer
    v-if="isDesktop"
    :model-value="open"
    title="活动详情"
    size="480px"
    append-to-body
    :z-index="2200"
    @update:model-value="$emit('update:open', $event)"
  >
    <div v-if="loading" class="gl-skel-stack" aria-busy="true">
      <div class="gl-skeleton" style="height: 88px; border-radius: 14px" />
      <div class="gl-skeleton" style="height: 140px; border-radius: 14px" />
    </div>
    <div v-else-if="error" class="gl-ad-error" role="alert">
      <p>{{ error }}</p>
      <button type="button" class="gl-btn-secondary gl-btn-sm" @click="fetchDetail">重试</button>
    </div>
    <div v-else-if="detail" class="gl-act-detail gl-content-fade">
      <div class="gl-ad-hero">
        <span class="gl-ad-date">{{ detail.selected_activity?.date || detail.record?.date || '—' }}</span>
        <div class="gl-ad-dist">
          <strong class="gl-num-italic">{{ fmtKm(activeDistance) }}</strong>
          <span>km</span>
        </div>
        <div class="gl-ad-sub">
          <span>计时用时 {{ fmtDuration(activeDuration) }}</span>
          <span>均配 {{ fmtPace(activePace) }}</span>
          <span v-if="activeHr != null">心率 {{ activeHr }} bpm</span>
        </div>
      </div>

      <section v-if="detail.selected_activity" class="gl-ad-section">
        <h4>活动指标</h4>
        <dl class="gl-ad-grid">
          <div><dt>计时用时</dt><dd>{{ fmtDuration(activeDuration) }}</dd></div>
          <div v-if="detail.selected_activity.moving_time_seconds != null"><dt>移动时间</dt><dd>{{ fmtDuration(detail.selected_activity.moving_time_seconds) }}</dd></div>
          <div v-if="movingPaceSeconds != null"><dt>移动均配</dt><dd>{{ fmtPace(movingPaceSeconds) }}</dd></div>
          <div><dt>暂停时长</dt><dd>{{ fmtDuration(detail.selected_activity.pause_total_seconds) }}</dd></div>
          <div><dt>最高心率</dt><dd>{{ detail.selected_activity.max_heart_rate_bpm ?? '—' }}<span v-if="detail.selected_activity.max_heart_rate_bpm"> bpm</span></dd></div>
          <div><dt>平均步频</dt><dd>{{ detail.selected_activity.average_cadence_spm ?? '—' }}<span v-if="detail.selected_activity.average_cadence_spm"> spm</span></dd></div>
          <div><dt>累计爬升</dt><dd>{{ detail.selected_activity.elevation_gain_m ?? '—' }}<span v-if="detail.selected_activity.elevation_gain_m != null"> m</span></dd></div>
          <div><dt>平均功率</dt><dd>{{ detail.selected_activity.average_running_power_w ?? '—' }}<span v-if="detail.selected_activity.average_running_power_w"> W</span></dd></div>
          <div><dt>活动来源</dt><dd>{{ srcLabel(detail.selected_activity.source) }}</dd></div>
        </dl>
      </section>

      <section class="gl-ad-section">
        <div class="gl-ad-sec-head">
          <h4>已存储分段</h4>
          <span class="gl-badge">{{ segmentStatusLabel(detail.segment_validation?.detail_status) }}</span>
        </div>
        <p v-if="!detail.normalized_segments.length" class="gl-ad-empty">暂无规范化分段数据。</p>
        <table v-else class="gl-ad-table">
          <thead>
            <tr>
              <th>#</th>
              <th>距离</th>
              <th>用时</th>
              <th>配速</th>
              <th>心率</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="seg in detail.normalized_segments" :key="seg.index">
              <td class="gl-num">{{ seg.index }}</td>
              <td class="gl-num">{{ seg.distance_m != null ? `${Math.round(seg.distance_m)} m` : '—' }}</td>
              <td class="gl-num">{{ fmtDuration(seg.duration_seconds) }}</td>
              <td class="gl-num">{{ fmtPace(seg.average_pace_seconds_per_km) }}</td>
              <td class="gl-num">{{ seg.average_heart_rate_bpm ?? '—' }}</td>
            </tr>
          </tbody>
        </table>
      </section>
    </div>
  </el-drawer>

  <BottomSheet
    v-else
    :model-value="open"
    title="活动详情"
    @update:model-value="$emit('update:open', $event)"
  >
    <div v-if="loading" class="gl-skel-stack" aria-busy="true">
      <div class="gl-skeleton" style="height: 88px; border-radius: 14px" />
      <div class="gl-skeleton" style="height: 140px; border-radius: 14px" />
    </div>
    <div v-else-if="error" class="gl-ad-error" role="alert">
      <p>{{ error }}</p>
      <button type="button" class="gl-btn-secondary gl-btn-sm" @click="fetchDetail">重试</button>
    </div>
    <div v-else-if="detail" class="gl-act-detail gl-content-fade">
      <div class="gl-ad-hero">
        <span class="gl-ad-date">{{ detail.selected_activity?.date || detail.record?.date || '—' }}</span>
        <div class="gl-ad-dist">
          <strong class="gl-num-italic">{{ fmtKm(activeDistance) }}</strong>
          <span>km</span>
        </div>
        <div class="gl-ad-sub">
          <span>计时用时 {{ fmtDuration(activeDuration) }}</span>
          <span>均配 {{ fmtPace(activePace) }}</span>
          <span v-if="activeHr != null">心率 {{ activeHr }} bpm</span>
        </div>
      </div>

      <section v-if="detail.selected_activity" class="gl-ad-section">
        <h4>活动指标</h4>
        <dl class="gl-ad-grid">
          <div><dt>计时用时</dt><dd>{{ fmtDuration(activeDuration) }}</dd></div>
          <div v-if="detail.selected_activity.moving_time_seconds != null"><dt>移动时间</dt><dd>{{ fmtDuration(detail.selected_activity.moving_time_seconds) }}</dd></div>
          <div v-if="movingPaceSeconds != null"><dt>移动均配</dt><dd>{{ fmtPace(movingPaceSeconds) }}</dd></div>
          <div><dt>暂停时长</dt><dd>{{ fmtDuration(detail.selected_activity.pause_total_seconds) }}</dd></div>
          <div><dt>最高心率</dt><dd>{{ detail.selected_activity.max_heart_rate_bpm ?? '—' }}<span v-if="detail.selected_activity.max_heart_rate_bpm"> bpm</span></dd></div>
          <div><dt>平均步频</dt><dd>{{ detail.selected_activity.average_cadence_spm ?? '—' }}<span v-if="detail.selected_activity.average_cadence_spm"> spm</span></dd></div>
          <div><dt>累计爬升</dt><dd>{{ detail.selected_activity.elevation_gain_m ?? '—' }}<span v-if="detail.selected_activity.elevation_gain_m != null"> m</span></dd></div>
          <div><dt>平均功率</dt><dd>{{ detail.selected_activity.average_running_power_w ?? '—' }}<span v-if="detail.selected_activity.average_running_power_w"> W</span></dd></div>
          <div><dt>活动来源</dt><dd>{{ srcLabel(detail.selected_activity.source) }}</dd></div>
        </dl>
      </section>

      <section class="gl-ad-section">
        <div class="gl-ad-sec-head">
          <h4>已存储分段</h4>
          <span class="gl-badge">{{ segmentStatusLabel(detail.segment_validation?.detail_status) }}</span>
        </div>
        <p v-if="!detail.normalized_segments.length" class="gl-ad-empty">暂无规范化分段数据。</p>
        <table v-else class="gl-ad-table">
          <thead>
            <tr>
              <th>#</th>
              <th>距离</th>
              <th>用时</th>
              <th>配速</th>
              <th>心率</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="seg in detail.normalized_segments" :key="seg.index">
              <td class="gl-num">{{ seg.index }}</td>
              <td class="gl-num">{{ seg.distance_m != null ? `${Math.round(seg.distance_m)} m` : '—' }}</td>
              <td class="gl-num">{{ fmtDuration(seg.duration_seconds) }}</td>
              <td class="gl-num">{{ fmtPace(seg.average_pace_seconds_per_km) }}</td>
              <td class="gl-num">{{ seg.average_heart_rate_bpm ?? '—' }}</td>
            </tr>
          </tbody>
        </table>
      </section>
    </div>
  </BottomSheet>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { BottomSheet, useBreakpoints } from "@/design-system";
import { getMobileTrainingDetail, type MobileTrainingDetailResponse } from "@/api/mobileTraining";

const props = defineProps<{
  open: boolean;
  recordRef: string | null;
  activityRef?: string | null;
}>();

defineEmits<{
  "update:open": [val: boolean];
}>();

const { isDesktop } = useBreakpoints();
const loading = ref(false);
const error = ref("");
const detail = ref<MobileTrainingDetailResponse | null>(null);
let reqSeq = 0;

const activeDistance = computed(() => detail.value?.selected_activity?.distance_km ?? detail.value?.record?.distance_km ?? null);
const activeDuration = computed(() => detail.value?.selected_activity?.duration_seconds ?? detail.value?.record?.duration_seconds ?? null);
const activePace = computed(() => detail.value?.selected_activity?.average_pace_seconds_per_km ?? detail.value?.record?.average_pace_seconds_per_km ?? null);
const activeHr = computed(() => detail.value?.selected_activity?.average_heart_rate_bpm ?? detail.value?.record?.average_heart_rate ?? null);
const movingPaceSeconds = computed(() => {
  const act = detail.value?.selected_activity;
  if (!act || act.moving_time_seconds == null || act.moving_time_seconds <= 0) return null;
  if (act.distance_km == null || act.distance_km <= 0) return null;
  if (act.duration_seconds != null && act.moving_time_seconds === act.duration_seconds) return null;
  return Math.round(act.moving_time_seconds / act.distance_km);
});

function fmtKm(v: number | null) {
  return v == null || !Number.isFinite(v) ? "—" : v.toFixed(2);
}
function fmtDuration(sec?: number | null) {
  if (sec == null || !Number.isFinite(sec) || sec < 0) return "—";
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.round(sec % 60);
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}
function fmtPace(sec?: number | null) {
  if (sec == null || !Number.isFinite(sec) || sec <= 0) return "—";
  const rounded = Math.round(sec);
  const m = Math.floor(rounded / 60);
  const s = rounded % 60;
  return `${m}:${String(s).padStart(2, "0")}/km`;
}
function srcLabel(src?: string) {
  return ({ garmin: "Garmin", manual: "手动记录", excel: "Excel 导入" } as Record<string, string>)[String(src || "").toLowerCase()] || "已记录";
}
function segmentStatusLabel(status?: string) {
  return (
    ({
      VALID: "结构完整",
      COMPLETE: "结构完整",
      SUMMARY_ONLY: "仅汇总圈",
      CONFLICTED: "存在重叠冲突",
      PARTIAL: "部分缺失",
      UNAVAILABLE: "暂无分段",
    } as Record<string, string>)[String(status || "").toUpperCase()] || "暂无分段"
  );
}

async function fetchDetail() {
  if (!props.open || !props.recordRef) return;
  const seq = ++reqSeq;
  loading.value = true;
  error.value = "";
  detail.value = null;
  try {
    const res = await getMobileTrainingDetail(
      String(props.recordRef),
      props.activityRef ? String(props.activityRef) : undefined,
    );
    if (seq === reqSeq) detail.value = res;
  } catch {
    if (seq === reqSeq) error.value = "活动详情读取失败，请稍后重试。";
  } finally {
    if (seq === reqSeq) loading.value = false;
  }
}

watch(
  () => [props.open, props.recordRef, props.activityRef],
  () => {
    void fetchDetail();
  },
);
</script>

<style scoped>
.gl-skel-stack { display: flex; flex-direction: column; gap: 12px; }
.gl-ad-error {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 10px;
  padding: 14px 16px;
  border-radius: var(--radius-md);
  background: var(--err-bg);
  border: 1px solid color-mix(in srgb, var(--err) 25%, transparent);
  color: var(--err);
  font-size: 13px;
}
.gl-ad-error p { margin: 0; }
.gl-btn-sm { min-height: 32px; padding: 0 12px; font-size: 12.5px; }
.gl-act-detail { display: flex; flex-direction: column; gap: 18px; }
.gl-ad-hero {
  background: var(--card-tint);
  border: 1px solid var(--edge);
  border-radius: var(--radius-md);
  padding: 16px 18px;
}
.gl-ad-date { font-size: 12px; color: var(--mut); }
.gl-ad-dist { display: flex; align-items: baseline; gap: 6px; margin: 4px 0 8px; }
.gl-ad-dist strong { font-size: 40px; line-height: 1; color: var(--num-lg-ink); }
.gl-ad-dist span { color: var(--mut); font-weight: 600; }
.gl-ad-sub { display: flex; flex-wrap: wrap; gap: 12px; font-size: 13px; color: var(--ink); font-weight: 560; }
.gl-ad-section h4 { margin: 0 0 10px; font-size: 14px; font-weight: 700; color: var(--ink); }
.gl-ad-sec-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.gl-ad-sec-head h4 { margin: 0; }
.gl-ad-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin: 0;
}
.gl-ad-grid > div {
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--wash);
}
.gl-ad-grid dt { font-size: 11.5px; color: var(--dim); }
.gl-ad-grid dd { margin: 2px 0 0; font-size: 15px; font-weight: 700; color: var(--ink); }
.gl-ad-empty { margin: 0; font-size: 13px; color: var(--dim); }
.gl-ad-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.gl-ad-table th { text-align: left; padding: 7px 6px; background: var(--wash); color: var(--dim); font-weight: 600; }
.gl-ad-table td { padding: 8px 6px; border-bottom: 1px solid var(--rule); color: var(--ink); }
</style>
