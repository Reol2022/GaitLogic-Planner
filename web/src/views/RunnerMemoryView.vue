<template>
  <div class="page-stack">
    <PageHeader title="洛教练记忆" subtitle="只有你确认的偏好和安排才会用于训练讨论，不会修改正式课表。" />
    <section class="memory-panel" aria-live="polite">
      <p v-if="notice">{{ notice }}</p>
      <p v-if="!state">正在读取记忆设置…</p>
      <p v-else-if="!state.available">长期记忆功能暂未开放。</p>
      <template v-else>
        <label><input type="checkbox" :checked="state.enabled" :disabled="busy" @change="toggle" /> 启用跨会话记忆</label>
        <p>启用后，相关已确认偏好可能随训练问题发送给配置的教练模型。关闭后停止新增和用于回答；可继续查看和删除已有记忆。</p>
        <h2>当前正式目标</h2>
        <p v-if="state.profile?.current_cycle">
          {{ state.profile.current_cycle.name }} · {{ state.profile.current_cycle.race_name || '未填写目标赛事' }}
          {{ state.profile.current_cycle.race_date || '' }}
          {{ state.profile.current_cycle.target_result ? ' · 目标 ' + state.profile.current_cycle.target_result : '' }}
          （来自正式训练周期）
        </p>
        <p v-else>没有有效的正式训练周期。</p>
        <router-link to="/training-plan">管理正式计划</router-link>
        <form v-if="state.enabled" @submit.prevent="preview">
          <label for="memory-command">拟保存的偏好</label>
          <input id="memory-command" v-model="command" placeholder="例如：记住我以后每周五休息" maxlength="200" required />
          <button :disabled="busy">预览</button>
        </form>
        <p v-if="draft">待保存：{{ description(draft) }}
          <button :disabled="busy" @click="propose">加入待确认</button>
        </p>
        <h2>待确认与有效记忆</h2>
        <p v-if="!state.items.length">暂无记忆。</p>
        <article v-for="item in state.items" :key="item.id">
          <strong>{{ description(item) }}</strong>
          <small>{{ item.status === 'active' ? '你已确认' : '待确认' }} · 版本 {{ item.version }} · {{ item.updated_at.slice(0,10) }}</small>
          <div>
            <template v-if="item.status === 'pending_confirmation' && state.enabled">
              <button :disabled="busy" @click="decide(item.id, 'confirm')">确认</button>
              <button :disabled="busy" @click="decide(item.id, 'reject')">拒绝</button>
            </template>
            <button :disabled="busy" @click="erase(item.id)">删除此项及历史版本</button>
          </div>
        </article>
        <button :disabled="busy" @click="erase()">清除全部长期记忆</button>
      </template>
    </section>
  </div>
</template>
<script setup lang="ts">
import { onMounted, ref } from 'vue'
import request from '@/api/request'

interface Candidate { kind: string; value: string; valid_until: string | null }
interface MemoryItem extends Candidate { id: number; version: number; status: string; updated_at: string }
interface State { available: boolean; enabled: boolean; items: MemoryItem[]; profile: {
  current_cycle: { name: string; race_name: string | null; race_date: string | null; target_result: string | null } | null
} | null }
const root = '/runner-memory'
const state = ref<State | null>(null)
const draft = ref<Candidate | null>(null)
const command = ref('')
const notice = ref('')
const busy = ref(false)
const labels: Record<string, string> = {
  MON:'周一', TUE:'周二', WED:'周三', THU:'周四', FRI:'周五', SAT:'周六', SUN:'周日',
  INTERVAL:'间歇跑', TEMPO:'节奏跑', HILLS:'坡跑', EASY:'轻松跑', BRIEF:'简短', DETAILED:'详细',
}
function description(item: Candidate) {
  const value = labels[item.value] || '未知'
  if (item.kind === 'TEMP_REST_DAY') return `${item.valid_until} 休息（临时）`
  if (item.kind === 'REST_DAY') return `通常${value}休息`
  if (item.kind === 'SESSION_FORMAT') return `偏好${value}`
  return `偏好${value}的回答`
}
async function refresh() { state.value = await request.get<State>(root) }
async function action(run: () => Promise<void>) {
  if (busy.value) return
  busy.value = true; notice.value = ''
  try { await run() } catch { notice.value = '操作未完成，请刷新后再试。' }
  finally { busy.value = false }
}
function toggle(event: Event) {
  const input = event.target as HTMLInputElement
  const enabled = input.checked
  input.checked = state.value?.enabled ?? false
  void action(async () => { await request.put(root + '/setting', { enabled }); draft.value = null; await refresh() })
}
function preview() {
  void action(async () => {
    draft.value = null
    draft.value = await request.post<Candidate | null>(root + '/extract', { message: command.value })
    if (!draft.value) notice.value = '未识别可保存的明确偏好。可尝试「记住我喜欢坡跑」或「记住我这周五休息」。'
  })
}
function propose() {
  void action(async () => { await request.post(root, draft.value); draft.value = null; command.value = ''; await refresh() })
}
function decide(id: number, decision: 'confirm' | 'reject') {
  void action(async () => { await request.post(`${root}/${id}/${decision}`); await refresh() })
}
function erase(id?: number) {
  if (!window.confirm(id == null ? '清除全部长期记忆？不会删除正式计划或训练记录。' : '删除此项以及它的所有历史版本？')) return
  void action(async () => { await request.delete(id == null ? root : root + '/' + id); await refresh() })
}
onMounted(() => action(refresh))
</script>
<style scoped>
.memory-panel { padding: 1.25rem; border: 1px solid var(--card-border); border-radius: 16px; }
form, article { display: flex; gap: .65rem; flex-wrap: wrap; align-items: center; margin: .8rem 0; }
article { padding: .8rem 0; border-bottom: 1px solid var(--card-border); }
button, input { min-height: 2.25rem; padding: .35rem .5rem; }
input[type="checkbox"] { min-height: auto; }
small { opacity: .8; }
</style>
