<template>
  <span><template v-for="(part,i) in parts" :key="i"><button v-if="part.term" type="button" class="term" @click="selected=part.term">{{part.text}}</button><span v-else>{{part.text}}</span></template></span>
  <el-dialog v-if="selected" :model-value="true" :title="selected.name_zh + ' · ' + selected.name_en" width="min(440px, 90vw)" @close="selected=null" append-to-body>
    <p>{{selected.definition}}</p><p><strong>适用条件</strong> {{selected.applicability}}</p>
    <p><strong>常见误解</strong> {{selected.common_misconceptions}}</p>
    <small>{{selected.source_ids.join(' · ')}} · v{{selected.version}} · 通用术语说明</small>
  </el-dialog>
</template>
<script setup lang="ts">
import { computed, ref } from 'vue';
import { termParts, type TermAnnotation } from '../../../../mobile/utils/coachPresentation';
const props=defineProps<{text:string;terms:TermAnnotation[]}>();
const selected=ref<TermAnnotation|null>(null);
const parts=computed(()=>termParts(props.text,props.terms));
</script>
<style scoped>
.term{display:inline;border:0;border-bottom:1px dashed currentColor;padding:0;color:#267b8a;background:transparent;font:inherit;cursor:pointer}
.term:focus-visible{outline:2px solid currentColor}
</style>
