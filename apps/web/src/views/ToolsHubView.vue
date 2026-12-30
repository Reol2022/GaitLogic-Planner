<template>
  <div class="page-stack gl-tools-hub gl-page-enter">
    <PageHeader
      title="训练工具箱"
      subtitle="高频训练工具集中入口。"
    />

    <section aria-label="核心工具">
      <div class="gl-tools-section-head">
        <h2>核心工具</h2>
      </div>
      <div class="gl-core-grid">
        <router-link
          v-for="item in coreTools"
          :key="item.path"
          :to="item.path"
          class="gl-core-link"
        >
          <TrainingCard clickable class="gl-core-card">
            <span class="gl-core-icon">
              <AppIcon :name="item.icon" :size="20" color="var(--a)" />
            </span>
            <div class="gl-core-copy">
              <h3>{{ item.title }}</h3>
              <p>{{ item.desc }}</p>
            </div>
          </TrainingCard>
        </router-link>
      </div>
    </section>

    <section class="gl-more-section" aria-label="更多工具与配置">
      <div class="gl-tools-section-head">
        <h2>更多工具与配置</h2>
      </div>
      <div class="gl-more-grid">
        <router-link
          v-for="item in moreTools"
          :key="item.path"
          :to="item.path"
          class="gl-more-item"
        >
          <span class="gl-more-icon">
            <AppIcon :name="item.icon" :size="17" />
          </span>
          <span class="gl-more-copy">
            <strong>{{ item.title }}</strong>
            <small>{{ item.desc }}</small>
          </span>
          <AppIcon name="right" :size="14" color="var(--dim)" class="gl-more-arrow" />
        </router-link>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { AppIcon, TrainingCard, type IconName } from '@/design-system'

interface CoreToolItem {
  path: string
  title: string
  desc: string
  icon: IconName
}

interface SecondaryToolItem {
  path: string
  title: string
  desc: string
  icon: IconName
}

const coreTools: CoreToolItem[] = [
  {
    path: '/ai-plan',
    title: 'AI 制定计划',
    desc: '智能生成周期课表草稿',
    icon: 'spark',
  },
  {
    path: '/training-readiness',
    title: '负荷与恢复',
    desc: '负荷变化与恢复打卡',
    icon: 'pulse',
  },
  {
    path: '/pace-calculator',
    title: '配速计算器',
    desc: 'VDOT 与七档配速换算',
    icon: 'gauge',
  },
  {
    path: '/data-management',
    title: '数据管理',
    desc: '课表导入与记录管理',
    icon: 'file',
  },
]

const moreTools: SecondaryToolItem[] = [
  { path: '/runner-state', title: '训练状态', desc: '跑量趋势、执行度与压力信号', icon: 'chart' },
  { path: '/pace-rules', title: '配速规则', desc: '维护个人默认训练配速区间', icon: 'sliders' },
  { path: '/data-sync', title: '设备与同步', desc: '连接运动手表平台自动同步', icon: 'watch' },
  { path: '/adaptive-weekly-review', title: '每周复盘与自适应调整', desc: '复盘本周完成度并审阅下周调整提案', icon: 'cycle' },
  { path: '/cycles', title: '训练周期管理', desc: '管理进行中、草稿与归档训练周期', icon: 'cal' },
]
</script>

<style scoped>
.gl-tools-hub {
  gap: 20px;
}

.gl-tools-section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 10px;
  padding: 0 2px;
}

.gl-tools-section-head h2 {
  margin: 0;
  font-size: 14.5px;
  font-weight: 720;
  color: var(--ink);
}

.gl-core-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.gl-core-link {
  display: block;
  text-decoration: none;
  color: inherit;
  min-width: 0;
  border-radius: var(--radius-lg);
}

.gl-core-card {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 18px;
  transition: transform var(--dur-fast) var(--curve), border-color var(--dur-fast) ease, box-shadow var(--dur-fast) var(--curve);
}

.gl-core-link:hover .gl-core-card {
  transform: translateY(-2px);
  border-color: color-mix(in srgb, var(--vivid) 36%, var(--edge));
}

.gl-core-link:active .gl-core-card {
  transform: scale(var(--press-scale-card, 0.985));
}

.gl-core-icon {
  display: grid;
  width: 38px;
  height: 38px;
  place-items: center;
  border-radius: 11px;
  background: var(--soft);
  border: 1px solid color-mix(in srgb, var(--vivid) 22%, var(--edge));
  flex-shrink: 0;
}

.gl-core-copy {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.gl-core-card h3 {
  margin: 0;
  font-size: 15.5px;
  font-weight: 720;
  line-height: 1.3;
  color: var(--ink);
}

.gl-core-card p {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.45;
  color: var(--mut);
}

.gl-more-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.gl-more-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border-radius: var(--radius-md);
  border: 1px solid var(--edge);
  background: var(--paper);
  box-shadow: var(--sh);
  text-decoration: none;
  color: var(--ink);
  transition: border-color var(--dur-fast) ease, background-color var(--dur-fast) ease, transform var(--dur-instant) var(--curve);
}

.gl-more-item:hover {
  border-color: color-mix(in srgb, var(--vivid) 30%, var(--edge));
  background: var(--subtle);
}

.gl-more-item:active {
  transform: scale(0.99);
}

.gl-more-icon {
  display: grid;
  width: 34px;
  height: 34px;
  flex-shrink: 0;
  place-items: center;
  border-radius: 10px;
  background: var(--wash);
  color: var(--mut);
}

.gl-more-copy {
  display: grid;
  gap: 2px;
  min-width: 0;
  flex: 1;
}

.gl-more-copy strong {
  font-size: 13.5px;
  font-weight: 650;
  color: var(--ink);
}

.gl-more-copy small {
  font-size: 12px;
  color: var(--mut);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.gl-more-arrow {
  flex-shrink: 0;
}

@media (max-width: 1023px) {
  .gl-core-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }
}

@media (max-width: 768px) {
  .gl-core-grid {
    gap: 10px;
  }

  .gl-core-card {
    padding: 14px;
    gap: 10px;
    border-radius: var(--radius-md);
  }

  .gl-core-icon {
    width: 34px;
    height: 34px;
    border-radius: 10px;
  }

  .gl-core-card h3 {
    font-size: 14.5px;
  }

  .gl-core-card p {
    font-size: 12px;
  }

  .gl-more-grid {
    grid-template-columns: 1fr;
    gap: 8px;
  }
}

@media (max-width: 359px) {
  .gl-core-card {
    padding: 12px 11px;
  }

  .gl-core-card h3 {
    font-size: 13.5px;
  }

  .gl-core-card p {
    font-size: 11px;
  }
}
</style>
