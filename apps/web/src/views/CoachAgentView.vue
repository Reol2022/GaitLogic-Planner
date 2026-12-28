<template>
  <div
    class="coach-chat-page gl-coach-workspace"
    :class="{
      'is-short-viewport': shortViewport,
      'has-context-rail': isDesktop && contextPanelOpen,
      'is-mobile-view': !isDesktop,
    }"
    :style="viewportStyle"
  >
    <!-- Center Main Chat Column (DOM-first for accessibility; visually centered via CSS order) -->
    <main class="chat-panel gl-coach-main">
      <!-- Compact Workspace Header -->
      <header class="coach-chat-header gl-coach-head">
        <div class="gilo-heading">
          <button
            v-if="!isDesktop"
            type="button"
            class="gl-head-icon-btn"
            aria-label="历史与话题"
            @click="drawerOpen = true"
          >
            <AppIcon name="menu" :size="18" />
          </button>
          <GiloAvatar />
          <div class="gl-head-copy">
            <h1>和 Gilo 聊训练</h1>
          </div>
        </div>

        <div class="gl-head-actions">
          <button
            type="button"
            class="gl-ctx-toggle"
            :class="{ 'is-active': isDesktop ? contextPanelOpen : contextSheetOpen }"
            @click="isDesktop ? (contextPanelOpen = !contextPanelOpen) : (contextSheetOpen = true)"
          >
            <AppIcon name="pulse" :size="14" />
            <span>训练上下文</span>
          </button>
          <button
            type="button"
            class="gl-head-history-btn"
            @click="drawerOpen = true"
          >
            历史与话题
          </button>
          <button
            v-if="entryPrompt && shortViewport"
            type="button"
            class="gl-btn-secondary gl-btn-xs"
            :disabled="sending || preparingEntry"
            @click="prepareContextConversation"
          >
            带入问题
          </button>
        </div>
      </header>

      <GiloAutomationPanel
        class="gl-automation-wrap"
        :disabled="sending || startingPrompt"
        @analyze="startWithPrompt"
      />

      <!-- Contextual Entry Banner from Today/Training -->
      <section v-if="entryPrompt && !shortViewport" class="context-entry gl-context-banner" aria-label="来自训练页面的问题">
        <div>
          <strong>带着当前训练问题开始</strong>
          <p>{{ entryPrompt }}</p>
          <small>仅准备问题；发送后会重新查询你有权访问的事实，不自动修改计划。</small>
        </div>
        <button
          type="button"
          class="gl-btn-primary gl-btn-xs"
          :disabled="sending || preparingEntry"
          @click="prepareContextConversation"
        >
          放入新对话
        </button>
      </section>

      <!-- Chat Message Stream -->
      <div v-if="!activeConversationId" class="empty-chat gl-empty-wrap">
        <GiloWelcome :disabled="sending || startingPrompt" @select="startWithPrompt" />
      </div>

      <template v-else>
        <div
          ref="messageListRef"
          class="message-list gl-msg-stream"
          aria-live="polite"
          @scroll.passive="handleMessageScroll"
        >
          <div class="gl-msg-stream__inner">
            <div v-if="messagesLoading" class="message-loading gl-skel-stack">
              <div class="gl-skeleton" style="height: 22px; width: 40%" />
              <div class="gl-skeleton" style="height: 76px; width: 88%" />
              <div class="gl-skeleton" style="height: 52px; width: 65%; align-self: flex-end" />
            </div>

            <template v-else>
              <div class="gl-stream-top-actions">
                <button
                  v-if="nextBefore"
                  type="button"
                  class="gl-btn-ghost gl-btn-xs"
                  :disabled="loadingOlder"
                  @click="loadOlder"
                >
                  {{ loadingOlder ? '加载中…' : '加载更早消息' }}
                </button>
                <button
                  v-if="browsingHistory"
                  type="button"
                  class="gl-btn-secondary gl-btn-xs"
                  @click="returnToLatest"
                >
                  返回最新
                </button>
              </div>

              <GiloWelcome v-if="!messages.length" :disabled="sending || startingPrompt" @select="startWithPrompt" />

              <TransitionGroup name="gl-msg-list" tag="div" class="message-turns">
                <article
                  v-for="(item, index) in messages"
                  :id="'coach-message-' + item.id"
                  :key="item.id"
                  class="chat-message"
                  :class="[item.role, { 'is-pending': isWorking(item) }]"
                >
                  <time
                    v-if="index === 0 || messageDate(item) !== messageDate(messages[index - 1])"
                    class="message-date"
                  >
                    {{ messageDate(item) }}
                  </time>

                  <span v-if="item.role !== 'user'" class="message-role">
                    <GiloAvatar v-if="item.role === 'assistant'" :active="isWorking(item)" />
                    <span>{{ item.role === 'assistant' ? 'Gilo · 洛教练' : '系统提示' }}</span>
                  </span>

                  <div class="message-bubble" :class="item.role === 'assistant' ? 'gl-coach-bubble' : 'gl-user-bubble'">
                    <CoachMessageBody
                      v-if="item.content && item.role === 'assistant'"
                      :content="item.content"
                      :annotations="visibleTerms(item.presentation)"
                    />
                    <p v-else-if="item.content" class="message-content">{{ item.content }}</p>

                    <div v-else-if="item.status === 'pending'" class="execution-card gl-glass gl-glass--frosted">
                      <div v-if="isWorking(item)" class="gilo-signal" aria-hidden="true">
                        <i /><i /><i /><i />
                      </div>
                      <span class="execution-current">{{ progressLabel(item.progress?.stage) }}</span>
                      <details v-if="item.progress?.summary?.length" class="execution-details">
                        <summary>查看已获取信息</summary>
                        <p v-for="summary in item.progress.summary" :key="summary.code">
                          {{ summary.message }}<template v-if="summary.count !== null && summary.count !== undefined">：{{ summary.count }} 条</template>
                        </p>
                      </details>
                    </div>

                    <p v-else class="message-state">
                      {{ item.lifecycle === 'cancelled' ? '本轮已停止，未保存模型回答。' : '本轮回复未能完成，可重试。' }}
                    </p>

                    <!-- Progressive disclosure: Facts, Warnings, Structured Response, Limitations, Evidence -->
                    <div v-if="item.role === 'assistant' && item.warnings.length" class="notice-list warning">
                      <p v-for="notice in item.warnings" :key="notice.code">{{ notice.message }}</p>
                    </div>

                    <CoachStructuredResponse
                      v-if="item.role === 'assistant' && item.status === 'completed'"
                      :presentation="item.presentation"
                      :disabled="sending || !!restoredTurn"
                      @question="sendSuggested(item.id, $event)"
                      @proposal="router.push({ path: '/adaptive-weekly-review', query: { proposal_id: String($event) } })"
                    />

                    <div v-if="item.role === 'assistant' && (item.training_fact_context || item.limitations.length || item.evidence_refs.length)" class="gl-evidence-chain">
                      <details v-if="item.training_fact_context" class="fact-details gl-ev-item">
                        <summary>训练事实与统计口径</summary>
                        <div class="gl-ev-body">
                          <p>
                            {{ item.training_fact_context.range_label }}：
                            {{ item.training_fact_context.range_start }} 至 {{ item.training_fact_context.range_end }}
                            （数据截至 {{ item.training_fact_context.as_of }}）
                          </p>
                          <p v-if="item.training_fact_context.sources.length">
                            来源：{{ item.training_fact_context.sources.join('、') }}
                          </p>
                          <p v-if="item.training_fact_context.gaps.length">
                            数据缺口：{{ item.training_fact_context.gaps.join('、') }}
                          </p>
                          <p v-for="issue in item.training_fact_context.issues" :key="issue.code">
                            {{ issue.message }}
                          </p>
                        </div>
                      </details>

                      <details v-if="item.limitations.length" class="notice-list limitation gl-ev-item">
                        <summary>数据缺口与回答限制（{{ item.limitations.length }}）</summary>
                        <div class="gl-ev-body">
                          <p v-for="notice in item.limitations" :key="notice.code">{{ notice.message }}</p>
                        </div>
                      </details>

                      <details v-if="item.evidence_refs.length" class="evidence-details gl-ev-item">
                        <summary>训练知识依据（{{ item.evidence_refs.length }}）</summary>
                        <div class="gl-ev-body">
                          <p v-for="reference in item.evidence_refs" :key="reference.document_id + reference.section">
                            <strong>{{ reference.title }}</strong>：{{ reference.excerpt }}
                            <span v-if="reference.doi" class="evidence-meta">（DOI: {{ reference.doi }}）</span>
                            <span v-if="reference.applicability_notes?.length" class="evidence-meta"> · {{ reference.applicability_notes.join('；') }}</span>
                            <span v-if="reference.conflict_notices?.length" class="evidence-meta"> · 争议提示：{{ reference.conflict_notices.join('；') }}</span>
                          </p>
                        </div>
                      </details>
                    </div>

                    <div class="gl-msg-foot">
                      <button
                        v-if="item.role === 'assistant' && item.content"
                        type="button"
                        class="turn-erase"
                        @click="copyText(item.content)"
                      >
                        复制
                      </button>
                      <button
                        v-if="item.role === 'user' && !item.id.startsWith('local-')"
                        class="turn-erase"
                        type="button"
                        :disabled="sending || !!restoredTurn"
                        @click="eraseTurn(item.id)"
                      >
                        删除此轮
                      </button>
                    </div>
                  </div>
                </article>
              </TransitionGroup>
            </template>
          </div>
        </div>

        <!-- Floating Bottom Composer Dock -->
        <div class="gl-composer-dock">
          <div v-if="submitError" class="submit-error gl-err-strip">
            <span>{{ submitError }}</span>
            <button v-if="retryPayload" type="button" class="gl-btn-secondary gl-btn-xs" @click="retryLastMessage">重试</button>
          </div>

          <section v-if="memoryDraft || memoryDeletion.length || memoryNotice" class="context-entry gl-memory-card" aria-live="polite">
            <div v-if="memoryDraft">
              <strong>{{ describeMemory(memoryDraft) }}</strong>
              <p>这是待确认的记忆{{ memoryDraft.kind.startsWith('GOAL_') ? '；不会更改正式训练目标' : '' }}。</p>
              <div class="gl-btn-row">
                <button type="button" class="gl-btn-primary gl-btn-xs" :disabled="memoryBusy" @click="saveChatMemory">确认保存</button>
                <button type="button" class="gl-btn-secondary gl-btn-xs" :disabled="memoryBusy" @click="editChatMemory">修改表达</button>
                <button type="button" class="gl-btn-ghost gl-btn-xs" :disabled="memoryBusy" @click="dismissChatMemory">不保存</button>
              </div>
            </div>
            <div v-else-if="memoryDeletion.length">
              <strong>选择要删除的记忆及其历史版本</strong>
              <div class="gl-btn-row gl-mt-2">
                <button
                  v-for="row in memoryDeletion"
                  :key="row.id"
                  type="button"
                  class="gl-btn-secondary gl-btn-xs"
                  :disabled="memoryBusy"
                  @click="forgetChatMemory(row.id)"
                >
                  {{ describeMemory(row) }}
                </button>
                <button type="button" class="gl-btn-ghost gl-btn-xs" :disabled="memoryBusy" @click="dismissChatMemory">取消</button>
              </div>
            </div>
            <p v-else>{{ memoryNotice }}</p>
          </section>

          <div class="gl-composer-chips">
            <button
              v-for="chip in quickChips"
              :key="chip"
              type="button"
              class="gl-composer-chip gl-glass gl-glass--frosted"
              :disabled="sending || !!restoredTurn"
              @click="draft = chip"
            >
              {{ chip }}
            </button>
          </div>

          <form
            class="composer gl-composer-glass gl-glass"
            :class="`gl-glass--${preference.glassTier}`"
            @submit.prevent="sendMessage"
          >
            <el-input
              v-model="draft"
              type="textarea"
              :autosize="{ minRows: 1, maxRows: 5 }"
              maxlength="4000"
              placeholder="洛教练，帮我看看最近的训练…"
              :disabled="sending || !!restoredTurn"
              aria-label="发送给 AI 教练的消息"
              class="gl-composer-el-input"
              @keydown="onComposerKeydown"
            />
            <div class="gl-composer-btns">
              <button
                v-if="pendingTurn || restoredTurn"
                type="button"
                class="gl-composer-stop"
                :disabled="cancelling"
                aria-label="停止本轮"
                title="停止本轮"
                @click="stopTurn"
              >
                <AppIcon name="stop" :size="13" />
              </button>
              <button
                type="submit"
                class="gl-composer-send"
                :disabled="!draft.trim() || sending || !!restoredTurn"
                aria-label="发送消息"
              >
                <AppIcon v-if="!sending" name="up" :size="17" :stroke-width="2.2" />
                <AppIcon v-else name="refresh" :size="16" class="gl-spin" />
              </button>
            </div>
          </form>
          <p class="gl-composer-disclaimer">建议仅供训练参考，不替代医疗诊断；Enter 发送，Shift + Enter 换行。</p>
        </div>
      </template>
    </main>

    <!-- Desktop Left Rail: Persistent Conversations & In-thread Search (visually placed left via CSS grid-column) -->
    <aside v-if="isDesktop" class="gl-coach-rail gl-coach-rail--left">
      <form v-if="activeConversationId" class="gl-rail-search" @submit.prevent="findHistory">
        <AppIcon name="search" :size="14" color="var(--dim)" />
        <input
          v-model="historyKeyword"
          aria-label="搜索当前会话"
          placeholder="搜索当前会话…"
          maxlength="80"
        />
        <button
          v-if="historyKeyword.trim().length >= 2"
          type="submit"
          class="gl-rail-search__go"
        >
          查找
        </button>
      </form>

      <div v-if="historyResults !== null" class="gl-history-hits">
        <div class="gl-history-hits__bar">
          <span>搜索结果 ({{ historyResults.length }})</span>
          <button type="button" class="gl-link-btn" @click="historyResults = null; historyKeyword = ''">清空</button>
        </div>
        <p v-if="!historyResults.length" class="gl-rail-empty">本会话没有找到匹配消息。</p>
        <button
          v-for="row in historyResults"
          :key="row.id"
          type="button"
          class="gl-hit-row"
          @click="openHistory(row.id)"
        >
          <small>{{ messageDate(row) }}</small>
          <span>{{ row.content?.slice(0, 72) }}</span>
        </button>
      </div>

      <div class="gl-rail-scroll">
        <button
          v-if="defaultId"
          type="button"
          class="gl-primary-thread-btn"
          :class="{ 'is-active': activeConversationId === defaultId }"
          @click="selectConversation(defaultId)"
        >
          <AppIcon name="gilo" :size="15" />
          <span>回到主对话</span>
        </button>

        <form
          v-if="renamingConversation"
          class="gl-inline-action-card"
          data-testid="coach-rename-form"
          @submit.prevent="submitRenameConversation"
          @keydown.esc.prevent="cancelRenameConversation"
        >
          <label class="gl-inline-action-label" for="coach-rename-desktop">重命名对话</label>
          <input
            id="coach-rename-desktop"
            v-model="renameTitle"
            data-testid="coach-rename-input"
            class="gl-inline-action-input"
            maxlength="160"
            placeholder="例如：10 月训练分析"
            :disabled="renamingBusy"
          />
          <p v-if="renameError" class="gl-inline-action-error" role="alert">{{ renameError }}</p>
          <div class="gl-btn-row">
            <button type="submit" class="gl-btn-primary gl-btn-xs" data-testid="coach-rename-save" :disabled="renamingBusy">
              {{ renamingBusy ? '保存中…' : '保存名称' }}
            </button>
            <button type="button" class="gl-btn-ghost gl-btn-xs" :disabled="renamingBusy" @click="cancelRenameConversation">取消</button>
          </div>
        </form>

        <div
          v-if="deletingConversation"
          class="gl-inline-action-card gl-inline-action-card--warn"
          data-testid="coach-delete-confirm"
          role="alert"
        >
          <strong class="gl-inline-action-label">{{ deletingConversation.isPrimary ? '清除主对话' : '删除会话' }}</strong>
          <p class="gl-inline-action-copy">
            {{
              deletingConversation.isPrimary
                ? '将删除主对话中的消息和摘要，保留独立话题、长期记忆及训练记录。'
                : `删除后无法恢复「${deletingConversation.title}」及其中消息。`
            }}
          </p>
          <div class="gl-btn-row">
            <button type="button" class="gl-btn-danger-sm" data-testid="coach-delete-submit" :disabled="deletingBusy" @click="confirmRemoveConversation">
              {{ deletingBusy ? '删除中…' : deletingConversation.isPrimary ? '清除主对话' : '删除会话' }}
            </button>
            <button type="button" class="gl-btn-ghost gl-btn-xs" :disabled="deletingBusy" @click="cancelRemoveConversation">取消</button>
          </div>
        </div>

        <CoachConversationList
          :items="conversations"
          :active-id="activeConversationId ?? undefined"
          :loading="conversationsLoading"
          @create="createConversation"
          @select="selectConversation"
          @rename="renameConversation"
          @archive="archiveConversation"
          @delete="removeConversation"
        />

        <button
          v-if="conversationPage * 20 < conversationTotal"
          type="button"
          class="gl-btn-ghost gl-w-full"
          :disabled="conversationsLoading"
          @click="refreshConversations(true)"
        >
          更多历史话题
        </button>
      </div>
    </aside>

    <!-- Desktop Right Rail: Live Training Context (on-demand) -->
    <aside v-if="isDesktop && contextPanelOpen" class="gl-coach-rail gl-coach-rail--right">
      <div class="gl-rail-head">
        <strong>实时训练上下文</strong>
        <button type="button" class="gl-icon-mini" aria-label="收起上下文面板" @click="contextPanelOpen = false">
          <AppIcon name="x" :size="15" />
        </button>
      </div>

      <div class="gl-rail-scroll gl-ctx-cards">
        <div class="gl-ctx-card">
          <small class="gl-ctx-label">今日计划 ({{ contextDate }})</small>
          <template v-if="contextWorkouts.length">
            <div v-for="w in contextWorkouts" :key="w.id" class="gl-ctx-workout">
              <strong>{{ w.planned_content }}</strong>
              <span>{{ w.planned_distance_km != null ? `${w.planned_distance_km} km` : '未设距离' }}<template v-if="w.target_pace_text"> · {{ w.target_pace_text }}</template></span>
            </div>
          </template>
          <p v-else class="gl-ctx-empty">今日暂无排定课表</p>
        </div>

        <div class="gl-ctx-card">
          <small class="gl-ctx-label">训练准备度</small>
          <template v-if="contextReadiness">
            <strong class="gl-ctx-val">{{ readinessLabel(contextReadiness.assessment.status) }}</strong>
            <p class="gl-ctx-empty">{{ contextReadiness.assessment.reasons_json?.[0] || '结合体感执行。' }}</p>
          </template>
          <p v-else class="gl-ctx-empty">暂无今日准备度评估（缺失数据不作推测）。</p>
        </div>

        <div class="gl-ctx-card">
          <small class="gl-ctx-label">隐私与边界说明</small>
          <p class="gl-ctx-empty">此面板仅作浏览参考，不会自动写入长期记忆；所有课表修改必须由你主动确认后生效。</p>
        </div>
      </div>
    </aside>

    <!-- Mobile/Compact Conversation Drawer (BottomSheet on mobile, Drawer kept accessible in tests) -->
    <el-drawer v-model="drawerOpen" title="历史会话" direction="ltr" size="86%" class="history-drawer">
      <div class="gl-drawer-inner">
        <button v-if="defaultId" type="button" class="gl-btn-secondary gl-w-full" @click="selectConversation(defaultId)">回到主对话</button>
        <form v-if="activeConversationId" class="gl-rail-search gl-mt-2" @submit.prevent="findHistory">
          <AppIcon name="search" :size="14" color="var(--dim)" />
          <input v-model="historyKeyword" aria-label="搜索当前会话" placeholder="搜索当前会话" maxlength="80" />
          <button type="submit" class="gl-rail-search__go" :disabled="historyKeyword.trim().length < 2">搜索</button>
        </form>
        <div v-if="historyResults !== null" class="gl-history-hits">
          <p v-if="!historyResults.length" class="gl-rail-empty">本会话没有找到匹配消息。</p>
          <button v-for="row in historyResults" :key="row.id" type="button" class="gl-hit-row" @click="openHistory(row.id)">
            <small>{{ messageDate(row) }}</small>
            <span>{{ row.content?.slice(0, 90) }}</span>
          </button>
        </div>
        <form
          v-if="renamingConversation && !isDesktop"
          class="gl-inline-action-card"
          data-testid="coach-rename-form"
          @submit.prevent="submitRenameConversation"
          @keydown.esc.prevent="cancelRenameConversation"
        >
          <label class="gl-inline-action-label" for="coach-rename-drawer">重命名对话</label>
          <input
            id="coach-rename-drawer"
            v-model="renameTitle"
            data-testid="coach-rename-input"
            class="gl-inline-action-input"
            maxlength="160"
            placeholder="例如：10 月训练分析"
            :disabled="renamingBusy"
          />
          <p v-if="renameError" class="gl-inline-action-error" role="alert">{{ renameError }}</p>
          <div class="gl-btn-row">
            <button type="submit" class="gl-btn-primary gl-btn-xs" data-testid="coach-rename-save" :disabled="renamingBusy">
              {{ renamingBusy ? '保存中…' : '保存名称' }}
            </button>
            <button type="button" class="gl-btn-ghost gl-btn-xs" :disabled="renamingBusy" @click="cancelRenameConversation">取消</button>
          </div>
        </form>

        <div
          v-if="deletingConversation && !isDesktop"
          class="gl-inline-action-card gl-inline-action-card--warn"
          data-testid="coach-delete-confirm"
          role="alert"
        >
          <strong class="gl-inline-action-label">{{ deletingConversation.isPrimary ? '清除主对话' : '删除会话' }}</strong>
          <p class="gl-inline-action-copy">
            {{
              deletingConversation.isPrimary
                ? '将删除主对话中的消息和摘要，保留独立话题、长期记忆及训练记录。'
                : `删除后无法恢复「${deletingConversation.title}」及其中消息。`
            }}
          </p>
          <div class="gl-btn-row">
            <button type="button" class="gl-btn-danger-sm" data-testid="coach-delete-submit" :disabled="deletingBusy" @click="confirmRemoveConversation">
              {{ deletingBusy ? '删除中…' : deletingConversation.isPrimary ? '清除主对话' : '删除会话' }}
            </button>
            <button type="button" class="gl-btn-ghost gl-btn-xs" :disabled="deletingBusy" @click="cancelRemoveConversation">取消</button>
          </div>
        </div>

        <CoachConversationList
          :items="conversations"
          :active-id="activeConversationId ?? undefined"
          :loading="conversationsLoading"
          @create="createConversation"
          @select="selectConversation"
          @rename="renameConversation"
          @archive="archiveConversation"
          @delete="removeConversation"
        />
        <button
          v-if="conversationPage * 20 < conversationTotal"
          type="button"
          class="gl-btn-ghost gl-w-full"
          :disabled="conversationsLoading"
          @click="refreshConversations(true)"
        >
          更多历史话题
        </button>
      </div>
    </el-drawer>

    <!-- Mobile Training Context BottomSheet -->
    <BottomSheet v-model="contextSheetOpen" title="实时训练上下文">
      <div class="gl-ctx-cards">
        <div class="gl-ctx-card">
          <small class="gl-ctx-label">今日计划 ({{ contextDate }})</small>
          <template v-if="contextWorkouts.length">
            <div v-for="w in contextWorkouts" :key="w.id" class="gl-ctx-workout">
              <strong>{{ w.planned_content }}</strong>
              <span>{{ w.planned_distance_km != null ? `${w.planned_distance_km} km` : '未设距离' }}</span>
            </div>
          </template>
          <p v-else class="gl-ctx-empty">今日暂无排定课表</p>
        </div>
        <div class="gl-ctx-card">
          <small class="gl-ctx-label">训练准备度</small>
          <p class="gl-ctx-empty">{{ contextReadiness ? readinessLabel(contextReadiness.assessment.status) : '暂无今日准备度评估' }}</p>
        </div>
        <div class="gl-ctx-card">
          <small class="gl-ctx-label">安全边界</small>
          <p class="gl-ctx-empty">建议仅供训练参考，不替代医生或专业教练；修改正式计划须经你确认。</p>
        </div>
      </div>
    </BottomSheet>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import {
  describeMemory,
  visibleTerms,
  type FollowUpRef,
  type MemoryCandidate,
  type MemoryRow,
  type SuggestedQuestion,
} from '@gaitlogic/shared'
import { AppIcon, BottomSheet, useBreakpoints, useTheme } from '@/design-system'
import { coachEntryPrompt, localDate } from '@/utils/coreExperience'
import { shouldSubmitCoachMessage } from '@/utils/coachKeyboard'
import CoachConversationList from '@/components/coach/CoachConversationList.vue'
import CoachStructuredResponse from '@/components/coach/CoachStructuredResponse.vue'
import CoachMessageBody from '@/components/coach/CoachMessageBody.vue'
import GiloAvatar from '@/components/coach/GiloAvatar.vue'
import GiloWelcome from '@/components/coach/GiloWelcome.vue'
import GiloAutomationPanel from '@/components/coach/GiloAutomationPanel.vue'
import {
  cancelCoachTurn,
  createCoachConversation,
  deleteCoachConversation,
  eraseCoachMessage,
  getCoachAgentErrorMessage,
  getCoachConversationTurnStatus,
  getCoachMessageAround,
  getCoachTimeline,
  getDefaultCoachConversation,
  listCoachConversations,
  searchCoachHistory,
  sendCoachConversationMessage,
  updateCoachConversation,
} from '@/api/coachAgent'
import { listTodayWorkouts } from '@/api/plannedWorkouts'
import { getTodayReadiness } from '@/api/trainingReadiness'
import { getStoredToken } from '@/api/auth'
import type { CoachConversation, CoachStoredMessage, CoachTurnProgress, CoachTurnStage } from '@/types/coachAgent'
import type { PlannedWorkout, TrainingReadinessToday, TrainingStatus } from '@/types/models'
import { confirmMemory, deleteMemory, fetchMemoryRows, previewMemory } from '@/api/runnerMemory'

const { isDesktop } = useBreakpoints()
const { preference } = useTheme()
const route = useRoute()
const router = useRouter()

const contextPanelOpen = ref(typeof window !== 'undefined' ? window.innerWidth >= 1280 : true)
const contextSheetOpen = ref(false)
const contextDate = ref(localDate())
const contextWorkouts = ref<PlannedWorkout[]>([])
const contextReadiness = ref<TrainingReadinessToday | null>(null)

const quickChips = [
  '我今天该怎么跑？',
  '帮我总结最近 7 天的负荷趋势',
  '当前恢复状态适合上强度课吗？',
  '解释一下 M 配速和 T 配速的区别',
]

function isWorking(message: CoachStoredMessage) {
  return message.status === 'pending' && !message.progress?.terminal && !['COMPLETED', 'FAILED'].includes(message.progress?.stage || '')
}

function readinessLabel(status: TrainingStatus) {
  return { insufficient_data: '数据不足', normal: '状态稳定', watch: '关注恢复', reduce_load: '建议降负荷' }[status]
}

async function copyText(text: string) {
  try {
    await navigator.clipboard?.writeText(text)
    ElMessage.success('已复制回答内容')
  } catch {
    /* ignore clipboard permission refusal */
  }
}

const conversations = ref<CoachConversation[]>([])
const conversationPage = ref(1)
const conversationTotal = ref(0)
const messages = ref<CoachStoredMessage[]>([])
const activeConversationId = ref<string | null>(null)
const defaultId = ref<string | null>(null)
const nextBefore = ref<number | null>(null)
const loadingOlder = ref(false)
const browsingHistory = ref(false)
const historyKeyword = ref('')
const historyResults = ref<CoachStoredMessage[] | null>(null)
const pendingTurn = ref<{ conversation: string; turn: string } | null>(null)
const restoredTurn = ref<{ conversation: string; turn: string } | null>(null)
let restoreTimer: number | undefined
let activeStream: AbortController | null = null
let stoppedTurn: string | null = null
const cancelling = ref(false)
let historyGeneration = 0

const memoryDraft = ref<MemoryCandidate | null>(null)
const memoryDeletion = ref<MemoryRow[]>([])
const memoryNotice = ref('')
const memoryBusy = ref(false)
let memoryText = ''

function dismissChatMemory() {
  memoryDraft.value = null
  memoryDeletion.value = []
  memoryNotice.value = ''
  memoryText = ''
}
watch(activeConversationId, dismissChatMemory)
function editChatMemory() {
  draft.value = memoryText
  dismissChatMemory()
}
async function saveChatMemory() {
  if (!memoryDraft.value || memoryBusy.value) return
  const id = activeConversationId.value
  memoryBusy.value = true
  try {
    await confirmMemory(memoryDraft.value)
    if (id === activeConversationId.value) {
      dismissChatMemory()
      memoryNotice.value = '已保存。未改动正式训练计划。'
    }
  } catch {
    if (id === activeConversationId.value) {
      dismissChatMemory()
      memoryNotice.value = '未完成确认，可到记忆管理核对是否有待确认项。'
    }
  } finally {
    memoryBusy.value = false
  }
}
async function forgetChatMemory(id: number) {
  if (memoryBusy.value) return
  const conversation = activeConversationId.value
  memoryBusy.value = true
  try {
    await deleteMemory(id)
    if (conversation === activeConversationId.value) {
      dismissChatMemory()
      memoryNotice.value = '已删除长期记忆；源对话未删除。'
    }
  } catch {
    if (conversation === activeConversationId.value) {
      dismissChatMemory()
      memoryNotice.value = '删除未完成，请到记忆管理核对。'
    }
  } finally {
    memoryBusy.value = false
  }
}

const conversationsLoading = ref(false)
const messagesLoading = ref(false)
const sending = ref(false)
const startingPrompt = ref(false)
const drawerOpen = ref(false)
const draft = ref('')
const preparingEntry = ref(false)
const consumedEntry = ref<string | null>(null)
const proposalEntry = computed(() =>
  typeof route?.query.proposal_id === 'string' && /^[1-9]\d{0,15}$/.test(route.query.proposal_id)
    ? route.query.proposal_id
    : null,
)
const pendingProposalRef = ref<string | null>(null)
const entryKey = computed(() => JSON.stringify([route?.query.topic, route?.query.date, proposalEntry.value]))
const entryPrompt = computed(() =>
  consumedEntry.value === entryKey.value
    ? null
    : proposalEntry.value
      ? '请解释这份待确认训练调整方案，以及需要核对的条件。'
      : coachEntryPrompt(route?.query.topic, route?.query.date),
)
watch(entryKey, () => {
  consumedEntry.value = null
})

async function prepareContextConversation() {
  if (!entryPrompt.value || sending.value || preparingEntry.value) return
  const prompt = entryPrompt.value
  const key = entryKey.value
  preparingEntry.value = true
  try {
    if (draft.value.trim()) {
      try {
        await ElMessageBox.confirm('当前有未发送的问题，是否放弃并准备新问题？', '保留未发送内容', {
          confirmButtonText: '准备新问题',
          cancelButtonText: '继续编辑',
        })
      } catch {
        return
      }
    }
    if (proposalEntry.value && defaultId.value && activeConversationId.value !== defaultId.value) {
      await selectConversation(defaultId.value)
    }
    if (proposalEntry.value ? !!activeConversationId.value : await createConversation()) {
      pendingProposalRef.value = proposalEntry.value
      draft.value = prompt
      consumedEntry.value = key
      const query = { ...route.query }
      delete query.topic
      delete query.date
      delete query.proposal_id
      try {
        await router.replace({ path: route.path || '/coach', query, hash: route.hash })
      } catch {
        ElMessage.warning('问题已放入对话，但地址未更新；刷新后可能再次显示入口提示。')
      }
    }
  } finally {
    preparingEntry.value = false
  }
}

const submitError = ref('')
const retryPayload = ref<{ message: string; turnId: string; followUp?: FollowUpRef; proposalRef?: string } | null>(null)
const messageListRef = ref<HTMLElement | null>(null)
const viewportHeight = ref<number | null>(null)
const viewportWidth = ref(typeof window !== 'undefined' ? window.innerWidth : 1440)
const shortViewport = computed(() => viewportWidth.value <= 768 && viewportHeight.value !== null && viewportHeight.value < 550)
const viewportStyle = computed(() =>
  viewportHeight.value && !isDesktop.value
    ? { '--coach-viewport-height': `${viewportHeight.value}px` }
    : undefined,
)

function updateViewport() {
  viewportHeight.value = window.visualViewport?.height ?? window.innerHeight
  viewportWidth.value = window.innerWidth
}
function onComposerKeydown(event: KeyboardEvent) {
  if (shouldSubmitCoachMessage(event, window.innerWidth <= 768)) {
    event.preventDefault()
    void sendMessage()
  }
}

onMounted(() => {
  updateViewport()
  window.visualViewport?.addEventListener('resize', updateViewport)
  window.addEventListener('resize', updateViewport)
})
onBeforeUnmount(() => {
  window.visualViewport?.removeEventListener('resize', updateViewport)
  window.removeEventListener('resize', updateViewport)
})

let progressPollToken = 0

const progressLabels: Record<CoachTurnStage, string> = {
  QUEUED: '正在排队准备本轮分析',
  CONTEXT_LOADING: '正在准备对话上下文',
  FACTS_LOADING: '正在读取训练数据',
  FACTS_READY: '已获取训练事实，正在组织分析',
  GENERATING: '正在生成训练分析',
  VALIDATING: '正在核对回答',
  COMPLETED: '分析已完成',
  FAILED: '本轮分析未能完成',
}

function progressLabel(stage?: CoachTurnStage): string {
  return stage ? progressLabels[stage] : progressLabels.QUEUED
}

function turnId(): string {
  return crypto.randomUUID ? crypto.randomUUID().replace(/-/g, '') : `${Date.now()}_${Math.random().toString(36).slice(2)}`
}

async function refreshConversations(more = false): Promise<void> {
  conversationsLoading.value = true
  try {
    const page = more ? await listCoachConversations(conversationPage.value + 1) : await listCoachConversations()
    if (more) {
      const ids = new Set(conversations.value.map((item) => item.id))
      conversations.value.push(...page.items.filter((item) => !ids.has(item.id)))
    } else {
      conversations.value = page.items
    }
    conversationPage.value = page.page
    conversationTotal.value = page.total
  } finally {
    conversationsLoading.value = false
  }
}

async function loadMessages(id: string): Promise<void> {
  const generation = ++historyGeneration
  messagesLoading.value = true
  submitError.value = ''
  retryPayload.value = null
  let loaded = false
  try {
    const page = await getCoachTimeline(id)
    if (generation !== historyGeneration || activeConversationId.value !== id) return
    messages.value = page.items
    watchRestoredTurn(id, page.active_turn_id)
    nextBefore.value = page.next_before ?? null
    browsingHistory.value = false
    loaded = true
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  } finally {
    if (generation === historyGeneration) messagesLoading.value = false
  }
  if (loaded && activeConversationId.value === id) await scrollToBottom()
}

async function selectConversation(id: string): Promise<void> {
  pendingProposalRef.value = null
  stopProgressPolling()
  window.clearTimeout(restoreTimer)
  restoredTurn.value = null
  activeConversationId.value = id
  historyResults.value = null
  historyKeyword.value = ''
  drawerOpen.value = false
  await loadMessages(id)
}

function watchRestoredTurn(id: string, turn?: string | null) {
  window.clearTimeout(restoreTimer)
  restoredTurn.value = turn && !pendingTurn.value ? { conversation: id, turn } : null
  if (restoredTurn.value) {
    restoreTimer = window.setTimeout(async () => {
      if (activeConversationId.value !== id || sending.value) return
      try {
        const page = await getCoachTimeline(id)
        if (activeConversationId.value !== id || sending.value) return
        if (!browsingHistory.value) {
          messages.value = page.items
          nextBefore.value = page.next_before ?? null
        }
        watchRestoredTurn(id, page.active_turn_id)
      } catch {
        if (activeConversationId.value === id) watchRestoredTurn(id, turn)
      }
    }, 1800)
  }
}

function messageDate(item: CoachStoredMessage): string {
  if (!item.completed_at) return item.created_at.slice(0, 10)
  const raw = item.completed_at
  const value = new Date(/(?:Z|[+-]\d\d:\d\d)$/.test(raw) ? raw : raw + 'Z')
  return Number.isNaN(value.valueOf()) ? '' : value.toLocaleDateString('zh-CN')
}

async function loadOlder(): Promise<void> {
  const id = activeConversationId.value
  const before = nextBefore.value
  const generation = historyGeneration
  const list = messageListRef.value
  if (!id || !before || !list || loadingOlder.value) return
  loadingOlder.value = true
  try {
    const page = await getCoachTimeline(id, before)
    if (historyGeneration !== generation || activeConversationId.value !== id) return
    const { scrollTop, scrollHeight } = list
    const included = new Set(messages.value.map((row) => row.id))
    messages.value = [...page.items.filter((row) => !included.has(row.id)), ...messages.value]
    nextBefore.value = page.next_before ?? null
    browsingHistory.value = true
    await nextTick()
    if (historyGeneration === generation) list.scrollTop = scrollTop + list.scrollHeight - scrollHeight
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  } finally {
    loadingOlder.value = false
  }
}

async function findHistory(): Promise<void> {
  const id = activeConversationId.value
  const keyword = historyKeyword.value.trim()
  if (!id || keyword.length < 2) return
  try {
    const page = await searchCoachHistory(id, keyword)
    if (activeConversationId.value === id && historyKeyword.value.trim() === keyword) {
      historyResults.value = page.items
    }
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  }
}

async function openHistory(messageId: string): Promise<void> {
  const id = activeConversationId.value
  const generation = ++historyGeneration
  if (!id) return
  try {
    const page = await getCoachMessageAround(id, messageId)
    if (generation !== historyGeneration || activeConversationId.value !== id) return
    messages.value = page.items
    nextBefore.value = page.next_before ?? null
    browsingHistory.value = true
    drawerOpen.value = false
    await nextTick()
    document.getElementById('coach-message-' + messageId)?.scrollIntoView?.({ block: 'center' })
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  }
}

function returnToLatest() {
  if (activeConversationId.value) void loadMessages(activeConversationId.value)
}

async function stopTurn() {
  const target = pendingTurn.value || restoredTurn.value
  if (!target || cancelling.value) return
  cancelling.value = true
  try {
    const result = await cancelCoachTurn(target.conversation, target.turn)
    if (result.lifecycle === 'cancelled') {
      if (pendingTurn.value?.turn === target.turn && pendingTurn.value.conversation === target.conversation) {
        stoppedTurn = target.turn
        activeStream?.abort()
      } else if (activeConversationId.value === target.conversation) {
        await loadMessages(target.conversation)
      }
      ElMessage.info('已停止本轮；远端是否停止推理未知。')
    }
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  } finally {
    cancelling.value = false
  }
}

async function eraseTurn(messageId: string) {
  const id = activeConversationId.value
  if (!id || sending.value || restoredTurn.value) return
  try {
    await ElMessageBox.confirm('删除这一轮问题和回答，并清除本会话已保存的历史摘录。训练记录和长期记忆不受影响。', '删除此轮', {
      type: 'warning',
    })
    if (activeConversationId.value !== id) return
    await eraseCoachMessage(id, messageId)
    await loadMessages(id)
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(getCoachAgentErrorMessage(error))
  }
}

async function createConversation(): Promise<boolean> {
  try {
    const conversation = await createCoachConversation()
    await refreshConversations()
    await selectConversation(conversation.id)
    return true
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
    return false
  }
}

async function startWithPrompt(prompt: string): Promise<void> {
  if (startingPrompt.value || sending.value) return
  startingPrompt.value = true
  try {
    if (!activeConversationId.value && !(await createConversation())) return
    draft.value = prompt
    await sendMessage()
  } finally {
    startingPrompt.value = false
  }
}

async function sendMessage(): Promise<void> {
  const message = draft.value.trim()
  if (!message || !activeConversationId.value || sending.value || memoryBusy.value || restoredTurn.value) return
  if (browsingHistory.value) {
    const target = activeConversationId.value
    await loadMessages(target)
    if (activeConversationId.value !== target || sending.value) return
  }
  dismissChatMemory()
  if (message.length <= 200 && /^(?:请)?记住|^(?:请)?忘掉|^(?:我)?这周|^以后(?:周|每周|目标)|^我考虑跑|^我不准备跑/.test(message)) {
    const id = activeConversationId.value
    memoryBusy.value = true
    try {
      if (/^(?:请)?忘掉/.test(message)) {
        const state = await fetchMemoryRows()
        if (id !== activeConversationId.value) return
        const kind = /阈值|课型|间歇|节奏|坡跑/.test(message)
          ? 'SESSION_FORMAT'
          : /临时|这周/.test(message)
            ? 'TEMP_REST_DAY'
            : /休息日/.test(message)
              ? 'REST_DAY'
              : /详略|回答/.test(message)
                ? 'ANSWER_DETAIL'
                : null
        memoryDeletion.value = state.items.filter((item) => item.status === 'active' && (!kind || item.kind === kind))
        if (!memoryDeletion.value.length) memoryNotice.value = '没有可删除的有效记忆。'
        draft.value = ''
        return
      }
      const candidate = await previewMemory(message)
      if (id !== activeConversationId.value) return
      if (candidate) {
        memoryText = message
        memoryDraft.value = candidate
        draft.value = ''
        return
      }
    } catch {
      if (id !== activeConversationId.value) return
      if (/^(?:请)?(?:记住|忘掉)/.test(message)) {
        memoryNotice.value = '记忆功能暂不可用，没有写入或删除。'
        return
      }
    } finally {
      memoryBusy.value = false
    }
  }
  const payload = { message, turnId: turnId(), proposalRef: pendingProposalRef.value || undefined }
  pendingProposalRef.value = null
  draft.value = ''
  await submit(payload)
}

async function sendSuggested(messageId: string, question: SuggestedQuestion): Promise<void> {
  if (sending.value || restoredTurn.value || startingPrompt.value) return
  startingPrompt.value = true
  try {
    const primary = defaultId.value || (await getDefaultCoachConversation()).id
    if (activeConversationId.value !== primary) await selectConversation(primary)
    if (activeConversationId.value === primary && !restoredTurn.value && !sending.value) {
      await submit({ message: question.question, turnId: turnId(), followUp: { message_id: messageId, question_id: question.id } })
    }
  } finally {
    startingPrompt.value = false
  }
}

async function retryLastMessage(): Promise<void> {
  if (retryPayload.value && !sending.value) await submit(retryPayload.value, true)
}

function stopProgressPolling(): void {
  progressPollToken += 1
}

function queuedProgress(): CoachTurnProgress {
  return { stage: 'QUEUED', sequence: 0, summary: [], terminal: false }
}

function showOptimisticTurn(payload: { message: string; turnId: string }, retry: boolean): string {
  const localAssistantId = `pending-${payload.turnId}`
  if (retry) {
    const failedIndex = [...messages.value]
      .map((item) => item.role === 'assistant' && item.status === 'failed')
      .lastIndexOf(true)
    if (failedIndex >= 0) {
      messages.value[failedIndex] = {
        ...messages.value[failedIndex],
        content: null,
        status: 'pending',
        progress: queuedProgress(),
      }
      return messages.value[failedIndex].id
    }
  }
  const timestamp = new Date().toISOString()
  const nextSequence = Math.max(0, ...messages.value.map((item) => item.sequence_no)) + 1
  messages.value.push(
    {
      id: `local-user-${payload.turnId}`,
      role: 'user',
      content: payload.message,
      status: 'completed',
      sequence_no: nextSequence,
      evidence_refs: [],
      created_at: timestamp,
      warnings: [],
      limitations: [],
      tool_calls: [],
    },
    {
      id: localAssistantId,
      role: 'assistant',
      content: null,
      status: 'pending',
      sequence_no: nextSequence + 1,
      evidence_refs: [],
      created_at: timestamp,
      warnings: [],
      limitations: [],
      tool_calls: [],
      progress: queuedProgress(),
    },
  )
  void scrollToBottom()
  return localAssistantId
}

function applyProgress(localAssistantId: string, progress: CoachTurnProgress): void {
  const index = messages.value.findIndex((item) => item.id === localAssistantId)
  if (index >= 0) messages.value[index] = { ...messages.value[index], progress }
}

async function pollTurnProgress(
  conversationId: string,
  clientTurnId: string,
  localAssistantId: string,
): Promise<void> {
  const token = ++progressPollToken
  let delayMs = 700
  while (token === progressPollToken && activeConversationId.value === conversationId) {
    try {
      const status = await getCoachConversationTurnStatus(conversationId, clientTurnId)
      if (token !== progressPollToken || activeConversationId.value !== conversationId) return
      applyProgress(localAssistantId, status.progress)
      if (status.progress.terminal || status.message_status !== 'pending') return
    } catch {
      /* reservation race */
    }
    await new Promise<void>((resolve) => window.setTimeout(resolve, delayMs))
    delayMs = Math.min(2000, Math.round(delayMs * 1.35))
  }
}

async function submit(
  payload: { message: string; turnId: string; followUp?: FollowUpRef; proposalRef?: string },
  retry = false,
): Promise<void> {
  if (!activeConversationId.value) return
  const conversationId = activeConversationId.value
  sending.value = true
  pendingTurn.value = { conversation: conversationId, turn: payload.turnId }
  submitError.value = ''
  retryPayload.value = null
  const localAssistantId = showOptimisticTurn(payload, retry)
  const controller = new AbortController()
  activeStream = controller
  void pollTurnProgress(conversationId, payload.turnId, localAssistantId)
  try {
    let stageSequence = 0
    const result = await sendCoachConversationMessage(conversationId, payload.message, payload.turnId, {
      signal: controller.signal,
      followUp: payload.followUp,
      proposalRef: payload.proposalRef,
      onAnswer: (content) => {
        if (activeConversationId.value !== conversationId || controller.signal.aborted) return
        const row = messages.value.find((item) => item.id === localAssistantId)
        if (row) {
          row.content = content
          if (!userScrolledUp.value) void scrollToBottom()
        }
      },
      onStage: (stage, summary) => {
        if (activeConversationId.value !== conversationId || controller.signal.aborted) return
        if (!stageSequence) stopProgressPolling()
        const current = messages.value.find((row) => row.id === localAssistantId)?.progress
        if (current && current.sequence > stageSequence) stageSequence = current.sequence
        applyProgress(localAssistantId, { stage, summary, sequence: ++stageSequence, terminal: false })
      },
    })
    if (activeConversationId.value === conversationId && !browsingHistory.value) await loadMessages(conversationId)
    await refreshConversations()
    if (result.status !== 'completed' && result.lifecycle !== 'cancelled') {
      submitError.value = '本轮教练回复未完成，原问题已安全保存。'
      retryPayload.value = payload
    }
  } catch (error) {
    if (stoppedTurn === payload.turnId) {
      if (activeConversationId.value === conversationId && !browsingHistory.value) await loadMessages(conversationId)
      return
    }
    submitError.value = getCoachAgentErrorMessage(error)
    retryPayload.value = payload
    stopProgressPolling()
    try {
      const status = await getCoachConversationTurnStatus(conversationId, payload.turnId)
      if (activeConversationId.value === conversationId && !browsingHistory.value) {
        pendingTurn.value = null
        await loadMessages(conversationId)
        if (status.message_status === 'completed' || status.lifecycle === 'cancelled') {
          retryPayload.value = null
          submitError.value = ''
          return
        }
        if (!status.progress.terminal) {
          retryPayload.value = null
          submitError.value = '连接已中断，正在核对本轮服务端状态。'
          watchRestoredTurn(conversationId, payload.turnId)
          return
        }
        return
      }
    } catch {
      /* preserve retry payload */
    }
    const pending = messages.value.find((item) => item.id === localAssistantId)
    if (pending) {
      pending.status = 'failed'
      pending.progress = {
        ...pending.progress,
        stage: 'FAILED',
        sequence: (pending.progress?.sequence || 0) + 1,
        summary: pending.progress?.summary || [],
        terminal: true,
      }
    }
  } finally {
    stopProgressPolling()
    if (activeStream === controller) activeStream = null
    if (stoppedTurn === payload.turnId) stoppedTurn = null
    pendingTurn.value = null
    sending.value = false
  }
}

async function archiveConversation(id: string): Promise<void> {
  try {
    await updateCoachConversation(id, { status: 'archived' })
    await refreshConversations()
    if (activeConversationId.value === id) activeConversationId.value = null
    drawerOpen.value = false
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  }
}

const renamingConversation = ref<{ id: string; currentTitle: string } | null>(null)
const renameTitle = ref('')
const renameError = ref('')
const renamingBusy = ref(false)
const deletingConversation = ref<{ id: string; isPrimary: boolean; title: string } | null>(null)
const deletingBusy = ref(false)

function renameConversation(id: string, currentTitle: string): void {
  deletingConversation.value = null
  renameError.value = ''
  renameTitle.value = currentTitle
  renamingConversation.value = { id, currentTitle }
  void nextTick(() => {
    const input = document.querySelector<HTMLInputElement>('[data-testid="coach-rename-input"]')
    input?.focus()
    input?.select()
  })
}

function cancelRenameConversation(): void {
  renamingConversation.value = null
  renameTitle.value = ''
  renameError.value = ''
}

async function submitRenameConversation(): Promise<void> {
  if (!renamingConversation.value || renamingBusy.value) return
  const title = renameTitle.value.trim()
  if (!title) {
    renameError.value = '对话名称不能为空'
    return
  }
  if (title.length > 160) {
    renameError.value = '对话名称不能超过 160 个字符'
    return
  }
  const { id, currentTitle } = renamingConversation.value
  if (title === currentTitle.trim()) {
    cancelRenameConversation()
    return
  }
  renamingBusy.value = true
  renameError.value = ''
  try {
    await updateCoachConversation(id, { title })
    await refreshConversations()
    ElMessage.success('对话名称已更新')
    cancelRenameConversation()
  } catch (error) {
    renameError.value = getCoachAgentErrorMessage(error)
  } finally {
    renamingBusy.value = false
  }
}

function removeConversation(id: string): void {
  cancelRenameConversation()
  const target = conversations.value.find((item) => item.id === id)
  deletingConversation.value = {
    id,
    isPrimary: id === defaultId.value,
    title: target?.title || '该会话',
  }
}

function cancelRemoveConversation(): void {
  deletingConversation.value = null
}

async function confirmRemoveConversation(): Promise<void> {
  if (!deletingConversation.value || deletingBusy.value) return
  const { id } = deletingConversation.value
  deletingBusy.value = true
  try {
    await deleteCoachConversation(id)
    if (activeConversationId.value === id) {
      stopProgressPolling()
      activeConversationId.value = null
      messages.value = []
    }
    if (id === defaultId.value) {
      const nextPrimary = await getDefaultCoachConversation()
      defaultId.value = nextPrimary.id
      await selectConversation(nextPrimary.id)
    }
    await refreshConversations()
    deletingConversation.value = null
    drawerOpen.value = false
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  } finally {
    deletingBusy.value = false
  }
}

const userScrolledUp = ref(false)
function handleMessageScroll(): void {
  const el = messageListRef.value
  if (!el) return
  userScrolledUp.value = el.scrollHeight - el.scrollTop - el.clientHeight > 96
}

async function scrollToBottom(force = false): Promise<void> {
  if (!force && userScrolledUp.value) return
  await nextTick()
  if (messageListRef.value) messageListRef.value.scrollTop = messageListRef.value.scrollHeight
}

async function loadContextSummary() {
  if (!getStoredToken()) return
  try {
    contextWorkouts.value = await listTodayWorkouts(contextDate.value)
  } catch {
    contextWorkouts.value = []
  }
  try {
    contextReadiness.value = await getTodayReadiness()
  } catch {
    contextReadiness.value = null
  }
}

onMounted(async () => {
  void loadContextSummary()
  try {
    const primary = await getDefaultCoachConversation()
    defaultId.value = primary.id
    await Promise.all([refreshConversations(), selectConversation(primary.id)])
  } catch (error) {
    ElMessage.error(getCoachAgentErrorMessage(error))
  }
})

onBeforeUnmount(() => {
  stopProgressPolling()
  activeStream?.abort()
  window.clearTimeout(restoreTimer)
  activeConversationId.value = null
})
</script>

<style scoped>
.gl-coach-workspace {
  height: 100%;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
  padding: 8px 22px 16px;
  overflow: hidden;
}

@media (min-width: 1024px) {
  .gl-coach-workspace {
    grid-template-columns: 268px minmax(0, 1fr);
  }
  .gl-coach-workspace.has-context-rail {
    grid-template-columns: 268px minmax(0, 1fr) 292px;
  }
  .gl-coach-rail--left {
    grid-column: 1;
    grid-row: 1;
  }
  .gl-coach-main {
    grid-column: 2;
    grid-row: 1;
  }
  .gl-coach-rail--right {
    grid-column: 3;
    grid-row: 1;
  }
}

/* Left / Right Desktop Rails */
.gl-coach-rail {
  min-height: 0;
  display: flex;
  flex-direction: column;
  border-radius: var(--radius-lg);
  border: 1px solid var(--edge);
  background: var(--paper);
  box-shadow: inset 0 1px 0 var(--hi), var(--sh);
  overflow: hidden;
}

.gl-rail-head {
  padding: 13px 15px;
  border-bottom: 1px solid var(--rule);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 13.5px;
  color: var(--ink);
  flex-shrink: 0;
}

.gl-rail-search {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 10px 12px 6px;
  padding: 6px 10px;
  border-radius: 11px;
  background: var(--wash);
  border: 1px solid var(--rule);
}

.gl-rail-search input {
  flex: 1;
  min-width: 0;
  border: 0;
  outline: 0;
  background: transparent;
  font-size: 12.5px;
  color: var(--ink);
}

.gl-rail-search__go {
  border: 0;
  background: transparent;
  color: var(--a);
  font-size: 12px;
  font-weight: 650;
  cursor: pointer;
}

.gl-rail-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 8px 10px 12px;
}

.gl-primary-thread-btn {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 11px;
  margin-bottom: 8px;
  border-radius: 11px;
  border: 1px solid var(--rule);
  background: var(--wash);
  color: var(--ink);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: background-color var(--dur-fast) ease, color var(--dur-fast) ease;
}

.gl-primary-thread-btn.is-active {
  background: var(--soft);
  color: var(--a);
  border-color: color-mix(in srgb, var(--vivid) 28%, var(--edge));
}

.gl-history-hits {
  margin: 4px 10px 8px;
  padding: 8px;
  border-radius: 11px;
  background: var(--wash);
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.gl-history-hits__bar {
  display: flex;
  justify-content: space-between;
  font-size: 11.5px;
  color: var(--mut);
}

.gl-hit-row {
  text-align: left;
  padding: 6px 8px;
  border-radius: 8px;
  border: 0;
  background: var(--paper);
  cursor: pointer;
  font-size: 12px;
  color: var(--ink);
}

.gl-hit-row small {
  display: block;
  font-size: 10.5px;
  color: var(--dim);
}

.gl-rail-empty {
  margin: 8px 0;
  font-size: 12px;
  color: var(--mut);
}

/* Main Center Chat Column */
.gl-coach-main {
  min-height: 0;
  display: flex;
  flex-direction: column;
  border-radius: var(--radius-lg);
  border: 1px solid var(--edge);
  background: var(--paper);
  box-shadow: inset 0 1px 0 var(--hi), var(--sh);
  overflow: hidden;
  position: relative;
}

.gl-coach-head {
  padding: 14px 18px;
  min-height: 68px;
  border-bottom: 1px solid var(--rule);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-shrink: 0;
}

.gilo-heading {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
}

.gl-head-copy {
  min-width: 0;
}

.eyebrow {
  margin: 0;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.04em;
  color: var(--a);
  text-transform: uppercase;
}

.gl-head-copy h1 {
  margin: 1px 0 0;
  font-size: 16.5px;
  font-weight: 760;
  color: var(--ink);
  line-height: 1.25;
}

.gilo-tagline {
  margin: 1px 0 0;
  font-size: 11.5px;
  color: var(--dim);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.gl-head-actions {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-shrink: 0;
}

.gl-head-icon-btn,
.gl-icon-mini {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  border: 0;
  background: var(--wash);
  color: var(--ink);
  display: grid;
  place-items: center;
  cursor: pointer;
}

.gl-ctx-toggle,
.gl-head-history-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 32px;
  padding: 0 11px;
  border-radius: 999px;
  border: 1px solid var(--rule);
  background: var(--wash);
  color: var(--mut);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}

.gl-ctx-toggle.is-active {
  background: var(--soft);
  color: var(--a);
  border-color: color-mix(in srgb, var(--vivid) 28%, var(--edge));
}

.gl-automation-wrap {
  padding: 0 16px;
}

.gl-context-banner {
  margin: 10px 16px 0;
  padding: 12px 14px;
  border-radius: 14px;
  background: var(--soft);
  border: 1px solid color-mix(in srgb, var(--vivid) 26%, var(--edge));
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.gl-context-banner strong {
  font-size: 13px;
  color: var(--ink);
}

.gl-context-banner p {
  margin: 2px 0;
  font-size: 13px;
  color: var(--ink);
}

.gl-context-banner small {
  font-size: 11px;
  color: var(--mut);
}

/* Scrollable Message Stream */
.gl-empty-wrap {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  align-items: safe center;
  justify-content: center;
  padding: 20px 20px 168px;
}

.gl-msg-stream {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 16px 20px 200px;
  overscroll-behavior: contain;
}

.gl-msg-stream__inner {
  max-width: 760px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
}

.gl-stream-top-actions {
  display: flex;
  justify-content: center;
  gap: 8px;
  margin-bottom: 10px;
}

.gl-skel-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 20px 0;
}

.message-turns {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.chat-message {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.chat-message.user {
  align-items: flex-end;
}

.message-date {
  align-self: center;
  font-size: 11px;
  color: var(--dim);
  padding: 3px 10px;
  border-radius: 999px;
  background: var(--wash);
  margin: 4px 0 6px;
}

.message-role {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
  font-weight: 680;
  color: var(--mut);
}

.gl-user-bubble {
  max-width: 82%;
  padding: 11px 15px;
  border-radius: 18px 18px 5px 18px;
  background: color-mix(in srgb, var(--vivid) 15%, var(--paper));
  border: 1px solid color-mix(in srgb, var(--vivid) 24%, transparent);
  color: var(--ink);
  font-size: 14px;
  line-height: 1.68;
}

.gl-coach-bubble {
  max-width: 100%;
  padding: 14px 16px 12px;
  border-radius: 6px 20px 20px 20px;
  background: var(--wash);
  border: 1px solid var(--edge);
  color: var(--ink);
}

.message-content {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.message-state {
  margin: 0;
  font-size: 13px;
  color: var(--mut);
}

/* Streaming Waveform Card */
.execution-card {
  display: inline-flex;
  flex-direction: column;
  gap: 8px;
  padding: 11px 14px;
  border-radius: 14px;
}

.gilo-signal {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  height: 16px;
}

.gilo-signal i {
  display: block;
  width: 3px;
  height: 14px;
  border-radius: 3px;
  background: var(--vivid);
  animation: gl-wave-pulse 0.85s ease-in-out infinite;
}

.gilo-signal i:nth-child(2) { animation-delay: 0.14s; }
.gilo-signal i:nth-child(3) { animation-delay: 0.28s; }
.gilo-signal i:nth-child(4) { animation-delay: 0.42s; }

.execution-current {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink);
}

.execution-details summary {
  cursor: pointer;
  font-size: 12px;
  color: var(--mut);
}

/* Evidence Chain Accordion */
.gl-evidence-chain {
  margin-top: 12px;
  border-top: 1px solid var(--rule);
}

.gl-ev-item {
  border-bottom: 1px solid var(--rule);
}

.gl-ev-item summary {
  cursor: pointer;
  padding: 9px 0;
  font-size: 12.5px;
  font-weight: 650;
  color: var(--mut);
  list-style: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.gl-ev-item summary::-webkit-details-marker {
  display: none;
}

.gl-ev-item summary::after {
  content: "▾";
  font-size: 11px;
  transition: transform var(--dur-fast) var(--curve);
}

.gl-ev-item[open] summary::after {
  transform: rotate(180deg);
}

.gl-ev-body {
  padding: 0 0 10px;
  font-size: 12px;
  line-height: 1.65;
  color: var(--mut);
}

.gl-ev-body p {
  margin: 0 0 5px;
}

.notice-list.warning {
  margin-top: 10px;
  padding: 9px 12px;
  border-radius: 11px;
  background: var(--warn-bg);
  border: 1px solid var(--warn-border);
  font-size: 12.5px;
  color: var(--warn);
}

.notice-list.warning p {
  margin: 0;
}

.gl-msg-foot {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 8px;
}

.turn-erase {
  border: 0;
  background: transparent;
  padding: 0;
  font-size: 11.5px;
  color: var(--dim);
  cursor: pointer;
}

.turn-erase:hover:not(:disabled) {
  color: var(--a);
}

/* Floating Liquid Glass Composer Dock at Bottom of Chat */
.gl-composer-dock {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  padding: 20px 18px 14px;
  max-width: 796px;
  margin: 0 auto;
  background: linear-gradient(to top, var(--paper) 64%, color-mix(in srgb, var(--paper) 82%, transparent) 84%, transparent 100%);
  pointer-events: none;
  z-index: 6;
}

.gl-composer-dock > * {
  pointer-events: auto;
}

.gl-err-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 9px 12px;
  margin-bottom: 8px;
  border-radius: 12px;
  background: var(--err-bg);
  border: 1px solid color-mix(in srgb, var(--err) 30%, transparent);
  color: var(--err);
  font-size: 12.5px;
}

.gl-memory-card {
  margin-bottom: 8px;
  padding: 11px 13px;
  border-radius: 14px;
  background: var(--paper);
  border: 1px solid color-mix(in srgb, var(--vivid) 30%, var(--edge));
  box-shadow: var(--sh);
  font-size: 12.5px;
}

.gl-memory-card p {
  margin: 4px 0 8px;
  color: var(--mut);
}

.gl-composer-chips {
  display: flex;
  gap: 7px;
  overflow-x: auto;
  scrollbar-width: none;
  padding: 2px 8px 6px;
  mask-image: linear-gradient(90deg, transparent 0%, #000 12px, #000 calc(100% - 12px), transparent 100%);
  -webkit-mask-image: linear-gradient(90deg, transparent 0%, #000 12px, #000 calc(100% - 12px), transparent 100%);
}

.gl-composer-chips::-webkit-scrollbar {
  display: none;
}

.gl-composer-chip {
  flex-shrink: 0;
  padding: 5px 11px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 560;
  color: var(--ink);
  cursor: pointer;
  white-space: nowrap;
  transition: transform var(--dur-instant) var(--curve), border-color var(--dur-fast) ease, color var(--dur-fast) ease;
}

.gl-composer-chip:hover:not(:disabled) {
  border-color: var(--mid);
  color: var(--a);
  transform: translateY(-1px);
}

.gl-composer-glass {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  padding: 8px 8px 8px 16px;
  border-radius: 26px;
  background-color: var(--glass);
  transition: border-color var(--dur-fast) ease, box-shadow var(--dur-base) var(--curve);
}

.gl-composer-glass:focus-within {
  border-color: color-mix(in srgb, var(--vivid) 42%, var(--edge));
  box-shadow:
    inset 0 1px 1px var(--hi),
    0 0 0 3px var(--vivid-glow),
    0 12px 32px rgba(8, 14, 24, 0.16);
}

.gl-composer-el-input {
  flex: 1;
  min-width: 0;
}

.gl-composer-el-input :deep(.el-textarea__inner) {
  background: transparent !important;
  box-shadow: none !important;
  border: 0 !important;
  padding: 5px 0 !important;
  font-size: 14.5px;
  line-height: 24px;
  color: var(--ink);
  resize: none;
}

.gl-composer-el-input :deep(.el-textarea__inner::placeholder) {
  color: var(--dim);
}

.gl-composer-btns {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.gl-composer-send,
.gl-composer-stop {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: 0;
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: transform var(--dur-instant) var(--spring), background-color var(--dur-fast) ease;
}

.gl-composer-send {
  background: var(--vivid);
  color: var(--on);
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.28), 0 4px 12px var(--vivid-glow);
}

.gl-composer-send:hover:not(:disabled) {
  transform: scale(1.06);
}

.gl-composer-send:active:not(:disabled) {
  transform: scale(0.92);
}

.gl-composer-send:disabled {
  background: var(--wash);
  color: var(--dim);
  box-shadow: none;
  cursor: not-allowed;
}

.gl-composer-stop {
  background: var(--err-bg);
  color: var(--err);
  border: 1px solid color-mix(in srgb, var(--err) 30%, transparent);
}

.gl-composer-disclaimer {
  margin: 5px 0 0;
  text-align: center;
  font-size: 10.5px;
  color: var(--dim);
}

/* Context Cards */
.gl-ctx-cards {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.gl-ctx-card {
  padding: 12px 13px;
  border-radius: 14px;
  background: var(--wash);
  border: 1px solid var(--rule);
}

.gl-ctx-label {
  display: block;
  font-size: 11px;
  font-weight: 700;
  color: var(--a);
  margin-bottom: 6px;
}

.gl-ctx-workout {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 13px;
  color: var(--ink);
}

.gl-ctx-workout span {
  font-size: 12px;
  color: var(--mut);
}

.gl-ctx-val {
  display: block;
  font-size: 15px;
  color: var(--ink);
  margin-bottom: 4px;
}

.gl-ctx-empty {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--mut);
}

.gl-btn-xs {
  min-height: 29px;
  padding: 0 11px;
  font-size: 12px;
  border-radius: 9px;
}

.gl-btn-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.gl-w-full { width: 100%; }
.gl-mt-2 { margin-top: 8px; }

.gl-inline-action-card {
  display: grid;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 12px;
  border: 1px solid var(--rule);
  background: var(--wash);
}

.gl-inline-action-card--warn {
  border-color: var(--warn-border);
  background: var(--warn-bg);
}

.gl-inline-action-label {
  font-size: 12.5px;
  font-weight: 700;
  color: var(--ink);
}

.gl-inline-action-copy {
  margin: 0;
  font-size: 12px;
  line-height: 1.5;
  color: var(--mut);
}

.gl-inline-action-input {
  width: 100%;
  min-height: 32px;
  padding: 4px 10px;
  border-radius: 9px;
  border: 1px solid var(--field-line);
  background: var(--paper);
  color: var(--ink);
  font-size: 13px;
}

.gl-inline-action-input:focus {
  border-color: var(--vivid);
  outline: none;
}

.gl-inline-action-error {
  margin: 0;
  font-size: 12px;
  color: var(--err);
}

.gl-btn-danger-sm {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 29px;
  padding: 0 11px;
  border: 0;
  border-radius: 9px;
  background: var(--err);
  color: #fff;
  font-size: 12px;
  font-weight: 650;
  cursor: pointer;
}

.gl-btn-danger-sm:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.gl-link-btn {
  border: 0;
  background: transparent;
  color: var(--a);
  font-size: 12px;
  cursor: pointer;
}

/* Mobile Layout (320-1023px): Full height, keyboard-aware, safe above floating MobileTabBar */
@media (max-width: 1023px) {
  .gl-coach-workspace {
    padding: 0;
    gap: 0;
    height: 100%;
    max-height: calc(var(--coach-viewport-height, 100dvh) - var(--mobile-topbar-h) - var(--safe-top) - 6px);
  }

  .gl-coach-main {
    border-radius: 0;
    border-left: 0;
    border-right: 0;
    border-bottom: 0;
    box-shadow: none;
    background: transparent;
  }

  .gl-coach-head {
    padding: 8px 12px;
    min-height: 52px;
    background: var(--bg-74);
    backdrop-filter: blur(16px);
    -webkit-backdrop-filter: blur(16px);
  }

  .gilo-tagline,
  .eyebrow {
    display: none;
  }

  .gl-head-copy h1 {
    font-size: 15px;
    white-space: nowrap;
  }

  .gl-ctx-toggle,
  .gl-head-history-btn {
    padding: 0 9px;
    font-size: 11.5px;
  }

  .gl-empty-wrap {
    align-items: flex-start;
    padding: 14px 12px calc(var(--mobile-dock-h) + var(--safe-bottom) + 150px);
  }

  .gl-msg-stream {
    padding: 12px 12px calc(var(--mobile-dock-h) + var(--safe-bottom) + 170px);
  }

  .gl-coach-bubble {
    background: var(--paper);
    box-shadow: var(--sh);
  }

  .gl-composer-dock {
    padding: 18px 12px calc(var(--mobile-dock-h) + var(--safe-bottom) + 14px);
    background: linear-gradient(to top, var(--bg) 68%, color-mix(in srgb, var(--bg) 82%, transparent) 86%, transparent 100%);
    z-index: 30;
  }
}

@media (max-width: 430px) {
  .gl-head-history-btn {
    display: none;
  }
}

@media (min-width: 1024px) {
  .gl-head-history-btn {
    display: none;
  }
}
</style>
