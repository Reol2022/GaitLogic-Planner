<template>
  <section class="gl-review-card" :class="{ 'is-compact': compact }">
    <div class="gl-review-head">
      <AppIcon name="check" :size="17" color="var(--icon-accent)" />
      <h3>{{ title }}</h3>
      <span v-if="badge" class="gl-badge gl-review-badge">{{ badge }}</span>
    </div>
    <p v-if="metaText" class="gl-review-meta gl-num">{{ metaText }}</p>
    <p class="gl-review-copy">{{ summaryText }}</p>
    <button type="button" class="gl-btn-primary gl-review-btn" @click="goReview">
      {{ ctaLabel }}
    </button>
  </section>
</template>

<script setup lang="ts">
import { useRouter } from "vue-router";
import { AppIcon } from "@/design-system";

withDefaults(
  defineProps<{
    title?: string;
    badge?: string;
    metaText?: string;
    summaryText?: string;
    ctaLabel?: string;
    compact?: boolean;
  }>(),
  {
    title: "每周复盘",
    badge: "",
    metaText: "",
    summaryText: "回顾本周计划完成率、负荷变化及恢复信号，核对自适应调整建议后再应用到正式课表。",
    ctaLabel: "查看周报告 →",
    compact: false,
  },
);

const router = useRouter();

function goReview() {
  void router.push("/weekly-review");
}
</script>

<style scoped>
.gl-review-card {
  background: var(--card-tint);
  border: 1px solid var(--mid);
  border-radius: var(--radius-lg);
  padding: 18px 20px;
  box-shadow: var(--sh);
}

.gl-review-card.is-compact {
  padding: 16px 18px;
}

.gl-review-head {
  display: flex;
  align-items: center;
  gap: 8px;
}

.gl-review-head h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 720;
  color: var(--ink);
}

.gl-review-badge {
  margin-left: auto;
}

.gl-review-meta {
  margin: 8px 0 0;
  font-size: 12.5px;
  font-weight: 660;
  color: var(--a);
}

.gl-review-copy {
  margin: 8px 0 14px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--mut);
}

.gl-review-card.is-compact .gl-review-copy {
  margin: 6px 0 12px;
  font-size: 12.5px;
}

.gl-review-btn {
  width: 100%;
}
</style>
