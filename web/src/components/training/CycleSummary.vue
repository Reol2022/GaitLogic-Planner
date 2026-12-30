<template>
  <view v-if="cycle" class="cycle-overview" @click="platform.navigate('/pages/workspace/resources?kind=cycles')">
    <view class="row"><text class="cycle-title">{{cycle}}</text><text>管理周期 ›</text></view>
    <text class="cycle-label">最近 28 天</text>
    <view class="row"><text class="cycle-number">{{metric(summary?.total_distance_km,' km')}}</text><text>{{metric(summary?.total_sessions,' 次训练')}}</text></view>
  </view>
</template>
<script setup lang="ts">
import {computed,ref} from 'vue'
import {onMounted,onUnmounted} from 'vue'
import {api,auth,platform,requireAuth} from '../../services/runtime'
import {metric} from '../../utils/display'
import {PageScope} from '../../services/page-scope'
import type {OnboardingStatusDto} from '../../domain/today-state'
const scope=new PageScope(()=>auth.epoch())
const status=ref<OnboardingStatusDto>()
type Summary={total_distance_km:number|null;total_sessions:number}
const summary=ref<Summary>()
const cycle=computed(()=>status.value?.active_cycle_name)
async function load(){
 const run=scope.begin()
 try{
   if(!await requireAuth()||!scope.current(run))return
   const value=await scope.wait(api.get<OnboardingStatusDto>('/onboarding/status'))
   if(!scope.current(run))return
   status.value=value
   const training=await scope.wait(api.get<{summary:Summary}>('/mobile/training?days=28&limit=20'))
   if(scope.current(run))summary.value=training.summary
 }catch{if(scope.current(run))status.value=undefined}
}
function clear(){scope.stop();status.value=undefined;summary.value=undefined}
onMounted(load);onUnmounted(clear)
</script>
<style scoped>
.cycle-overview{background:var(--gl-coffee);color:#fff;border-radius:20px;padding:20px;font-size:13px;cursor:pointer;box-shadow:var(--gl-shadow)}
.cycle-title{font-weight:700;font-size:16px}
.cycle-label{display:block;margin:22px 0 0;color:#e3d8ce}
.cycle-number{font-size:34px;font-weight:750;letter-spacing:-1px;color:#ffb184}
</style>