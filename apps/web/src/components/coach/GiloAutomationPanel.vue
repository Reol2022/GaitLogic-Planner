<template>
  <details v-if="settings?.reviews_available || settings?.plan_actions_available" class="automation" @toggle="onToggle">
    <summary>跑后复盘与课表操作<span v-if="cards.length">（{{ cards.length }} 条复盘）</span></summary>
    <div class="panel">
      <p v-if="notice" role="status">{{ notice }}</p>
      <ul v-if="written.length">
        <li v-for="item in written" :key="item.workout_id">{{ item.date }} 第 {{ item.session_index }} 堂：{{ item.title }}</li>
      </ul>
      <div v-if="settings?.reviews_available">
        <label><input v-model="review" type="checkbox" /> 接收同步后的训练小结</label>
        <button :disabled="busy" @click="saveReview">保存复盘设置</button>
        <article v-for="card in cards" :key="card.record_ref">
          <strong>{{ card.date }} · {{ card.distance_km }} 公里</strong>
          <span v-if="card.average_heart_rate"> · 平均心率 {{ card.average_heart_rate }} bpm</span>
          <p>{{ card.assessment }}</p>
          <button :disabled="disabled" @click="emit('analyze', '帮我分析这次实际训练 ' + card.record_ref + '，优先看配速和实际分段')">深入复盘</button>
        </article>
      </div>
      <div v-if="settings?.plan_actions_available">
        <p>当前课表权限：{{ modeLabel[settings.plan_mode] }}<template v-if="settings.through_date">（至 {{ settings.through_date }}，授权最长 7 天）</template></p>
        <p>新建完整周期可前往 <RouterLink to="/ai-plan">AI 课表草稿</RouterLink>；这里用于当前周期的新增与替换。</p>
        <fieldset :disabled="busy">
          <legend>Gilo 专属授权</legend>
          <select v-model="mode" aria-label="授权模式">
            <option value="DISABLED">只读</option><option value="REQUIRE_APPROVAL">逐次确认</option><option value="DIRECT_WRITE">限域直写</option>
          </select>
          <label>最晚训练日期 <input v-model="through" type="date" /></label>
          <label><input v-model="createAllowed" type="checkbox" /> 允许新增</label>
          <label><input v-model="updateAllowed" type="checkbox" /> 允许替换</label>
          <p v-if="mode === 'DIRECT_WRITE'">仅限单堂轻松跑、恢复跑（最多 15 公里）或休息。预览有效期 15 分钟。</p>
          <label><input v-model="consent" type="checkbox" /> 确认只授权当前周期及以上范围</label>
          <button @click="saveGrant">保存授权</button>
          <button @click="revoke">撤销课表授权</button>
        </fieldset>
        <fieldset v-if="settings.plan_mode !== 'DISABLED'" :disabled="busy || !!preview">
          <legend>准备具体的课表变更</legend>
          <label>输入明确指令 <input v-model="command" maxlength="160" placeholder="把明天第 1 堂改为 8 公里恢复跑" /></label>
          <button :disabled="!settings || pending.length >= settings.max_operations || !command.trim()" @click="parseCommand">解析并加入变更</button>
          <label>训练日期 <input v-model="day" type="date" @change="readTargets" /></label>
          <label>目标 <select v-model="target">
            <option value="">新增</option>
            <option v-for="item in targets" :key="item.workout_id" :disabled="!item.modifiable" :value="String(item.workout_id)">第 {{ item.session_index }} 堂：{{ item.title }}</option>
          </select></label>
          <label v-if="!target">堂次 <input v-model.number="slot" type="number" min="1" max="20" /></label>
          <label>名称 <input v-model="title" maxlength="80" /></label>
          <label>类型 <select v-model="kind"><option value="easy">轻松跑</option><option value="recovery">恢复跑</option><option value="rest">休息</option><option v-if="settings.plan_mode === 'REQUIRE_APPROVAL'" value="long_run">长距离</option></select></label>
          <label v-if="kind !== 'rest'">公里 <input v-model.number="km" type="number" min="0.01" max="200" step="0.01" /></label>
          <button :disabled="!canAdd" @click="add">加入变更</button>
          <button :disabled="!pending.length" @click="prepare">查看变更预览</button>
          <button v-if="pending.length" @click="pending = []">清空待预览变更</button>
          <ul><li v-for="(item, i) in pending" :key="i">{{ item.date }} 第 {{ item.session_index }} 堂：{{ item.title }}（{{ item.distance_km }} km）</li></ul>
        </fieldset>
        <section v-if="preview">
          <p>以下操作只影响未来计划，不改历史训练。替换课程会覆盖原课程的结构和目标。</p>
          <ul>
            <li v-for="(entry, i) in preview.preview.entries" :key="i">{{ entry.operation.date }} 第 {{ entry.operation.session_index }} 堂：
              {{ entry.before ? entry.before.title + ' → ' : '新增 ' }}{{ entry.operation.title }}
              （{{ entry.operation.distance_km ?? '—' }} km）
              <details v-if="entry.before"><summary>查看原课程内容</summary><pre>{{ entry.before.planned_content }}</pre><pre v-if="entry.before.structured_workout">{{ JSON.stringify(entry.before.structured_workout, null, 2) }}</pre></details>
            </li>
          </ul>
          <details v-if="preview.preview.impact"><summary>查看影响数据</summary><pre>{{ JSON.stringify(preview.preview.impact, null, 2) }}</pre></details>
          <button :disabled="busy" @click="apply">应用以上变更</button>
          <button :disabled="busy" @click="discard">返回编辑</button>
        </section>
      </div>
    </div>
  </details>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import request from '@/api/request';

defineProps<{ disabled?: boolean }>();
const emit = defineEmits<{ analyze: [prompt: string] }>();
type Mode = 'DISABLED' | 'REQUIRE_APPROVAL' | 'DIRECT_WRITE';
type Settings = { reviews_available: boolean; plan_actions_available: boolean; review_enabled: boolean; plan_mode: Mode;
  grant_version: number; active_cycle_id: number | null; through_date: string | null; today: string; allow_create: boolean; allow_update: boolean; max_operations: number };
type Card = { record_ref: string; date: string; distance_km: number; average_heart_rate: number | null; assessment: string };
type Operation = { operation: 'CREATE' | 'UPDATE'; date: string; session_index: number; title: string; distance_km: number;
  training_type: string; workout_id?: number; expected_version?: number };
type Target = { workout_id: number; revision: number; session_index: number; title: string; modifiable: boolean };
type Written = Pick<Target, 'workout_id' | 'session_index' | 'title'> & { date: string };
type Receipt = { state: string; proposal_ref?: string; preview_ref?: string; content_hash?: string;
  preview: { entries: { operation: Operation; before: null | { title: string; planned_content: string; structured_workout?: unknown } }[]; impact?: unknown };
  result?: { verified: boolean; code?: string; workouts?: Written[] } };
const modeLabel: Record<Mode, string> = { DISABLED: '只读', REQUIRE_APPROVAL: '逐次确认', DIRECT_WRITE: '限域直写' };
const settings = ref<Settings>(); const cards = ref<Card[]>([]); const busy = ref(false); const notice = ref('');
const mode = ref<Mode>('DISABLED'); const review = ref(false); const through = ref(''); const consent = ref(false);
const createAllowed = ref(false); const updateAllowed = ref(false);
const day = ref(''); const title = ref(''); const kind = ref('easy'); const km = ref(8); const slot = ref(1);
const target = ref(''); const targets = ref<Target[]>([]); const pending = ref<Operation[]>([]);
const command = ref('');
const written = ref<Written[]>([]);
const preview = ref<Receipt>(); let requestId = ''; let active = false; let timer: ReturnType<typeof setInterval> | undefined;
let targetSequence = 0;
const canAdd = computed(() => !!settings.value && !!day.value && !!title.value.trim()
  && pending.value.length < settings.value.max_operations && (kind.value === 'rest' || (typeof km.value === 'number' && km.value > 0))
  && (target.value ? settings.value.allow_update : settings.value.allow_create));
async function refresh() {
  if (!active || !settings.value?.review_enabled) { cards.value = []; return; }
  try {
    const result = await request.get<Card[]>('/coach/post-run', { skipErrorMessage: true });
    if (active && settings.value?.review_enabled) cards.value = result;
  } catch { /* Keep previously read cards if the network is unavailable. */ }
}
function hydrate(result: Settings) {
  settings.value = result;
  mode.value = result.plan_mode;
  through.value = result.through_date || '';
  createAllowed.value = result.allow_create;
  updateAllowed.value = result.allow_update;
  review.value = result.review_enabled;
  consent.value = false;
}
onMounted(async () => {
  active = true;
  try {
    const result = await request.get<Settings>('/coach/automation', { skipErrorMessage: true });
    if (!active) return;
    hydrate(result);
    await refresh();
    if (active) timer = setInterval(() => { if (!document.hidden) void refresh(); }, 60_000);
  } catch { /* Optional features do not block the chat page. */ }
});
onUnmounted(() => { active = false; if (timer) clearInterval(timer); });
function onToggle(event: Event) { if ((event.target as HTMLDetailsElement).open) void refresh(); }
async function saveGrant() {
  if (!settings.value || busy.value) return;
  busy.value = true;
  try {
    const result = await request.put<Settings>('/coach/automation', {
      plan_mode: mode.value, cycle_id: settings.value.active_cycle_id, expected_grant_version: settings.value.grant_version,
      through_date: through.value || null, confirm_plan_scope: consent.value, allow_create: createAllowed.value,
      allow_update: updateAllowed.value, max_operations: mode.value === 'DIRECT_WRITE' ? 1 :
        settings.value.plan_mode === 'REQUIRE_APPROVAL' ? settings.value.max_operations : 7,
    });
    hydrate(result); pending.value = []; discard(); notice.value = '课表授权已保存。';
  } catch { consent.value = false; notice.value = '未保存课表授权。请刷新页面，重新核对当前授权、日期范围和确认选项。'; }
  finally { busy.value = false; }
}
async function saveReview() {
  busy.value = true;
  try {
    const result = await request.put<Settings>('/coach/automation/reviews', { enabled: review.value });
    hydrate(result); if (!result.review_enabled) cards.value = [];
    notice.value = result.review_enabled ? '以后同步的新训练将在这里显示。' : '跑后复盘已关闭。';
    await refresh();
  } catch { notice.value = '未保存跑后复盘设置。'; }
  finally { busy.value = false; }
}
function revoke() { mode.value = 'DISABLED'; void saveGrant(); }
async function readTargets() {
  const sequence = ++targetSequence;
  target.value = ''; targets.value = [];
  if (!day.value) return;
  try {
    const result = await request.get<Target[]>('/coach/plan-actions/calendar', { params: { day: day.value } });
    if (sequence === targetSequence) targets.value = result;
  } catch { if (sequence === targetSequence) notice.value = '无法读取这一天的课表。'; }
}
function add() {
  if (!canAdd.value) return;
  const old = targets.value.find(item => String(item.workout_id) === target.value && item.modifiable);
  if (target.value && !old) return;
  pending.value.push({ date: day.value, operation: old ? 'UPDATE' : 'CREATE', title: title.value.trim(),
    session_index: old?.session_index ?? slot.value, training_type: kind.value, distance_km: kind.value === 'rest' ? 0 : km.value,
    ...(old ? { workout_id: old.workout_id, expected_version: old.revision } : {}) });
  title.value = '';
}
function discard() { preview.value = undefined; requestId = ''; }
async function parseCommand() {
  if (!settings.value || pending.value.length >= settings.value.max_operations || busy.value) return;
  busy.value = true;
  try {
    const op = await request.post<Operation>('/coach/plan-actions/resolve-command', { text: command.value.trim() });
    pending.value.push(op); command.value = ''; notice.value = '';
  } catch { notice.value = '没有解析到唯一且可修改的课程。请指定日期和堂次，或者使用表单。'; }
  finally { busy.value = false; }
}
async function prepare() {
  if (busy.value) return;
  busy.value = true;
  try {
    requestId = crypto.randomUUID();
    preview.value = await request.post<Receipt>('/coach/plan-actions', {
      execution: settings.value?.plan_mode === 'DIRECT_WRITE' ? 'PREVIEW' : 'PROPOSE',
      operations: pending.value, client_request_id: requestId,
    });
    notice.value = '';
  } catch { notice.value = '无法预览。请核对日期、课表版本、堂次和授权范围。'; }
  finally { busy.value = false; }
}
async function apply() {
  if (!preview.value || busy.value) return;
  const item = preview.value;
  busy.value = true;
  try {
    const result = item.proposal_ref
      ? await request.post<Receipt>('/coach/plan-actions/' + encodeURIComponent(item.proposal_ref) + '/confirm', { content_hash: item.content_hash })
      : await request.post<Receipt>('/coach/plan-actions', { execution: 'EXECUTE', operations: pending.value,
        client_request_id: requestId, preview_ref: item.preview_ref, content_hash: item.content_hash });
    notice.value = result.state === 'APPLIED' && result.result?.verified
      ? '课表已写入并回读核对。' : '未完成改课：请返回重新核对授权和课表。';
    written.value = result.state === 'APPLIED' && result.result?.verified ? (result.result.workouts ?? []) : [];
    pending.value = []; discard(); await readTargets();
  } catch { notice.value = '未确认结果。可以在当前预览上再次核对，同一请求不会重复执行。'; }
  finally { busy.value = false; }
}
</script>

<style scoped>
.automation {
  margin: 10px 20px 0;
  padding: 0;
  border: 1px solid var(--rule);
  border-radius: var(--radius-sm);
  background: var(--wash);
  overflow: hidden;
  flex-shrink: 0;
}

@media (max-width: 1023px) {
  .automation {
    margin: 8px 12px 0;
  }
}

.automation > summary {
  cursor: pointer;
  padding: 9px 14px;
  font-size: 12.5px;
  font-weight: 620;
  color: var(--mut);
  list-style: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  transition: color var(--dur-fast) ease, background-color var(--dur-fast) ease;
}

.automation > summary::-webkit-details-marker {
  display: none;
}

.automation > summary::after {
  content: "▾";
  font-size: 11px;
  color: var(--dim);
  transition: transform var(--dur-fast) var(--curve);
}

.automation[open] > summary::after {
  transform: rotate(180deg);
}

.automation > summary:hover {
  color: var(--ink);
  background: color-mix(in srgb, var(--soft) 50%, transparent);
}

.panel {
  max-height: 40vh;
  overflow: auto;
  padding: 10px 14px 12px;
  border-top: 1px solid var(--rule);
  background: var(--paper);
  font-size: 13px;
  color: var(--ink);
}

.panel fieldset,
.panel article {
  margin: 8px 0;
  padding: 10px 12px;
  border: 1px solid var(--rule);
  border-radius: var(--radius-xs);
  background: var(--wash);
}

.panel label,
.panel button,
.panel select {
  margin: 4px 6px 4px 0;
}

.panel pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  padding: 8px;
  border-radius: var(--radius-xs);
  background: var(--paper);
  border: 1px solid var(--rule);
  font-family: var(--font-mono);
  font-size: 12px;
}
</style>
