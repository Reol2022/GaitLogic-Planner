<template>
  <div class="page-stack readiness-page">
    <PageHeader
      title="负荷与恢复"
      subtitle="查看训练负荷、恢复趋势、疼痛记录和当前训练状态参考。"
    >
      <template #actions>
        <el-button :icon="Refresh" :loading="loading" @click="reload">刷新</el-button>
        <el-button type="primary" :icon="EditPen" @click="openCheckinDialog">填写恢复状态</el-button>
      </template>
    </PageHeader>

    <el-alert
      v-if="availabilityMessage"
      :title="availabilityMessage"
      :type="availabilityType"
      show-icon
      :closable="false"
    />

    <template v-if="todayReadiness">
      <section class="panel recovery-device-panel">
        <div class="panel-header">
          <h2 class="panel-title">设备恢复数据</h2>
          <el-tag v-if="todayRecovery?.device_provider" effect="plain">Garmin</el-tag>
        </div>
        <div class="panel-body">
          <div v-if="todayRecovery" class="recovery-device-grid">
            <span><strong>昨晚睡眠</strong>{{ durationText(todayRecovery.sleep_duration_minutes) }}</span>
            <span><strong>HRV</strong>{{ valueText(todayRecovery.hrv_value, todayRecovery.hrv_metric) }}</span>
            <span><strong>静息心率</strong>{{ valueText(todayRecovery.resting_heart_rate_bpm, "bpm") }}</span>
            <span><strong>Body Battery</strong>{{ valueText(todayRecovery.body_battery_end) }}</span>
          </div>
          <div class="device-meta">
            <span>数据日期：{{ todayRecovery?.checkin_date || "暂无" }}</span>
            <span>最近同步：{{ formatDateTime(garminStatus?.recovery_last_successful_sync_at || todayRecovery?.device_synced_at) }}</span>
            <span v-if="todayRecovery?.device_missing_fields_json?.length">部分缺失：{{ todayRecovery.device_missing_fields_json.join("、") }}</span>
            <span v-if="garminStatus?.recovery_last_error_code" class="device-warning">最近同步失败，已保留此前有效数据。</span>
            <span v-if="!todayRecovery">尚无恢复数据；请先同步 Garmin，或填写设备无法获取的主观感受。</span>
          </div>
        </div>
      </section>
      <section class="panel status-panel">
        <div class="panel-header">
          <h2 class="panel-title">当前状态</h2>
          <el-tag :class="readinessStatusClass(todayReadiness.assessment.status)" effect="plain">
            {{ readinessStatusLabel(todayReadiness.assessment.status) }}
          </el-tag>
        </div>
        <div class="panel-body status-body">
          <div class="status-copy">
            <strong>{{ readinessStatusLabel(todayReadiness.assessment.status) }}</strong>
            <span>数据质量：{{ dataQualityLabel(todayReadiness.assessment.data_quality) }}</span>
            <span>最近计算：{{ formatDateTime(todayReadiness.assessment.generated_at) }}</span>
            <span>今日恢复打卡：{{ todayReadiness.recovery_checkin_completed ? "已完成" : "未完成" }}</span>
          </div>
          <div class="status-list">
            <h3>主要原因</h3>
            <ul>
              <li v-for="reason in todayReadiness.assessment.reasons_json" :key="reason">{{ reason }}</li>
            </ul>
          </div>
          <div class="status-list">
            <h3>今日建议</h3>
            <ul>
              <li v-for="item in todayReadiness.assessment.recommendations_json" :key="item.action">
                {{ item.message }}
              </li>
            </ul>
          </div>
        </div>
      </section>

      <section class="metric-grid readiness-metrics">
        <div class="metric-card">
          <p class="metric-label">最近 7 天 sRPE</p>
          <div class="metric-value">{{ fmt(summary?.rolling_7d_srpe_load_au) }}</div>
        </div>
        <div class="metric-card">
          <p class="metric-label">28 天平均周 sRPE</p>
          <div class="metric-value">{{ fmt(summary?.baseline_28d_weekly_srpe_load_au) }}</div>
        </div>
        <div class="metric-card">
          <p class="metric-label">最近 7 天跑量</p>
          <div class="metric-value">{{ fmt(summary?.rolling_7d_distance_km) }} km</div>
        </div>
        <div class="metric-card">
          <p class="metric-label">28 天平均周跑量</p>
          <div class="metric-value">{{ fmt(summary?.baseline_28d_weekly_distance_km) }} km</div>
        </div>
        <div class="metric-card">
          <p class="metric-label">恢复打卡覆盖率</p>
          <div class="metric-value">{{ percent(summary?.recovery_checkin_coverage_ratio) }}</div>
        </div>
        <div class="metric-card">
          <p class="metric-label">时长与 RPE 覆盖率</p>
          <div class="metric-value">{{ percent(summary?.srpe_coverage_ratio) }}</div>
        </div>
      </section>

      <section class="readiness-grid">
        <article class="panel">
          <div class="panel-header">
            <h2 class="panel-title">训练负荷</h2>
          </div>
          <div class="panel-body info-list">
            <span>最近 7 天训练时长：{{ fmt(summary?.rolling_7d_duration_minutes) }} 分钟</span>
            <span>高强度距离：{{ fmt(summary?.rolling_7d_high_intensity_distance_km) }} km</span>
            <span>关键课数量：{{ summary?.rolling_7d_key_workout_count ?? 0 }}</span>
            <span>完成训练次数：{{ summary?.rolling_7d_training_session_count ?? 0 }}</span>
            <span>负荷变化：{{ signedPercent(summary?.load_change_percentage) }}</span>
          </div>
        </article>

        <article class="panel">
          <div class="panel-header">
            <h2 class="panel-title">恢复趋势</h2>
          </div>
          <div class="panel-body signal-list">
            <span v-for="signal in recoverySignals" :key="signal.signal_key">{{ signal.message }}</span>
            <el-empty v-if="recoverySignals.length === 0" description="暂无恢复异常信号" />
          </div>
        </article>

        <article class="panel">
          <div class="panel-header">
            <h2 class="panel-title">表现变化</h2>
          </div>
          <div class="panel-body signal-list">
            <span v-for="signal in performanceSignals" :key="signal.signal_key">{{ signal.message }}</span>
            <el-empty v-if="performanceSignals.length === 0" description="暂无明显表现异常" />
          </div>
        </article>

        <article class="panel">
          <div class="panel-header">
            <h2 class="panel-title">疼痛记录</h2>
          </div>
          <div class="panel-body signal-list">
            <span v-for="signal in painSignals" :key="signal.signal_key">{{ signal.message }}</span>
            <p class="medical-note">
              疼痛等级只用于训练状态参考，不构成医学分级或诊断。疼痛持续或加重时，请暂停高强度训练，并寻求具备资质的医疗或康复专业人员评估。
            </p>
          </div>
        </article>
      </section>

      <section class="panel">
        <div class="panel-header">
          <h2 class="panel-title">训练负荷趋势</h2>
          <el-radio-group v-model="loadSource" size="small">
            <el-radio-button label="srpe">GaitLogic sRPE</el-radio-button>
            <el-radio-button label="garmin">Garmin 原生</el-radio-button>
          </el-radio-group>
        </div>
        <div v-show="loadSource === 'srpe'" class="panel-body">
          <el-radio-group v-model="trendDays" size="small" @change="loadTrend">
            <el-radio-button :label="7">7 天</el-radio-button>
            <el-radio-button :label="28">28 天</el-radio-button>
            <el-radio-button :label="42">42 天</el-radio-button>
          </el-radio-group>
          <div ref="loadChartRef" class="chart"></div>
          <p class="chart-note">sRPE = 实际训练时长（分钟）× 整堂训练 RPE。缺少时长或 RPE 时不参与该日 sRPE 计算。</p>
        </div>
        <NativeLoadChart v-if="loadSource === 'garmin'" />
      </section>

      <section class="panel">
        <div class="panel-header">
          <h2 class="panel-title">数据完整度</h2>
        </div>
        <div class="panel-body info-list">
          <span>最近 7 天恢复打卡：{{ Math.round((summary?.recovery_checkin_coverage_ratio ?? 0) * 7) }} / 7 天</span>
          <span>训练历史天数：{{ summary?.history_days ?? 0 }} 天</span>
          <span>缺失指标：{{ missingDataText }}</span>
          <span>历史不足或覆盖率偏低时，系统会降低数据质量等级，并避免给出激进调整。</span>
        </div>
      </section>
    </template>

    <el-dialog v-model="checkinDialogVisible" title="30 秒恢复打卡" width="620px">
      <el-alert
        title="这些数据仅用于生成个人训练负荷和恢复参考。你可以选择不填写任何高级身体指标。"
        type="info"
        :closable="false"
        class="privacy-alert"
      />
      <el-form label-position="top" class="checkin-form">
        <div class="form-grid">
          <el-form-item>
            <template #label>
              <span class="field-label">睡眠质量 <ScaleHelp field="sleep_quality" /></span>
            </template>
            <el-rate v-model="checkinForm.sleep_quality" :max="5" clearable />
          </el-form-item>
          <el-form-item>
            <template #label>
              <span class="field-label">主观疲劳 <ScaleHelp field="subjective_fatigue" /></span>
            </template>
            <el-slider v-model="checkinForm.subjective_fatigue" :min="1" :max="5" show-stops />
          </el-form-item>
          <el-form-item>
            <template #label>
              <span class="field-label">腿感 <ScaleHelp field="leg_feeling" /></span>
            </template>
            <el-rate v-model="checkinForm.leg_feeling" :max="5" clearable />
          </el-form-item>
        </div>
        <el-collapse>
          <el-collapse-item :title="checkinForm.pain_level ? `疼痛与高级指标（当前疼痛 ${checkinForm.pain_level}/10）` : '疼痛、酸痛与高级身体指标'" name="advanced">
            <div class="form-grid">
              <el-form-item>
                <template #label>
                  <span class="field-label">肌肉酸痛 <ScaleHelp field="muscle_soreness" /></span>
                </template>
                <el-slider v-model="checkinForm.muscle_soreness" :min="1" :max="5" show-stops />
              </el-form-item>
              <el-form-item>
                <template #label>
                  <span class="field-label">压力 <ScaleHelp field="stress_level" /></span>
                </template>
                <el-slider v-model="checkinForm.stress_level" :min="1" :max="5" show-stops />
              </el-form-item>
              <el-form-item>
                <template #label>
                  <span class="field-label">疼痛等级 <ScaleHelp field="pain_level" /></span>
                </template>
                <el-slider v-model="checkinForm.pain_level" :min="0" :max="10" show-stops />
              </el-form-item>
              <el-form-item label="睡眠时长（小时）">
                <el-input-number v-model="checkinForm.sleep_duration_hours" :min="0" :max="24" :step="0.5" style="width: 100%" />
              </el-form-item>
              <el-form-item>
                <template #label>
                  <span class="field-label">心情 <ScaleHelp field="mood_level" /></span>
                </template>
                <el-rate v-model="checkinForm.mood_level" :max="5" clearable />
              </el-form-item>
              <el-form-item label="静息心率">
                <el-input-number v-model="checkinForm.resting_heart_rate_bpm" :min="0" style="width: 100%" />
              </el-form-item>
              <el-form-item label="HRV">
                <el-input-number v-model="checkinForm.hrv_value" :min="0" style="width: 100%" />
              </el-form-item>
              <el-form-item label="HRV 类型">
                <el-input v-model="checkinForm.hrv_metric" placeholder="如 rMSSD" />
              </el-form-item>
              <el-form-item label="疼痛部位">
                <el-input v-model="checkinForm.pain_location" />
              </el-form-item>
              <el-form-item label="疼痛趋势">
                <el-select v-model="checkinForm.pain_trend" style="width: 100%">
                  <el-option label="未知" value="unknown" />
                  <el-option label="好转" value="improving" />
                  <el-option label="稳定" value="stable" />
                  <el-option label="加重" value="worsening" />
                </el-select>
              </el-form-item>
              <el-form-item label="是否影响步态">
                <el-switch v-model="checkinForm.pain_affects_gait" />
              </el-form-item>
              <el-form-item label="疾病或异常症状">
                <el-input v-model="checkinForm.illness_symptoms" />
              </el-form-item>
              <el-form-item label="备注" class="full">
                <el-input v-model="checkinForm.notes" type="textarea" :rows="2" />
              </el-form-item>
            </div>
          </el-collapse-item>
        </el-collapse>
      </el-form>
      <template #footer>
        <el-button @click="checkinDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingCheckin" @click="saveCheckin">保存并刷新状态</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, defineComponent, h, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import NativeLoadChart from "@/components/NativeLoadChart.vue";
import { EditPen, Refresh, WarningFilled } from "@element-plus/icons-vue";
import { ElButton, ElIcon, ElMessage, ElPopover } from "element-plus";
import * as echarts from "echarts";
import type { ECharts } from "echarts";
import { baseCategoryAxis, baseLegend, baseTooltip, baseValueAxis, CHART_COLORS, nullableMetric } from "@/utils/chartTheme";

import {
  getTodayRecoveryCheckin,
  getLatestDeviceRecoveryCheckin,
  getTodayReadiness,
  getTrainingLoadTrend,
  recalculateReadiness,
  saveTodayRecoveryCheckin,
} from "@/api/trainingReadiness";
import { getGarminStatus } from "@/api/garminSync";
import { trackUsageEvent } from "@/api/usageEvents";
import type {
  DailyTrainingLoad,
  GarminConnectionStatus,
  RecoveryCheckin,
  ReadinessDataQuality,
  RecoveryCheckinPayload,
  TrainingLoadSummaryRead,
  TrainingReadinessToday,
  TrainingStatus,
} from "@/types/models";

type Signal = { dimension: string; signal_key: string; level: string; message: string; evidence?: Record<string, unknown> };
type ScaleField =
  | "sleep_quality"
  | "subjective_fatigue"
  | "muscle_soreness"
  | "stress_level"
  | "leg_feeling"
  | "mood_level"
  | "pain_level";
type CheckinForm = RecoveryCheckinPayload & { sleep_duration_hours?: number | null };

const scaleHelp: Record<ScaleField, { title: string; items: string[] }> = {
  sleep_quality: {
    title: "睡眠质量 1-5",
    items: ["1 = 很差，醒来仍明显疲惫", "2 = 偏差，睡得不踏实", "3 = 一般，可以正常训练", "4 = 较好，恢复感不错", "5 = 很好，精神和恢复感都很好"],
  },
  subjective_fatigue: {
    title: "主观疲劳 1-5",
    items: ["1 = 几乎不疲劳", "2 = 轻微疲劳", "3 = 中等疲劳", "4 = 明显疲劳", "5 = 非常疲劳，建议保守训练"],
  },
  muscle_soreness: {
    title: "肌肉酸痛 1-5",
    items: ["1 = 无酸痛", "2 = 轻微酸痛", "3 = 可感知酸痛但不影响日常", "4 = 明显酸痛，训练需保守", "5 = 很强酸痛，建议减少负荷"],
  },
  stress_level: {
    title: "压力 1-5",
    items: ["1 = 很放松", "2 = 压力较低", "3 = 一般", "4 = 压力较高", "5 = 压力很高，恢复可能受影响"],
  },
  leg_feeling: {
    title: "腿感 1-5",
    items: ["1 = 很沉重或不适", "2 = 偏沉，启动困难", "3 = 一般", "4 = 比较轻松", "5 = 很轻快，状态很好"],
  },
  mood_level: {
    title: "心情 1-5",
    items: ["1 = 很差", "2 = 偏低", "3 = 一般", "4 = 较好", "5 = 很好"],
  },
  pain_level: {
    title: "疼痛等级 0-10",
    items: ["0 = 无疼痛", "1-3 = 轻微疼痛", "4-6 = 中等疼痛，建议降低强度", "7-10 = 明显疼痛，建议暂停高强度并寻求专业评估"],
  },
};

const ScaleHelp = defineComponent({
  name: "ScaleHelp",
  props: {
    field: {
      type: String,
      required: true,
    },
  },
  setup(props) {
    return () => {
      const help = scaleHelp[props.field as ScaleField];
      return h(
        ElPopover,
        { trigger: "click", width: 280, placement: "top", popperClass: "scale-help-popper" },
        {
          reference: () =>
            h(
              ElButton,
              { class: "scale-help-button", text: true, circle: true, "aria-label": `${help.title}说明` },
              () => h(ElIcon, null, () => h(WarningFilled))
            ),
          default: () =>
            h("div", { class: "scale-help-content" }, [
              h("strong", help.title),
              h(
                "ul",
                null,
                help.items.map((item) => h("li", item))
              ),
            ]),
        }
      );
    };
  },
});

const loading = ref(false);
const savingCheckin = ref(false);
const todayReadiness = ref<TrainingReadinessToday | null>(null);
const todayRecovery = ref<RecoveryCheckin | null>(null);
const garminStatus = ref<GarminConnectionStatus | null>(null);
const availabilityMessage = ref("");
const availabilityType = ref<"info" | "warning" | "error">("info");
const trendDays = ref(42);
const loadSource = ref<"srpe" | "garmin">("srpe");
watch(loadSource, async (source) => {
  if (source === "srpe") {
    await nextTick();
    loadChart?.resize();
  }
});
const trendItems = ref<DailyTrainingLoad[]>([]);
const loadChartRef = ref<HTMLDivElement | null>(null);
const checkinDialogVisible = ref(false);
const checkinForm = reactive<CheckinForm>(initialCheckinForm());
const loadedObjectiveForm = ref<Pick<CheckinForm, "sleep_duration_hours" | "resting_heart_rate_bpm" | "hrv_value" | "hrv_metric"> | null>(null);
let loadChart: ECharts | null = null;

const summary = computed(() => todayReadiness.value?.assessment.metrics_json as TrainingLoadSummaryRead | undefined);
const recoverySignals = computed(() => signalList(todayReadiness.value?.assessment.recovery_signals_json));
const performanceSignals = computed(() => signalList(todayReadiness.value?.assessment.performance_signals_json));
const painSignals = computed(() => signalList(todayReadiness.value?.assessment.pain_signals_json));
const missingDataText = computed(() => {
  const missing = summary.value?.missing_data || todayReadiness.value?.assessment.missing_data_json || [];
  if (!missing.length) return "暂无";
  return missing.map((item) => missingDataLabel(String(item))).join("、");
});

function initialCheckinForm(): CheckinForm {
  return {
    sleep_duration_hours: null,
    sleep_quality: null,
    subjective_fatigue: null,
    muscle_soreness: null,
    stress_level: null,
    leg_feeling: null,
    pain_level: 0,
    pain_trend: "unknown",
    pain_affects_gait: false,
  };
}

function signalList(value?: Array<Record<string, unknown>> | null): Signal[] {
  return (value || []).map((item) => ({
    dimension: String(item.dimension || ""),
    signal_key: String(item.signal_key || ""),
    level: String(item.level || ""),
    message: String(item.message || ""),
    evidence: (item.evidence || {}) as Record<string, unknown>,
  }));
}

function fmt(value?: number | string | null) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed.toFixed(1) : "-";
}

function percent(value?: number | null) {
  if (value == null) return "-";
  return `${Math.round(value * 100)}%`;
}

function signedPercent(value?: number | null) {
  if (value == null) return "-";
  return `${value > 0 ? "+" : ""}${value.toFixed(1)}%`;
}

function formatDateTime(value?: string | null) {
  if (!value) return "-";
  return value.replace("T", " ").slice(0, 16);
}

function durationText(value?: number | null) {
  if (value == null) return "暂无";
  return `${Math.floor(value / 60)} 小时 ${value % 60} 分`;
}

function valueText(value?: number | string | null, unit?: string | null) {
  if (value == null || value === "") return "暂无";
  return `${value}${unit ? ` ${unit}` : ""}`;
}

function readinessStatusLabel(value: TrainingStatus) {
  return {
    insufficient_data: "数据不足",
    normal: "状态稳定",
    watch: "关注恢复",
    reduce_load: "建议降负荷",
  }[value];
}

function readinessStatusClass(value: TrainingStatus) {
  return `readiness-tag readiness-${value}`;
}

function dataQualityLabel(value: ReadinessDataQuality) {
  return { low: "低", medium: "中", high: "高" }[value];
}

function missingDataLabel(value: string) {
  return {
    training_logs: "训练日志",
    duration_or_rpe: "实际时长或 RPE",
    recovery_checkins: "恢复打卡",
  }[value] || value;
}

function handleAvailability(error: unknown) {
  const status = (error as any)?.response?.status;
  if (status === 404) {
    availabilityMessage.value = "负荷与恢复功能暂未开放。";
    availabilityType.value = "info";
  } else if (status === 403) {
    availabilityMessage.value = "负荷与恢复功能当前处于灰度测试阶段。";
    availabilityType.value = "warning";
  } else if (status === 503) {
    availabilityMessage.value = "服务暂时不可用，请稍后重试。";
    availabilityType.value = "error";
  } else {
    availabilityMessage.value = "训练状态加载失败，请稍后重试。";
    availabilityType.value = "error";
  }
  todayReadiness.value = null;
}

async function loadToday() {
  try {
    const [readiness, recovery, connection] = await Promise.all([
      getTodayReadiness(),
      getLatestDeviceRecoveryCheckin(),
      getGarminStatus(true).catch(() => null),
    ]);
    todayReadiness.value = readiness;
    todayRecovery.value = recovery;
    garminStatus.value = connection;
    availabilityMessage.value = "";
    if (todayReadiness.value.assessment.status === "reduce_load") {
      trackUsageEvent("reduce_load_suggestion_viewed", {
        status: todayReadiness.value.assessment.status,
        data_quality: todayReadiness.value.assessment.data_quality,
      });
    }
    await nextTick();
    renderLoadChart();
  } catch (error) {
    handleAvailability(error);
  }
}

function dateDaysAgo(days: number) {
  const target = new Date();
  target.setDate(target.getDate() - days + 1);
  return target.toISOString().slice(0, 10);
}

async function loadTrend() {
  if (!todayReadiness.value) return;
  const startDate = dateDaysAgo(trendDays.value);
  const endDate = new Date().toISOString().slice(0, 10);
  trendItems.value = (await getTrainingLoadTrend(startDate, endDate)).items;
  await nextTick();
  renderLoadChart();
}

function renderLoadChart() {
  if (!loadChartRef.value || trendItems.value.length === 0) return;
  loadChart ||= echarts.init(loadChartRef.value);
  loadChart.setOption({
    color: [CHART_COLORS.brand, CHART_COLORS.actual],
    tooltip: baseTooltip(),
    legend: baseLegend({ left: "center", right: undefined, top: 0, data: ["sRPE", "跑量"] }),
    grid: { left: 48, right: 48, top: 48, bottom: 38 },
    xAxis: baseCategoryAxis(trendItems.value.map((item) => item.load_date.slice(5))),
    yAxis: [
      baseValueAxis("sRPE"),
      baseValueAxis("km", { splitLine: { show: false } }),
    ],
    series: [
      {
        name: "sRPE",
        type: "line",
        smooth: 0.25,
        connectNulls: false,
        symbolSize: 6,
        lineStyle: { width: 2.5 },
        data: trendItems.value.map((item) => nullableMetric(item.srpe_load_au)),
      },
      {
        name: "跑量",
        type: "bar",
        yAxisIndex: 1,
        barMaxWidth: 22,
        itemStyle: { borderRadius: [5, 5, 0, 0], opacity: 0.85 },
        data: trendItems.value.map((item) => nullableMetric(item.distance_km)),
      },
    ],
  });
}

async function reload() {
  loading.value = true;
  try {
    await loadToday();
    await loadTrend();
  } finally {
    loading.value = false;
  }
}

function resetCheckinForm() {
  Object.assign(checkinForm, initialCheckinForm());
  loadedObjectiveForm.value = null;
}

function applyCheckinToForm(value: RecoveryCheckinPayload | null) {
  resetCheckinForm();
  if (!value) return;
  Object.assign(checkinForm, {
    ...value,
    sleep_duration_hours:
      value.sleep_duration_minutes == null ? null : Number((value.sleep_duration_minutes / 60).toFixed(1)),
  });
  loadedObjectiveForm.value = {
    sleep_duration_hours: checkinForm.sleep_duration_hours,
    resting_heart_rate_bpm: checkinForm.resting_heart_rate_bpm,
    hrv_value: checkinForm.hrv_value,
    hrv_metric: checkinForm.hrv_metric,
  };
}

async function openCheckinDialog() {
  checkinDialogVisible.value = true;
  try {
    applyCheckinToForm(await getTodayRecoveryCheckin());
  } catch {
    resetCheckinForm();
  }
}

function nullableScale(value: number | null | undefined) {
  if (value == null || value < 1) return null;
  return value;
}

function blankToNull(value: string | null | undefined) {
  const text = value?.trim();
  return text ? text : null;
}

function buildCheckinPayload(): RecoveryCheckinPayload {
  const sleepHours = checkinForm.sleep_duration_hours;
  const payload: RecoveryCheckinPayload = {
    sleep_quality: nullableScale(checkinForm.sleep_quality),
    subjective_fatigue: nullableScale(checkinForm.subjective_fatigue),
    muscle_soreness: nullableScale(checkinForm.muscle_soreness),
    stress_level: nullableScale(checkinForm.stress_level),
    mood_level: nullableScale(checkinForm.mood_level),
    leg_feeling: nullableScale(checkinForm.leg_feeling),
    pain_level: checkinForm.pain_level ?? 0,
    pain_location: blankToNull(checkinForm.pain_location),
    pain_trend: checkinForm.pain_trend || "unknown",
    pain_affects_gait: Boolean(checkinForm.pain_affects_gait),
    illness_symptoms: blankToNull(checkinForm.illness_symptoms),
    notes: blankToNull(checkinForm.notes),
  };
  const initial = loadedObjectiveForm.value;
  if (!initial || sleepHours !== initial.sleep_duration_hours) {
    payload.sleep_duration_minutes = sleepHours == null ? null : Math.round(sleepHours * 60);
  }
  if (!initial || checkinForm.resting_heart_rate_bpm !== initial.resting_heart_rate_bpm) {
    payload.resting_heart_rate_bpm = checkinForm.resting_heart_rate_bpm ?? null;
  }
  if (!initial || checkinForm.hrv_value !== initial.hrv_value) {
    payload.hrv_value = checkinForm.hrv_value ?? null;
  }
  if (!initial || checkinForm.hrv_metric !== initial.hrv_metric) {
    payload.hrv_metric = blankToNull(checkinForm.hrv_metric);
  }
  return payload;
}

async function saveCheckin() {
  savingCheckin.value = true;
  try {
    await saveTodayRecoveryCheckin(buildCheckinPayload());
    await recalculateReadiness();
    trackUsageEvent("readiness_recalculated", { source: "recovery_checkin" });
    checkinDialogVisible.value = false;
    ElMessage.success("恢复状态已保存");
    trackUsageEvent("recovery_checkin_saved", { source: "training_readiness" });
    await reload();
  } finally {
    savingCheckin.value = false;
  }
}

function resizeCharts() {
  loadChart?.resize();
}

onMounted(async () => {
  trackUsageEvent("readiness_detail_viewed");
  await reload();
  window.addEventListener("resize", resizeCharts);
});

onBeforeUnmount(() => {
  window.removeEventListener("resize", resizeCharts);
  loadChart?.dispose();
  loadChart = null;
});
</script>

<style scoped>
.readiness-page {
  gap: 16px;
}

.status-body {
  display: grid;
  grid-template-columns: minmax(220px, 0.8fr) minmax(260px, 1fr) minmax(260px, 1fr);
  gap: 18px;
}

.status-copy,
.info-list,
.signal-list {
  display: grid;
  gap: 10px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

.status-copy strong {
  color: var(--text);
  font-size: 24px;
}

.status-list h3 {
  margin: 0 0 8px;
  color: var(--text);
  font-size: 14px;
}

.status-list ul {
  display: grid;
  gap: 7px;
  margin: 0;
  padding-left: 18px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}

.readiness-metrics {
  grid-template-columns: repeat(6, minmax(130px, 1fr));
}

.readiness-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.recovery-device-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.recovery-device-grid span {
  display: grid;
  gap: 6px;
  padding: 14px 16px;
  border: 1px solid var(--gl-border-subtle);
  border-radius: var(--gl-radius-sm);
  background: var(--gl-bg-subtle);
  color: var(--gl-text-primary);
  font-size: 18px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.recovery-device-grid span strong {
  color: var(--gl-text-muted);
  font-size: 12px;
  font-weight: 600;
}

.device-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin-top: 14px;
  color: var(--gl-text-muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.device-warning {
  color: var(--el-color-warning-dark-2);
}

.signal-list :deep(.el-empty) {
  padding: 6px 0;
}

.medical-note,
.chart-note {
  margin: 0;
  color: #7a4d12;
  font-size: 12px;
  line-height: 1.7;
}

.chart {
  width: 100%;
  height: 320px;
}

.privacy-alert {
  margin-bottom: 14px;
}

.checkin-form {
  min-width: 0;
}

.field-label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.scale-help-button {
  width: 18px;
  height: 18px;
  min-height: 18px;
  padding: 0;
  color: #64748b;
  vertical-align: middle;
}

:global(.scale-help-content strong) {
  display: block;
  margin-bottom: 8px;
  color: var(--ink);
}

:global(.scale-help-content ul) {
  display: grid;
  gap: 5px;
  margin: 0;
  padding-left: 18px;
  color: #4b5563;
  line-height: 1.5;
}

.readiness-tag {
  border-radius: 999px;
  font-weight: 700;
}

.readiness-normal {
  --el-tag-text-color: var(--gl-text-secondary);
  --el-tag-border-color: var(--gl-border);
  --el-tag-bg-color: var(--gl-bg-subtle);
}

.readiness-watch {
  --el-tag-text-color: #9a6516;
  --el-tag-border-color: #efd59e;
  --el-tag-bg-color: var(--yellow-soft);
}

.readiness-reduce_load {
  --el-tag-text-color: #a23434;
  --el-tag-border-color: #efbbbb;
  --el-tag-bg-color: #fff0f0;
}

.readiness-insufficient_data {
  --el-tag-text-color: #1f4e79;
  --el-tag-border-color: #b5d2e8;
  --el-tag-bg-color: var(--blue-soft);
}

@media (max-width: 1100px) {
  .readiness-metrics {
    grid-template-columns: repeat(3, minmax(130px, 1fr));
  }

  .status-body {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 768px) {
  .readiness-grid,
  .readiness-metrics {
    grid-template-columns: 1fr;
  }

  .recovery-device-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .chart {
    height: 260px;
  }
}
</style>
