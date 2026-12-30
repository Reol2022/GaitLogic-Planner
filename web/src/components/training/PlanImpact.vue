<template>
  <view v-if="impact && impact.weekly && impact.weekly.length" class="spaced">
    <text class="item-title">涉及的训练周</text>
    <view class="spaced" v-for="week in impact.weekly" :key="week.week_start">
      <text class="body">{{ week.week_start }} 起 · 改动 {{ week.changed_count }} 堂</text>
      <text class="body">{{ week.planned_distance_delta_km == null ? '距离信息不足，无法计算跑量变化' : '计划跑量变化 ' + signed(week.planned_distance_delta_km) + ' km' }}</text>
      <text v-if="week.planned_quality_session_delta != null" class="body">节奏跑与间歇跑变化 {{ signed(week.planned_quality_session_delta) }} 堂</text>
    </view>
    <text v-for="(change,index) in impact.planned_type_changes" :key="index" class="body">{{ change.date }} 第 {{ change.session_index }} 堂 · {{ label(change.before) }} → {{ label(change.after) }}</text>
    <text class="muted spaced">仅统计改动的堂次。计划类型不能代表实际生理强度，跑量变化不代表整周目标。</text>
  </view>
</template>
<script lang="ts">
export type Impact = {
  weekly: Array<{week_start:string; changed_count:number; planned_distance_delta_km:string|null; planned_quality_session_delta?:number}>
  planned_type_changes?: Array<{date:string; session_index:number; before:string|null; after:string}>
}
</script>
<script setup lang="ts">
defineProps<{impact?:Impact}>()
const names: Record<string,string> = {
  easy:'轻松跑',recovery:'恢复跑',rest:'休息',long_run:'长距离',tempo:'节奏跑',interval:'间歇跑',unknown:'未分类'
}
const label=(kind:string|null)=>kind ? names[kind] || kind : '新增'
const signed=(value:string|number)=>Number(value)>0 ? '+'+value : String(value)
</script>