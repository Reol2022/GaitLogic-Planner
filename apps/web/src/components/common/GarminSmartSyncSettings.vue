<template>
  <section v-if="state && state.status !== 'DISABLED'" class="smart-settings" aria-label="Garmin 自动同步设置">
    <div class="smart-settings__list">
      <SettingRow
        title="开启自动同步"
        description="在登录、定时与 MCP 查询时自动更新 Garmin 数据。关闭不影响手动同步。"
      >
        <label class="gl-toggle-wrap">
          <input v-model="form.enabled" type="checkbox" class="gl-toggle-input" aria-label="开启自动同步（登录、定时与 MCP 查询）" />
          <span class="gl-toggle-track" aria-hidden="true" />
        </label>
      </SettingRow>

      <SettingRow
        title="检查频率"
        description="后台轮询检查新活动的时间间隔。"
        stacked-on-mobile
      >
        <select v-model.number="form.interval_minutes" class="gl-native-select" aria-label="检查频率">
          <option :value="30">30 分钟</option>
          <option :value="60">1 小时</option>
          <option :value="180">3 小时</option>
          <option :value="1440">每天</option>
        </select>
      </SettingRow>

      <SettingRow
        title="同步恢复数据"
        description="同时自动同步睡眠、HRV 等恢复数据。恢复数据需单独同意；MCP 读取仍需额外授权。"
      >
        <label class="gl-toggle-wrap">
          <input v-model="form.recovery_enabled" type="checkbox" class="gl-toggle-input" aria-label="同时自动同步睡眠、HRV 等恢复数据" />
          <span class="gl-toggle-track" aria-hidden="true" />
        </label>
      </SettingRow>
    </div>

    <div class="smart-settings__meta">
      <p>活动最近成功：{{ state.last_success_by_scope.activities || '暂无' }} · 恢复最近成功：{{ state.last_success_by_scope.recovery || '暂无' }}</p>
      <p role="status">{{ statusText }}<span v-if="state.next_retry_at"> · 下次允许重试：{{ state.next_retry_at }}</span></p>
      <p>已有设备数据：{{ freshnessText }}。同步关闭不代表数据仍然新鲜。</p>
      <p v-if="error" class="smart-settings__error" role="alert">{{ error }}</p>
      <div class="smart-settings__actions">
        <el-button type="primary" :loading="saving" @click="save">保存自动同步设置</el-button>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { getSmartSync, saveSmartSync, type SyncFreshness } from '@/api/smartSync'
import { SettingRow } from '@/design-system'

const state = ref<SyncFreshness | null>(null)
const form = reactive({ enabled: false, interval_minutes: 30, recovery_enabled: false })
const saving = ref(false)
const error = ref('')

const freshnessText = computed(() =>
  ({ FRESH: '近期已更新', STALE: '已过期，分析最新训练前请先同步', UNKNOWN: '新鲜度未知' })[state.value?.data_freshness ?? 'UNKNOWN'],
)
const statusText = computed(() =>
  state.value?.status === 'REAUTH_REQUIRED'
    ? '连接已失效，请重新连接 Garmin'
    : state.value?.error_category
      ? `最近同步未完成：${state.value.error_category}`
      : ({
          QUEUED: '等待后台同步',
          RUNNING: '正在同步',
          FRESH: '数据近期已更新',
          STALE: '等待下一次更新',
          AUTO_SYNC_DISABLED: '自动同步已关闭',
        } as Record<string, string>)[state.value?.status ?? ''] || '暂不可用',
)

async function save() {
  saving.value = true
  error.value = ''
  try {
    state.value = await saveSmartSync({ ...form })
  } catch {
    error.value = '设置保存失败，请稍后重试。'
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  try {
    state.value = await getSmartSync()
    Object.assign(form, {
      enabled: state.value.enabled,
      interval_minutes: state.value.interval_minutes,
      recovery_enabled: state.value.recovery_enabled,
    })
  } catch {
    /* Existing manual sync remains usable when Smart Sync is unavailable. */
  }
})
</script>

<style scoped>
.smart-settings {
  border-bottom: 1px solid var(--rule);
  margin-bottom: 16px;
}

.smart-settings__list {
  border: 1px solid var(--rule);
  border-radius: var(--radius-md);
  background: var(--wash);
  overflow: hidden;
}

.smart-settings__meta {
  display: grid;
  gap: 6px;
  padding: 14px 4px 16px;
}

.smart-settings__meta p {
  margin: 0;
  color: var(--mut);
  font-size: 12.5px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.smart-settings__error {
  color: var(--err) !important;
  font-weight: 560;
}

.smart-settings__actions {
  margin-top: 6px;
  display: flex;
  justify-content: flex-end;
}

.gl-toggle-wrap {
  position: relative;
  display: inline-flex;
  align-items: center;
  cursor: pointer;
}

.gl-toggle-input {
  position: absolute;
  opacity: 0;
  width: 44px;
  height: 26px;
  margin: 0;
  cursor: pointer;
}

.gl-toggle-track {
  width: 44px;
  height: 26px;
  border-radius: 999px;
  background: var(--field-line);
  padding: 3px;
  display: block;
  position: relative;
  transition: background-color var(--dur-fast) ease;
}

.gl-toggle-track::before {
  content: "";
  display: block;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.24);
  transition: transform 240ms var(--spring);
}

.gl-toggle-input:checked + .gl-toggle-track {
  background: var(--vivid);
}

.gl-toggle-input:checked + .gl-toggle-track::before {
  transform: translateX(18px);
}

.gl-toggle-input:focus-visible + .gl-toggle-track {
  outline: 2px solid var(--vivid);
  outline-offset: 2px;
}

.gl-native-select {
  min-width: 140px;
  height: 36px;
  padding: 0 12px;
  border-radius: var(--radius-xs);
  border: 1px solid var(--field-line);
  background: var(--paper);
  color: var(--ink);
  font-size: 13.5px;
}
</style>
