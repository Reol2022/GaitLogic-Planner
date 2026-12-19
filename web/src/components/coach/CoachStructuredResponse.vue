<template>
  <div v-if="blocks.length || questions.length || actions.length" class="structured">
    <section v-for="block in blocks" :key="block.id" class="response-card" :class="block.type">
      <strong>{{block.title}}</strong>
      <small>{{block.source_label}}<template v-if="block.range_start"> · {{block.range_start}}<template v-if="block.range_end && block.range_end!==block.range_start"> 至 {{block.range_end}}</template></template></small>
      <div v-for="row in block.rows" :key="row.label" class="metric-row">
        <span>{{row.label}}</span><span v-for="item in row.metrics" :key="item.label">{{item.label}} <b>{{displayMetric(item)}}</b></span>
        <div v-if="block.type==='training_volume_chart' && row.metrics.length" class="bar-track"><div class="bar" :style="{width: barWidth(block.rows.map(row=>row.metrics[0]?.value||0),row.metrics[0].value)}"/></div>
      </div>
      <p v-if="block.detail">{{block.detail}}</p>
    </section>
    <button v-for="action in actions" :key="action.proposal_id" class="proposal-link" type="button" @click="emit('proposal',action.proposal_id)">打开方案并核对</button>
    <div v-if="questions.length" class="suggested"><button v-for="question in questions" :key="question.id" type="button" :disabled="disabled" @click="emit('question',question)">{{question.question}} ↗</button></div>
  </div>
</template>
<script setup lang="ts">
import { computed } from 'vue';
import { visibleBlocks, visibleQuestions, visibleActions, displayMetric, type CoachPresentation, type SuggestedQuestion } from '../../../../mobile/utils/coachPresentation';
const props=defineProps<{presentation?:CoachPresentation|null;disabled?:boolean}>();
const emit=defineEmits<{(e:'question',question:SuggestedQuestion):void;(e:'proposal',id:number):void}>();
const blocks=computed(()=>visibleBlocks(props.presentation).filter(block=>block.type!=='warning_card'));
const actions=computed(()=>visibleActions(props.presentation));
const questions=computed(()=>visibleQuestions(props.presentation));
function barWidth(values:number[],value:number){const max=Math.max(...values,1);return (value/max*100)+'%';}
</script>
<style scoped>
.structured{display:grid;gap:8px;margin-top:12px}.response-card{padding:12px;border:1px solid #cddfe6;border-radius:10px;background:#f7fafb;overflow-wrap:anywhere}.response-card small{display:block;color:#68798a;margin:4px 0 8px}.metric-row{display:flex;flex-wrap:wrap;gap:7px 14px;padding:6px 0;border-top:1px solid #e1e9ed;font-size:13px}.bar-track{height:7px;border-radius:5px;background:#e2edf0;flex-basis:100%;overflow:hidden}.bar{height:100%;background:#378b99;border-radius:5px}.suggested{display:flex;flex-wrap:wrap;gap:6px}.suggested button{background:transparent;border:1px solid #bcced9;border-radius:16px;padding:6px 10px;text-align:left;color:inherit;cursor:pointer;font:inherit;font-size:12px}.suggested button:disabled{opacity:.5;cursor:default}
</style>
