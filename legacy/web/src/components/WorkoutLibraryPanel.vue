<template>
  <details v-if="available" class="workout-library">
    <summary>个人课程库</summary>
    <p>模板与训练日历分开保存；修改模板不会改动已有安排。</p>
    <button type="button" :disabled="busy" @click="load()">刷新</button>
    <button type="button" :disabled="busy" @click="changeArchive">{{ archived ? "查看使用中的模板" : "查看已归档模板" }}</button>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!items.length && !busy">暂无{{ archived ? "已归档的" : "" }}课程模板。</p>
    <ul>
      <li v-for="item in items" :key="item.template_id">
        <button type="button" :disabled="busy" @click="show(item.template_id)">{{ item.name }}</button>
        · {{ item.scope === "MAIN_SET_ONLY" ? "仅主课" : "完整课表" }} · 版本 {{ item.revision }}
      </li>
    </ul>
    <button v-if="nextId !== null" type="button" :disabled="busy" @click="load(nextId)">加载更多</button>
    <template v-if="current">
      <strong>{{ current.name }} · 版本 {{ current.revision }}</strong>
      <p v-if="current.purpose">{{ current.purpose }}</p>
      <p v-if="current.tags.length">{{ current.tags.join(" · ") }}</p>
      <pre>{{ JSON.stringify(current.specification, null, 2) }}</pre>
    </template>
  </details>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import request from "@/api/request";

type Template = { template_id: number; name: string; revision: number; scope: string; tags: string[] };
type Detail = Template & { purpose: string | null; specification: unknown };
type Page = { items: Template[]; next_before_id: number | null };
const path = "/training-intelligence/workout-templates";
const available = ref(false);
const items = ref<Template[]>([]);
const current = ref<Detail | null>(null);
const archived = ref(false);
const busy = ref(false);
const error = ref("");
const nextId = ref<number | null>(null);

async function load(before: number | null = null) {
  busy.value = true;
  error.value = "";
  try {
    const page = await request.get<Page>(path, { params: { before_id: before, archived: archived.value }, skipErrorMessage: true });
    items.value = before === null ? page.items : [...items.value, ...page.items];
    nextId.value = page.next_before_id;
    available.value = true;
  } catch {
    error.value = "读取课程库失败，请重试。";
  } finally {
    busy.value = false;
  }
}

function changeArchive() {
  archived.value = !archived.value;
  items.value = [];
  nextId.value = null;
  current.value = null;
  void load();
}

async function show(id: number) {
  busy.value = true;
  error.value = "";
  current.value = null;
  try {
    current.value = await request.get<Detail>(`${path}/${id}`, { skipErrorMessage: true });
  } catch {
    error.value = "读取课程详情失败，请重试。";
  } finally {
    busy.value = false;
  }
}
onMounted(() => { void load(); });
</script>

<style scoped>
.workout-library { padding: 12px 14px; border: 1px solid var(--el-border-color); border-radius: 8px; }
summary, button { cursor: pointer; }
button { margin-inline-end: 8px; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
