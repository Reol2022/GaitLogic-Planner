<template>
  <!-- #ifdef H5 -->
  <DesktopNav active="/pages/tools/index" />
  <!-- #endif -->
  <view :class="themeClass" class="screen">
  <view class="tab-heading"><PageHeader title="训练工具箱" /></view>
  <scroll-view @touchstart="navSwipe.start" @touchmove="navSwipe.move" @touchend="navSwipe.end" @touchcancel="navSwipe.cancel" scroll-y class="tab-content"><view class="page shell-page tools-layout">

    <view class="tool-section" v-for="group in groups" :key="group.title"><text class="section-title">{{ group.title }}</text><view :class="group.title === '训练计算' ? 'tool-grid calculation-grid' : 'tool-grid'"><view v-for="(entry, index) in group.items" :key="entry.path" :class="group.title === '训练计算' ? (index < 2 ? 'tool-tile calculation-tile' : 'tool-tile calculation-wide') : 'tool-tile'" @click="platform.navigate(entry.path)"><view class="icon-well"><image class="tool-icon" :src="'/static/tools/' + entry.icon + '.png'" /></view><view class="tool-copy"><text v-if="group.title === '训练计算' && index < 2" class="tool-value">{{ index ? 'min/km' : 'VDOT' }}</text><text class="tool-title">{{ entry.title }}</text><text class="tool-description">{{ entry.description }}</text></view><text v-if="group.title !== '训练计算' || index >= 2" class="tool-chevron">›</text></view></view></view>
  </view></scroll-view>
  </view>
</template>
<script setup lang="ts">
// #ifdef H5
import DesktopNav from '../../components/common/DesktopNav.vue'
// #endif
import PageHeader from '../../components/common/PageHeader.vue'
import { useTheme } from '../../services/theme'
import { onShow } from '@dcloudio/uni-app'
import { requireAuth, platform } from '../../services/runtime'
import { tabSwipe } from '../../utils/swipe'
const groups = [
  { title: '训练计算', items: [
    { title: 'VDOT 与配速档案', description: '成绩计算与规则应用', icon: 'medal', path: '/pages/workspace/pace-profile' },
    { title: '配速换算', description: '距离、用时与圈速', icon: 'pace', path: '/pages/workspace/pace' },
    { title: 'AI 制定计划', description: '根据训练基础生成草稿', icon: 'spark', path: '/pages/workspace/ai-plan' },
  ] },
  { title: '计划与文件', items: [
    { title: '训练周期', description: '周期、训练块与每日计划', icon: 'cycle', path: '/pages/workspace/resources?kind=cycles' },
    { title: '每日课表', description: '管理训练与填写日志', icon: 'tasks', path: '/pages/workspace/resources?kind=workouts' },
    { title: '模板导入', description: '导入课表与训练记录', icon: 'upload', path: '/pages/workspace/imports' },
    { title: '下载与导出', description: 'Excel 模板与已有 AI 课表导出', icon: 'download', path: '/pages/workspace/exports' },
  ] },
  { title: '快捷入口', items: [
    { title:'待办中心',description:'查看未处理的训练事项',icon:'tasks',path:'/pages/workspace/tasks' },
    { title: '每周复盘', description: '回顾本周训练', icon: 'review', path: '/pages/workspace/weekly' },
    { title: '训练状态', description: '查看近期训练负荷', icon: 'pulse', path: '/pages/workspace/status' },
    { title: '恢复记录', description: '记录睡眠和身体感受', icon: 'rest', path: '/pages/workspace/recovery' },
    { title: '历史与趋势', description: '恢复、准备度与已保存状态快照', icon: 'trend', path: '/pages/workspace/history' },
    { title: '训练统计', description: '跑量、频率与近期趋势', icon: 'stats', path: '/pages/analytics/index' },
    { title: '配速规则', description: '设置各类训练的配速范围', icon: 'rules', path: '/pages/workspace/resources?kind=pace-rules' },
  ] },
  { title: '设备与设置', items: [
    { title: 'Garmin 同步', description: '更新活动和恢复数据', icon: 'sync', path: '/pages/workspace/sync' },
    { title: 'Garmin 连接与设置', description: '账号连接、验证与同步偏好', icon: 'watch', path: '/pages/workspace/garmin-settings' },
    { title: '教练偏好', description: '训练习惯、双跑与禁用训练类型', icon: 'prefs', path: '/pages/workspace/preferences' },
    { title: '意见反馈', description: '提交与查看反馈', icon: 'feedback', path: '/pages/workspace/feedback' },
  ] },
]
onShow(() => { void requireAuth() })
const navSwipe = tabSwipe('/pages/tools/index', path => platform.tab(path))
const themeClass = useTheme(true)
</script>
<style>

.tool-grid { display:flex; flex-direction:column; background-color:var(--tone-surface); border-radius:14px; padding:5px 10px; }
.tool-tile { display:flex; flex-direction:row; align-items:center; width:100%; box-sizing:border-box; padding:11px 1px; border-bottom:1px solid transparent; border-bottom-color:var(--tone-line); }
.icon-well { width:38px; height:38px; border-radius:10px; background-color:var(--tone-primary-soft); display:flex; align-items:center; justify-content:center; margin-right:10px; }
.tool-icon { width:25px; height:25px; }
.tool-title { font-size: 15px; font-weight: 600; color: var(--tone-text); line-height:22px; margin-bottom:1px; }
.tool-description { font-size: 12px; color: var(--tone-muted); line-height: 20px; }
.calculation-grid { flex-direction:row; flex-wrap:wrap; justify-content:space-between; background-color:transparent; padding:0; }
.calculation-tile { width:49%; min-height:112px; flex-direction:column; align-items:flex-start; border-width:0; background-color:var(--tone-surface); border-radius:12px; padding:12px; margin-bottom:8px; }
.calculation-wide { background-color:var(--tone-surface); border-width:0; border-radius:12px; padding:11px 12px; }
.tool-copy { flex:1; min-width:0; }
.tool-chevron { font-size:20px; color:var(--tone-muted); margin-left:7px; }
</style>
