<template>
  <view class="coach-facts">
    <text class="item-title">训练上下文</text>
    <StatePanel :loading="loading" :error="error" @retry="load"/>
    <view v-for="item in facts" :key="item.name" class="row data-line">
      <text class="muted">{{item.name}}</text><text class="value">{{item.value}}</text>
    </view>
    <button class="quiet-action" @click="platform.navigate('/pages/profile/runner-memory')">教练记忆 ›</button>
    <button class="quiet-action" @click="platform.navigate('/pages/workspace/weekly')">每周复盘 ›</button>
    <button class="quiet-action" @click="platform.navigate('/pages/profile/mcp-plan-write')">课表提案 ›</button>
  </view>
</template>
<script setup lang="ts">
import {ref,onMounted,onUnmounted} from 'vue'
import {api,auth,platform} from '../../services/runtime'
import {PageScope} from '../../services/page-scope'
import {metric} from '../../utils/display'
import StatePanel from '../common/StatePanel.vue'
const scope=new PageScope(()=>auth.epoch())
const facts=ref<{name:string;value:string}[]>([]),error=ref(''),loading=ref(false)
async function load(){
 const version=scope.begin();error.value='';loading.value=true
 try{
   type Summary={as_of:string;summary:{total_distance_km:number|null;total_sessions:number}}
   const week=await scope.wait(api.get<Summary>('/mobile/training?days=7&limit=20'))
   if(!scope.current(version))return
   const range='?start_date='+week.as_of+'&end_date='+week.as_of
   const [day,plans,state]=await Promise.all([
     scope.wait(api.get<Summary>('/mobile/training'+range+'&limit=20')),
     scope.wait(api.get<{planned_content:string|null}[]>('/planned-workouts'+range)),
     scope.wait(api.get<{snapshot:{recovery:{hrv_value:number|null}}}>('/runner-state/current'))
   ])
   if(!scope.current(version))return
   facts.value=[
    {name:'今日计划',value:plans.length?plans.map(p=>p.planned_content||'训练').join('、'):'暂无'},
    {name:'今日活动',value:metric(day.summary.total_distance_km,' km')},
    {name:'近 7 天跑量',value:metric(week.summary.total_distance_km,' km')},
    {name:'近 7 天训练',value:metric(week.summary.total_sessions,' 次')},
    {name:'最近 HRV',value:metric(state.snapshot.recovery.hrv_value,' ms')}
   ]
 }catch{if(scope.current(version))error.value='训练数据暂时无法读取。'}
 finally{if(scope.current(version))loading.value=false}
}
onMounted(load);onUnmounted(()=>scope.stop())
</script>
<style scoped>
.coach-facts{padding:18px;overflow:auto}
.data-line{padding:14px 0;border-bottom:1px solid var(--tone-line)}
.value{font-size:13px;text-align:right;font-weight:650;color:var(--tone-text);max-width:56%}
.quiet-action{margin:10px 0;text-align:left}
</style>