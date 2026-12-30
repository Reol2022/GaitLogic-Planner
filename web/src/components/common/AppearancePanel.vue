<template>
  <view class="card appearance">
    <text class="item-title">外观与主题</text>
    <view class="modes">
      <button v-for="item in modes" :key="item.key" :class="['mode-btn',{chosen:item.key===appearance.mode}]"
        :aria-pressed="item.key===appearance.mode" @click="save({mode:item.key})">{{item.name}}</button>
    </view>
    <view class="swatches">
      <button v-for="item in accents" :key="item.key" :aria-label="item.name" :aria-pressed="appearance.accent===item.key"
        class="swatch" :class="{picked:appearance.accent===item.key}" @click="save({accent:item.key})">
        <view :style="{backgroundColor:item.color}" class="swatch-inner"/>
      </button>
    </view>
    <view class="row"><text class="body">减少动态效果</text>
      <switch :checked="appearance.reduced" :color="selected" @change="save({reduced:!appearance.reduced})"/>
    </view>
    <text v-if="error" class="error-text">{{error}}</text>
  </view>
</template>
<script setup lang="ts">
import {ref,computed} from 'vue'
import {modes,accents,appearance,updateAppearance} from '../../services/theme'
const props=defineProps<{tab?:boolean}>()
const selected=computed(()=>accents.find(item=>item.key===appearance.value.accent)?.color)
const error=ref('')
function save(value:Parameters<typeof updateAppearance>[0]){
  error.value=updateAppearance(value,!!props.tab)?'':'无法保存本机外观设置，请重试。'
}
</script>
<style scoped>
.modes,.swatches{display:flex;align-items:center;flex-direction:row;margin:14px 0}
.modes{border-radius:14px;padding:4px;background:var(--tone-control);border:1px solid var(--tone-line)}
.mode-btn{margin:0;padding:0;flex:1;font-size:13px;color:var(--tone-muted);line-height:35px;border-radius:10px;background:transparent}
.chosen{background:var(--tone-surface);color:var(--tone-text);font-weight:650;box-shadow:0 1px 6px #0001}
.swatch{display:flex;align-items:center;justify-content:center;padding:0;margin:0 4px 0 0;background:transparent;width:40px;height:40px;border:2px solid transparent;border-radius:50%}
.swatch-inner{width:30px;height:30px;border-radius:50%}
.picked{border-color:var(--tone-text)}
</style>