<template>
  <div class="page-stack gl-tools-hub gl-page-enter">
    <PageHeader
      title="训练工具箱"
      subtitle="高频训练工具集中入口，按使用频率分层展示。"
    />

    <section aria-label="核心工具">
      <div class="gl-tools-section-head">
        <h2>核心工具</h2>
        <span>常用 4 项</span>
      </div>
      <div class="gl-core-grid">
        <router-link
          v-for="item in coreTools"
          :key="item.path"
          :to="item.path"
          class="gl-core-link"
        >
          <TrainingCard interactive class="gl-core-card">
            <div class="gl-core-card__top">
              <span class="gl-core-icon">
                <AppIcon :name="item.icon" :size="20" color="var(--a)" />
              </span>
              <span class="gl-core-tag">{{ item.tag }}</span>
            </div>
            <h3>{{ item.title }}</h3>
            <p>{{ item.desc }}</p>
            <span class="gl-core-cta">
              打开工具 <AppIcon name="right" :size="13" />
            </span>
          </TrainingCard>
        </router-link>
      </div>
    </section>

    <section class="gl-more-section" aria-label="更多工具与配置">
      <div class="gl-tools-section-head">
        <h2>更多工具与配置</h2>
        <span>按需使用</span>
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
  tag: string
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
    tag: '智能规划',
    desc: '按目标赛事与近期跑量生成个性化周期课表草稿，预览确认后再启用。',
    icon: 'spark',
  },
  {
    path: '/training-readiness',
    title: '负荷与恢复',
    tag: '每日状态',
    desc: '查看 sRPE 负荷变化、30 秒恢复打卡与当前训练准备度评估。',
    icon: 'pulse',
  },
  {
    path: '/pace-calculator',
    title: '配速计算器',
    tag: 'VDOT',
    desc: '输入比赛成绩实时推算 REC / E / M / T1 / T2 / I / R 七档配速区间。',
    icon: 'gauge',
  },
  {
    path: '/data-management',
    title: '数据与导入导出',
    tag: '表格导入',
    desc: 'Excel / CSV 标准课表导入、训练记录补录与历史导入记录查看。',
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
  margin-bottom: 12px;
  padding: 0 2px;
}

.gl-tools-section-head h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 720;
  color: var(--ink);
}

.gl-tools-section-head span {
  font-size: 12px;
  color: var(--dim);
}

.gl-core-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.gl-core-link {
  display: block;
  text-decoration: none;
  color: inherit;
  min-width: 0;
}

.gl-core-card {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 20px;
  transition: transform var(--dur-fast) var(--curve), border-color var(--dur-fast) ease;
}

.gl-core-link:hover .gl-core-card {
  transform: translateY(-2px);
  border-color: color-mix(in srgb, var(--vivid) 36%, var(--edge));
}

.gl-core-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.gl-core-icon {
  display: grid;
  width: 40px;
  height: 40px;
  place-items: center;
  border-radius: 12px;
  background: var(--soft);
  border: 1px solid color-mix(in srgb, var(--vivid) 22%, var(--edge));
}

.gl-core-tag {
  padding: 3px 9px;
  border-radius: var(--radius-xs);
  background: var(--wash);
  color: var(--mut);
  font-size: 11.5px;
  font-weight: 650;
}

.gl-core-card h3 {
  margin: 4px 0 0;
  font-size: 17px;
  font-weight: 720;
  color: var(--ink);
}

.gl-core-card p {
  margin: 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--mut);
  flex: 1;
}

.gl-core-cta {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 4px;
  font-size: 12.5px;
  font-weight: 680;
  color: var(--a);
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
  padding: 13px 15px;
  border-radius: var(--radius-md);
  border: 1px solid var(--edge);
  background: var(--paper);
  box-shadow: var(--sh);
  text-decoration: none;
  color: var(--ink);
  transition: border-color var(--dur-fast) ease, background-color var(--dur-fast) ease;
}

.gl-more-item:hover {
  border-color: color-mix(in srgb, var(--vivid) 30%, var(--edge));
  background: var(--subtle);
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

@media (max-width: 768px) {
  .gl-core-grid,
  .gl-more-grid {
    grid-template-columns: 1fr;
  }

  .gl-core-card {
    padding: 16px;
  }
}
</style>
