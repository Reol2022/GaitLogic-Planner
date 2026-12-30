<template>
  <view :class="themeClass" :style="themeStyle" class="wide-shell">
    <!-- Ambient parallax orbs (H5 pseudo-elements in effects-h5.css, zero box overflow) -->
    <view class="ambient" aria-hidden="true" />

    <!-- 3-layer progressive bottom blur curtain under floating mobile dock (H5 < 1024px) -->
    <view v-if="isRootTab" class="mobile-bottom-blur" aria-hidden="true">
      <view class="blur-l1" />
      <view class="blur-l2" />
      <view class="blur-l3" />
    </view>

    <!-- Left Collapsible Sidebar -->
    <view class="desk" :class="{ compact }">
      <view class="wordmark" @click="go('/pages/today/index')">
        <BrandMark :small="compact" />
      </view>
      <view class="desk-links">
        <button
          v-for="item in tabs"
          :key="item.path"
          :aria-label="item.aria || item.label"
          :title="item.label"
          :class="['desk-link', { 'desk-current': activeNav === item.path }]"
          @click="go(item.path)"
        >
          <AppIcon :name="item.iconName" :size="19" :color="activeNav === item.path ? accentInk : mutedInk" />
          <text class="desk-link-label">{{ item.label }}</text>
        </button>
      </view>
      <view class="desk-foot">
        <button
          :class="['desk-link', { 'desk-current': active === '/pages/workspace/tasks' }]"
          title="待办中心"
          aria-label="待办中心"
          @click="go('/pages/workspace/tasks')"
        >
          <AppIcon name="bell" :size="18" :color="active === '/pages/workspace/tasks' ? accentInk : mutedInk" />
          <text class="desk-link-label">待办中心</text>
        </button>
        <button
          class="desk-link collapse"
          :aria-label="compact ? '展开导航' : '折叠导航'"
          :title="compact ? '展开侧栏' : '收起侧栏'"
          @click="toggle"
        >
          <AppIcon name="panel" :size="18" :color="mutedInk" />
          <text class="desk-link-label">{{ compact ? '展开侧栏' : '收起侧栏' }}</text>
        </button>
      </view>
    </view>

    <!-- Sticky Liquid-Glass Desktop Topbar (Shown on ALL 30 authenticated routes) -->
    <view class="desk-top liquid-glass">
      <view class="top-left">
        <button class="icon-btn" aria-label="切换侧栏" @click="toggle">
          <AppIcon name="panel" :size="18" :color="mutedInk" />
        </button>
        <button v-if="isSubPage" class="icon-btn back-btn" aria-label="返回上一页" @click="goBack">
          <AppIcon name="back" :size="18" :color="textInk" />
        </button>
        <text class="desk-title">{{ displayTitle }}</text>
      </view>

      <button class="finder" @click="openFinder">
        <AppIcon name="search" :size="15" :color="dimInk" />
        <text class="finder-label">搜索页面或近期活动</text>
        <text class="finder-kbd">Ctrl K</text>
      </button>

      <view class="top-right">
        <button class="chip" @click="go('/pages/workspace/sync')">
          <AppIcon name="cycle" :size="14" :color="mutedInk" />
          <text class="chip-text">同步管理</text>
        </button>
        <button v-if="active !== '/pages/coach/index'" class="chip warm" @click="go('/pages/coach/index')">
          <AppIcon name="gilo" :size="15" :color="accentInk" />
          <text class="chip-text">问 Gilo</text>
        </button>
        <button class="chip avatar" aria-label="个人中心" @click="go('/pages/profile/index')">
          {{ initial }}
        </button>
      </view>
    </view>

    <!-- Ctrl+K Command Palette -->
    <view v-if="opened" class="finder-mask" @click.self="closeFinder">
      <view class="results liquid-glass" role="dialog" aria-label="快捷搜索">
        <view class="finder-head">
          <AppIcon name="search" :size="17" :color="dimInk" />
          <input
            class="finder-input"
            :focus="opened"
            v-model="query"
            placeholder="搜索页面、工具或近 28 天活动…"
            :maxlength="80"
            @confirm="first"
          />
          <button class="finder-close" @click="closeFinder">Esc</button>
        </view>
        <scroll-view scroll-y class="result-list">
          <view v-if="pageMatches.length" class="result-group">
            <text class="result-group-title">页面与工具</text>
            <button v-for="row in pageMatches" :key="row.path" class="result-row desk-link" @click="go(row.path)">
              <text class="result-row-text">{{ row.label }}</text>
              <AppIcon name="right" :size="14" :color="dimInk" />
            </button>
          </view>
          <view v-if="recentMatches.length" class="result-group">
            <text class="result-group-title">近期训练活动</text>
            <button v-for="row in recentMatches" :key="row.path" class="result-row desk-link" @click="go(row.path)">
              <text class="result-row-text">{{ row.label }}</text>
              <AppIcon name="right" :size="14" :color="dimInk" />
            </button>
          </view>
          <text v-if="notice" class="muted result-notice">{{ notice }}</text>
          <text v-else-if="!pageMatches.length && !recentMatches.length" class="muted result-notice">没有匹配的页面或近 28 天内的近期活动。</text>
        </scroll-view>
      </view>
    </view>
  </view>
</template>

<script lang="ts">
import { ref } from 'vue'
const compact = ref(false)
try {
  compact.value = uni.getStorageSync('gl.sidebar') === 'compact'
} catch {
  compact.value = false
}
</script>

<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { onHide } from '@dcloudio/uni-app'
import { api, auth, platform } from '../../services/runtime'
import { themeClass, themeStyle, themeTokens } from '../../services/theme'
import { metric } from '../../utils/display'
import { trainingDetailPage } from '../../utils/training-ref'
import BrandMark from './BrandMark.vue'
import AppIcon from './AppIcon.vue'

const props = defineProps<{
  active: string
  title?: string
  back?: boolean
}>()

const tabs = [
  { label: '今日工作台', iconName: 'home', path: '/pages/today/index' },
  { label: '训练中心', aria: '训练与日历', iconName: 'cal', path: '/pages/training/index' },
  { label: 'Gilo 洛教练', aria: 'Gilo 教练', iconName: 'gilo', path: '/pages/coach/index' },
  { label: '训练工具箱', iconName: 'grid', path: '/pages/tools/index' },
  { label: '我的与设置', iconName: 'person', path: '/pages/profile/index' },
]

const routeTitles: Record<string, string> = {
  '/pages/today/index': '今日工作台',
  '/pages/training/index': '训练中心',
  '/pages/training/detail': '训练详情',
  '/pages/coach/index': 'Gilo 洛教练',
  '/pages/tools/index': '训练工具箱',
  '/pages/analytics/index': '训练统计',
  '/pages/profile/index': '我的与设置',
  '/pages/profile/settings': '应用设置',
  '/pages/profile/runner-memory': '洛教练记忆',
  '/pages/profile/mcp-plan-write': 'AI 课表权限与提案',
  '/pages/workspace/resources': '训练计划管理',
  '/pages/workspace/log': '训练日志',
  '/pages/workspace/pace': '配速换算',
  '/pages/workspace/pace-profile': 'VDOT 与配速档案',
  '/pages/workspace/recovery': '恢复记录',
  '/pages/workspace/feedback': '意见反馈',
  '/pages/workspace/ai-plan': 'AI 制定计划',
  '/pages/workspace/cycle-state': '周期状态',
  '/pages/workspace/preferences': '教练偏好',
  '/pages/workspace/sync': 'Garmin 同步',
  '/pages/workspace/garmin-settings': 'Garmin 连接与设置',
  '/pages/workspace/weekly': '每周复盘',
  '/pages/workspace/tasks': '待办中心',
  '/pages/workspace/status': '训练状态',
  '/pages/workspace/conversations': '对话管理',
  '/pages/workspace/imports': '模板导入',
  '/pages/workspace/exports': '下载与导出',
  '/pages/workspace/history': '历史与趋势',
  '/pages/workspace/onboarding': '新手引导',
  '/pages/workspace/automation': 'Gilo 复盘与授权',
}

const routeToParentTab: Record<string, string> = {
  '/pages/training/detail': '/pages/training/index',
  '/pages/workspace/weekly': '/pages/training/index',
  '/pages/workspace/resources': '/pages/training/index',
  '/pages/workspace/log': '/pages/training/index',
  '/pages/workspace/cycle-state': '/pages/training/index',
  '/pages/analytics/index': '/pages/training/index',
  '/pages/workspace/conversations': '/pages/coach/index',
  '/pages/workspace/automation': '/pages/coach/index',
  '/pages/workspace/pace': '/pages/tools/index',
  '/pages/workspace/pace-profile': '/pages/tools/index',
  '/pages/workspace/ai-plan': '/pages/tools/index',
  '/pages/workspace/imports': '/pages/tools/index',
  '/pages/workspace/exports': '/pages/tools/index',
  '/pages/workspace/recovery': '/pages/tools/index',
  '/pages/workspace/status': '/pages/tools/index',
  '/pages/workspace/history': '/pages/tools/index',
  '/pages/workspace/feedback': '/pages/tools/index',
  '/pages/profile/settings': '/pages/profile/index',
  '/pages/profile/runner-memory': '/pages/profile/index',
  '/pages/profile/mcp-plan-write': '/pages/profile/index',
  '/pages/workspace/preferences': '/pages/profile/index',
  '/pages/workspace/sync': '/pages/profile/index',
  '/pages/workspace/garmin-settings': '/pages/profile/index',
  '/pages/workspace/onboarding': '/pages/profile/index',
}

const cleanActive = computed(() => props.active.split('?')[0])
const isRootTab = computed(() => tabs.some((t) => t.path === cleanActive.value))
const isSubPage = computed(() => props.back ?? !isRootTab.value)
const activeNav = computed(() =>
  isRootTab.value ? cleanActive.value : routeToParentTab[cleanActive.value] || '',
)
const displayTitle = computed(() => props.title || routeTitles[cleanActive.value] || 'GaitLogic')

const accentInk = computed(() => themeTokens.value['--a'])
const textInk = computed(() => themeTokens.value['--ink'])
const mutedInk = computed(() => themeTokens.value['--mut'])
const dimInk = computed(() => themeTokens.value['--dim'])

const initial = computed(() => (auth.state.user?.nickname || auth.state.user?.username || '我').slice(0, 1))

const pages = [
  ...tabs.map((t) => ({ label: t.label, path: t.path })),
  ...[
    ['周期管理', 'workspace/resources'],
    ['每日课表', 'workspace/resources?kind=workouts'],
    ['待办中心', 'workspace/tasks'],
    ['训练统计', 'analytics/index'],
    ['状态与恢复', 'workspace/status'],
    ['恢复记录', 'workspace/recovery'],
    ['每周复盘', 'workspace/weekly'],
    ['历史与趋势', 'workspace/history'],
    ['设备同步 Garmin', 'workspace/sync'],
    ['Garmin 连接与设置', 'workspace/garmin-settings'],
    ['应用设置', 'profile/settings'],
    ['VDOT 与配速档案', 'workspace/pace-profile'],
    ['配速换算', 'workspace/pace'],
    ['AI 制定计划', 'workspace/ai-plan'],
    ['模板导入', 'workspace/imports'],
    ['下载与导出', 'workspace/exports'],
    ['教练偏好', 'workspace/preferences'],
    ['洛教练记忆', 'profile/runner-memory'],
    ['授权与提案', 'profile/mcp-plan-write'],
    ['Gilo 复盘与授权', 'workspace/automation'],
  ].map(([label, path]) => ({ label, path: '/pages/' + path })),
]

type Recent = { record_ref: string | null; date: string; distance_km: number | null; actual_training_type?: string }
const opened = ref(false)
const query = ref('')
const notice = ref('')
const recent = ref<{ path: string; label: string }[]>([])

const pageMatches = computed(() => {
  const q = query.value.trim().toLowerCase()
  return pages.filter((row) => !q || row.label.toLowerCase().includes(q))
})
const recentMatches = computed(() => {
  const q = query.value.trim().toLowerCase()
  return recent.value.filter((row) => !q || row.label.toLowerCase().includes(q))
})

let generation = 0
let abort: (() => void) | undefined

function closeFinder() {
  opened.value = false
  generation++
  abort?.()
  abort = undefined
  recent.value = []
  query.value = ''
  notice.value = ''
}

async function openFinder() {
  if (opened.value || !auth.state.user) return
  opened.value = true
  const run = ++generation
  try {
    const req = api.get<{ items: Recent[] }>('/mobile/training?days=28&limit=20')
    abort = () => req.cancel()
    const res = await req.promise
    if (run !== generation) return
    recent.value = res.items.flatMap((row) => {
      const path = row.record_ref && trainingDetailPage(row.record_ref)
      return path ? [{ path, label: row.date + ' · ' + (row.actual_training_type || '训练') + ' · ' + metric(row.distance_km, ' km') }] : []
    })
  } catch {
    if (run === generation) notice.value = '近期活动暂时无法读取，仍可搜索页面。'
  }
}

function first() {
  const row = pageMatches.value[0] || recentMatches.value[0]
  if (row) go(row.path)
}

function goBack() {
  const stack = getCurrentPages()
  if (stack.length > 1) {
    uni.navigateBack()
  } else {
    const parent = routeToParentTab[cleanActive.value] || '/pages/today/index'
    platform.tab(parent)
  }
}

function go(path: string) {
  closeFinder()
  if (path === props.active) return
  if (tabs.some((row) => row.path === path)) platform.tab(path)
  else if (getCurrentPages().length > 1) uni.redirectTo({ url: path })
  else platform.navigate(path)
}

function toggle() {
  compact.value = !compact.value
  try {
    uni.setStorageSync('gl.sidebar', compact.value ? 'compact' : 'full')
  } catch {
    /* ignore */
  }
}

function key(e: KeyboardEvent) {
  if (e.key === 'Escape' && opened.value) closeFinder()
  if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== 'k' || window.innerWidth < 1024) return
  const currentRoute = '/' + (getCurrentPages().slice(-1)[0]?.route || '')
  if (currentRoute !== cleanActive.value) return
  e.preventDefault()
  void openFinder()
}

function resize() {
  if (window.innerWidth < 1024 && opened.value) closeFinder()
}

onMounted(() => {
  window.addEventListener('keydown', key)
  window.addEventListener('resize', resize)
})
onHide(closeFinder)
onUnmounted(() => {
  window.removeEventListener('keydown', key)
  window.removeEventListener('resize', resize)
  closeFinder()
})
</script>

<style scoped>
.wide-shell,
.desk,
.desk-top {
  display: none;
}

@media (min-width: 1024px) {
  .wide-shell {
    display: contents;
  }

  .desk {
    position: fixed;
    display: flex;
    flex-direction: column;
    inset: 0 auto 0 0;
    width: var(--rail);
    z-index: 1100;
    background-color: var(--paper);
    border-right: 1px solid var(--edge);
    padding: 0 12px 16px;
    box-sizing: border-box;
    transition: width 0.24s var(--gl-curve);
    overflow: hidden;
  }

  .wordmark {
    height: 64px;
    flex-shrink: 0;
    display: flex;
    align-items: center;
    padding: 0 10px;
    cursor: pointer;
  }

  .desk-links {
    flex: 1;
    overflow: auto;
    display: flex;
    flex-direction: column;
    gap: 4px;
    margin-top: 8px;
  }

  .desk-foot {
    margin-top: auto;
    padding-top: 12px;
    border-top: 1px solid var(--rule);
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .desk-link {
    width: 100%;
    min-height: 44px;
    display: flex;
    flex-direction: row;
    align-items: center;
    gap: 12px;
    padding: 0 12px;
    margin: 0;
    border-radius: 13px;
    background-color: transparent;
    color: var(--mut);
    font-size: 13.5px;
    font-weight: 550;
    text-align: left;
    border: 0;
    white-space: nowrap;
  }
  .desk-link:hover {
    background-color: var(--wash);
    color: var(--ink);
  }
  .desk-link.desk-current {
    background-color: var(--soft);
    color: var(--a);
    font-weight: 680;
  }
  .desk-link-label {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .compact .desk-link-label {
    display: none;
  }
  .compact .desk-link,
  .compact .wordmark {
    justify-content: center;
    padding: 0;
  }

  .desk-top {
    position: fixed;
    inset: 0 0 auto var(--rail);
    height: 64px;
    z-index: 1050;
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    padding: 0 28px;
    border-width: 0 0 1px 0;
    border-radius: 0;
    box-shadow: 0 1px 0 var(--rule);
    transition: left 0.24s var(--gl-curve);
  }

  .top-left,
  .top-right {
    display: flex;
    flex-direction: row;
    align-items: center;
    gap: 8px;
    flex-shrink: 0;
  }

  .icon-btn {
    width: 34px;
    height: 34px;
    margin: 0;
    padding: 0;
    border-radius: 10px;
    border: 0;
    background-color: transparent;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .icon-btn:hover {
    background-color: var(--wash);
  }

  .desk-title {
    font-size: 19px;
    font-weight: 760;
    letter-spacing: -0.025em;
    color: var(--ink);
    white-space: nowrap;
  }

  .finder {
    margin: 0 auto;
    display: flex;
    flex-direction: row;
    align-items: center;
    gap: 9px;
    width: clamp(230px, 26vw, 380px);
    height: 38px;
    padding: 0 12px;
    border-radius: 12px;
    background-color: var(--paper);
    border: 1px solid var(--edge);
    color: var(--dim);
    font-size: 13px;
    box-shadow: var(--sh);
    white-space: nowrap;
    overflow: hidden;
  }
  .finder:hover {
    border-color: var(--mid);
    color: var(--ink);
  }
  .finder-label {
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .finder-kbd {
    margin-left: auto;
    flex-shrink: 0;
    font-size: 11px;
    font-weight: 600;
    line-height: 20px;
    padding: 0 6px;
    border-radius: 6px;
    background-color: var(--wash);
    border: 1px solid var(--rule);
    color: var(--mut);
  }

  .chip {
    display: inline-flex;
    flex-direction: row;
    align-items: center;
    gap: 6px;
    height: 34px;
    line-height: 34px;
    margin: 0;
    padding: 0 13px;
    border-radius: 999px;
    background-color: var(--paper);
    border: 1px solid var(--edge);
    color: var(--mut);
    font-size: 12.5px;
    font-weight: 600;
    box-shadow: var(--sh);
    white-space: nowrap;
  }
  .chip:hover {
    border-color: var(--mid);
    color: var(--ink);
  }
  .chip.warm {
    background-color: var(--soft);
    color: var(--a);
    border-color: var(--mid);
  }
  .chip.avatar {
    width: 34px;
    padding: 0;
    justify-content: center;
    background-color: var(--soft);
    color: var(--a);
    border-color: var(--rule);
    font-weight: 750;
  }

  .finder-mask {
    position: fixed;
    z-index: 1700;
    inset: 0;
    background-color: var(--tone-backdrop);
    backdrop-filter: blur(4px);
    -webkit-backdrop-filter: blur(4px);
    padding: 12vh 20px;
    display: flex;
    justify-content: center;
    align-items: flex-start;
  }
  .results {
    width: min(560px, 100%);
    border-radius: 22px;
    overflow: hidden;
    padding: 0;
  }
  .finder-head {
    display: flex;
    flex-direction: row;
    align-items: center;
    gap: 10px;
    padding: 14px 16px;
    border-bottom: 1px solid var(--rule);
  }
  .finder-input {
    flex: 1;
    height: 34px;
    font-size: 14.5px;
    color: var(--ink);
    background: transparent;
    border: 0;
  }
  .finder-close {
    margin: 0;
    padding: 0 8px;
    height: 24px;
    line-height: 24px;
    font-size: 11px;
    font-weight: 600;
    color: var(--mut);
    background-color: var(--wash);
    border: 1px solid var(--rule);
    border-radius: 6px;
  }
  .result-list {
    max-height: 52vh;
    padding: 8px 10px 14px;
  }
  .result-group {
    margin-bottom: 10px;
  }
  .result-group-title {
    display: block;
    font-size: 11px;
    font-weight: 650;
    color: var(--dim);
    padding: 6px 10px 4px;
  }
  .result-row {
    width: 100%;
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    padding: 0 12px;
    margin: 0;
    height: 40px;
    line-height: 40px;
    border-radius: 11px;
    background: transparent;
    border: 0;
    color: var(--ink);
    font-size: 13.5px;
    font-weight: 550;
    text-align: left;
  }
  .result-row:hover {
    background-color: var(--soft);
    color: var(--a);
  }
  .result-notice {
    display: block;
    padding: 16px 12px;
    text-align: center;
  }
}
</style>
