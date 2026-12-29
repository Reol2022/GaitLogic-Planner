<template>
  <div class="page-stack">
    <PageHeader
      title="我的训练计划"
      subtitle="每日训练计划主来源：日期、星期、阶段、训练内容、重点说明、计划 km 和主类型。"
    />

    <div class="toolbar">
      <div class="filter-row">
        <el-select
          v-model="filterCycleId"
          placeholder="当前训练周期"
          style="width: 220px"
          @change="loadFilterBlocks"
        >
          <el-option v-for="cycle in cycles" :key="cycle.id" :label="cycle.name" :value="cycle.id" />
        </el-select>
        <el-select v-model="filterBlockId" clearable placeholder="训练块" style="width: 220px">
          <el-option v-for="block in filterBlocks" :key="block.id" :label="block.block_name" :value="block.id" />
        </el-select>
        <el-date-picker
          v-model="dateRange"
          type="daterange"
          range-separator="至"
          start-placeholder="开始日期"
          end-placeholder="结束日期"
          value-format="YYYY-MM-DD"
        />
        <el-select v-model="mainType" clearable placeholder="训练类型" style="width: 170px">
          <el-option v-for="item in mainTypeOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-button :icon="Search" @click="load">查询</el-button>
      </div>
      <el-button type="primary" :icon="Plus" :disabled="hasNoActiveCycle" @click="openDialog()">新增计划</el-button>
    </div>

    <el-alert
      v-if="hasNoActiveCycle"
      title="当前没有正在进行的训练周期，请先到训练周期页面启用一个草稿周期。"
      type="warning"
      :closable="false"
      show-icon
    />

    <div class="panel">
      <el-table class="desktop-workout-table" :data="pagedWorkouts" v-loading="loading">
        <el-table-column prop="workout_date" label="日期" width="120" />
        <el-table-column prop="weekday" label="星期" width="90" />
        <el-table-column prop="phase_name" label="阶段" min-width="120" />
        <el-table-column prop="planned_content" label="计划内容" min-width="260" show-overflow-tooltip />
        <el-table-column prop="planned_distance_km" label="计划 km" width="110" align="right" />
        <el-table-column label="主类型" width="130">
          <template #default="{ row }">
            <el-tag effect="plain">{{ labelFor(mainTypeOptions, row.main_type_normalized) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="完成状态" width="120">
          <template #default="{ row }">
            <el-tag :class="statusClass(row.workout_log?.status_normalized)" effect="plain">
              {{ labelFor(statusOptions, row.workout_log?.status_normalized) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="268">
          <template #default="{ row }">
            <div class="table-actions table-actions--nowrap">
              <el-button size="small" :icon="Edit" @click="openDialog(row)">编辑</el-button>
              <el-button size="small" type="primary" :icon="Document" @click="goLog(row.id)">日志</el-button>
              <el-button size="small" type="danger" :icon="Delete" @click="remove(row)">删除</el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>
      <div class="mobile-workout-list" v-loading="loading">
        <article v-for="row in pagedWorkouts" :key="row.id" class="workout-card">
          <div class="workout-card-head">
            <div>
              <strong>{{ row.workout_date || row.date_text || "未设置日期" }}</strong>
              <span>{{ row.weekday || labelFor(mainTypeOptions, row.main_type_normalized) }}</span>
            </div>
            <el-tag :class="statusClass(row.workout_log?.status_normalized)" effect="plain">
              {{ labelFor(statusOptions, row.workout_log?.status_normalized) }}
            </el-tag>
          </div>
          <p>{{ row.planned_content }}</p>
          <div class="workout-card-meta">
            <span>{{ row.planned_distance_km || 0 }} km · {{ labelFor(mainTypeOptions, row.main_type_normalized) }}</span>
          </div>
          <div class="workout-card-actions">
            <el-button size="small" :icon="Edit" @click="openDialog(row)">编辑</el-button>
            <el-button size="small" type="primary" :icon="Document" @click="goLog(row.id)">日志</el-button>
            <el-button size="small" type="danger" :icon="Delete" @click="remove(row)">删除</el-button>
          </div>
        </article>
        <el-empty v-if="!loading && pagedWorkouts.length === 0" description="暂无训练计划" />
      </div>
      <div class="table-footer">
        <el-pagination
          v-model:current-page="currentPage"
          v-model:page-size="pageSize"
          background
          layout="total, sizes, prev, pager, next"
          :page-sizes="[10, 20, 50, 100]"
          :total="workouts.length"
        />
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑训练计划' : '新增训练计划'" width="780px">
      <el-form label-width="108px">
        <div class="form-grid">
          <el-form-item label="训练周期">
            <el-select v-model="form.cycle_id" filterable style="width: 100%" @change="loadBlocks">
              <el-option v-for="cycle in cycles" :key="cycle.id" :label="cycle.name" :value="cycle.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="训练块">
            <el-select v-model="form.block_id" filterable style="width: 100%">
              <el-option v-for="block in blocks" :key="block.id" :label="block.block_name" :value="block.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="日期">
            <el-date-picker v-model="form.workout_date" value-format="YYYY-MM-DD" type="date" />
          </el-form-item>
          <el-form-item label="计划 km">
            <el-input-number v-model="form.planned_distance_km" :precision="1" :min="0" style="width: 100%" />
          </el-form-item>
          <el-form-item label="主类型">
            <el-select v-model="form.main_type_normalized" style="width: 100%">
              <el-option v-for="item in mainTypeOptions" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
          </el-form-item>
          <el-form-item label="计划内容" class="full">
            <el-input v-model="form.planned_content" type="textarea" :rows="3" />
          </el-form-item>
        </div>
        <el-collapse class="advanced-collapse">
          <el-collapse-item title="高级字段" name="advanced">
            <div class="form-grid">
              <el-form-item label="星期">
                <el-input v-model="form.weekday" />
              </el-form-item>
              <el-form-item label="月份">
                <el-input v-model="form.month_text" />
              </el-form-item>
              <el-form-item label="阶段">
                <el-input v-model="form.phase_name" />
              </el-form-item>
              <el-form-item label="排序">
                <el-input-number v-model="form.sort_order" :min="1" style="width: 100%" />
              </el-form-item>
              <el-form-item label="主类型原文">
                <el-input v-model="form.main_type_raw" />
              </el-form-item>
              <el-form-item label="来源 Sheet">
                <el-input v-model="form.source_sheet" />
              </el-form-item>
              <el-form-item label="重点说明" class="full">
                <el-input v-model="form.focus_note" type="textarea" :rows="2" />
              </el-form-item>
            </div>
          </el-collapse-item>
        </el-collapse>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submit">{{ editingId ? '保存计划更改' : '创建训练计划' }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { Delete, Document, Edit, Plus, Search } from "@element-plus/icons-vue";
import { ElMessageBox } from "element-plus";

import {
  createPlannedWorkout,
  deletePlannedWorkout,
  listPlannedWorkouts,
  updatePlannedWorkout,
} from "@/api/plannedWorkouts";
import { listTrainingBlocks } from "@/api/trainingBlocks";
import { getActiveTrainingCycle, listTrainingCycles } from "@/api/trainingCycles";
import type {
  PlannedWorkout,
  PlannedWorkoutCreatePayload,
  TrainingBlock,
  TrainingCycle,
  WorkoutMainTypeNormalized,
  WorkoutStatusNormalized,
} from "@/types/models";
import { labelFor, mainTypeOptions, statusOptions } from "@/types/options";

const router = useRouter();
const cycles = ref<TrainingCycle[]>([]);
const activeCycle = ref<TrainingCycle | null>(null);
const blocks = ref<TrainingBlock[]>([]);
const filterBlocks = ref<TrainingBlock[]>([]);
const workouts = ref<PlannedWorkout[]>([]);
const filterCycleId = ref<number | null>(null);
const filterBlockId = ref<number | null>(null);
const dateRange = ref<[string, string] | null>(null);
const mainType = ref<WorkoutMainTypeNormalized | null>(null);
const loading = ref(false);
const dialogVisible = ref(false);
const editingId = ref<number | null>(null);
const currentPage = ref(1);
const pageSize = ref(20);
const hasNoActiveCycle = computed(() => cycles.value.length > 0 && !activeCycle.value);

type PlannedWorkoutForm = Pick<
  PlannedWorkoutCreatePayload,
  | "cycle_id"
  | "block_id"
  | "workout_date"
  | "date_text"
  | "weekday"
  | "month_text"
  | "phase_name"
  | "planned_content"
  | "focus_note"
  | "planned_distance_km"
  | "main_type_raw"
  | "main_type_normalized"
  | "source_sheet"
  | "source_row"
  | "sort_order"
>;

const emptyForm: PlannedWorkoutForm = {
  cycle_id: 0,
  block_id: 0,
  workout_date: null,
  date_text: null,
  weekday: null,
  month_text: null,
  phase_name: null,
  planned_content: "",
  focus_note: null,
  planned_distance_km: null,
  main_type_raw: null,
  main_type_normalized: "unknown",
  source_sheet: "web",
  source_row: null,
  sort_order: 1,
};
const form = reactive<PlannedWorkoutForm>({ ...emptyForm });

const weekdayNames = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
watch(
  () => form.workout_date,
  (val) => {
    if (!val || !/^\d{4}-\d{2}-\d{2}$/.test(val)) return;
    const [y, m, d] = val.split("-").map(Number);
    const dt = new Date(y, m - 1, d);
    if (Number.isNaN(dt.getTime())) return;
    form.weekday = weekdayNames[dt.getDay()];
    form.month_text = val.slice(0, 7);
  },
);

const pagedWorkouts = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value;
  return workouts.value.slice(start, start + pageSize.value);
});

async function load() {
  loading.value = true;
  try {
    workouts.value = await listPlannedWorkouts({
      cycle_id: filterCycleId.value,
      block_id: filterBlockId.value,
      start_date: dateRange.value?.[0] || null,
      end_date: dateRange.value?.[1] || null,
      main_type_normalized: mainType.value,
    });
    currentPage.value = 1;
  } finally {
    loading.value = false;
  }
}

async function loadCycles() {
  cycles.value = await listTrainingCycles();
  try {
    activeCycle.value = await getActiveTrainingCycle();
    filterCycleId.value = activeCycle.value.id;
  } catch {
    activeCycle.value = null;
    filterCycleId.value = null;
  }
}

async function loadBlocks() {
  blocks.value = await listTrainingBlocks(form.cycle_id || null);
  if (!blocks.value.some((block) => block.id === form.block_id)) {
    form.block_id = blocks.value[0]?.id || 0;
  }
}

async function loadFilterBlocks() {
  filterBlockId.value = null;
  filterBlocks.value = filterCycleId.value ? await listTrainingBlocks(filterCycleId.value) : [];
  await load();
}

async function openDialog(row?: PlannedWorkout) {
  Object.assign(form, emptyForm);
  form.cycle_id = filterCycleId.value || activeCycle.value?.id || 0;
  if (!form.cycle_id) return;
  editingId.value = row?.id ?? null;
  if (row) {
    Object.assign(form, {
      cycle_id: row.cycle_id,
      block_id: row.block_id,
      workout_date: row.workout_date,
      date_text: row.date_text,
      weekday: row.weekday,
      month_text: row.month_text,
      phase_name: row.phase_name,
      planned_content: row.planned_content,
      focus_note: row.focus_note,
      planned_distance_km: row.planned_distance_km,
      main_type_raw: row.main_type_raw,
      main_type_normalized: row.main_type_normalized,
      source_sheet: row.source_sheet,
      source_row: row.source_row,
      sort_order: row.sort_order,
    });
  }
  await loadBlocks();
  dialogVisible.value = true;
}

async function submit() {
  if (form.workout_date) form.date_text = form.workout_date;
  if (editingId.value) await updatePlannedWorkout(editingId.value, form);
  else await createPlannedWorkout(form);
  dialogVisible.value = false;
  await load();
}

function goLog(id: number) {
  router.push(`/workouts/${id}/log`);
}

function statusClass(status?: WorkoutStatusNormalized | null) {
  if (status?.startsWith("completed")) return "status-tag status-done";
  if (status === "missed" || status === "skipped") return "status-tag status-alert";
  if (status === "rest" || status === "rest_or_cancelled") return "status-tag status-rest";
  return "status-tag status-pending";
}

async function remove(row: PlannedWorkout) {
  await ElMessageBox.confirm("确认删除这条训练计划？", "删除确认", {
    type: "warning",
    confirmButtonText: "删除计划",
    cancelButtonText: "取消",
  });
  await deletePlannedWorkout(row.id);
  await load();
}

onMounted(async () => {
  await loadCycles();
  filterBlocks.value = filterCycleId.value ? await listTrainingBlocks(filterCycleId.value) : [];
  await load();
});
</script>

<style scoped>
.mobile-workout-list {
  display: none;
}

.advanced-collapse {
  margin-top: 8px;
}

@media (max-width: 768px) {
  .desktop-workout-table {
    display: none;
  }

  .mobile-workout-list {
    display: grid;
    gap: 10px;
    padding: 12px;
  }

  .workout-card {
    display: grid;
    gap: 10px;
    padding: 14px;
    border: 1px solid var(--rule);
    border-radius: 6px;
    background: var(--paper);
    box-shadow: var(--card-shadow);
  }

  .workout-card-head,
  .workout-card-actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .workout-card-head div {
    display: grid;
    gap: 3px;
  }

  .workout-card-head span,
  .workout-card-meta {
    color: var(--mut);
    font-size: 12px;
  }

  .workout-card p {
    margin: 0;
    color: var(--ink);
    line-height: 1.6;
  }

  .workout-card-actions .el-button {
    flex: 1;
    margin-left: 0;
  }
}
</style>
