<template>
  <section class="gilo-welcome" aria-label="Gilo 教练欢迎页">
    <GiloAvatar hero active />
    <p class="welcome-eyebrow">GILO · 耐力训练智能教练</p>
    <h2>你好，我是 <span>Gilo</span></h2>
    <p class="welcome-description">
      基于你的真实课表、活动与恢复数据，提供可核对的训练分析。<br />
      也可以叫我吉洛，或洛教练。
    </p>
    <div class="welcome-prompts">
      <button
        v-for="item in prompts"
        :key="item.title"
        type="button"
        :disabled="disabled"
        @click="emit('select', item.prompt)"
      >
        <span class="prompt-icon" aria-hidden="true"><component :is="item.icon" /></span>
        <span class="prompt-copy">
          <strong>{{ item.title }}</strong>
          <small>{{ item.description }}</small>
        </span>
        <span class="prompt-arrow" aria-hidden="true">↗</span>
      </button>
    </div>
    <p class="welcome-boundary">基于已有训练事实分析 · 计划变更由你确认 · 不替代医疗诊断</p>
  </section>
</template>

<script setup lang="ts">
import { Calendar, TrendCharts, Document, ChatDotRound } from "@element-plus/icons-vue";
import GiloAvatar from "./GiloAvatar.vue";

defineProps<{ disabled?: boolean }>();
const emit = defineEmits<{ (event: "select", prompt: string): void }>();

const prompts = [
  { title: "今天怎么练", description: "解读今日课表、配速与执行重点", prompt: "今天怎么练？", icon: Calendar },
  { title: "最近状态如何", description: "结合近期跑量、心率与恢复信号", prompt: "看看最近状态", icon: TrendCharts },
  { title: "一起复盘本周", description: "对比计划与实际执行情况", prompt: "帮我复盘本周", icon: Document },
  { title: "聊聊下个目标", description: "梳理后续周期安排与备赛节奏", prompt: "讨论训练计划", icon: ChatDotRound },
];
</script>

<style scoped>
.gilo-welcome {
  width: min(100%, 620px);
  margin: auto;
  text-align: center;
  padding: 28px 20px;
}

.welcome-eyebrow {
  margin: 0 0 8px;
  font-size: 11px;
  letter-spacing: 0.14em;
  color: var(--gl-primary-strong);
  font-weight: 700;
}

.gilo-welcome h2 {
  font-size: 28px;
  letter-spacing: -0.025em;
  margin: 0 0 12px;
  color: var(--gl-text-primary);
  font-weight: 700;
}

.gilo-welcome h2 span {
  color: var(--gl-brand);
}

.welcome-description {
  font-size: 14px;
  line-height: 1.75;
  color: var(--gl-text-muted);
  margin: 0;
}

.welcome-prompts {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin: 24px 0 18px;
  text-align: left;
}

.welcome-prompts button {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
  min-height: 72px;
  padding: 14px 16px;
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-md);
  background: var(--gl-bg-surface);
  text-align: left;
  cursor: pointer;
  font-family: inherit;
  transition:
    transform var(--gl-duration-fast) var(--gl-ease),
    border-color var(--gl-duration-fast) var(--gl-ease),
    box-shadow var(--gl-duration-fast) var(--gl-ease);
}

.welcome-prompts button:hover:not(:disabled) {
  transform: translateY(-2px);
  border-color: var(--gl-brand);
  box-shadow: var(--gl-shadow-sm);
}

.welcome-prompts button:focus-visible {
  outline: 2px solid var(--gl-brand);
  outline-offset: 2px;
}

.welcome-prompts button:disabled {
  opacity: 0.5;
  cursor: default;
}

.prompt-icon {
  flex-shrink: 0;
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: var(--gl-radius-sm);
  background: var(--gl-brand-soft);
  color: var(--gl-brand-strong);
}

.prompt-icon svg {
  width: 18px;
  height: 18px;
}

.prompt-copy {
  min-width: 0;
}

.welcome-prompts strong {
  display: block;
  font-size: 13px;
  color: var(--gl-text-primary);
  font-weight: 650;
}

.welcome-prompts small {
  display: block;
  font-size: 12px;
  color: var(--gl-text-muted);
  line-height: 1.5;
  margin-top: 2px;
}

.prompt-arrow {
  margin-left: auto;
  color: var(--gl-text-faint);
  font-size: 14px;
}

.welcome-boundary {
  font-size: 12px;
  color: var(--gl-text-muted);
  margin: 0;
}

@media (max-width: 768px) {
  .gilo-welcome {
    padding: 16px 8px;
  }

  .gilo-welcome h2 {
    font-size: 22px;
  }

  .welcome-prompts {
    gap: 8px;
    margin-top: 18px;
  }

  .welcome-prompts button {
    min-height: 68px;
    padding: 12px;
    gap: 8px;
  }

  .prompt-icon {
    width: 28px;
    height: 28px;
  }

  .prompt-arrow {
    display: none;
  }
}

@media (max-width: 360px) {
  .welcome-prompts {
    grid-template-columns: 1fr;
  }
}
</style>
