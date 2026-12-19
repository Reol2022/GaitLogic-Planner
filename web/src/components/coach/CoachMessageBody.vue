<template>
  <div class="message-content">
    <template v-for="(block, index) in blocks" :key="index">
      <div v-if="block.kind === 'table'" class="table-scroll">
        <table><thead><tr><th v-for="(cell, column) in block.head" :key="column" scope="col"><CoachTermText :text="cell" :terms="terms"/></th></tr></thead>
          <tbody><tr v-for="(row, entry) in block.rows" :key="entry"><td v-for="(cell, column) in row" :key="column"><CoachTermText :text="cell" :terms="terms"/></td></tr></tbody>
        </table>
      </div>
      <p v-else-if="block.kind === 'heading'" class="body-heading"><CoachTermText :text="block.text" :terms="terms"/></p>
      <pre v-else-if="block.kind === 'code'">{{block.text}}</pre><p v-else><CoachTermText :text="block.text" :terms="terms"/></p>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";

import CoachTermText from "./CoachTermText.vue";
import type { TermAnnotation } from "../../../../mobile/utils/coachPresentation";
const props = defineProps<{ content: string; annotations?: TermAnnotation[] }>();
const terms=computed(()=>props.annotations || []);
type Block = { kind: "table"; head: string[]; rows: string[][] } | { kind: "text" | "heading" | "code"; text: string };
const cells = (line: string) => line.trim().replace(/^\||\|$/g, "").split("|").map(cell => cell.trim());
const separator = (line: string) => line.includes("|") && cells(line).every(cell => /^:?-{3,}:?$/.test(cell));

const blocks = computed<Block[]>(() => {
  const lines = props.content.split(/\r?\n/);
  const result: Block[] = [];
  let text: string[] = [];
  const flush = () => {
    if (text.length) result.push({ kind: "text", text: text.join("\n") });
    text = [];
  };
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (/^\s*(?:`{3}|~{3})/.test(line)) {
      flush(); const fence=line.trim().slice(0,3); const code=[line];
      while (i+1<lines.length) {const next=lines[++i];code.push(next);if(next.trim().startsWith(fence))break;}
      result.push({kind:"code",text:code.join("\n")});
    } else if (line.includes("|") && lines[i + 1] && separator(lines[i + 1])) {
      const head = cells(line);
      if (head.length < 2 || head.length > 12 || cells(lines[i + 1]).length !== head.length) { text.push(line); continue; }
      flush();
      i++;
      const rows: string[][] = [];
      while (lines[i + 1]?.includes("|") && rows.length < 80 && cells(lines[i + 1]).length === head.length) rows.push(cells(lines[++i]));
      result.push({ kind: "table", head, rows });
    } else if (/^#{1,4} /.test(line)) {
      flush();
      result.push({ kind: "heading", text: line.replace(/^#{1,4} /, "") });
    } else text.push(line);
  }
  flush();
  return result;
});
</script>

<style scoped>
.message-content{white-space:pre-wrap;overflow-wrap:anywhere}.message-content p{margin:0 0 .65em}.message-content p:last-child{margin-bottom:0}
.body-heading{font-weight:700}.table-scroll{max-width:100%;overflow-x:auto;margin:.55em 0}
table{border-collapse:collapse;text-align:left;white-space:normal;min-width:16rem}
th,td{padding:.45em .6em;border:1px solid var(--el-border-color-light)}th{background:var(--el-fill-color-light)}
</style>
