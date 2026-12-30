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
        <div class="gl-date-group">
          <button
            type="button"
            class="gl-icon-pill gl-glass gl-glass--frosted"
            aria-label="前一天"
            title="前一天"
            @click="stepDay(-1)"
          >
            <AppIcon name="back" :size="14" />
          </button>
          <label class="gl-date-pill gl-glass gl-glass--frosted" aria-label="切换日期">
            <AppIcon name="cal" :size="14" color="var(--mut)" />
            <input v-model="today" type="date" class="gl-date-input" @change="onDateInputChange" />
          </label>
          <button
            type="button"
            class="gl-icon-pill gl-glass gl-glass--frosted"
            aria-label="后一天"
            title="后一天"
            @click="stepDay(1)"
          >
            <AppIcon name="right" :size="14" />
          </button>
          <button
            v-if="today !== localDate()"
            type="button"
            class="gl-today-jump gl-glass gl-glass--frosted"
            @click="jumpToToday"
          >
            今
          </button>
        </div>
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

    <RefreshingBar :active="loading && hasLoadedOnce" label="正在更新工作台数据" />

    <!-- Warning Banners (Error / Readiness / Rules) -->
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

    <!-- Isomorphic First-Load Skeleton (Top 4 KPI + Dual-Column Bento Grid) -->
    <div
      v-if="loading && !hasLoadedOnce"
      class="gl-workbench"
      aria-label="正在加载训练工作台"
      aria-busy="true"
    >
      <WorkbenchKpiStrip class="gl-kpi-row" :items="[]" loading />

      <div class="gl-wb-col gl-wb-col--main">
        <TrainingCard variant="hero" class="gl-area-today">
          <div class="gl-skel-head">
            <span class="gl-skeleton" style="height: 22px; width: 40%" />
            <span class="gl-skeleton" style="height: 22px; width: 16%; border-radius: 999px" />
          </div>
          <span class="gl-skeleton" style="display: block; height: 54px; width: 38%; margin: 12px 0 16px" />
          <div class="gl-stats-3" style="gap: 12px">
            <span v-for="n in 3" :key="n" class="gl-skeleton" style="height: 40px" />
          </div>
        </TrainingCard>

        <div class="gl-area-mileage gl-skeleton" style="height: 292px; border-radius: 20px" />

        <TrainingCard class="gl-area-activities">
          <div class="gl-skel-head">
            <span class="gl-skeleton" style="height: 18px; width: 30%" />
            <span class="gl-skeleton" style="height: 14px; width: 18%" />
          </div>
          <span v-for="n in 3" :key="n" class="gl-skeleton" style="display: block; height: 52px; margin-top: 8px; border-radius: 12px" />
        </TrainingCard>
      </div>

      <div class="gl-wb-col gl-wb-col--side">
        <TrainingCard variant="tinted" class="gl-area-coach">
          <div class="gl-skel-head">
            <span class="gl-skeleton" style="height: 18px; width: 42%" />
            <span class="gl-skeleton" style="height: 14px; width: 20%" />
          </div>
          <span class="gl-skeleton" style="display: block; height: 14px; width: 96%; margin-bottom: 8px" />
          <span class="gl-skeleton" style="display: block; height: 14px; width: 78%; margin-bottom: 14px" />
          <span class="gl-skeleton" style="display: block; height: 38px; width: 100%; border-radius: 12px" />
        </TrainingCard>

        <TrainingCard class="gl-area-recovery">
          <div class="gl-skel-head">
            <span class="gl-skeleton" style="height: 18px; width: 48%" />
            <span class="gl-skeleton" style="height: 20px; width: 22%; border-radius: 999px" />
          </div>
          <div class="gl-stats-3" style="gap: 10px; margin-top: 10px">
            <span v-for="n in 3" :key="n" class="gl-skeleton" style="height: 36px" />
          </div>
          <span class="gl-skeleton" style="display: block; height: 64px; margin-top: 12px; border-radius: 12px" />
        </TrainingCard>

        <TrainingCard class="gl-area-upcoming">
          <div class="gl-skel-head">
            <span class="gl-skeleton" style="height: 18px; width: 38%" />
            <span class="gl-skeleton" style="height: 14px; width: 14%" />
          </div>
          <span v-for="n in 3" :key="n" class="gl-skeleton" style="display: block; height: 38px; margin-top: 8px" />
        </TrainingCard>

        <div class="gl-area-review gl-skeleton" style="height: 132px; border-radius: 20px" />
      </div>
    </div>

    <!-- Main Dual-Column Bento Training Workbench -->
    <div v-else class="gl-workbench" :class="{ 'is-linked': coachHovered, 'is-refreshing': loading }">
      <!-- Top Key Metrics Strip (Natural Week vs Rolling 7d clearly distinguished) -->
      <WorkbenchKpiStrip class="gl-kpi-row" :items="kpiItems" />

      <!-- Primary Column (~62%): Today Training -> Rolling Mileage Chart -> Recent Activities -->
      <div class="gl-wb-col gl-wb-col--main">
        <!-- Row 1 Left: Today Training Hero + Session RPE -->
        <div class="gl-area-today">
          <TrainingCard variant="hero" show-track :linked="coachHovered" class="gl-today-hero-card">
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
                    <button
                      type="button"
                      :class="[workouts[0].workout_log ? 'gl-btn-secondary' : 'gl-btn-primary', 'gl-btn-sm']"
                      @click="openQuickCheckin(workouts[0], 'completed_normal')"
                    >
                      {{ workouts[0].workout_log ? '更新打卡' : '按计划完成' }}
                    </button>
                    <button type="button" class="gl-btn-secondary gl-btn-sm" @click="openQuickCheckin(workouts[0], 'completed_adjusted')">
                      按调整完成
                    </button>
                    <button type="button" class="gl-btn-ghost gl-btn-sm" @click="goLog(workouts[0].id)">
                      完整日志 ›
                    </button>
                  </div>
                </div>
              </template>

              <!-- Multi-session List -->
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
                    <button
                      type="button"
                      :class="[row.workout_log ? 'gl-btn-secondary' : 'gl-btn-primary', 'gl-btn-sm']"
                      @click="openQuickCheckin(row, 'completed_normal')"
                    >
                      {{ row.workout_log ? '更新打卡' : '按计划完成' }}
                    </button>
                    <button type="button" class="gl-btn-secondary gl-btn-sm" @click="openQuickCheckin(row, 'completed_adjusted')">
                      按调整完成
                    </button>
                    <button type="button" class="gl-btn-ghost gl-btn-sm" @click="goLog(row.id)">
                      完整日志 ›
                    </button>
                  </div>
                </article>
              </div>

              <!-- Integrated Session RPE Feedback Bar -->
              <div class="gl-rpe-inline">
                <div class="gl-rpe-inline__head">
                  <strong>训练反馈 (Session RPE)</strong>
                  <span v-if="workouts[0].workout_log?.rpe != null" class="gl-badge" :class="{ 'gl-badge--warn': workouts[0].workout_log.rpe >= 8 }">
                    当前 RPE {{ workouts[0].workout_log.rpe }}/10
                  </span>
                  <small v-else>{{ workouts[0].workout_log ? '点击即时保存' : '点击填入并打开打卡面板' }}</small>
                </div>
                <div class="gl-rpe-bar" role="group" aria-label="快速评定 RPE 1 到 10">
                  <button
                    v-for="score in 10"
                    :key="score"
                    type="button"
                    class="gl-rpe-btn"
                    :data-zone="rpeZone(score)"
                    :class="{ 'is-selected': workouts[0].workout_log?.rpe === score }"
                    :aria-pressed="workouts[0].workout_log?.rpe === score"
                    @click="quickSetRpe(workouts[0], score)"
                  >
                    {{ score }}
                  </button>
                </div>
              </div>
            </template>

            <!-- No planned workout, BUT actual activity exists on selected date -->
            <template v-else-if="todayActivities.length > 0">
              <div class="gl-unplanned-hero">
                <div class="gl-hero-distance gl-hero-distance--compact">
                  <MetricDisplay
                    :value="todayActivitiesTotalKm"
                    :decimals="2"
                    size="lg"
                    accent
                    italic
                    unit="km"
                    placeholder="—"
                  />
                  <span class="gl-unplanned-note">无正式排课 · 已记录 {{ todayActivities.length }} 条实际活动</span>
                </div>

                <ul class="gl-today-act-list">
                  <li v-for="act in todayActivities" :key="act.id">
                    <button type="button" class="gl-today-act-row" @click="openActivity(act)">
                      <div class="gl-today-act-row__left">
                        <strong>{{ displayActivityTitle(act) }}</strong>
                        <small>
                          <template v-if="formatActivityStartTime(act.start_time_local)">{{ formatActivityStartTime(act.start_time_local) }} · </template>
                          {{ activitySourceLabel(act.source) }} · {{ formatActivityDuration(act.duration_seconds) }} · {{ formatActivityPace(act.average_pace_seconds_per_km) }}
                          <template v-if="act.average_heart_rate != null"> · {{ act.average_heart_rate }} bpm</template>
                        </small>
                      </div>
                      <span class="gl-today-act-row__right gl-num">
                        {{ act.distance_km != null ? `${act.distance_km.toFixed(2)} km` : '—' }}
                        <AppIcon name="right" :size="13" color="var(--dim)" />
                      </span>
                    </button>
                  </li>
                </ul>

                <div class="gl-btn-row gl-mt-2">
                  <button type="button" class="gl-btn-secondary gl-btn-sm" @click="router.push('/training-calendar?tab=records')">
                    查看全部活动
                  </button>
                  <button type="button" class="gl-btn-ghost gl-btn-sm" @click="router.push('/training-calendar?tab=calendar')">
                    打开训练日历 ›
                  </button>
                </div>
              </div>
            </template>

            <!-- No planned workout AND no actual activity on selected date -->
            <template v-else>
              <div class="gl-empty-hero">
                <h3 class="gl-empty-title">所选日期暂无训练课表</h3>
                <p class="gl-sub">
                  {{ showOnboarding ? '创建或导入训练计划后，每日任务将自动呈现于此。' : '未排课不代表休息日。下方已为你保留近期跑量走势与最近活动记录。' }}
                </p>
                <div class="gl-btn-row gl-mt-3">
                  <button
                    v-if="connectedCount > 0"
                    type="button"
                    class="gl-btn-primary gl-btn-sm"
                    :disabled="syncingLatest"
                    @click="syncLatestActivity"
                  >
                    <AppIcon name="cycle" :size="14" :class="{ 'gl-spin': syncingLatest }" />
                    <span>同步最新活动</span>
                  </button>
                  <button v-else type="button" class="gl-btn-secondary gl-btn-sm" @click="router.push('/data-management')">
                    导入或记录训练
                  </button>
                  <button type="button" class="gl-btn-ghost gl-btn-sm" @click="router.push('/training-calendar?tab=calendar')">
                    打开训练日历 ›
                  </button>
                </div>
              </div>
            </template>
          </TrainingCard>
        </div>

        <!-- Row 2 Left: Rolling Mileage Bar Chart (reused from Training Center, 7d/28d) -->
          <RollingMileageHeroCard
          class="gl-area-mileage"
          :days="chartDays"
          :total-distance-km="activeChartTraining?.summary.total_distance_km ?? null"
          :range-start="activeChartTraining?.range_start ?? null"
          :range-end="activeChartTraining?.range_end ?? null"
          :series="activeChartSeries"
          :loading="chartLoading"
          :error="chartError"
          @change-days="changeChartDays"
        />

        <!-- Row 3 Left: Recent 3-5 Individual Activities -->
        <RecentActivitiesCard
          class="gl-area-activities"
          :items="recentActivities"
          :loading="activitiesLoading"
          :refreshing="activitiesLoading && hasLoadedOnce"
          :error="activitiesError"
          :range-label="activitiesRangeLabel"
          @open-activity="openActivity"
          @retry="loadRecentActivitiesOnly"
          @view-all="router.push('/training-calendar?tab=records')"
        />
      </div>

      <!-- Secondary Column (~38%): Gilo Coach -> Recovery & State -> Upcoming -> Weekly Review -->
      <div class="gl-wb-col gl-wb-col--side">
        <!-- Row 1 Right: Gilo Coach Advice (strictly Chinese summary) -->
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
            <span v-if="coachHeaderBadge" class="gl-badge" :class="coachHeaderBadge.cls">
              {{ coachHeaderBadge.label }}
            </span>
            <button v-else type="button" class="gl-link-btn" @click="router.push(coachEntry('today', today))">
              进入对话 <AppIcon name="right" :size="13" />
            </button>
          </div>

          <p class="gl-coach-copy">{{ coachSummaryCopy }}</p>

          <button
            type="button"
            :class="[isTodayCompleted ? 'gl-btn-primary' : 'gl-btn-secondary', 'gl-w-full', 'gl-mt-3']"
            @click="router.push(coachEntry('today', today))"
          >
            带着今日问题问 Gilo <AppIcon name="arrow" :size="15" />
          </button>
        </TrainingCard>

        <!-- Row 2 Right: Recovery & Runner State Summary -->
        <RecoveryStateSummaryCard
          class="gl-area-recovery"
          :today-readiness="todayReadiness"
          :readiness-message="readinessMessage"
          :is-today="isSelectedToday"
          :snapshot="runnerSnapshot"
          :today-rule-evaluation="todayRuleEvaluation"
          :rule-evaluation-loading="ruleEvaluationLoading"
          :show-onboarding="showOnboarding"
          @recalculate-rule="recalculateRuleEvaluation"
        />

        <!-- Row 3 Right (top): Upcoming Planned Sessions -->
        <TrainingCard class="gl-area-upcoming">
          <div class="gl-card-head">
            <span class="gl-card-title">
              <AppIcon name="cal" :size="15" color="var(--icon-accent)" />
              <strong>接下来安排</strong>
            </span>
            <button type="button" class="gl-link-btn" @click="router.push('/training-calendar?tab=calendar')">
              日历 <AppIcon name="right" :size="13" />
            </button>
          </div>

          <div v-if="upcomingWorkouts.length" class="gl-kv-list gl-kv-list--tight">
            <button
              v-for="item in upcomingWorkouts"
              :key="item.id"
              type="button"
              class="gl-upcoming-row"
              @click="goLog(item.id)"
            >
              <div class="gl-upcoming-row__copy">
                <small>{{ item.workout_date }}</small>
                <strong>{{ item.planned_content }}</strong>
              </div>
              <span class="gl-upcoming-row__right">
                <span class="gl-badge">{{ item.planned_distance_km != null ? `${item.planned_distance_km} km` : '查看' }}</span>
                <AppIcon name="right" :size="13" color="var(--dim)" />
              </span>
            </button>
          </div>
          <p v-else class="gl-sub gl-mt-2">未来 7 天暂无已排定的课表。</p>
        </TrainingCard>

        <!-- Row 3 Right (bottom): Weekly Review Entry Card -->
        <WeeklyReviewEntryCard
          class="gl-area-review"
          compact
          :badge="weekCompletionBadge"
          :meta-text="weeklyReviewMetaText"
        />
      </div>
    </div>

    <!-- Reused Activity Detail Drawer (el-drawer on Desktop, BottomSheet on Mobile) -->
    <ActivityDetailDrawer
      v-model:open="detailOpen"
      :record-ref="detailRecordRef"
      :activity-ref="detailActivityRef"
    />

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
            <span>实际时长</span>
            <input
              v-model="quickDurationInput"
              type="text"
              inputmode="numeric"
              placeholder="如 32:02、1:45:00、45m"
              class="gl-native-input"
              @blur="normalizeQuickDuration"
            />
            <small v-if="quickDurationParsed.error" class="gl-field-error">{{ quickDurationParsed.error }}</small>
            <small v-else-if="quickDurationParsed.label || autoPaceText" class="gl-field-hint">
              <template v-if="quickDurationParsed.label">已识别为 {{ quickDurationParsed.label }}</template>
              <template v-if="quickDurationParsed.label && autoPaceText"> · </template>
              <template v-if="autoPaceText">自动估算均配：{{ autoPaceText }}</template>
            </small>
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
import {
  AppIcon,
  BottomSheet,
  Dialog,
  MetricDisplay,
  RefreshingBar,
  TrainingCard,
  useBreakpoints,
} from '@/design-system'
import TrainingTypeBadge from '@/components/common/TrainingTypeBadge.vue'
import RollingMileageHeroCard from '@/components/training/RollingMileageHeroCard.vue'
import WorkbenchKpiStrip, { type WorkbenchKpiItem } from '@/components/training/WorkbenchKpiStrip.vue'
import RecentActivitiesCard from '@/components/training/RecentActivitiesCard.vue'
import RecoveryStateSummaryCard from '@/components/training/RecoveryStateSummaryCard.vue'
import WeeklyReviewEntryCard from '@/components/training/WeeklyReviewEntryCard.vue'
import ActivityDetailDrawer from '@/components/training/ActivityDetailDrawer.vue'
import { listPlannedWorkouts, listTodayWorkouts } from '@/api/plannedWorkouts'
import { getActiveTrainingCycle, listTrainingCycles } from '@/api/trainingCycles'
import { updateWorkoutLog } from '@/api/workoutLogs'
import { getTodayReadiness, recalculateReadiness } from '@/api/trainingReadiness'
import { getTodayRuleEvaluation, recalculateTodayRuleEvaluation } from '@/api/ruleLoop'
import { getCurrentRunnerState } from '@/api/runnerState'
import {
  getMobileActivities,
  getMobileSeries,
  getMobileTraining,
  type MobileActivityItem,
  type MobileSeriesDay,
  type MobileTrainingResponse,
} from '@/api/mobileTraining'
import { trackUsageEvent } from '@/api/usageEvents'
import { startDataSync } from '@/api/dataSync'
import { getTodayDashboard } from '@/api/simplifiedWorkflow'
import { notifyStateChanged } from '@/composables/useNotifications'
import { useDeviceSyncSummary } from '@/composables/useDeviceSyncSummary'
import { coachEntry, localDate } from '@/utils/coreExperience'
import { formatSecondsToInput, parseFlexibleDuration } from '@/utils/durationFormat'
import {
  activitySourceLabel,
  displayActivityTitle,
  formatActivityDuration,
  formatActivityPace,
  formatActivityStartTime,
} from '@/utils/activityDisplay'
import {
  buildLoadKpiCard,
  computeNaturalWeekQueryEnd,
  computeRollingAnchorDate,
  localizeCoachEvaluationSummary,
  ruleActionLabelZh,
} from '@/utils/todayWorkbench'
import type {
  PlannedWorkout,
  RuleLoopEvaluation,
  TrainingCycle,
  TrainingCycleLifecycle,
  TrainingReadinessToday,
  TrainingStatus,
  WorkoutLogPayload,
  WorkoutStatusNormalized,
} from '@/types/models'
import type { RunnerStateSnapshot } from '@/types/runnerState'
import { labelFor, statusOptions } from '@/types/options'

const router = useRouter()
const { isDesktop } = useBreakpoints()
const { connectedCount, firstConnectedProvider, applyDeviceSyncSummary } = useDeviceSyncSummary()

const today = ref(localDate())
const serverToday = ref(localDate())
const loadError = ref('')

const workouts = ref<PlannedWorkout[]>([])
const weekWorkouts = ref<PlannedWorkout[]>([])
const upcomingWorkouts = ref<PlannedWorkout[]>([])
const cycles = ref<TrainingCycle[]>([])
const activeCycle = ref<TrainingCycle | null>(null)
const lifecycle = ref<TrainingCycleLifecycle | null>(null)

const loading = ref(false)
const hasLoadedOnce = ref(false)
const loadingCycles = ref(true)

const quickDialogVisible = ref(false)
const savingQuick = ref(false)
const quickWorkout = ref<PlannedWorkout | null>(null)
const quickForm = reactive<WorkoutLogPayload>(initialQuickForm())
const quickDurationInput = ref('')

const todayReadiness = ref<TrainingReadinessToday | null>(null)
const readinessMessage = ref('')
const runnerSnapshot = ref<RunnerStateSnapshot | null>(null)
const todayRuleEvaluation = ref<RuleLoopEvaluation | null>(null)
const ruleEvaluationLoading = ref(false)

const syncingLatest = ref(false)
const coachHovered = ref(false)

/* Shared rolling & natural-week facts (cached per anchorDate to prevent duplicate requests) */
const chartDays = ref<7 | 28>(7)
const naturalWeekTraining = ref<MobileTrainingResponse | null>(null)
const rolling7Training = ref<MobileTrainingResponse | null>(null)
const rolling7Series = ref<MobileSeriesDay[]>([])
const rolling28Training = ref<MobileTrainingResponse | null>(null)
const rolling28Series = ref<MobileSeriesDay[]>([])
const chartLoading = ref(false)
const chartError = ref('')

const allRecentActivities = ref<MobileActivityItem[]>([])
const activitiesLoading = ref(false)
const activitiesError = ref('')

const detailOpen = ref(false)
const detailRecordRef = ref<string | null>(null)
const detailActivityRef = ref<string | null>(null)

let loadSeq = 0
let chartSeq = 0
let cachedAnchorDate = ''

const isSelectedToday = computed(() => today.value === serverToday.value)
const formattedDateTitle = computed(() => formatLocalDateZh(today.value))
const showOnboarding = computed(() => !loadingCycles.value && cycles.value.length === 0)
const showCompletedCycle = computed(
  () => !loadingCycles.value && lifecycle.value?.state === 'completed' && !activeCycle.value,
)
const showNoActiveCycle = computed(
  () => !loadingCycles.value && cycles.value.length > 0 && !activeCycle.value && !showCompletedCycle.value,
)

/* Natural week boundaries (Mon - Sun) strictly separated from rolling 7d */
const weekStart = computed(() => mondayOfWeek(today.value))
const weekEnd = computed(() => isoDateOffset(weekStart.value, 6))
const weekRangeLabel = computed(
  () => `${weekStart.value.slice(5).replace('-', '.')}–${weekEnd.value.slice(5).replace('-', '.')}`,
)

const weekPlannedKm = computed(() =>
  weekWorkouts.value.reduce((sum, w) => sum + Number(w.planned_distance_km || 0), 0),
)

const weekActualKm = computed<number | null>(() => {
  const naturalEnd = computeNaturalWeekQueryEnd(weekStart.value, weekEnd.value, serverToday.value)
  if (naturalEnd === null) return null
  return naturalWeekTraining.value?.summary.total_distance_km ?? null
})

const weekCompletionPct = computed<number | null>(() => {
  if (weekPlannedKm.value <= 0 || weekActualKm.value == null) return null
  return Math.min(100, Math.round((weekActualKm.value / weekPlannedKm.value) * 100))
})

const weekCompletionBadge = computed(() =>
  weekCompletionPct.value != null ? `完成 ${weekCompletionPct.value}%` : '',
)

const weeklyReviewMetaText = computed(() => {
  const actual = weekActualKm.value != null ? `${weekActualKm.value.toFixed(1)} km` : '—'
  if (weekPlannedKm.value > 0) {
    return `本周 ${weekRangeLabel.value}：实际 ${actual} / 计划 ${weekPlannedKm.value.toFixed(1)} km`
  }
  return `本周 ${weekRangeLabel.value}：实际 ${actual}（暂无排定里程）`
})

/* Active chart dataset (switching 7d <-> 28d NEVER mutates top 7d KPIs) */
const activeChartTraining = computed(() =>
  chartDays.value === 28 ? (rolling28Training.value ?? rolling7Training.value) : rolling7Training.value,
)
const activeChartSeries = computed(() =>
  chartDays.value === 28 && rolling28Series.value.length > 0 ? rolling28Series.value : rolling7Series.value,
)

/* Recent activities (top 5) & selected date's actual activities (for no-plan days) */
const recentActivities = computed(() => allRecentActivities.value.slice(0, 5))
const todayActivities = computed(() =>
  allRecentActivities.value.filter((item) => item.date === today.value),
)
const todayActivitiesTotalKm = computed<number | null>(() => {
  if (!todayActivities.value.length) return null
  const valid = todayActivities.value.filter(
    (a) => typeof a.distance_km === 'number' && Number.isFinite(a.distance_km),
  )
  if (!valid.length) return null
  return valid.reduce((sum, a) => sum + Number(a.distance_km), 0)
})
const activitiesRangeLabel = computed(() => {
  if (!recentActivities.value.length) return ''
  return `近 28 天最新 ${recentActivities.value.length} 条`
})

/* Today hero metrics */
const plannedTodayTotal = computed(() =>
  workouts.value.reduce((sum, w) => sum + Number(w.planned_distance_km || 0), 0),
)
const actualTodayTotal = computed(() =>
  workouts.value.reduce((sum, w) => sum + Number(w.workout_log?.actual_distance_km || 0), 0),
)
const heroHasActual = computed(() => workouts.value.some((w) => w.workout_log?.actual_distance_km != null))
const heroDistanceKm = computed(() => (heroHasActual.value ? actualTodayTotal.value : plannedTodayTotal.value))
const isTodayCompleted = computed(
  () =>
    workouts.value.length > 0 &&
    workouts.value.every((w) => w.workout_log?.status_normalized?.startsWith('completed')),
)

const primaryHeroCaption = computed(() => {
  if (workouts.value.length === 0) {
    return todayActivities.value.length > 0 ? '今日实际活动' : '今日安排'
  }
  if (workouts.value.length > 1) return `今日 ${workouts.value.length} 堂训练`
  return workouts.value[0].planned_content || '今日训练'
})

const heroStatusBadge = computed(() => {
  if (workouts.value.length === 0) {
    if (todayActivities.value.length > 0) return { label: '无排课 · 有活动', cls: '' }
    return { label: '无排课', cls: '' }
  }
  const firstStatus = workouts.value[0].workout_log?.status_normalized
  if (firstStatus?.startsWith('completed')) return { label: '已完成', cls: '' }
  if (firstStatus === 'missed' || firstStatus === 'skipped') return { label: '未执行', cls: 'gl-badge--err' }
  if (firstStatus === 'rest' || firstStatus === 'rest_or_cancelled') return { label: '休息日', cls: '' }
  return { label: '待训练', cls: '' }
})

/* Top 4 KPI strip items (no duplicate rolling 7d mileage; distinguish days vs activities vs logs) */
const kpiItems = computed<WorkbenchKpiItem[]>(() => {
  const natKm = weekActualKm.value
  const natSub =
    weekPlannedKm.value > 0
      ? `${weekRangeLabel.value} · 计划 ${weekPlannedKm.value.toFixed(1)} km${weekCompletionPct.value != null ? ` (${weekCompletionPct.value}%)` : ''}`
      : `${weekRangeLabel.value} · 自然周累计`

  const anchor = computeRollingAnchorDate(today.value, serverToday.value)
  const r7Start = rolling7Training.value?.range_start || isoDateOffset(anchor, -6)
  const r7End = rolling7Training.value?.range_end || anchor
  const r7Range = `${r7Start.slice(5).replace('-', '.')}–${r7End.slice(5).replace('-', '.')}`

  const r7Acts = allRecentActivities.value.filter(
    (item) => item.date >= r7Start && item.date <= r7End,
  )
  const r7Sessions = rolling7Training.value?.summary.total_sessions ?? null
  const unresolved = rolling7Training.value?.summary.unresolved_activity_count ?? 0

  const actDays = new Set(r7Acts.map((item) => item.date))
  for (const d of rolling7Series.value) {
    if (d.status === 'RECORDED_TRAINING' || d.session_count > 0) {
      actDays.add(d.date)
    }
  }
  const hasR7Data = rolling7Training.value != null || allRecentActivities.value.length > 0 || rolling7Series.value.length > 0
  const r7ActivityCount = hasR7Data ? (r7Acts.length > 0 ? r7Acts.length : (r7Sessions ?? 0)) : null
  const r7TrainingDays = hasR7Data ? actDays.size : null
  const r7PlannedDone = r7Acts.filter((item) => item.association_status === 'linked_to_plan').length

  const r7ActSub =
    unresolved > 0
      ? `含 ${unresolved} 条待核对`
      : r7Sessions != null && r7ActivityCount != null && r7Sessions !== r7ActivityCount
        ? `对应 ${r7Sessions} 条训练日志`
        : `${r7Range} · 独立活动`

  const r7DaysSub =
    r7PlannedDone > 0
      ? `课表完成 ${r7PlannedDone} 次`
      : r7Sessions != null
        ? `已归档 ${r7Sessions} 条日志`
        : `${r7Range} · 有记录日`

  const loadCard = buildLoadKpiCard(todayReadiness.value, runnerSnapshot.value, isSelectedToday.value)

  return [
    {
      key: 'natural_week_km',
      label: '本自然周跑量',
      value: natKm,
      decimals: 1,
      unit: 'km',
      accent: natKm != null && natKm > 0,
      subtext: natSub,
      progressPct: weekCompletionPct.value,
      to: '/training-calendar?tab=calendar',
    },
    {
      key: 'rolling_7d_activities',
      label: '近 7 天活动',
      value: r7ActivityCount,
      decimals: 0,
      unit: '条',
      subtext: r7ActSub,
      to: '/training-calendar?tab=records',
    },
    {
      key: 'rolling_7d_days',
      label: '近 7 天训练天数',
      value: r7TrainingDays,
      decimals: 0,
      unit: '天',
      subtext: r7DaysSub,
      to: '/training-calendar?tab=overview',
    },
    {
      key: 'load_change',
      label: loadCard.label,
      badge: loadCard.badge,
      value: loadCard.value,
      decimals: loadCard.decimals,
      unit: loadCard.unit,
      showSign: loadCard.showSign,
      subtext: loadCard.subtext,
      tone: loadCard.tone,
      to: '/training-readiness',
    },
  ]
})

/* Readiness & Coach Chinese copy */
const readinessStatusText = computed(() =>
  todayReadiness.value ? readinessStatusLabel(todayReadiness.value.assessment.status) : '数据不足',
)
const readinessReasonText = computed(
  () => todayReadiness.value?.assessment.reasons_json?.[0] || '请按今日课表执行，并结合身体感受灵活调整。',
)
const readinessNeedsAttention = computed(
  () =>
    isSelectedToday.value &&
    !!todayReadiness.value &&
    ['watch', 'reduce_load'].includes(todayReadiness.value.assessment.status),
)
const importantRuleWarnings = computed(() =>
  (todayRuleEvaluation.value?.evaluation.matched_rules || []).filter((rule) =>
    ['caution', 'high', 'blocking'].includes(rule.severity),
  ),
)

const coachSummaryCopy = computed(() =>
  localizeCoachEvaluationSummary({
    ruleEvaluation: todayRuleEvaluation.value,
    workouts: workouts.value,
    hasActualWorkout: heroHasActual.value,
    todayActivities: todayActivities.value,
  }),
)

const coachHeaderBadge = computed<{ label: string; cls: string } | null>(() => {
  const ev = todayRuleEvaluation.value
  const action = ev?.evaluation.final_action
  if (action && ['adjust_recommended', 'downgrade_recommended', 'rest_recommended', 'require_user_review', 'block_auto_apply'].includes(action)) {
    return { label: ruleActionLabelZh(action), cls: 'gl-badge--warn' }
  }
  if (ev && (ev.decision_readiness === 'BLOCKED' || ev.data_limited)) {
    return { label: '数据有限', cls: 'gl-badge--warn' }
  }
  return null
})

/* Quick Check-in duration helpers */
const quickDurationParsed = computed(() => parseFlexibleDuration(quickDurationInput.value))
watch(quickDurationInput, (val) => {
  const parsed = parseFlexibleDuration(val)
  if (!parsed.error) {
    quickForm.actual_duration_seconds = parsed.seconds
  }
})
function normalizeQuickDuration() {
  if (quickDurationParsed.value.seconds != null && !quickDurationParsed.value.error) {
    quickDurationInput.value = formatSecondsToInput(quickDurationParsed.value.seconds)
  }
}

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

function stepDay(delta: number) {
  today.value = isoDateOffset(today.value, delta)
  void load()
}
function onDateInputChange() {
  if (today.value) void load()
}
function jumpToToday() {
  today.value = localDate()
  void load()
}

function rpeZone(score: number): 'easy' | 'moderate' | 'hard' | 'max' {
  if (score <= 3) return 'easy'
  if (score <= 6) return 'moderate'
  if (score <= 8) return 'hard'
  return 'max'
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

/* Unified Workbench Data Loading (zero duplicate requests, stale-response guarded) */
async function loadPlanWindow(seq: number) {
  const ws = weekStart.value
  const we = weekEnd.value
  const nextStart = isoDateOffset(today.value, 1)
  const nextEnd = isoDateOffset(today.value, 7)
  const mergedEnd = we > nextEnd ? we : nextEnd
  try {
    const rows = await listPlannedWorkouts({ start_date: ws, end_date: mergedEnd })
    if (seq !== loadSeq) return
    weekWorkouts.value = rows.filter((w) => !!w.workout_date && w.workout_date >= ws && w.workout_date <= we)
    upcomingWorkouts.value = rows
      .filter((w) => !!w.workout_date && w.workout_date >= nextStart && w.workout_date <= nextEnd)
      .slice(0, 4)
  } catch {
    if (seq !== loadSeq) return
    weekWorkouts.value = []
    upcomingWorkouts.value = []
  }
}

async function loadMobileFacts(seq: number) {
  const anchor = computeRollingAnchorDate(today.value, serverToday.value)
  const anchorChanged = anchor !== cachedAnchorDate
  const r7Start = isoDateOffset(anchor, -6)
  const naturalEnd = computeNaturalWeekQueryEnd(weekStart.value, weekEnd.value, serverToday.value)
  const needSeparateNaturalWeek =
    naturalEnd !== null && !(weekStart.value === r7Start && naturalEnd === anchor)

  chartLoading.value = true
  chartError.value = ''
  activitiesLoading.value = true
  activitiesError.value = ''

  if (anchorChanged) {
    cachedAnchorDate = anchor
    rolling28Training.value = null
    rolling28Series.value = []
  }

  const r28Start = isoDateOffset(anchor, -27)
  const tasks: Promise<unknown>[] = [
    getMobileTraining({ start_date: r7Start, end_date: anchor, limit: 20 }).then((res) => {
      if (seq !== loadSeq) return
      rolling7Training.value = res
      if (!needSeparateNaturalWeek && naturalEnd !== null) {
        naturalWeekTraining.value = res
      }
    }),
    getMobileSeries({ start_date: r7Start, end_date: anchor })
      .then((res) => {
        if (seq !== loadSeq) return
        rolling7Series.value = res.items
      })
      .catch(() => {
        if (seq !== loadSeq) return
        if (chartDays.value === 7) chartError.value = '跑量序列读取失败，请稍后重试。'
      }),
    getMobileActivities({ start_date: r28Start, end_date: anchor, limit: 20 })
      .then((res) => {
        if (seq !== loadSeq) return
        allRecentActivities.value = res.items || []
      })
      .catch(() => {
        if (seq !== loadSeq) return
        activitiesError.value = '最近活动读取失败，请稍后重试。'
      }),
  ]

  if (needSeparateNaturalWeek && naturalEnd !== null) {
    tasks.push(
      getMobileTraining({ start_date: weekStart.value, end_date: naturalEnd, limit: 20 })
        .then((res) => {
          if (seq !== loadSeq) return
          naturalWeekTraining.value = res
        })
        .catch(() => {
          if (seq !== loadSeq) return
          naturalWeekTraining.value = null
        }),
    )
  } else if (naturalEnd === null) {
    naturalWeekTraining.value = null
  }

  if (chartDays.value === 28) {
    tasks.push(fetchChart28(anchor, ++chartSeq, seq))
  }

  await Promise.allSettled(tasks)
  if (seq !== loadSeq) return
  chartLoading.value = false
  activitiesLoading.value = false
}

async function fetchChart28(anchor: string, cSeq: number, parentLoadSeq?: number) {
  const start = isoDateOffset(anchor, -27)
  const [trRes, serRes] = await Promise.allSettled([
    getMobileTraining({ start_date: start, end_date: anchor, limit: 20 }),
    getMobileSeries({ start_date: start, end_date: anchor }),
  ])
  if (cSeq !== chartSeq) return
  if (parentLoadSeq !== undefined && parentLoadSeq !== loadSeq) return
  if (trRes.status === 'fulfilled') rolling28Training.value = trRes.value
  if (serRes.status === 'fulfilled') {
    rolling28Series.value = serRes.value.items
    chartError.value = ''
  } else if (!rolling28Series.value.length) {
    chartError.value = '28 天跑量序列读取失败，请稍后重试。'
  }
}

async function changeChartDays(next: number) {
  const target: 7 | 28 = next === 28 ? 28 : 7
  if (chartDays.value === target) return
  chartDays.value = target
  chartError.value = ''

  if (target === 7) return
  if (rolling28Series.value.length > 0 && rolling28Training.value != null) return

  const anchor = computeRollingAnchorDate(today.value, serverToday.value)
  const cSeq = ++chartSeq
  chartLoading.value = true
  try {
    await fetchChart28(anchor, cSeq)
  } finally {
    if (cSeq === chartSeq) chartLoading.value = false
  }
}

async function loadRecentActivitiesOnly() {
  const anchor = computeRollingAnchorDate(today.value, serverToday.value)
  const start = isoDateOffset(anchor, -27)
  activitiesLoading.value = true
  activitiesError.value = ''
  try {
    const res = await getMobileActivities({ start_date: start, end_date: anchor, limit: 20 })
    allRecentActivities.value = res.items || []
  } catch {
    activitiesError.value = '最近活动读取失败，请稍后重试。'
  } finally {
    activitiesLoading.value = false
  }
}

async function loadReadiness(seq: number) {
  if (!isSelectedToday.value) {
    todayReadiness.value = null
    readinessMessage.value = ''
    return
  }
  try {
    const res = await getTodayReadiness()
    if (seq !== loadSeq) return
    todayReadiness.value = res
    readinessMessage.value = ''
    if (res) trackUsageEvent('readiness_card_viewed', { source: 'today' })
  } catch (error) {
    if (seq !== loadSeq) return
    const status = (error as { response?: { status?: number } })?.response?.status
    todayReadiness.value = null
    if (status === 403) readinessMessage.value = '负荷与恢复功能当前处于灰度测试阶段。'
    else if (status === 503) readinessMessage.value = '训练状态服务暂时不可用，请稍后重试。'
    else readinessMessage.value = ''
  }
}

async function loadRunnerState(seq: number) {
  try {
    const res = await getCurrentRunnerState()
    if (seq !== loadSeq) return
    runnerSnapshot.value = res.snapshot
  } catch {
    if (seq === loadSeq && !runnerSnapshot.value) runnerSnapshot.value = null
  }
}

async function loadRuleEvaluation(seq: number) {
  ruleEvaluationLoading.value = true
  try {
    const res = await getTodayRuleEvaluation(today.value)
    if (seq === loadSeq) todayRuleEvaluation.value = res
  } catch {
    if (seq === loadSeq) todayRuleEvaluation.value = null
  } finally {
    if (seq === loadSeq) ruleEvaluationLoading.value = false
  }
}

async function loadDailyHub(seq: number) {
  try {
    const dashboard = await getTodayDashboard(true)
    if (seq !== loadSeq) return
    lifecycle.value = dashboard.lifecycle
    if (dashboard.today) serverToday.value = dashboard.today
    applyDeviceSyncSummary(dashboard.data_sync)
  } catch {
    /* Non-blocking hub info */
  }
}

async function load() {
  const seq = ++loadSeq
  loading.value = true
  loadError.value = ''
  try {
    const todayRows = await listTodayWorkouts(today.value)
    if (seq !== loadSeq) return
    workouts.value = todayRows
    await Promise.allSettled([
      loadPlanWindow(seq),
      loadMobileFacts(seq),
      loadReadiness(seq),
      loadRunnerState(seq),
      loadDailyHub(seq),
      loadRuleEvaluation(seq),
    ])
  } catch {
    if (seq !== loadSeq) return
    workouts.value = []
    todayRuleEvaluation.value = null
    todayReadiness.value = null
    loadError.value = '训练加载失败，请稍后点击刷新。未加载不代表没有训练。'
  } finally {
    if (seq === loadSeq) {
      loading.value = false
      hasLoadedOnce.value = true
    }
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

async function loadCycles() {
  loadingCycles.value = true
  try {
    cycles.value = await listTrainingCycles()
    try {
      activeCycle.value = await getActiveTrainingCycle()
    } catch {
      activeCycle.value = null
    }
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

function openActivity(item: MobileActivityItem) {
  detailRecordRef.value = item.record_ref
  detailActivityRef.value = item.activity_ref
  detailOpen.value = true
}

function openQuickCheckin(row: PlannedWorkout, status: 'completed_normal' | 'completed_adjusted') {
  quickWorkout.value = row
  Object.assign(quickForm, initialQuickForm(), row.workout_log || {})
  quickForm.status_normalized = status
  quickForm.actual_distance_km =
    row.workout_log?.actual_distance_km ?? (status === 'completed_normal' ? Number(row.planned_distance_km || 0) : null)
  quickForm.review_note = status === 'completed_adjusted' ? quickForm.review_note || '调整后完成。' : quickForm.review_note
  quickDurationInput.value = formatSecondsToInput(quickForm.actual_duration_seconds)
  quickDialogVisible.value = true
  trackUsageEvent('workout_quick_checkin_opened', { planned_workout_id: row.id })
}

async function quickSetRpe(row: PlannedWorkout, rpe: number) {
  if (!row.workout_log) {
    openQuickCheckin(row, 'completed_normal')
    quickForm.rpe = rpe
    return
  }
  const previousRpe = row.workout_log.rpe ?? null
  row.workout_log.rpe = rpe
  try {
    await updateWorkoutLog(row.id, { ...row.workout_log, rpe })
    ElMessage.success(`RPE 已更新为 ${rpe}/10`)
    trackUsageEvent('workout_log_saved', { planned_workout_id: row.id, source: 'quick_rpe' })
    void Promise.allSettled([
      todayReadiness.value ? recalculateReadiness() : Promise.resolve(),
      recalculateRuleEvaluation(),
    ]).then(() => void load())
  } catch {
    row.workout_log.rpe = previousRpe
  }
}

async function saveQuickCheckin() {
  if (!quickWorkout.value) return
  if (quickDurationInput.value.trim() && quickDurationParsed.value.error) {
    ElMessage.warning(quickDurationParsed.value.error)
    return
  }
  const targetWorkoutId = quickWorkout.value.id
  const payload = { ...quickForm }
  savingQuick.value = true
  try {
    await updateWorkoutLog(targetWorkoutId, payload)
    ElMessage.success('训练已打卡')
    quickDialogVisible.value = false
    trackUsageEvent('workout_log_saved', { planned_workout_id: targetWorkoutId })
    const row = workouts.value.find((w) => w.id === targetWorkoutId)
    if (row) {
      row.workout_log = { ...(row.workout_log || {}), ...payload } as PlannedWorkout['workout_log']
    }
    void Promise.allSettled([
      todayReadiness.value ? recalculateReadiness() : Promise.resolve(),
      recalculateRuleEvaluation(),
      load(),
    ])
    notifyStateChanged()
  } finally {
    savingQuick.value = false
  }
}

async function syncLatestActivity() {
  syncingLatest.value = true
  try {
    await startDataSync(firstConnectedProvider.value || 'garmin', { sync_mode: 'recent_7d' }, `today-${Date.now()}`)
    ElMessage.success('已创建同步任务')
    notifyStateChanged()
    void load()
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

.gl-date-group {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.gl-date-pill {
  position: relative;
  height: 36px;
  padding: 0 11px;
  border-radius: 12px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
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

.gl-date-input::-webkit-calendar-picker-indicator {
  opacity: 0;
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  cursor: pointer;
}

.gl-today-jump {
  height: 36px;
  padding: 0 10px;
  border-radius: 12px;
  color: var(--a);
  font-size: 12.5px;
  font-weight: 700;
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

/* ==========================================================================
   Dual-Column Bento Training Workbench (62:38 desktop proportion)
   ========================================================================== */
.gl-workbench {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) minmax(320px, 1fr);
  gap: 16px;
  align-items: start;
  transition: opacity var(--dur-fast) ease;
}

.gl-workbench.is-refreshing {
  opacity: 0.86;
}

.gl-kpi-row {
  grid-column: 1 / -1;
}

.gl-wb-col {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

@media (min-width: 1440px) {
  .gl-workbench {
    gap: 18px;
  }

  .gl-wb-col {
    gap: 18px;
  }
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
  margin: 6px 0 12px;
}

.gl-hero-distance--compact {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin: 4px 0 12px;
}

.gl-unplanned-note {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--mut);
}

.gl-stats-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0;
  margin-top: 6px;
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
  padding: 4px 0 12px;
}

.gl-hero-single-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px 12px;
  padding-top: 12px;
  margin-top: 4px;
  border-top: 1px solid var(--rule);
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
  margin-top: 8px;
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

/* Integrated Session RPE Feedback */
.gl-rpe-inline {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--rule);
}

.gl-rpe-inline__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12.5px;
  color: var(--ink);
}

.gl-rpe-inline__head small {
  color: var(--dim);
  font-size: 11.5px;
}

.gl-rpe-bar {
  display: grid;
  grid-template-columns: repeat(10, 1fr);
  gap: 4px;
  margin-top: 8px;
}

.gl-rpe-btn {
  height: 34px;
  border: 1px solid transparent;
  border-radius: 9px;
  background: var(--wash);
  color: var(--ink);
  font-size: 12.5px;
  font-weight: 680;
  cursor: pointer;
  transition: transform var(--dur-instant) var(--spring), background-color var(--dur-fast) ease, color var(--dur-fast) ease;
}

.gl-rpe-btn[data-zone="easy"]:not(.is-selected) {
  background: color-mix(in srgb, var(--ok) 11%, var(--wash));
}

.gl-rpe-btn[data-zone="moderate"]:not(.is-selected) {
  background: color-mix(in srgb, var(--info) 10%, var(--wash));
}

.gl-rpe-btn[data-zone="hard"]:not(.is-selected) {
  background: color-mix(in srgb, var(--warn) 12%, var(--wash));
}

.gl-rpe-btn[data-zone="max"]:not(.is-selected) {
  background: color-mix(in srgb, var(--err) 11%, var(--wash));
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
  transform: scale(1.05);
  box-shadow: 0 3px 10px var(--vivid-glow);
}

/* Unplanned Actual Activities inside Today Hero */
.gl-unplanned-hero {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.gl-today-act-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.gl-today-act-row {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 11px 13px;
  border-radius: 13px;
  border: 1px solid var(--edge);
  background: var(--paper);
  text-align: left;
  cursor: pointer;
  transition: border-color var(--dur-fast) ease, background-color var(--dur-fast) ease, transform var(--dur-instant) var(--curve);
}

.gl-today-act-row:hover {
  border-color: var(--mid);
  background: var(--subtle);
}

.gl-today-act-row:active {
  transform: scale(0.99);
}

.gl-today-act-row__left {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.gl-today-act-row__left strong {
  font-size: 14px;
  font-weight: 700;
  color: var(--ink);
}

.gl-today-act-row__left small {
  font-size: 11.5px;
  color: var(--mut);
}

.gl-today-act-row__right {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 14.5px;
  font-weight: 760;
  color: var(--ink);
  white-space: nowrap;
  flex-shrink: 0;
}

.gl-empty-hero {
  padding: 8px 0 4px;
}

.gl-empty-title {
  margin: 0 0 6px;
  font-size: 18px;
  font-weight: 720;
  color: var(--ink);
}

/* Gilo Summary Card & KV Rows */
.gl-coach-copy {
  margin: 0;
  font-size: 13.5px;
  line-height: 1.68;
  color: var(--ink);
}

.gl-kv-list {
  display: flex;
  flex-direction: column;
  margin-top: 12px;
  border-top: 1px solid var(--rule);
}

.gl-kv-list--tight {
  margin-top: 4px;
}

.gl-kv-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 0;
  font-size: 12.5px;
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
  padding: 9px 8px;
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

.gl-upcoming-row__copy {
  min-width: 0;
}

.gl-upcoming-row small {
  display: block;
  font-size: 11px;
  color: var(--dim);
}

.gl-upcoming-row strong {
  display: block;
  font-size: 13px;
  color: var(--ink);
  margin-top: 1px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.gl-upcoming-row__right {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

/* Helpers */
.gl-sub {
  margin: 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--mut);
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

.gl-field-error {
  font-size: 11.5px;
  font-weight: 500;
  color: var(--err);
}

/* ==========================================================================
   Responsive Breakpoints: Laptop / Tablet / Mobile Web Priority Order
   ========================================================================== */
@media (max-width: 1199px) {
  .gl-workbench {
    grid-template-columns: minmax(0, 1.38fr) minmax(280px, 1fr);
    gap: 14px;
  }

  .gl-wb-col {
    gap: 14px;
  }
}

@media (max-width: 1023px) {
  .gl-workbench {
    grid-template-columns: minmax(0, 1.35fr) minmax(272px, 1fr);
  }
}

@media (max-width: 879px) {
  .gl-workbench {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 767px) {
  .gl-today-date {
    font-size: 18px;
  }

  .gl-today-head__controls {
    width: 100%;
    justify-content: space-between;
    flex-wrap: wrap;
  }

  .gl-date-group {
    min-width: 0;
    max-width: 100%;
    flex-wrap: wrap;
  }

  .gl-date-pill {
    min-width: 0;
    max-width: 100%;
  }

  /* Strict Mobile Web priority order:
     1. Today Training -> 2. Gilo Advice -> 3. Recovery State
     4. Core KPIs -> 5. Rolling Mileage -> 6. Recent Activities -> 7. Upcoming & Review */
  .gl-workbench {
    display: flex;
    flex-direction: column;
    align-items: stretch;
    width: 100%;
    gap: 12px;
  }

  .gl-workbench > *,
  .gl-wb-col > * {
    width: 100%;
    min-width: 0;
    max-width: 100%;
  }

  .gl-wb-col {
    display: contents;
  }

  .gl-area-today { order: 1; }
  .gl-area-coach { order: 2; }
  .gl-area-recovery { order: 3; }
  .gl-kpi-row { order: 4; }
  .gl-area-mileage { order: 5; }
  .gl-area-activities { order: 6; }
  .gl-area-upcoming { order: 7; }
  .gl-area-review { order: 8; }

  .gl-field-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 520px) {
  .gl-rpe-bar {
    grid-template-columns: repeat(5, 1fr);
    gap: 6px;
  }

  .gl-rpe-btn {
    min-height: 44px;
    font-size: 13.5px;
  }
}

@media (max-width: 430px) {
  .gl-stats-3 strong {
    font-size: 16px;
  }
}

@media (max-width: 359px) {
  .gl-date-pill {
    padding: 0 8px;
  }

  .gl-date-input {
    font-size: 12px;
    max-width: 112px;
  }

  .gl-stats-3 strong {
    font-size: 14.5px;
  }

  .gl-stats-3 > div + div {
    padding-left: 9px;
  }
}
</style>
