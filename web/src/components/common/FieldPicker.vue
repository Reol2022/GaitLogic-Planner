<template>
  <!-- #ifdef H5 -->
  <BrowserPicker :mode="mode" :fields="fields" :range="range" :value="value" :disabled="disabled" :label="label" @change="update" />
  <!-- #endif -->
  <!-- #ifdef MP-WEIXIN -->
  <picker :disabled="disabled" :mode="mode" :fields="fields" :range="range" :value="value" @change="update($event.detail.value)">
    <slot />
  </picker>
  <!-- #endif -->
</template>
<script setup lang="ts">
// #ifdef H5
import BrowserPicker from '../../adapters/platform/BrowserPicker'
// #endif
withDefaults(defineProps<{ mode?:'selector'|'date'; fields?:string; value?:string|number; range?:string[]; disabled?:boolean; label?:string }>(),
 {mode:'selector', fields:'day', range:()=>[], label:'选择', disabled:false})
const emit=defineEmits<{ (name:'change',e:{detail:{value:string}}):void }>()
function update(value:string|number){emit('change',{detail:{value:String(value)}})}
</script>
