<template>
  <view :class="themeClass" class="wide-shell">
    <view class="desk" :class="{compact}">
      <view class="wordmark"><BrandMark :small="compact" /></view>
      <view class="desk-links">
        <button v-for="item in tabs" :key="item.path" :aria-label="item.aria || item.label" :title="item.label"
          :class="['desk-link',{'desk-current':active===item.path}]" @click="go(item.path)">
          <image :src="'/static/navigation/'+item.icon+'.png'"/><text>{{item.label}}</text>
        </button>
      </view>
      <button class="desk-link" title="待办中心" aria-label="待办中心" @click="go('/pages/workspace/tasks')"><image src="/static/tools/tasks.png"/><text>待办中心</text></button>
      <button class="desk-link collapse" :aria-label="compact?'展开导航':'折叠导航'" @click="toggle">
        <view class="panel-icon"/><text>收起侧栏</text>
      </button>
    </view>
    <view v-if="current" class="desk-top">
      <button class="icon-btn" aria-label="切换侧栏" @click="toggle"><view class="panel-icon"/></button>
      <text class="desk-title">{{current.label}}</text>
      <button class="finder" @click="openFinder"><view class="lens"/>搜索页面或近期活动<text>Ctrl K</text></button>
      <button class="chip" @click="go('/pages/workspace/sync')">同步管理</button>
      <button v-if="current.icon!=='coach'" class="chip warm" @click="go('/pages/coach/index')">问 Gilo</button>
      <button class="chip avatar" aria-label="个人中心" @click="go('/pages/profile/index')">{{initial}}</button>
    </view>
    <view v-if="opened" class="finder-mask" @click.self="closeFinder">
      <view class="results" role="dialog" aria-label="快捷搜索">
        <view class="row"><input class="input" :focus="opened" v-model="query" placeholder="按名称、日期或距离搜索" :maxlength="80" @confirm="first"/>
          <button class="chip" @click="closeFinder">关闭</button></view>
        <scroll-view scroll-y class="result-list">
          <button v-for="row in matches" :key="row.path" class="desk-link" @click="go(row.path)">{{row.label}}</button>
          <text v-if="notice" class="muted">{{notice}}</text>
          <text v-else-if="!matches.length" class="muted">没有匹配的页面或近 28 天内的近期活动。</text>
        </scroll-view>
      </view>
    </view>
  </view>
</template>
<script lang="ts">
import {ref} from 'vue'
const compact = ref(uni.getStorageSync('gl.sidebar') === 'compact')
</script>
<script setup lang="ts">
import {computed,onMounted,onUnmounted} from 'vue'
import {onHide} from '@dcloudio/uni-app'
import {api,auth,platform} from '../../services/runtime'
import {themeClass} from '../../services/theme'
import {metric} from '../../utils/display'
import {trainingDetailPage} from '../../utils/training-ref'
import BrandMark from './BrandMark.vue'
const props=defineProps<{active:string}>()
const tabs=[
 {label:'今日工作台',icon:'today',path:'/pages/today/index'},
 {label:'训练中心',aria:'训练与日历',icon:'training',path:'/pages/training/index'},
 {label:'Gilo 洛教练',aria:'Gilo 教练',icon:'coach',path:'/pages/coach/index'},
 {label:'训练工具箱',icon:'tools',path:'/pages/tools/index'},
 {label:'我的与设置',icon:'profile',path:'/pages/profile/index'}
]
const current=computed(()=>tabs.find(row=>row.path===props.active))
const initial=computed(()=>(auth.state.user?.nickname || auth.state.user?.username || '我').slice(0,1))
const pages=[...tabs,...[
 ['周期管理','workspace/resources'],['每日课表','workspace/resources?kind=workouts'],['待办中心','workspace/tasks'],
 ['训练统计','analytics/index'],['状态与恢复','workspace/status'],['每周复盘','workspace/weekly'],
 ['设备同步 Garmin','workspace/sync'],['应用设置','profile/settings'],['VDOT 与配速档案','workspace/pace-profile'],
 ['配速换算','workspace/pace'],['AI 制定计划','workspace/ai-plan'],['模板导入','workspace/imports'],
 ['下载与导出','workspace/exports'],['教练偏好','workspace/preferences'],['授权与提案','profile/mcp-plan-write']
].map(([label,path])=>({label,path:'/pages/'+path}))]
type Recent={record_ref:string|null;date:string;distance_km:number|null;actual_training_type?:string}
const opened=ref(false),query=ref(''),notice=ref('')
const recent=ref<{path:string;label:string}[]>([])
const matches=computed(()=>[...pages,...recent.value].filter(row=>row.label.toLowerCase().includes(query.value.trim().toLowerCase())))
let generation=0,abort:(()=>void)|undefined
function closeFinder(){opened.value=false;generation++;abort?.();abort=undefined;recent.value=[];query.value='';notice.value=''}
async function openFinder(){
 if(opened.value || !auth.state.user) return
 opened.value=true
 const run=++generation
 try{
   const req=api.get<{items:Recent[]}>('/mobile/training?days=28&limit=20')
   abort=()=>req.cancel()
   const res=await req.promise
   if(run!==generation)return
   recent.value=res.items.flatMap(row=>{
     const path=row.record_ref && trainingDetailPage(row.record_ref)
     return path?[{path,label:row.date+' · '+(row.actual_training_type||'训练')+' · '+metric(row.distance_km,' km')}]:[]
   })
 }catch{if(run===generation)notice.value='近期活动暂时无法读取，仍可搜索页面。'}
}
function first(){const row=matches.value[0]; if(row)go(row.path)}
function go(path:string){
 closeFinder()
 if(path===props.active)return
 if(tabs.some(row=>row.path===path))platform.tab(path)
 else if(getCurrentPages().length>1)uni.redirectTo({url:path})
 else platform.navigate(path)
}
function toggle(){compact.value=!compact.value;uni.setStorageSync('gl.sidebar',compact.value?'compact':'full')}
function key(e:KeyboardEvent){
 if(e.key==='Escape' && opened.value)closeFinder()
 if(!(e.ctrlKey || e.metaKey) || e.key.toLowerCase()!=='k' || window.innerWidth<1024)return
 if('/'+getCurrentPages().slice(-1)[0]?.route!==props.active)return
 e.preventDefault();void openFinder()
}
function resize(){if(window.innerWidth<1024 && opened.value)closeFinder()}
onMounted(()=>{window.addEventListener('keydown',key);window.addEventListener('resize',resize)})
onHide(closeFinder)
onUnmounted(()=>{window.removeEventListener('keydown',key);window.removeEventListener('resize',resize);closeFinder()})
</script>
<style scoped>
.wide-shell,.desk {display:none}
@media(min-width:1024px){
.wide-shell{display:contents}
.desk,.desk-top{position:fixed;display:flex;box-sizing:border-box;z-index:1100;color:var(--tone-text)}
.desk{flex-direction:column;inset:0 auto 0 0;width:var(--rail);background:var(--tone-surface);border-right:1px solid var(--tone-line);padding:0 12px 16px}
.wordmark,.desk-link,.desk-top,.finder,.icon-btn{display:flex;align-items:center}
.wordmark{height:72px;flex-shrink:0;padding-left:12px}
.desk-links{flex:1;overflow:auto;margin-top:6px}
.desk-link,.icon-btn{color:var(--tone-muted);background:transparent;margin:0}
.desk-link{width:100%;min-height:44px;gap:13px;line-height:1.5;text-align:left;font-size:14px;font-weight:600;padding:10px 14px;margin:3px 0;border-radius:14px}
.desk-link uni-image{width:18px;height:18px;filter:grayscale(1);flex-shrink:0}
.desk-link:hover,.icon-btn:hover{background:var(--tone-control);color:var(--tone-text)}
.desk-link.desk-current,.chip.warm,.chip.avatar{color:var(--tone-primary-ink);background:var(--tone-primary-soft)}
.desk-current uni-image{filter:brightness(0) saturate(100%) invert(35%) sepia(94%) saturate(1927%) hue-rotate(350deg)}
.compact uni-text{display:none}
.compact .desk-link,.compact .wordmark,.icon-btn{justify-content:center;padding:0}
.panel-icon{width:17px;height:14px;border:1.6px solid currentColor;border-radius:3px;position:relative;box-sizing:border-box}
.panel-icon:after{content:'';position:absolute;top:0;bottom:0;left:4px;border-left:1px solid currentColor}
.desk-top{inset:0 0 auto var(--rail);height:68px;gap:10px;padding:0 26px}
.icon-btn{width:32px;height:34px;border-radius:8px}
.desk-title{font-size:20px;font-weight:750;letter-spacing:-.6px}
.finder,.chip{background:var(--tone-surface);border:1px solid var(--tone-line);color:var(--tone-muted);font-size:13px;margin:0;line-height:34px;border-radius:30px;padding:0 14px;box-shadow:var(--gl-shadow)}
.finder{margin:0 auto;gap:9px;white-space:nowrap;width:clamp(255px,24vw,400px);height:38px;border-radius:13px}
.finder uni-text{flex-shrink:0;margin-left:auto;font-size:11px;background:var(--tone-control);line-height:19px;padding:0 7px;border-radius:5px}
.lens{width:12px;height:12px;border:1.5px solid currentColor;border-radius:50%;position:relative}
.lens:after{content:'';width:5px;height:1px;background:currentColor;position:absolute;bottom:-2px;right:-4px;transform:rotate(45deg)}
.chip.avatar{width:36px;padding:0;font-weight:700}
.finder-mask{position:fixed;z-index:1700;inset:0;background:var(--tone-backdrop);padding:10vh 0}
.results{max-width:560px;margin:auto;background:var(--tone-surface);padding:20px;border-radius:20px;box-shadow:var(--gl-shadow)}
.results .input{flex:1;margin-right:12px}
.result-list{margin-top:12px;height:55vh}
}
</style>