<template>
  <view class="breakdown">
    <view v-for="(activity, index) in activities" :key="activity.activity_ref" class="breakdown-row activity-line" @click="$emit('activity', activity.activity_ref)">
      <view class="activity-icon"><view class="activity-dot" /></view>
      <view class="col">
        <text class="part-title">{{ activityLabel(detail, activity.activity_ref, index) }}</text>
        <text class="part-caption">{{ activityTime(activity.start_time_local) || duration(activity.duration_seconds) }} · {{ pace(activity.average_pace_seconds_per_km) }}</text>
        <text v-if="activity.average_heart_rate_bpm != null" class="part-caption">心率 {{ metric(activity.average_heart_rate_bpm, ' 次/分') }}</text>
      </view>
      <text class="part-value">{{ metric(activity.distance_km, ' 公里') }}</text>
    </view>
    <text v-if="detail.activities_complete === false" class="part-caption">这里只显示部分关联活动。</text>
    <text v-if="detail.activities.length > activities.length" class="part-caption">跨日关联活动不在今日明细展示。</text>
  </view>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import { duration, metric, pace } from '../../utils/display'
import { activityLabel, activityTime } from '../../utils/today-breakdown'
import type { ActivityPart, TodayDetail } from '../../utils/today-breakdown'
const props = defineProps<{ detail: TodayDetail; day: string }>()
defineEmits<{ (event: 'activity', ref: string): void }>()
const activities = computed(() => props.detail.activities.filter((item: ActivityPart) => item.date === props.day))
</script>
<style scoped>
.breakdown { padding:0; }
.breakdown-row { padding:10px 0; border-bottom:1px solid transparent; border-bottom-color:var(--tone-line); }
.activity-line { display:flex; flex-direction:row; align-items:center; }
.activity-icon { width:21px; margin-right:7px; display:flex; align-items:center; justify-content:center; }
.activity-dot { width:8px; height:8px; border-radius:4px; background-color:var(--tone-activity); }
.part-title { color:var(--tone-text); font-size:14px; }
.part-value { color:var(--tone-text); font-size:14px; font-weight:650; margin-left:8px; }
.part-caption { color:var(--tone-muted); font-size:12px; line-height:20px; }
</style>
