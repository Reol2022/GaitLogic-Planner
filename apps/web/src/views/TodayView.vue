<template>
  <div class="gl-today gl-page-enter">
    <!-- Top Workspace Row -->
    <header class="gl-today-head">
      <div class="gl-today-head__info">
        <h2 class="gl-today-date">{{ formattedDateTitle }}</h2>
        <span v-if="activeCycle" class="gl-badge">{{ activeCycle.name }}</span>
        <span v-else-if="!loadingCycles && showOnboarding" class="gl-badge">首次使用</span>
      </div>

      <div class="gl-today-head__controls">
        <label class="gl-date-pill gl-glass gl-glass--frosted" aria-label="切换日期">
          <AppIcon name="cal" :size="14" color="var(--mut)" />
          <input v-model="today" type="date" class="gl-date-input" @change="load" />
        </label>
        <button
          type="button"
          class="gl-icon-pill gl-glass gl-glass--frosted"
          :disabled="loading"
          aria-label="刷新今日数据"
          title="刷新"
          @click="load"
        >
          <AppIcon name="refresh" :size="15" :class="{ 'gl-spin': loading }" />
        </button>
      </div>
    </header>

    <!-- Actionable Proposal / Pending Notice Strip -->
    <button
      v-if="dashboardTasks.length > 0 && !showOnboarding"
      type="button"
      class="gl-notice-strip"
      @click="router.push('/todos')"
    >
      <span class="gl-notice-strip__left">
        <AppIcon name="bell" :size="16" color="var(--warn)" />
        <strong>{{ dashboardTasks.length }} 项待处理事项</strong>
        <span class="gl-notice-strip__sub">{{ dashboardTasks[0]?.description || '请及时查看并确认' }}</span>
      </span>
      <span class="gl-notice-strip__cta">去查看 <AppIcon name="arrow" :size="14" /></span>
    </button>

    <!-- Warning Banners (Readiness / Rules) -->
    <div v-if="loadError" class="gl-alert-bar gl-alert-bar--err" role="alert">
      <AppIcon name="alert" :size="16" />
      <span>{{ loadError }}</span>
      <button type="button" class="gl-link-btn" @click="load">重试</button>
    </div>

    <div v-if="readinessNeedsAttention" class="gl-alert-bar gl-alert-bar--warn">
      <AppIcon name="pulse" :size="16" />
      <span><strong>{{ readinessStatusText }}：</strong>{{ readinessReasonText }}</span>
    </div>

    <div
      v-for="warning in importantRuleWarnings"
      :key="warning.rule_code"
      class="gl-alert-bar gl-alert-bar--warn"
    >
      <AppIcon name="alert" :size="16" />
      <span>{{ warning.explanation }}</span>
    </div>

    <!-- Lifecycle Onboarding Hero -->
    <TrainingCard v-if="showOnboarding" variant="hero" show-track class="gl-lifecycle-card">
      <span class="gl-badge gl-badge--accent">欢迎使用 GaitLogic</span>
      <h3 class="gl-lifecycle-title">开始你的第一个训练计划</h3>
      <p class="gl-sub">
        还没有创建训练周期。可以从目标赛事生成 AI 课表草稿，或导入现有 Excel/CSV 课表，先预览确认再应用为正式计划。
      </p>
      <div class="gl-btn-row">
        <button type="button" class="gl-btn-primary" @click="router.push('/ai-plan')">
          <AppIcon name="spark" :size="15" />
          <span>AI 制定计划</span>
        </button>
        <button type="button" class="gl-btn-secondary" @click="router.push('/plan-imports')">导入现有课表</button>
        <button type="button" class="gl-btn-ghost" @click="router.push('/welcome')">查看完整引导 ›</button>
      </div>
    </TrainingCard>

    <TrainingCard v-else-if="showCompletedCycle" variant="tinted" class="gl-lifecycle-card">
      <span class="gl-badge">训练周期已完成</span>
      <h3 class="gl-lifecycle-title">{{ lifecycle?.latest_completed_cycle?.name || '上一训练周期' }} 已顺利收官</h3>
      <p class="gl-sub">历史训练记录完整保留。创建或启用下一周期后，今日计划将自动恢复。</p>
      <div class="gl-btn-row">
        <button type="button" class="gl-btn-primary" @click="router.push('/cycles')">管理训练周期</button>
        <button type="button" class="gl-btn-secondary" @click="router.push('/ai-plan')">制定下一周期</button>
      </div>
    </TrainingCard>

    <TrainingCard v-else-if="showNoActiveCycle" variant="tinted" class="gl-lifecycle-card">
      <span class="gl-badge">当前无进行中周期</span>
      <h3 class="gl-lifecycle-title">选择要执行的训练周期</h3>
      <p class="gl-sub">你也可以先同步设备或手动记录单次跑步，不必提前建计划。</p>
      <div class="gl-btn-row">
        <button type="button" class="gl-btn-primary" @click="router.push('/cycles')">去启用周期</button>
        <button type="button" class="gl-btn-secondary" @click="router.push('/data-management')">导入或记录训练</button>
      </div>
    </TrainingCard>

    <!-- Unified First-Load Skeleton (mirrors final 3-column bento layout) -->
    <div v-if="loading && !hasLoadedOnce" class="gl-bento" aria-label="正在加载今日工作台" aria-busy="true">
      <div class="gl-bento-col gl-bento-col--left">
        <TrainingCard class="gl-area-week">
          <div class="gl-skel-head">
            <span class="gl-skeleton" style="height: 18px; width: 46%" />
            <span class="gl-skeleton" style="height: 14px; width: 24%" />
          </div>
          <div class="gl-week-summary">
            <div style="flex: 1">
              <span class="gl-skeleton" style="display: block; height: 38px; width: 52%; margin-bottom: 8px" />
              <span class="gl-skeleton" style="display: block; height: 14px; width: 68%" />
            </div>
            <span class="gl-skeleton" style="width: 66px; height: 66px; border-radius: 50%; flex-shrink: 0" />
          </div>
          <div class="gl-week-bars" style="margin-top: 16px">
            <span v-for="n in 7" :key="n" class="gl-skeleton" style="height: 62px; border-radius: 6px" />
          </div>
        </TrainingCard>

        <TrainingCard class="gl-area-recovery">
          <div class="gl-skel-head">
            <span class="gl-skeleton" style="height: 18px; width: 52%" />
            <span class="gl-skeleton" style="height: 20px; width: 22%; border-radius: 999px" />
          </div>
          <div class="gl-stats-3" style="gap: 10px; margin-top: 12px">
            <span v-for="n in 3" :key="n" class="gl-skeleton" style="height: 40px" />
          </div>
          <span class="gl-skeleton" style="display: block; height: 14px; width: 88%; margin-top: 12px" />
        </TrainingCard>
      </div>

      <div class="gl-bento-col gl-bento-col--main">
        <TrainingCard variant="hero" class="gl-area-main">
          <div class="gl-skel-head">
            <span class="gl-skeleton" style="height: 22px; width: 42%" />
            <span class="gl-skeleton" style="height: 22px; width: 18%; border-radius: 999px" />
          </div>
          <span class="gl-skeleton" style="display: block; height: 58px; width: 46%; margin: 14px 0 18px" />
          <div class="gl-stats-3" style="gap: 12px; padding-bottom: 14px">
            <span v-for="n in 3" :key="n" class="gl-skeleton" style="height: 42px" />
          </div>
          <div class="gl-btn-row" style="padding-top: 14px; border-top: 1px solid var(--rule)">
            <span class="gl-skeleton" style="height: 34px; width: 96px; border-radius: 10px" />
            <span class="gl-skeleton" style="height: 34px; width: 92px; border-radius: 10px" />
          </div>
        </TrainingCard>

        <TrainingCard class="gl-area-feedback">
          <div class="gl-skel-head">
            <span class="gl-skeleton" style="height: 18px; width: 48%" />
            <span class="gl-skeleton" style="height: 16px; width: 22%" />
          </div>
          <span class="gl-skeleton" style="display: block; height: 36px; width: 100%; margin-top: 10px" />
        </TrainingCard>
      </div>

      <div class="gl-bento-col gl-bento-col--right">
        <TrainingCard variant="tinted" class="gl-area-coach">
          <div class="gl-skel-head">
            <span class="gl-skeleton" style="height: 18px; width: 40%" />
            <span class="gl-skeleton" style="height: 14px; width: 22%" />
          </div>
          <span class="gl-skeleton" style="display: block; height: 14px; width: 96%; margin-bottom: 8px" />
          <span class="gl-skeleton" style="display: block; height: 14px; width: 78%; margin-bottom: 14px" />
          <span class="gl-skeleton" style="display: block; height: 38px; width: 100%; border-radius: 12px" />
        </TrainingCard>

        <TrainingCard class="gl-area-upcoming">
          <div class="gl-skel-head">
            <span class="gl-skeleton" style="height: 18px; width: 36%" />
            <span class="gl-skeleton" style="height: 14px; width: 16%" />
          </div>
          <span v-for="n in 3" :key="n" class="gl-skeleton" style="display: block; height: 38px; margin-top: 8px" />
        </TrainingCard>

        <TrainingCard class="gl-area-sync">
          <span class="gl-skeleton" style="display: block; height: 22px; width: 100%" />
        </TrainingCard>
      </div>
    </div>

    <!-- Main V7.1 Responsive Bento Grid -->
    <div v-else class="gl-bento" :class="{ 'is-linked': coachHovered, 'is-refreshing': loading }">
      <!-- Column 1: Natural Week + Recovery/Readiness -->
      <div class="gl-bento-col gl-bento-col--left">
        <!-- Natural Week Card -->
        <TrainingCard class="gl-area-week">
          <div class="gl-card-head">
            <span class="gl-card-title">
              <AppIcon name="chart" :size="16" color="var(--icon-accent)" />
              <strong>本周训练（自然周）</strong>
            </span>
            <button type="button" class="gl-link-btn" @click="router.push('/training-calendar')">
              {{ weekRangeLabel }} <AppIcon name="right" :size="13" />
            </button>
          </div>

          <div class="gl-week-summary">
            <div>
              <MetricDisplay :value="weekActualKm" :decimals="1" size="lg" unit="km" />
              <div class="gl-meta-line">
                <span v-if="weekPlannedKm > 0">计划 {{ weekPlannedKm.toFixed(1) }} km · 完成 {{ weekCompletionPct }}%</span>
                <span v-else>本周暂无排定里程</span>
              </div>
            </div>

            <div class="gl-ring-box" aria-hidden="true">
              <svg viewBox="0 0 100 100" width="66" height="66">
                <circle cx="50" cy="50" r="40" fill="none" stroke="var(--rule)" stroke-width="10" />
                <circle
                  v-if="weekCompletionPct > 0"
                  cx="50"
                  cy="50"
                  r="40"
                  fill="none"
                  stroke="var(--vivid)"
                  stroke-width="10"
                  stroke-linecap="round"
                  transform="rotate(-90 50 50)"
                  :stroke-dasharray="`${(weekCompletionPct / 100) * 251.3} 252`"
                  class="gl-ring-arc"
                />
              </svg>
              <span class="gl-ring-text gl-num">{{ weekCompletionPct }}%</span>
            </div>
          </div>

          <div class="gl-week-bars" role="group" aria-label="本周每日训练分布">
            <button
              v-for="(day, idx) in weekDays"
              :key="day.date"
              type="button"
              class="gl-wbar"
              :class="{ 'is-today': day.date === today, 'is-future': day.isFuture, 'is-active': selectedWeekDayIndex === idx }"
              :aria-pressed="selectedWeekDayIndex === idx"
              @click="selectedWeekDayIndex = selectedWeekDayIndex === idx ? -1 : idx"
            >
              <span class="gl-wbar__track">
                <i
                  class="gl-wbar__fill"
                  :class="{ 'is-actual': day.actualKm > 0, 'is-plan': day.actualKm === 0 && day.plannedKm > 0 }"
                  :style="{ height: `${dayBarHeightPct(day)}%` }"
                />
              </span>
              <span class="gl-wbar__label">{{ day.weekday }}</span>
            </button>
          </div>

          <div v-if="pickedWeekDay" class="gl-week-detail">
            <strong>周{{ pickedWeekDay.weekday }} · {{ pickedWeekDay.title }}</strong>
            <span class="gl-num gl-accent">
              {{ pickedWeekDay.actualKm > 0 ? `${pickedWeekDay.actualKm.toFixed(1)} km (实际)` : pickedWeekDay.plannedKm > 0 ? `${pickedWeekDay.plannedKm.toFixed(1)} km (计划)` : '未排课' }}
            </span>
          </div>
        </TrainingCard>

        <!-- Recovery & Readiness Card -->
        <TrainingCard class="gl-area-recovery">
          <div class="gl-card-head">
            <span class="gl-card-title">
              <AppIcon name="pulse" :size="16" color="var(--icon-accent)" />
              <strong>恢复与训练准备度</strong>
            </span>
            <span v-if="readinessAvailable" class="gl-badge" :class="readinessBadgeClass">{{ readinessStatusText }}</span>
            <button v-else type="button" class="gl-link-btn" @click="router.push('/training-readiness')">记录 ›</button>
          </div>

          <template v-if="readinessAvailable">
            <div class="gl-stats-3">
              <div>
                <small>数据质量</small>
                <strong>{{ readinessQualityText }}</strong>
              </div>
              <div>
                <small>7日负荷变化</small>
                <strong>{{ readinessLoadChangeText }}</strong>
              </div>
              <div>
                <small>恢复打卡</small>
                <strong>{{ todayReadiness?.recovery_checkin_completed ? '已完成' : '未完成' }}</strong>
              </div>
            </div>
            <p class="gl-sub gl-mt-2">{{ readinessReasonText }}</p>
            <div class="gl-card-foot">
              <button
                v-if="!todayReadiness?.recovery_checkin_completed"
                type="button"
                class="gl-link-btn gl-accent"
                @click="router.push('/training-readiness')"
              >
                填写恢复状态 <AppIcon name="right" :size="13" />
              </button>
              <button
                v-else
                type="button"
                class="gl-link-btn"
                @click="router.push('/training-readiness')"
              >
                查看恢复趋势 <AppIcon name="right" :size="13" />
              </button>
            </div>
          </template>

          <template v-else>
            <p class="gl-sub gl-mt-2">
              {{ readinessMessage || '今日暂未记录睡眠、静息心率或主观疲劳状态。系统不会根据缺失数据推测恢复结论。' }}
            </p>
            <div class="gl-card-foot">
              <button type="button" class="gl-btn-secondary gl-btn-sm" @click="router.push('/training-readiness')">填写恢复打卡</button>
            </div>
          </template>

          <!-- Collapsible Scientific Rule Evaluation -->
          <div v-if="todayRuleEvaluation && !showOnboarding" class="gl-rule-accordion">
            <button
              type="button"
              class="gl-acc-trigger"
              :aria-expanded="rulesExpanded"
              @click="rulesExpanded = !rulesExpanded"
            >
              <span>科学规则评估 · {{ ruleStatusText }}</span>
              <AppIcon name="down" :size="14" class="gl-chev" :class="{ 'is-open': rulesExpanded }" />
            </button>
            <div class="gl-accordion-body" :class="{ 'is-open': rulesExpanded }">
              <div class="gl-accordion-inner">
                <p class="gl-sub gl-mt-1">{{ todayRuleEvaluation.message }}</p>
                <small class="gl-muted-block">{{ ruleDataLimitedText }} · 命中规则 {{ todayRuleEvaluation.evaluation.matched_rules.length }}</small>
                <div v-for="rule in todayRuleEvaluation.evaluation.matched_rules" :key="rule.rule_code" class="gl-rule-row">
                  <strong>{{ rule.rule_code }} · {{ severityLabel(rule.severity) }}</strong>
                  <p>{{ rule.explanation }}</p>
                </div>
                <div class="gl-btn-row gl-mt-2">
                  <button type="button" class="gl-btn-ghost gl-btn-sm" :disabled="ruleEvaluationLoading" @click="recalculateRuleEvaluation">重新评估</button>
                </div>
              </div>
            </div>
          </div>
        </TrainingCard>
      </div>

      <!-- Column 2: Hero Today Training + Session RPE -->
      <div class="gl-bento-col gl-bento-col--main">
        <TrainingCard variant="hero" show-track :linked="coachHovered" class="gl-area-main">
          <div class="gl-card-head">
            <span class="gl-card-title">
              <strong class="gl-hero-kicker">{{ primaryHeroCaption }}</strong>
            </span>
            <span class="gl-badge" :class="heroStatusBadge.cls">{{ heroStatusBadge.label }}</span>
          </div>

          <template v-if="workouts.length > 0">
            <div class="gl-hero-distance">
              <MetricDisplay
                :value="heroDistanceKm"
                :decimals="heroHasActual ? 2 : 1"
                size="xl"
                accent
                italic
                unit="km"
              />
            </div>

            <template v-if="workouts.length === 1">
              <div class="gl-stats-3 gl-hero-stats">
                <div>
                  <small>目标配速</small>
                  <strong>{{ workouts[0].target_pace_text || '—' }}</strong>
                </div>
                <div>
                  <small>实际用时</small>
                  <strong>{{ formatDuration(workouts[0].workout_log?.actual_duration_seconds) }}</strong>
                </div>
                <div>
                  <small>平均心率</small>
                  <strong>{{ workouts[0].workout_log?.avg_heart_rate ? `${workouts[0].workout_log.avg_heart_rate} bpm` : '—' }}</strong>
                </div>
              </div>

              <div class="gl-hero-single-foot">
                <div class="gl-session-tags">
                  <TrainingTypeBadge v-if="workouts[0].main_type_normalized" :type="workouts[0].main_type_normalized" />
                  <small v-if="heroHasActual && workouts[0].planned_distance_km != null" class="gl-session-meta">
                    计划 {{ workouts[0].planned_distance_km }} km
                  </small>
                </div>

                <div class="gl-session-actions">
                  <button type="button" class="gl-btn-primary gl-btn-sm" @click="openQuickCheckin(workouts[0], 'completed_normal')">
                    {{ workouts[0].workout_log ? '更新打卡' : '按计划完成' }}
                  </button>
                  <button type="button" class="gl-btn-secondary gl-btn-sm" @click="openQuickCheckin(workouts[0], 'completed_adjusted')">按调整完成</button>
                  <button type="button" class="gl-btn-ghost gl-btn-sm" @click="goLog(workouts[0].id)">完整日志 ›</button>
                </div>
              </div>
            </template>

            <!-- Multi-session Cards (no heavy nested shadows) -->
            <div v-else class="gl-session-list">
              <article v-for="(row, idx) in workouts" :key="row.id" class="gl-session-item">
                <div class="gl-session-item__main">
                  <div class="gl-session-tags">
                    <span class="gl-badge">堂次 {{ idx + 1 }}</span>
                    <TrainingTypeBadge v-if="row.main_type_normalized" :type="row.main_type_normalized" />
                    <span class="gl-badge" :class="workoutBadgeClass(row.workout_log?.status_normalized)">
                      {{ labelFor(statusOptions, row.workout_log?.status_normalized) }}
                    </span>
                  </div>
                  <h3 class="gl-session-title">{{ row.planned_content }}</h3>
                  <small class="gl-session-meta">
                    计划 {{ row.planned_distance_km == null ? '未设置' : `${row.planned_distance_km} km` }}
                    <template v-if="row.target_pace_text"> · {{ row.target_pace_text }}</template>
                    <template v-if="row.workout_log?.actual_distance_km != null"> · 实际 {{ row.workout_log.actual_distance_km }} km</template>
                  </small>
                </div>

                <div class="gl-session-actions">
                  <button type="button" class="gl-btn-primary gl-btn-sm" @click="openQuickCheckin(row, 'completed_normal')">
                    {{ row.workout_log ? '更新打卡' : '按计划完成' }}
                  </button>
                  <button type="button" class="gl-btn-secondary gl-btn-sm" @click="openQuickCheckin(row, 'completed_adjusted')">按调整完成</button>
                  <button type="button" class="gl-btn-ghost gl-btn-sm" @click="goLog(row.id)">完整日志 ›</button>
                </div>
              </article>
            </div>
          </template>

          <template v-else>
            <div class="gl-empty-hero">
              <h3 class="gl-empty-title">所选日期暂无训练课表</h3>
              <p class="gl-sub">
                {{ showOnboarding ? '创建或导入训练计划后，每日任务将自动呈现于此。' : '未排课不代表休息日，也不代表当天没有实际跑步活动。' }}
              </p>
              <div class="gl-btn-row gl-mt-3">
                <button v-if="connectedDataSources > 0" type="button" class="gl-btn-primary" :disabled="syncingLatest" @click="syncLatestActivity">
                  <AppIcon name="cycle" :size="15" :class="{ 'gl-spin': syncingLatest }" />
                  <span>同步最新活动</span>
                </button>
                <button v-else type="button" class="gl-btn-secondary" @click="router.push('/data-management')">导入或记录训练</button>
                <button type="button" class="gl-btn-ghost" @click="router.push('/training-calendar')">打开训练日历 ›</button>
              </div>
            </div>
          </template>
        </TrainingCard>

        <!-- Quick Session RPE Bar -->
        <TrainingCard v-if="workouts.length > 0" class="gl-area-feedback" :linked="coachHovered">
          <div class="gl-card-head">
            <span class="gl-card-title"><strong>训练反馈 (Session RPE)</strong></span>
            <span v-if="workouts[0].workout_log?.rpe != null" class="gl-badge" :class="{ 'gl-badge--warn': workouts[0].workout_log.rpe >= 8 }">
              当前 RPE {{ workouts[0].workout_log.rpe }}/10
            </span>
            <small v-else>点击快速填入并打开打卡面板</small>
          </div>
          <div class="gl-rpe-bar" role="group" aria-label="快速评定 RPE 1 到 10">
            <button
              v-for="score in 10"
              :key="score"
              type="button"
              class="gl-rpe-btn"
              :class="{ 'is-selected': workouts[0].workout_log?.rpe === score }"
              :aria-pressed="workouts[0].workout_log?.rpe === score"
              @click="quickSetRpe(workouts[0], score)"
            >
              {{ score }}
            </button>
          </div>
        </TrainingCard>
      </div>

      <!-- Column 3: Gilo Coach Card + Upcoming Sessions -->
      <div class="gl-bento-col gl-bento-col--right">
        <TrainingCard
          variant="tinted"
          :linked="coachHovered"
          class="gl-area-coach"
          @mouseenter="coachHovered = true"
          @mouseleave="coachHovered = false"
        >
          <div class="gl-card-head">
            <span class="gl-card-title">
              <AppIcon name="gilo" :size="19" color="var(--icon-accent)" />
              <strong>Gilo 洛教练</strong>
            </span>
            <button type="button" class="gl-link-btn" @click="router.push(coachEntry('today', today))">
              进入对话 <AppIcon name="right" :size="13" />
            </button>
          </div>

          <p class="gl-coach-copy">{{ coachSummaryCopy }}</p>

          <div class="gl-kv-list">
            <div class="gl-kv-row">
              <span>评估依据</span>
              <strong>{{ todayRuleEvaluation ? ruleStatusText : '待评估' }}</strong>
            </div>
          </div>

          <button type="button" class="gl-btn-primary gl-w-full gl-mt-3" @click="router.push(coachEntry('today', today))">
            带着今日问题问 Gilo <AppIcon name="arrow" :size="15" />
          </button>
        </TrainingCard>

        <!-- Upcoming Planned Sessions -->
        <TrainingCard class="gl-area-upcoming">
          <div class="gl-card-head">
            <span class="gl-card-title"><strong>接下来安排</strong></span>
            <button type="button" class="gl-link-btn" @click="router.push('/training-calendar')">
              日历 <AppIcon name="right" :size="13" />
            </button>
          </div>

          <div v-if="upcomingWorkouts.length" class="gl-kv-list">
            <button
              v-for="item in upcomingWorkouts"
              :key="item.id"
              type="button"
              class="gl-upcoming-row"
              @click="goLog(item.id)"
            >
              <div>
                <small>{{ item.workout_date }}</small>
                <strong>{{ item.planned_content }}</strong>
              </div>
              <span class="gl-badge">{{ item.planned_distance_km != null ? `${item.planned_distance_km} km` : '查看' }}</span>
            </button>
          </div>
          <p v-else class="gl-sub gl-mt-2">未来 7 天暂无已排定的课表。</p>
        </TrainingCard>

        <!-- Device Sync Quick Strip -->
        <TrainingCard class="gl-area-sync gl-area-sync--compact">
          <div
            v-if="connectedDataSources > 0"
            class="gl-sync-strip gl-sync-row-interactive"
            role="button"
            tabindex="0"
            @click="router.push('/data-sync')"
            @keydown.enter.prevent="router.push('/data-sync')"
          >
            <span class="gl-sync-strip__left">
              <span class="gl-live-dot is-ok" />
              <span>已连接 {{ connectedDataSources }} 个数据源</span>
            </span>
            <button
              type="button"
              class="gl-btn-secondary gl-btn-sm"
              :disabled="syncingLatest"
              @click.stop="syncLatestActivity"
            >
              <AppIcon name="cycle" :size="13" :class="{ 'gl-spin': syncingLatest }" />
              <span>同步</span>
            </button>
          </div>
          <button
            v-else
            type="button"
            class="gl-sync-strip gl-sync-row-btn"
            @click="router.push('/data-sync')"
          >
            <span class="gl-sync-strip__left">
              <span class="gl-live-dot is-idle" />
              <span>未连接外部运动设备</span>
            </span>
            <span class="gl-sync-strip__cta">去连接 <AppIcon name="right" :size="13" /></span>
          </button>
        </TrainingCard>
      </div>
    </div>

    <!-- Quick Check-in: Dialog on Desktop, Gesture BottomSheet on Mobile -->
    <component
      :is="isDesktop ? Dialog : BottomSheet"
      v-model="quickDialogVisible"
      :title="quickWorkout ? `记录训练 · ${quickWorkout.planned_content}` : '快速打卡'"
    >
      <div class="gl-quick-form">
        <div class="gl-field-grid">
          <label class="gl-field">
            <span>完成状态</span>
            <select v-model="quickForm.status_normalized" class="gl-native-input">
              <option v-for="opt in statusOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
          </label>
          <label class="gl-field">
            <span>实际距离 (km)</span>
            <input v-model.number="quickForm.actual_distance_km" type="number" step="0.01" min="0" class="gl-native-input" />
          </label>
          <label class="gl-field">
            <span>实际时长 (HH:mm:ss)</span>
            <input v-model="quickDuration" type="text" placeholder="00:45:00" class="gl-native-input" />
            <small v-if="autoPaceText" class="gl-field-hint">自动估算均配：{{ autoPaceText }}</small>
          </label>
          <label class="gl-field">
            <span>平均心率 (bpm)</span>
            <input v-model.number="quickForm.avg_heart_rate" type="number" min="0" max="240" class="gl-native-input" />
          </label>
        </div>

        <div class="gl-field">
          <span>主观用力程度 (RPE {{ quickForm.rpe ?? '未评' }}/10)</span>
          <div class="gl-rpe-bar">
            <button
              v-for="score in 10"
              :key="score"
              type="button"
              class="gl-rpe-btn"
              :class="{ 'is-selected': quickForm.rpe === score }"
              @click="quickForm.rpe = score"
            >
              {{ score }}
            </button>
          </div>
        </div>

        <label class="gl-field">
          <span>一句感受</span>
          <textarea v-model="quickForm.review_note" rows="2" class="gl-native-input" placeholder="例如：整体轻松，后半程略热" />
        </label>
      </div>

      <template #footer>
        <button type="button" class="gl-btn-secondary" @click="quickDialogVisible = false">取消</button>
        <button type="button" class="gl-btn-primary" :disabled="savingQuick" @click="saveQuickCheckin">
          {{ savingQuick ? '保存中…' : '保存打卡' }}
        </button>
      </template>
    </component>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { formatDurationSeconds, formatLocalDateZh, isoDateOffset, mondayOfWeek } from '@gaitlogic/shared'
import { AppIcon, BottomSheet, Dialog, MetricDisplay, TrainingCard, useBreakpoints } from '@/design-system'
import { coachEntry, localDate } from '@/utils/coreExperience'
import TrainingTypeBadge from '@/components/common/TrainingTypeBadge.vue'
import { listPlannedWorkouts, listTodayWorkouts } from '@/api/plannedWorkouts'
import { getActiveTrainingCycle, listTrainingCycles } from '@/api/trainingCycles'
import { listTrainingBlocks } from '@/api/trainingBlocks'
import { updateWorkoutLog } from '@/api/workoutLogs'
import { getTodayReadiness, recalculateReadiness } from '@/api/trainingReadiness'
import { getTodayRuleEvaluation, recalculateTodayRuleEvaluation } from '@/api/ruleLoop'
import { trackUsageEvent } from '@/api/usageEvents'
import { startDataSync } from '@/api/dataSync'
import { getTodayDashboard } from '@/api/simplifiedWorkflow'
import type {
  PlannedWorkout,
  RuleLoopEvaluation,
  TaskItem,
  TrainingBlock,
  TrainingCycle,
  TrainingCycleLifecycle,
  TrainingReadinessToday,
  TrainingStatus,
  WorkoutLogPayload,
  WorkoutStatusNormalized,
} from '@/types/models'
import { labelFor, statusOptions } from '@/types/options'

const router = useRouter()
const { isDesktop } = useBreakpoints()

const today = ref(localDate())
const loadError = ref('')
const workouts = ref<PlannedWorkout[]>([])
const weekWorkouts = ref<PlannedWorkout[]>([])
const upcomingWorkouts = ref<PlannedWorkout[]>([])
const cycles = ref<TrainingCycle[]>([])
const activeCycle = ref<TrainingCycle | null>(null)
const lifecycle = ref<TrainingCycleLifecycle | null>(null)
const blocks = ref<TrainingBlock[]>([])
const loading = ref(false)
const hasLoadedOnce = ref(false)
const loadingCycles = ref(true)
const quickDialogVisible = ref(false)
const savingQuick = ref(false)
const quickWorkout = ref<PlannedWorkout | null>(null)
const quickForm = reactive<WorkoutLogPayload>(initialQuickForm())
const todayReadiness = ref<TrainingReadinessToday | null>(null)
const readinessMessage = ref('')
const dashboardTasks = ref<TaskItem[]>([])
const connectedDataSources = ref(0)
const firstConnectedProvider = ref<string | null>(null)
const syncingLatest = ref(false)
const todayRuleEvaluation = ref<RuleLoopEvaluation | null>(null)
const ruleEvaluationLoading = ref(false)
const rulesExpanded = ref(false)
const coachHovered = ref(false)
const selectedWeekDayIndex = ref(-1)

const formattedDateTitle = computed(() => formatLocalDateZh(today.value))
const readinessAvailable = computed(() => !!todayReadiness.value && !readinessMessage.value)
const showOnboarding = computed(() => !loadingCycles.value && cycles.value.length === 0)
const showCompletedCycle = computed(() => !loadingCycles.value && lifecycle.value?.state === 'completed' && !activeCycle.value)
const showNoActiveCycle = computed(() => !loadingCycles.value && cycles.value.length > 0 && !activeCycle.value && !showCompletedCycle.value)

const plannedTodayTotal = computed(() =>
  workouts.value.reduce((sum, w) => sum + Number(w.planned_distance_km || 0), 0),
)
const actualTodayTotal = computed(() =>
  workouts.value.reduce((sum, w) => sum + Number(w.workout_log?.actual_distance_km || 0), 0),
)
const heroHasActual = computed(() => workouts.value.some((w) => w.workout_log?.actual_distance_km != null))
const heroDistanceKm = computed(() => (heroHasActual.value ? actualTodayTotal.value : plannedTodayTotal.value))

const primaryHeroCaption = computed(() => {
  if (workouts.value.length === 0) return '今日安排'
  if (workouts.value.length > 1) return `今日 ${workouts.value.length} 堂训练`
  return workouts.value[0].planned_content || '今日训练'
})

const heroStatusBadge = computed(() => {
  if (workouts.value.length === 0) return { label: '无排课', cls: '' }
  const firstStatus = workouts.value[0].workout_log?.status_normalized
  if (firstStatus?.startsWith('completed')) return { label: '已完成', cls: '' }
  if (firstStatus === 'missed' || firstStatus === 'skipped') return { label: '未执行', cls: 'gl-badge--err' }
  if (firstStatus === 'rest' || firstStatus === 'rest_or_cancelled') return { label: '休息日', cls: '' }
  return { label: '待训练', cls: '' }
})

/* Natural Week Derived Data (Strictly real API rows) */
const weekdayLabels = ['一', '二', '三', '四', '五', '六', '日']
const weekStart = computed(() => mondayOfWeek(today.value))
const weekEnd = computed(() => isoDateOffset(weekStart.value, 6))
const weekRangeLabel = computed(
  () => `${weekStart.value.slice(5).replace('-', '.')}–${weekEnd.value.slice(5).replace('-', '.')}`,
)

const weekDays = computed(() =>
  weekdayLabels.map((weekday, idx) => {
    const date = isoDateOffset(weekStart.value, idx)
    const items = weekWorkouts.value.filter((w) => w.workout_date === date)
    const plannedKm = items.reduce((sum, w) => sum + Number(w.planned_distance_km || 0), 0)
    const actualKm = items.reduce((sum, w) => sum + Number(w.workout_log?.actual_distance_km || 0), 0)
    return {
      date,
      weekday,
      plannedKm,
      actualKm,
      isFuture: date > today.value,
      title: items[0]?.planned_content || '未排课',
    }
  }),
)

const weekMaxKm = computed(() =>
  Math.max(10, ...weekDays.value.map((d) => Math.max(d.actualKm, d.plannedKm))),
)
const weekActualKm = computed(() =>
  weekDays.value.reduce((sum, d) => sum + d.actualKm, 0),
)
const weekPlannedKm = computed(() =>
  weekDays.value.reduce((sum, d) => sum + d.plannedKm, 0),
)
const weekCompletionPct = computed(() =>
  weekPlannedKm.value > 0 ? Math.min(100, Math.round((weekActualKm.value / weekPlannedKm.value) * 100)) : 0,
)
const pickedWeekDay = computed(() =>
  selectedWeekDayIndex.value >= 0 ? weekDays.value[selectedWeekDayIndex.value] : null,
)

function dayBarHeightPct(day: { actualKm: number; plannedKm: number }) {
  const val = day.actualKm > 0 ? day.actualKm : day.plannedKm
  if (val <= 0) return 6
  return Math.max(10, Math.min(100, Math.round((val / weekMaxKm.value) * 100)))
}

/* Readiness & Rule Derived Labels */
const readinessStatusText = computed(() =>
  todayReadiness.value ? readinessStatusLabel(todayReadiness.value.assessment.status) : '数据不足',
)
const readinessBadgeClass = computed(() => {
  const st = todayReadiness.value?.assessment.status
  if (st === 'watch') return 'gl-badge--warn'
  if (st === 'reduce_load') return 'gl-badge--err'
  return ''
})
const readinessQualityText = computed(() => {
  const q = todayReadiness.value?.assessment.data_quality
  return q === 'high' ? '高' : q === 'medium' ? '中' : '低'
})
const readinessReasonText = computed(
  () => todayReadiness.value?.assessment.reasons_json?.[0] || '请按今日课表执行，并结合身体感受灵活调整。',
)
const readinessLoadChangeText = computed(() => {
  const raw = todayReadiness.value?.assessment.metrics_json?.load_change_percentage
  if (raw == null) return '—'
  const val = Number(raw)
  return Number.isFinite(val) ? `${val > 0 ? '+' : ''}${val.toFixed(1)}%` : '—'
})
const readinessNeedsAttention = computed(
  () => today.value === localDate() && !!todayReadiness.value && ['watch', 'reduce_load'].includes(todayReadiness.value.assessment.status),
)
const ruleStatusText = computed(() => actionLabel(todayRuleEvaluation.value?.evaluation.final_action || 'show_info'))
const importantRuleWarnings = computed(() =>
  (todayRuleEvaluation.value?.evaluation.matched_rules || []).filter((rule) =>
    ['caution', 'high', 'blocking'].includes(rule.severity),
  ),
)
const ruleDataLimitedText = computed(() => {
  const r = todayRuleEvaluation.value?.decision_readiness
  if (r === 'BLOCKED' || todayRuleEvaluation.value?.data_limited) return '核心数据不足'
  if (r === 'PARTIAL') return '部分指标受限'
  return '数据完整度：可评估'
})

const coachSummaryCopy = computed(() => {
  if (todayRuleEvaluation.value?.message) return todayRuleEvaluation.value.message
  if (workouts.value.length > 0 && heroHasActual.value) {
    return '今日训练已记录。可以进入 Gilo 对话复盘执行偏差，并结合近期负荷讨论恢复策略。'
  }
  if (workouts.value.length > 0) {
    return `今日正式课表为「${workouts.value[0].planned_content}」。如需结合近期疲劳微调配速或课表，可携带今日事实去问 Gilo。`
  }
  return '当前日期无正式课表。你可以向 Gilo 询问近期跑量趋势、恢复安排或下一堂课的准备建议。'
})

const quickDuration = computed({
  get: () => secondsToTime(quickForm.actual_duration_seconds),
  set: (value: string) => {
    quickForm.actual_duration_seconds = timeToSeconds(value)
  },
})

const autoPaceText = computed(() => {
  const dist = Number(quickForm.actual_distance_km || 0)
  const dur = Number(quickForm.actual_duration_seconds || 0)
  if (!dist || !dur || dist <= 0) return ''
  const sec = Math.round(dur / dist)
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}/km`
})

watch(
  () => [quickForm.actual_distance_km, quickForm.actual_duration_seconds],
  ([distVal, durVal]) => {
    const d = Number(distVal || 0)
    const t = Number(durVal || 0)
    quickForm.avg_pace_seconds_per_km = d > 0 && t > 0 ? Math.round(t / d) : null
  },
)

function secondsToTime(value?: number | null) {
  if (value == null) return '00:00:00'
  const h = Math.floor(value / 3600)
  const m = Math.floor((value % 3600) / 60)
  const s = value % 60
  return [h, m, s].map((v) => String(v).padStart(2, '0')).join(':')
}

function timeToSeconds(value?: string | null) {
  if (!value) return null
  const parts = value.split(':').map(Number)
  if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) return null
  return parts[0] * 3600 + parts[1] * 60 + parts[2]
}

function formatDuration(sec?: number | null) {
  return formatDurationSeconds(sec)
}

function initialQuickForm(): WorkoutLogPayload {
  return {
    status_normalized: 'completed_normal',
    actual_distance_km: 0,
    actual_duration_seconds: null,
    avg_pace_seconds_per_km: null,
    avg_heart_rate: null,
    rpe: null,
    i_effective_km: null,
    t1_effective_km: null,
    t2_effective_km: null,
    m_effective_km: null,
    r_effective_km: null,
    sleep_hours: null,
    hrv: null,
    morning_heart_rate: null,
    weight_kg: null,
    leg_feeling: null,
    pain_location: null,
    pain_level: 0,
    main_session_data: null,
    review_note: null,
    tomorrow_adjustment: null,
    alert_message: null,
  }
}

async function loadWeekContext() {
  try {
    const [weekRows, nextRows] = await Promise.all([
      listPlannedWorkouts({ start_date: weekStart.value, end_date: weekEnd.value }),
      listPlannedWorkouts({ start_date: isoDateOffset(today.value, 1), end_date: isoDateOffset(today.value, 7) }),
    ])
    weekWorkouts.value = weekRows
    upcomingWorkouts.value = nextRows.slice(0, 3)
  } catch {
    weekWorkouts.value = []
    upcomingWorkouts.value = []
  }
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    workouts.value = await listTodayWorkouts(today.value)
    await Promise.all([loadWeekContext(), loadReadiness(), loadDailyHub(), loadRuleEvaluation()])
  } catch {
    workouts.value = []
    todayRuleEvaluation.value = null
    todayReadiness.value = null
    loadError.value = '训练加载失败，请稍后点击刷新。未加载不代表没有训练。'
  } finally {
    loading.value = false
    hasLoadedOnce.value = true
  }
}

async function loadRuleEvaluation() {
  ruleEvaluationLoading.value = true
  try {
    todayRuleEvaluation.value = await getTodayRuleEvaluation(today.value)
  } catch {
    todayRuleEvaluation.value = null
  } finally {
    ruleEvaluationLoading.value = false
  }
}

async function recalculateRuleEvaluation() {
  ruleEvaluationLoading.value = true
  try {
    todayRuleEvaluation.value = await recalculateTodayRuleEvaluation(today.value)
    ElMessage.success('今日规则建议已重新评估')
  } finally {
    ruleEvaluationLoading.value = false
  }
}

async function loadDailyHub() {
  try {
    const dashboard = await getTodayDashboard(true)
    lifecycle.value = dashboard.lifecycle
    dashboardTasks.value = dashboard.tasks
    connectedDataSources.value = dashboard.data_sync.connected_count
    firstConnectedProvider.value = dashboard.data_sync.providers.find((item) => item.connected)?.provider || null
  } catch {
    dashboardTasks.value = []
    connectedDataSources.value = 0
    firstConnectedProvider.value = null
  }
}

async function loadReadiness() {
  if (today.value !== localDate()) {
    todayReadiness.value = null
    readinessMessage.value = ''
    return
  }
  try {
    todayReadiness.value = await getTodayReadiness()
    readinessMessage.value = ''
    if (todayReadiness.value) trackUsageEvent('readiness_card_viewed', { source: 'today' })
  } catch (error) {
    const status = (error as { response?: { status?: number } })?.response?.status
    todayReadiness.value = null
    if (status === 403) readinessMessage.value = '负荷与恢复功能当前处于灰度测试阶段。'
    else if (status === 503) readinessMessage.value = '训练状态服务暂时不可用，请稍后重试。'
    else readinessMessage.value = ''
  }
}

async function loadCycles() {
  loadingCycles.value = true
  try {
    cycles.value = await listTrainingCycles()
    try {
      activeCycle.value = await getActiveTrainingCycle()
    } catch {
      activeCycle.value = null
    }
    blocks.value = activeCycle.value ? await listTrainingBlocks(activeCycle.value.id) : []
  } catch {
    cycles.value = []
    activeCycle.value = null
  } finally {
    loadingCycles.value = false
  }
}

function goLog(id: number) {
  void router.push(`/workouts/${id}/log`)
}

function openQuickCheckin(row: PlannedWorkout, status: 'completed_normal' | 'completed_adjusted') {
  quickWorkout.value = row
  Object.assign(quickForm, initialQuickForm(), row.workout_log || {})
  quickForm.status_normalized = status
  quickForm.actual_distance_km =
    row.workout_log?.actual_distance_km ?? (status === 'completed_normal' ? Number(row.planned_distance_km || 0) : null)
  quickForm.review_note = status === 'completed_adjusted' ? quickForm.review_note || '调整后完成。' : quickForm.review_note
  quickDialogVisible.value = true
  trackUsageEvent('workout_quick_checkin_opened', { planned_workout_id: row.id })
}

function quickSetRpe(row: PlannedWorkout, rpe: number) {
  openQuickCheckin(row, row.workout_log?.status_normalized === 'completed_adjusted' ? 'completed_adjusted' : 'completed_normal')
  quickForm.rpe = rpe
}

async function saveQuickCheckin() {
  if (!quickWorkout.value) return
  savingQuick.value = true
  try {
    await updateWorkoutLog(quickWorkout.value.id, quickForm)
    ElMessage.success('训练已打卡')
    quickDialogVisible.value = false
    trackUsageEvent('workout_log_saved', { planned_workout_id: quickWorkout.value.id })
    if (readinessAvailable.value) await recalculateReadiness()
    await recalculateRuleEvaluation()
    await load()
  } finally {
    savingQuick.value = false
  }
}

async function syncLatestActivity() {
  syncingLatest.value = true
  try {
    await startDataSync(firstConnectedProvider.value || 'garmin', { sync_mode: 'recent_7d' }, `today-${Date.now()}`)
    ElMessage.success('已创建同步任务')
    await loadDailyHub()
  } finally {
    syncingLatest.value = false
  }
}

function readinessStatusLabel(status: TrainingStatus) {
  return {
    insufficient_data: '数据不足',
    normal: '状态稳定',
    watch: '关注恢复',
    reduce_load: '建议降负荷',
  }[status]
}

function actionLabel(action: string) {
  return (
    {
      no_action: '暂无额外建议',
      show_info: '信息提示',
      keep_plan: '按计划执行',
      monitor: '注意观察',
      adjust_recommended: '建议适度调整',
      downgrade_recommended: '建议降低强度',
      rest_recommended: '建议休息',
      require_user_review: '需要重新确认',
      block_auto_apply: '已阻止自动应用',
    }[action] || '训练管理提示'
  )
}

function severityLabel(severity: string) {
  return (
    {
      info: '信息',
      notice: '关注',
      caution: '建议调整',
      high: '必须确认',
      blocking: '阻止自动应用',
    }[severity] || severity
  )
}

function workoutBadgeClass(status?: WorkoutStatusNormalized | null) {
  if (status === 'missed' || status === 'skipped') return 'gl-badge--err'
  return ''
}

function refreshSyncedFacts() {
  void load()
}

onMounted(async () => {
  window.addEventListener('garmin-facts-updated', refreshSyncedFacts)
  trackUsageEvent('today_viewed')
  await loadCycles()
  await load()
})

onBeforeUnmount(() => {
  window.removeEventListener('garmin-facts-updated', refreshSyncedFacts)
})
</script>

<style scoped>
.gl-today {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.gl-today-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.gl-today-head__info {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.gl-today-date {
  margin: 0;
  font-size: 20px;
  font-weight: 760;
  letter-spacing: -0.025em;
  color: var(--ink);
}

.gl-today-head__controls {
  display: flex;
  align-items: center;
  gap: 8px;
}

.gl-date-pill {
  height: 36px;
  padding: 0 11px;
  border-radius: 12px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.gl-date-input {
  border: 0;
  outline: 0;
  background: transparent;
  color: var(--ink);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}

.gl-icon-pill {
  width: 36px;
  height: 36px;
  border-radius: 12px;
  display: grid;
  place-items: center;
  color: var(--mut);
  cursor: pointer;
}

.gl-icon-pill:hover:not(:disabled) {
  color: var(--ink);
  border-color: var(--mid);
}

.gl-notice-strip {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 11px 16px;
  border-radius: 16px;
  background: var(--warn-bg);
  border: 1px solid var(--warn-border);
  color: var(--ink);
  text-align: left;
  cursor: pointer;
  transition: transform var(--dur-instant) var(--curve);
}

.gl-notice-strip:active {
  transform: scale(0.99);
}

.gl-notice-strip__left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex-wrap: wrap;
  font-size: 13px;
}

.gl-notice-strip__sub {
  color: var(--mut);
  font-size: 12.5px;
}

.gl-notice-strip__cta {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12.5px;
  font-weight: 680;
  color: var(--a);
  white-space: nowrap;
}

.gl-alert-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-radius: 13px;
  font-size: 13px;
}

.gl-alert-bar--warn {
  background: var(--warn-bg);
  border: 1px solid var(--warn-border);
  color: var(--warn);
}

.gl-alert-bar--err {
  background: var(--err-bg);
  border: 1px solid color-mix(in srgb, var(--err) 30%, transparent);
  color: var(--err);
}

.gl-lifecycle-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.gl-lifecycle-title {
  margin: 4px 0 0;
  font-size: 21px;
  font-weight: 760;
  color: var(--ink);
}

/* 3-Column Bento Layout (Desktop >= 1280px) */
.gl-bento {
  display: grid;
  grid-template-columns: minmax(272px, 1fr) minmax(360px, 1.38fr) minmax(280px, 1.04fr);
  gap: 16px;
  align-items: start;
}

.gl-bento-col {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

.gl-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.gl-card-title {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 14.5px;
  color: var(--ink);
}

.gl-hero-kicker {
  font-size: 18px;
  font-weight: 760;
  letter-spacing: -0.02em;
}

.gl-hero-distance {
  margin: 8px 0 12px;
}

.gl-stats-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0;
  margin-top: 8px;
}

.gl-stats-3 > div {
  min-width: 0;
  padding-right: 8px;
}

.gl-stats-3 > div + div {
  padding-left: 12px;
  border-left: 1px solid var(--rule);
}

.gl-stats-3 small {
  display: block;
  font-size: 11.5px;
  color: var(--dim);
}

.gl-stats-3 strong {
  display: block;
  margin-top: 2px;
  font-family: var(--font-num);
  font-size: 19px;
  font-weight: 760;
  color: var(--ink);
}

.gl-hero-stats {
  padding: 6px 0 12px;
}

.gl-hero-single-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px 12px;
  padding-top: 14px;
  margin-top: 4px;
  border-top: 1px solid var(--rule);
}

.gl-bento.is-refreshing {
  opacity: 0.72;
  transition: opacity var(--dur-fast) ease;
}

.gl-skel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}

.gl-session-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: 10px;
}

.gl-session-item {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 13px 14px;
  border-radius: 15px;
  background: var(--paper);
  border: 1px solid var(--edge);
}

.gl-session-tags {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.gl-session-title {
  margin: 6px 0 2px;
  font-size: 15.5px;
  font-weight: 700;
  color: var(--ink);
}

.gl-session-meta {
  font-size: 12px;
  color: var(--mut);
}

.gl-session-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.gl-empty-hero {
  padding: 12px 0 6px;
}

.gl-empty-title {
  margin: 0 0 6px;
  font-size: 18px;
  font-weight: 720;
  color: var(--ink);
}

/* Week Ring & Interactive Bars */
.gl-week-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.gl-meta-line {
  margin-top: 4px;
  font-size: 12px;
  color: var(--mut);
}

.gl-ring-box {
  position: relative;
  width: 66px;
  height: 66px;
  flex-shrink: 0;
}

.gl-ring-arc {
  transition: stroke-dasharray 0.72s var(--curve);
}

.gl-ring-text {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  font-size: 13.5px;
  font-weight: 800;
  color: var(--ink);
}

.gl-week-bars {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 5px;
  margin-top: 14px;
}

.gl-wbar {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 5px;
  padding: 5px 2px;
  border-radius: 10px;
  border: 0;
  background: transparent;
  cursor: pointer;
  color: var(--mut);
  font-size: 11.5px;
  transition: background-color var(--dur-fast) ease;
}

.gl-wbar:hover {
  background: var(--wash);
}

.gl-wbar.is-active {
  background: var(--tint);
  box-shadow: inset 0 0 0 1px var(--mid);
}

.gl-wbar.is-today {
  color: var(--a);
  font-weight: 720;
}

.gl-wbar__track {
  width: 60%;
  max-width: 24px;
  height: 62px;
  display: flex;
  align-items: flex-end;
}

.gl-wbar__fill {
  display: block;
  width: 100%;
  border-radius: 5px 5px 2px 2px;
  background: var(--wash);
  transition: height 0.45s var(--spring);
}

.gl-wbar__fill.is-actual {
  background: var(--mid);
}

.gl-wbar.is-today .gl-wbar__fill.is-actual {
  background: var(--vivid);
}

.gl-wbar__fill.is-plan {
  background: repeating-linear-gradient(-48deg, var(--rule) 0 2px, transparent 2px 5px);
  border: 1px dashed var(--field-line);
}

.gl-week-detail {
  margin-top: 10px;
  padding: 8px 12px;
  border-radius: 11px;
  background: var(--wash);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12.5px;
}

/* Session RPE 1-10 Grid */
.gl-rpe-bar {
  display: grid;
  grid-template-columns: repeat(10, 1fr);
  gap: 4px;
  margin-top: 8px;
}

.gl-rpe-btn {
  height: 36px;
  border: 0;
  border-radius: 9px;
  background: var(--wash);
  color: var(--ink);
  font-size: 12.5px;
  font-weight: 680;
  cursor: pointer;
  transition: transform var(--dur-instant) var(--spring), background-color var(--dur-fast) ease, color var(--dur-fast) ease;
}

.gl-rpe-btn:hover {
  background: var(--tint);
  color: var(--a);
  transform: translateY(-1px);
}

.gl-rpe-btn:active {
  transform: scale(0.92);
}

.gl-rpe-btn.is-selected {
  background: var(--vivid);
  color: var(--on);
  transform: scale(1.06);
  box-shadow: 0 3px 10px var(--vivid-glow);
}

/* Gilo Summary Card & KV Rows */
.gl-coach-copy {
  margin: 0;
  font-size: 13.5px;
  line-height: 1.72;
  color: var(--ink);
}

.gl-kv-list {
  display: flex;
  flex-direction: column;
  margin-top: 12px;
  border-top: 1px solid var(--rule);
}

.gl-kv-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 9px 0;
  font-size: 13px;
  color: var(--mut);
}

.gl-kv-row + .gl-kv-row {
  border-top: 1px solid var(--rule);
}

.gl-kv-row strong {
  color: var(--ink);
}

.gl-upcoming-row {
  width: calc(100% + 16px);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: 0 -8px;
  padding: 10px 8px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease;
}

.gl-upcoming-row:hover {
  background: var(--wash);
}

.gl-upcoming-row + .gl-upcoming-row {
  border-top: 1px solid var(--rule);
}

.gl-upcoming-row small {
  display: block;
  font-size: 11.5px;
  color: var(--dim);
}

.gl-upcoming-row strong {
  display: block;
  font-size: 13.5px;
  color: var(--ink);
  margin-top: 2px;
}

.gl-area-sync--compact {
  padding: 6px 8px;
}

.gl-sync-strip {
  width: 100%;
  min-height: 44px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 6px 10px;
  border: 0;
  border-radius: 12px;
  background: transparent;
  font-size: 13px;
  color: var(--mut);
  text-align: left;
}

.gl-sync-row-btn,
.gl-sync-row-interactive {
  cursor: pointer;
  transition: background-color var(--dur-fast) ease, color var(--dur-fast) ease;
}

.gl-sync-row-btn:hover,
.gl-sync-row-interactive:hover {
  background: var(--wash);
  color: var(--ink);
}

.gl-sync-strip__cta {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--mut);
  white-space: nowrap;
}

.gl-sync-strip__left {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.gl-live-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}

.gl-live-dot.is-ok {
  background: var(--ok);
}

.gl-live-dot.is-idle {
  background: var(--dim);
}

/* Accordion inside Recovery Card */
.gl-rule-accordion {
  margin-top: 10px;
  border-top: 1px solid var(--rule);
}

.gl-acc-trigger {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 0 4px;
  border: 0;
  background: transparent;
  color: var(--ink);
  font-size: 13px;
  font-weight: 650;
  cursor: pointer;
}

.gl-chev {
  color: var(--mut);
  transition: transform var(--dur-base) var(--curve);
}

.gl-chev.is-open {
  transform: rotate(180deg);
}

.gl-rule-row {
  margin-top: 8px;
  padding: 8px 10px;
  border-radius: 10px;
  background: var(--wash);
  font-size: 12px;
}

.gl-rule-row p {
  margin: 3px 0 0;
  color: var(--mut);
}

/* Helpers */
.gl-sub {
  margin: 0;
  font-size: 13px;
  line-height: 1.65;
  color: var(--mut);
}

.gl-muted-block {
  display: block;
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--dim);
}

.gl-link-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  border: 0;
  background: transparent;
  padding: 2px 4px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--mut);
  cursor: pointer;
  white-space: nowrap;
}

.gl-link-btn:hover {
  color: var(--a);
}

.gl-accent {
  color: var(--a) !important;
}

.gl-card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--rule);
}

.gl-btn-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.gl-btn-sm {
  min-height: 33px;
  padding: 0 12px;
  font-size: 12.5px;
  border-radius: 10px;
}

.gl-w-full {
  width: 100%;
}

.gl-mt-1 { margin-top: 4px; }
.gl-mt-2 { margin-top: 8px; }
.gl-mt-3 { margin-top: 12px; }

/* Quick Check-in Form */
.gl-quick-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.gl-field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.gl-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--mut);
}

.gl-native-input {
  width: 100%;
  padding: 9px 11px;
  border-radius: 11px;
  border: 1px solid var(--rule);
  background: var(--wash);
  color: var(--ink);
  font-size: 14px;
  font-weight: 560;
}

.gl-native-input:focus {
  border-color: var(--vivid);
  outline: none;
}

.gl-field-hint {
  font-size: 11.5px;
  font-weight: 500;
  color: var(--a);
}

/* Responsive Breakpoints */
@media (max-width: 1279px) {
  .gl-bento {
    grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr);
  }

  .gl-bento-col--left {
    grid-column: 1 / -1;
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 1023px) {
  .gl-bento {
    grid-template-columns: 1fr;
  }

  .gl-bento-col--left {
    display: flex;
    flex-direction: column;
  }
}

@media (max-width: 767px) {
  .gl-today-date {
    font-size: 18px;
  }

  /* Mobile V7.1 priority ordering: Hero Main -> Gilo -> Recovery -> Week -> Upcoming */
  .gl-bento {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .gl-bento-col {
    display: contents;
  }

  .gl-area-main { order: 1; }
  .gl-area-feedback { order: 2; }
  .gl-area-coach { order: 3; }
  .gl-area-recovery { order: 4; }
  .gl-area-week { order: 5; }
  .gl-area-upcoming { order: 6; }
  .gl-area-sync { order: 7; }

  .gl-field-grid {
    grid-template-columns: 1fr;
  }

  .gl-rpe-btn {
    height: 34px;
    font-size: 12px;
  }
}

@media (max-width: 430px) {
  .gl-stats-3 strong {
    font-size: 16px;
  }
}

@media (max-width: 359px) {
  .gl-stats-3 strong {
    font-size: 14.5px;
  }

  .gl-stats-3 > div + div {
    padding-left: 9px;
  }

  .gl-rpe-bar {
    gap: 3px;
  }

  .gl-rpe-btn {
    font-size: 11px;
  }
}
</style>
