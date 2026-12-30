<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/profile/index" />
  <!-- #endif -->
  <view :class="themeClass" :style="themeStyle" class="screen">
    <!-- #ifdef MP-WEIXIN -->
    <AmbientBackdrop />
    <!-- #endif -->
    <view :class="['tab-heading', { 'is-scrolled': headerScrolled }]"><PageHeader title="我的" /></view>
    <scroll-view
      @touchstart="navSwipe.start"
      @touchmove="navSwipe.move"
      @touchend="navSwipe.end"
      @touchcancel="navSwipe.cancel"
      @scroll="onPageScroll"
      scroll-y
      class="tab-content"
    >
      <view class="page shell-page profile-layout">
        <!-- Left Column: Identity, Active Cycle, Device -->
        <view class="profile-group">
          <StatePanel :loading="loading" :error="error" @retry="load" />
          <view v-if="auth.state.user != null" class="profile-identity">
            <view class="profile-avatar">
              <text class="profile-initial">{{ (auth.state.user.nickname || auth.state.user.username).slice(0, 1) }}</text>
            </view>
            <view class="col">
              <text class="profile-name">{{ auth.state.user.nickname || auth.state.user.username }}</text>
              <text v-if="auth.state.user.nickname" class="profile-handle">@{{ auth.state.user.username }}</text>
            </view>
          </view>

          <CycleSummary v-if="visible && auth.state.user" />

          <text class="section-title">我的设备</text>
          <text v-if="deviceNotice" class="muted">{{ deviceNotice }}</text>
          <view v-if="garmin != null" class="card device-card">
            <view class="device-head">
              <view class="device-icon-well">
                <AppIcon name="watch" :size="20" :color="accentInk" />
              </view>
              <view class="col">
                <text class="item-title device-name">Garmin</text>
                <view class="device-status-line">
                  <view :class="['status-dot', garminDotClass]" />
                  <text class="muted">{{ connectionStatus(garmin.status) }}</text>
                </view>
              </view>
              <button class="sync-action-pill" @click="platform.navigate('/pages/workspace/sync')">同步管理</button>
            </view>
            <view class="device-sync-grid">
              <view class="sync-col">
                <text class="label">活动同步</text>
                <text class="sync-val">{{ garminSyncTime(garmin.last_successful_sync_at) }}</text>
              </view>
              <view class="sync-col">
                <text class="label">恢复同步</text>
                <text class="sync-val">{{ garminSyncTime(garmin.recovery_last_successful_sync_at) }}</text>
              </view>
            </view>
            <text class="muted device-tz">时间按设备所在时区显示</text>
            <text v-if="garmin.last_error_code != null" class="error-text spaced">最近同步遇到问题，可在数据同步中查看详情。</text>
          </view>
        </view>

        <!-- Right Column: Account Menu, Appearance, Logout -->
        <view class="profile-group">
          <text class="section-title">档案与教练</text>
          <view class="card account-menu">
            <view v-if="auth.state.user != null" class="account-link" role="button" @click="openOnboarding">
              <view class="menu-icon-well"><AppIcon name="spark" :size="17" :color="accentInk" /></view>
              <text class="account-text">新手引导与开始设置</text>
              <AppIcon name="right" :size="15" :color="dimInk" />
            </view>
            <view v-if="auth.state.user != null" class="account-link" role="button" @click="platform.navigate('/pages/workspace/status')">
              <view class="menu-icon-well"><AppIcon name="pulse" :size="17" :color="accentInk" /></view>
              <text class="account-text">跑者档案与训练状态</text>
              <AppIcon name="right" :size="15" :color="dimInk" />
            </view>
            <view v-if="auth.state.user != null" class="account-link" role="button" @click="platform.navigate('/pages/profile/runner-memory')">
              <view class="menu-icon-well"><AppIcon name="memory" :size="17" :color="accentInk" /></view>
              <text class="account-text">洛教练记忆</text>
              <AppIcon name="right" :size="15" :color="dimInk" />
            </view>
            <view class="account-link" role="button" @click="platform.navigate('/pages/workspace/preferences')">
              <view class="menu-icon-well"><AppIcon name="sliders" :size="17" :color="accentInk" /></view>
              <text class="account-text">教练偏好</text>
              <AppIcon name="right" :size="15" :color="dimInk" />
            </view>
            <view class="account-link" role="button" @click="platform.navigate('/pages/workspace/garmin-settings')">
              <view class="menu-icon-well"><AppIcon name="watch" :size="17" :color="accentInk" /></view>
              <text class="account-text">佳明连接</text>
              <AppIcon name="right" :size="15" :color="dimInk" />
            </view>
            <view class="account-link" role="button" @click="platform.navigate('/pages/workspace/sync')">
              <view class="menu-icon-well"><AppIcon name="cycle" :size="17" :color="accentInk" /></view>
              <text class="account-text">数据同步</text>
              <AppIcon name="right" :size="15" :color="dimInk" />
            </view>
            <view class="account-link last-link" role="button" @click="platform.navigate('/pages/profile/settings')">
              <view class="menu-icon-well"><AppIcon name="shield" :size="17" :color="accentInk" /></view>
              <text class="account-text">应用设置</text>
              <AppIcon name="right" :size="15" :color="dimInk" />
            </view>
          </view>

          <AppearancePanel tab />

          <button class="logout-button" @click="logout">退出当前账号</button>
        </view>
      </view>
    </scroll-view>
    <!-- #ifdef MP-WEIXIN -->
    <FloatingTabBar active="/pages/profile/index" :elevated="headerScrolled" />
    <!-- #endif -->
  </view>
</template>

<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
// #ifdef MP-WEIXIN
import AmbientBackdrop from '../../components/common/AmbientBackdrop.vue'
import FloatingTabBar from '../../components/common/FloatingTabBar.vue'
// #endif
import CycleSummary from '../../components/training/CycleSummary.vue'
import AppearancePanel from '../../components/common/AppearancePanel.vue'
import PageHeader from '../../components/common/PageHeader.vue'
import AppIcon from '../../components/common/AppIcon.vue'
import { computed, ref } from 'vue'
import { useTheme, themeStyle, themeTokens } from '../../services/theme'
import { onShow, onHide, onUnload } from '@dcloudio/uni-app'
import { api, auth, requireAuth, platform } from '../../services/runtime'
import { tabSwipe } from '../../utils/swipe'
import { connectionStatus } from '../../utils/display'
import { garminSyncTime } from '../../utils/presentation'
import StatePanel from '../../components/common/StatePanel.vue'
import { ApiError } from '../../services/api/client'

interface GarminStatus { connected: boolean; status: string; last_successful_sync_at: string | null; recovery_last_successful_sync_at: string | null; last_error_code: string | null }

const accentInk = computed(() => themeTokens.value['--icon-accent'])
const dimInk = computed(() => themeTokens.value['--dim'])

const deviceNotice = ref('')
const garmin = ref<GarminStatus | null>(null)
const loading = ref(false)
const error = ref('')
let generation = 0
let cancel: (() => void) | null = null

const garminDotClass = computed(() => {
  if (!garmin.value?.connected) return 'idle'
  if (garmin.value.last_error_code != null || /fail|error/i.test(garmin.value.status)) return 'err'
  if (/reauth|backoff|stale|warn/i.test(garmin.value.status)) return 'warn'
  return ''
})

function stop(): void { generation++; cancel?.(); cancel = null; loading.value = false; garmin.value = null }
function logout(): void { stop(); auth.logout(); platform.relaunch('/pages/auth/login') }
async function openOnboarding(): Promise<void> {
  try { await api.post('/onboarding/reopen', {}).promise } catch { /* Best-effort server reopen. */ }
  platform.navigate('/pages/workspace/onboarding')
}
async function load(): Promise<void> {
  stop(); const current = generation; deviceNotice.value = ''; loading.value = true
  try {
    if (!(await requireAuth())) { if (current === generation) error.value = '请登录后查看个人信息。'; return }
    if (current !== generation) return
    const operation = api.get<GarminStatus>('/integrations/garmin/status'); cancel = () => operation.cancel(); const result = await operation.promise
    if (current === generation) { garmin.value = result; error.value = '' }
  } catch (e) {
    if (current !== generation) return
    if (e instanceof ApiError && e.code === 'UNAVAILABLE') { deviceNotice.value = e.message; error.value = ''; return }
    error.value = '账号验证或设备状态读取失败，请检查登录状态后重试。未将失败显示为未连接。'
  } finally { if (current === generation) loading.value = false }
}
const visible = ref(false)
onShow(() => { visible.value = true; void load() })
onHide(() => { visible.value = false; stop() })
onUnload(stop)
const navSwipe = tabSwipe('/pages/profile/index', (path) => platform.tab(path))
const headerScrolled = ref(false)
function onPageScroll(event: { detail?: { scrollTop?: number } }): void {
  const next = (event?.detail?.scrollTop ?? 0) > 16
  if (next !== headerScrolled.value) headerScrolled.value = next
}
const themeClass = useTheme(true)
</script>

<style scoped>
.profile-identity {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 14px;
  padding: 6px 4px 18px;
}
.profile-avatar {
  width: 52px;
  height: 52px;
  border-radius: 50%;
  background-color: var(--soft);
  border: 1.5px solid var(--mid);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.profile-initial {
  color: var(--a);
  font-size: 22px;
  font-weight: 760;
}
.profile-name {
  color: var(--ink);
  font-size: 20px;
  font-weight: 760;
  line-height: 26px;
}
.profile-handle {
  color: var(--dim);
  font-size: 13px;
  margin-top: 2px;
}

.device-card { padding: 16px 18px; }
.device-head { display: flex; flex-direction: row; align-items: center; gap: 12px; }
.device-icon-well {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background-color: var(--wash);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.device-name { margin-bottom: 2px; }
.device-status-line { display: flex; flex-direction: row; align-items: center; gap: 6px; }
.sync-action-pill {
  margin: 0;
  padding: 0 12px;
  height: 30px;
  line-height: 30px;
  border-radius: 999px;
  background-color: var(--soft);
  color: var(--a);
  font-size: 12px;
  font-weight: 650;
  border: 0;
  white-space: nowrap;
}
.device-sync-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  margin-top: 14px;
  padding: 12px 0;
  border-top: 1px solid var(--rule);
  border-bottom: 1px solid var(--rule);
}
.sync-col { display: flex; flex-direction: column; }
.sync-col + .sync-col { padding-left: 14px; border-left: 1px solid var(--rule); }
.sync-val { font-size: 13.5px; font-weight: 680; color: var(--ink); font-variant-numeric: tabular-nums; }
.device-tz { display: block; margin-top: 8px; font-size: 11.5px; }

.account-menu { padding: 4px 14px; }
.account-link {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 12px;
  padding: 12px 4px;
  border-bottom: 1px solid var(--rule);
  cursor: pointer;
  border-radius: 10px;
}
.account-link.last-link { border-bottom: 0; }
/* #ifdef H5 */
.account-link:hover { background-color: var(--wash); }
/* #endif */
.menu-icon-well {
  width: 32px;
  height: 32px;
  border-radius: 9px;
  background-color: var(--soft);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.account-text { flex: 1; text-align: left; font-size: 14px; font-weight: 550; color: var(--ink); }

.logout-button {
  width: 100%;
  max-width: none !important;
  height: 44px;
  line-height: 44px;
  margin-top: 6px;
  border-radius: 14px;
  border: 1px solid var(--rule);
  font-size: 14px;
  font-weight: 650;
  color: var(--err);
  background-color: var(--tone-danger-bg);
}
</style>
