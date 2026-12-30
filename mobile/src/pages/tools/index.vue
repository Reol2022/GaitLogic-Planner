<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/tools/index" />
  <!-- #endif -->
  <view :class="themeClass" :style="themeStyle" class="screen">
    <!-- #ifdef MP-WEIXIN -->
    <AmbientBackdrop />
    <!-- #endif -->
    <view :class="['tab-heading', { 'is-scrolled': headerScrolled }]"><PageHeader title="工具" /></view>
    <scroll-view
      @touchstart="navSwipe.start"
      @touchmove="navSwipe.move"
      @touchend="navSwipe.end"
      @touchcancel="navSwipe.cancel"
      @scroll="onPageScroll"
      scroll-y
      class="tab-content"
    >
      <view class="page shell-page tools-layout">
        <!-- Core Tools: 2x2 Compact Card Grid (parity with Web ToolsHubView) -->
        <view class="tool-section featured-section">
          <text class="section-title tool-group-label">核心工具</text>
          <view class="core-grid">
            <view
              v-for="item in coreTools"
              :key="item.path"
              class="core-card"
              hover-class="core-card-press"
              :hover-stay-time="100"
              @click="platform.navigate(item.path)"
            >
              <view class="core-icon-well">
                <AppIcon :name="item.icon" :size="19" :color="accentInk" />
              </view>
              <text class="core-title">{{ item.title }}</text>
              <text class="core-desc">{{ item.description }}</text>
            </view>
          </view>
        </view>

        <!-- Grouped Compact Tool Lists -->
        <view v-for="group in listGroups" :key="group.title" class="tool-section">
          <text class="section-title tool-group-label">{{ group.title }}</text>
          <view class="tool-list-card">
            <view
              v-for="entry in group.items"
              :key="entry.path"
              class="tool-tile"
              hover-class="tool-tile-press"
              :hover-stay-time="100"
              @click="platform.navigate(entry.path)"
            >
              <view class="icon-well">
                <AppIcon :name="entry.icon" :size="17" :color="accentInk" />
              </view>
              <view class="tool-copy">
                <text class="tool-title">{{ entry.title }}</text>
                <text class="tool-description">{{ entry.description }}</text>
              </view>
              <AppIcon name="right" :size="15" :color="dimInk" />
            </view>
          </view>
        </view>
      </view>
    </scroll-view>
    <!-- #ifdef MP-WEIXIN -->
    <FloatingTabBar active="/pages/tools/index" :elevated="headerScrolled" />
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
import PageHeader from '../../components/common/PageHeader.vue'
import AppIcon from '../../components/common/AppIcon.vue'
import { computed, ref } from 'vue'
import { useTheme, themeStyle, themeTokens } from '../../services/theme'
import { onShow } from '@dcloudio/uni-app'
import { requireAuth, platform } from '../../services/runtime'
import { tabSwipe } from '../../utils/swipe'

const accentInk = computed(() => themeTokens.value['--icon-accent'])
const dimInk = computed(() => themeTokens.value['--dim'])

const coreTools = [
  { title: 'AI 制定计划', description: '智能生成周期课表草稿', icon: 'spark', path: '/pages/workspace/ai-plan' },
  { title: '负荷与恢复', description: '负荷变化与恢复打卡', icon: 'pulse', path: '/pages/workspace/recovery' },
  { title: '配速计算器', description: 'VDOT 与七档配速换算', icon: 'gauge', path: '/pages/workspace/pace-profile' },
  { title: '数据管理', description: '课表导入与导出管理', icon: 'file', path: '/pages/workspace/imports' },
]

const listGroups = [
  {
    title: '更多工具',
    items: [
      { title: '配速换算', description: '距离、总用时与 400m 圈速', icon: 'sliders', path: '/pages/workspace/pace' },
      { title: '训练状态', description: '跑量趋势、执行度与压力信号', icon: 'chart', path: '/pages/workspace/status' },
      { title: '配速规则', description: '维护个人默认训练配速区间', icon: 'sliders', path: '/pages/workspace/resources?kind=pace-rules' },
      { title: '每周复盘', description: '回顾本周训练与调整方案', icon: 'check', path: '/pages/workspace/weekly' },
      { title: '训练周期', description: '周期、训练块与每日计划', icon: 'cycle', path: '/pages/workspace/resources?kind=cycles' },
    ],
  },
  {
    title: '计划与文件',
    items: [
      { title: '每日课表', description: '管理训练与填写日志', icon: 'tasks', path: '/pages/workspace/resources?kind=workouts' },
      { title: '下载与导出', description: 'Excel 模板与已有 AI 课表导出', icon: 'download', path: '/pages/workspace/exports' },
      { title: '待办中心', description: '查看未处理的训练事项', icon: 'bell', path: '/pages/workspace/tasks' },
      { title: '历史与趋势', description: '恢复、准备度与状态快照', icon: 'trend', path: '/pages/workspace/history' },
      { title: '训练统计', description: '跑量、频率与近期趋势', icon: 'chart', path: '/pages/analytics/index' },
    ],
  },
  {
    title: '设备与设置',
    items: [
      { title: 'Garmin 同步', description: '更新活动和恢复数据', icon: 'cycle', path: '/pages/workspace/sync' },
      { title: 'Garmin 连接与设置', description: '账号连接、验证与同步偏好', icon: 'watch', path: '/pages/workspace/garmin-settings' },
      { title: '教练偏好', description: '训练习惯、双跑与禁用训练类型', icon: 'medal', path: '/pages/workspace/preferences' },
      { title: '意见反馈', description: '提交与查看内测反馈', icon: 'feedback', path: '/pages/workspace/feedback' },
    ],
  },
]

onShow(() => { void requireAuth() })
const navSwipe = tabSwipe('/pages/tools/index', (path) => platform.tab(path))
const headerScrolled = ref(false)
function onPageScroll(event: { detail?: { scrollTop?: number } }): void {
  const next = (event?.detail?.scrollTop ?? 0) > 16
  if (next !== headerScrolled.value) headerScrolled.value = next
}
const themeClass = useTheme(true)
</script>

<style scoped>
.tool-group-label {
  margin-top: 4px;
  margin-bottom: 10px;
}
.featured-section {
  display: flex;
  flex-direction: column;
}
.core-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
/* #ifdef H5 */
@media (min-width: 1024px) {
  .core-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;
  }
}
/* #endif */
.core-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px;
  border-radius: var(--gl-radius);
  background-color: var(--paper);
  border: 1px solid var(--edge);
  box-shadow: var(--sh);
  cursor: pointer;
  transition: transform 0.14s var(--gl-curve), border-color 0.18s ease, background-color 0.18s ease;
}
.core-card-press {
  transform: scale(0.985);
  background-color: var(--subtle);
}
/* #ifdef H5 */
.core-card:hover {
  border-color: var(--vivid);
  transform: translateY(-1px);
}
.core-card:active {
  transform: scale(0.985);
}
/* #endif */
.core-icon-well {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background-color: var(--soft);
  border: 1px solid var(--mid);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.core-title {
  display: block;
  font-size: 14.5px;
  font-weight: 720;
  color: var(--ink);
  line-height: 20px;
}
.core-desc {
  display: block;
  font-size: 12px;
  color: var(--mut);
  line-height: 17px;
}
.tool-list-card {
  background-color: var(--paper);
  border: 1px solid var(--edge);
  border-radius: var(--gl-radius);
  padding: 4px 14px;
  box-shadow: var(--sh);
}
.tool-tile {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 12px;
  padding: 11px 4px;
  border-bottom: 1px solid var(--rule);
  cursor: pointer;
  border-radius: 10px;
}
.tool-tile:last-child {
  border-bottom: 0;
}
.tool-tile-press {
  background-color: var(--wash);
}
/* #ifdef H5 */
.tool-tile:hover {
  background-color: var(--wash);
}
/* #endif */
.icon-well {
  width: 32px;
  height: 32px;
  border-radius: 9px;
  background-color: var(--soft);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.tool-copy {
  flex: 1;
  min-width: 0;
}
.tool-title {
  font-size: 13.5px;
  font-weight: 650;
  color: var(--ink);
  line-height: 19px;
}
.tool-description {
  font-size: 11.5px;
  color: var(--dim);
  line-height: 16px;
  margin-top: 2px;
}
</style>
