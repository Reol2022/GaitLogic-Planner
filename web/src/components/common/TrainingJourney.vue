<template>
  <nav class="training-journey" aria-label="训练闭环">
    <router-link v-for="item in items" :key="item.step" :to="item.path" :aria-current="active === item.step ? 'step' : undefined" :class="{ current: active === item.step }">
      <span>{{ item.number }}</span><div><strong>{{ item.title }}</strong><small>{{ item.caption }}</small></div>
    </router-link>
  </nav>
</template>
<script setup lang="ts">
defineProps<{ active: "plan" | "train" | "record" | "review" }>();
const items = [
  { step: "plan", number: "01", title: "安排计划", caption: "先预览，再确认", path: "/training-plan" },
  { step: "train", number: "02", title: "执行训练", caption: "看今天的安排", path: "/today" },
  { step: "record", number: "03", title: "记录感受", caption: "同步与确认关联", path: "/data-sync" },
  { step: "review", number: "04", title: "复盘调整", caption: "修改须经你确认", path: "/weekly-review" },
];
</script>
<style scoped>
.training-journey {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.training-journey a {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  color: var(--gl-text-muted);
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-md);
  background: var(--gl-bg-surface);
  box-shadow: var(--gl-shadow-xs);
  text-decoration: none;
  transition:
    border-color var(--gl-duration-fast) var(--gl-ease),
    background var(--gl-duration-fast) var(--gl-ease),
    box-shadow var(--gl-duration-fast) var(--gl-ease);
}

.training-journey a:hover {
  border-color: var(--gl-border-strong);
  box-shadow: var(--gl-shadow-sm);
}

.training-journey a.current {
  border-color: var(--gl-brand);
  background: var(--gl-brand-soft);
}

.training-journey a > span {
  display: inline-grid;
  place-items: center;
  width: 26px;
  height: 26px;
  flex-shrink: 0;
  border-radius: var(--gl-radius-sm);
  background: var(--gl-bg-muted);
  color: var(--gl-text-secondary);
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.training-journey a.current > span {
  background: var(--gl-brand);
  color: #ffffff;
}

.training-journey strong {
  display: block;
  font-size: 13px;
  font-weight: 650;
  color: var(--gl-text-primary);
}

.training-journey small {
  display: block;
  margin-top: 2px;
  font-size: 11px;
  color: var(--gl-text-muted);
}

@media (max-width: 720px) {
  .training-journey {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }

  .training-journey a {
    padding: 10px 12px;
  }

  .training-journey small {
    display: none;
  }
}
</style>
