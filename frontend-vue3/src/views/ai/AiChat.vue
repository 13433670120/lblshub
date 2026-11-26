<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ChatDotRound, Delete, Plus, Promotion } from '@element-plus/icons-vue'
import MarkdownRenderer from '@/components/MarkdownRenderer.vue'
import { createSession, deleteSession, pageSession } from '@/api/session'
import { listAiChatRecordBySession } from '@/api/aiChatRecord'
import { streamAiChat, type SseEvent } from '@/api/aiChat'
import type { Citation, Session, TraceInfo } from '@/types'

// AI 对话页（阶段五第 4 轮）：会话列表 + SSE 流式对话 + 代码高亮 + 引用溯源 + 全链路可观测。
// 主链路固定为知识库问答 knowledge_qa，顶部 category 用于文档库元数据过滤（不选=全量检索）。

interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
  trace?: TraceInfo
  traceExpanded?: boolean
  error?: boolean
  streaming?: boolean
}

// 分类下拉的演示建议项；category 实际为用户上传文档时的自由文本，allow-create 支持任意输入
const CATEGORY_OPTIONS = ['后端', '前端', '数据库', '运维', '测试']

// ---------- 会话列表 ----------
const sessions = ref<Session[]>([])
const activeSessionId = ref<number | null>(null)
const loadingSessions = ref(false)

async function refreshSessions() {
  try {
    const res = await pageSession({ pageNum: 1, pageSize: 100 })
    sessions.value = res.records
  } catch {
    // 错误已由响应拦截器统一提示
  }
}

// 后端异步落库填充会话标题存在时序差：短轮询拉取列表直到标题出现（或约 2.4s 超时），避免固定延时竞态
async function refreshTitleUntilFilled(sessionId: number, attempt = 0) {
  await refreshSessions()
  const s = sessions.value.find((x) => x.id === sessionId)
  if (s?.title || attempt >= 5) return
  setTimeout(() => refreshTitleUntilFilled(sessionId, attempt + 1), 400)
}

async function handleCreateSession() {
  try {
    const session = await createSession()
    sessions.value = [session, ...sessions.value]
    await switchSession(session.id)
  } catch {
    // 错误已由响应拦截器统一提示
  }
}

async function switchSession(id: number) {
  if (activeSessionId.value === id) return
  // 切换前中止在途流，避免旧会话增量继续写入、或「停止」按钮误中止新会话的流
  abortController?.abort()
  activeSessionId.value = id
  await loadMessages(id)
}

async function handleDeleteSession(session: Session) {
  try {
    await ElMessageBox.confirm(`确定删除会话「${session.title || '未命名会话'}」吗？将级联删除其下所有对话。`, '删除确认', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning'
    })
  } catch {
    return
  }
  // 删除活动会话时先中止其可能存在的在途流，避免旧流继续运行
  if (session.id === activeSessionId.value) {
    abortController?.abort()
  }
  try {
    await deleteSession(session.id)
    sessions.value = sessions.value.filter((s) => s.id !== session.id)
    if (activeSessionId.value === session.id) {
      activeSessionId.value = null
      messages.value = []
    }
    ElMessage.success('删除成功')
  } catch {
    // 错误已由响应拦截器统一提示
  }
}

const currentTitle = computed(() => {
  const s = sessions.value.find((x) => x.id === activeSessionId.value)
  return s ? s.title || '未命名会话' : '选择或新建一个会话'
})

// ---------- 对话 ----------
const messages = ref<ChatMessage[]>([])
const input = ref('')
const category = ref('')
const sending = ref(false)
const loadingMessages = ref(false)
const listRef = ref<HTMLElement>()
let abortController: AbortController | null = null

function parseTrace(traceInfo: string | null): TraceInfo | undefined {
  if (!traceInfo) return undefined
  try {
    return JSON.parse(traceInfo) as TraceInfo
  } catch {
    return undefined
  }
}

// 加载会话历史：记录按 query/answer 展开为消息气泡，answer 附带上 traceInfo（含耗时/token）。
// 用自增序号防竞态：快速连点多个会话时，只有最后一次 loadMessages 的结果生效。
let loadSeq = 0

async function loadMessages(sessionId: number) {
  const seq = ++loadSeq
  loadingMessages.value = true
  messages.value = []
  try {
    const records = await listAiChatRecordBySession(sessionId)
    if (seq !== loadSeq) return // 期间已切换到别的会话，丢弃本次结果
    const msgs: ChatMessage[] = []
    for (const r of records) {
      if (r.query) msgs.push({ role: 'user', content: r.query })
      if (r.answer) {
        msgs.push({ role: 'assistant', content: r.answer, trace: parseTrace(r.traceInfo) })
      }
    }
    messages.value = msgs
    scrollToBottom()
  } catch {
    // 错误已由响应拦截器统一提示
  } finally {
    if (seq === loadSeq) loadingMessages.value = false
  }
}

async function handleSend() {
  const text = input.value.trim()
  if (!text || sending.value) return

  // 无活动会话时先新建一个（标题由后端按首条 query 自动填充）
  if (!activeSessionId.value) {
    try {
      const session = await createSession()
      sessions.value = [session, ...sessions.value]
      activeSessionId.value = session.id
      messages.value = []
    } catch {
      return
    }
  }

  input.value = ''
  const sessionId = activeSessionId.value
  const cat = category.value?.trim()
  messages.value.push({ role: 'user', content: text })
  const assistantMsg: ChatMessage = { role: 'assistant', content: '', streaming: true }
  messages.value.push(assistantMsg)
  sending.value = true
  scrollToBottom()

  // 本地持有本次请求的 controller：切换/删除会话可能已发起新流，复位前校验是否仍是本次请求
  const controller = new AbortController()
  abortController = controller
  let aborted = false
  let sseError: string | null = null

  try {
    await streamAiChat(
      {
        chatType: 'knowledge_qa',
        query: text,
        sessionId,
        ...(cat ? { category: cat } : {})
      },
      (e: SseEvent) => {
        switch (e.event) {
          case 'delta': {
            try {
              const parsed = JSON.parse(e.data)
              if (typeof parsed.content === 'string') assistantMsg.content += parsed.content
            } catch {
              // 忽略单个 delta 解析失败，继续累积后续增量
            }
            scrollToBottom()
            break
          }
          case 'citations': {
            try {
              assistantMsg.citations = JSON.parse(e.data) as Citation[]
            } catch {
              // 引用解析失败不阻断主回复
            }
            break
          }
          case 'trace': {
            try {
              assistantMsg.trace = JSON.parse(e.data) as TraceInfo
            } catch {
              // trace 解析失败仅影响可观测展示
            }
            break
          }
          case 'error': {
            try {
              sseError = JSON.parse(e.data).message || 'AI 服务调用失败'
            } catch {
              sseError = 'AI 服务调用失败'
            }
            break
          }
          // meta / related_errors / done：knowledge_qa 主链路无需额外处理
        }
      },
      controller.signal
    )
  } catch (err) {
    if ((err as Error).name === 'AbortError') {
      aborted = true
    } else {
      sseError = (err as Error).message || 'AI 服务调用失败'
    }
  } finally {
    if (aborted) {
      assistantMsg.content += '\n\n_（已停止生成）_'
    } else if (sseError && !assistantMsg.content) {
      assistantMsg.content = sseError
      assistantMsg.error = true
    } else if (sseError) {
      assistantMsg.content += `\n\n_（${sseError}）_`
      assistantMsg.error = true
    }
    assistantMsg.streaming = false
    sending.value = false
    if (abortController === controller) abortController = null
    if (!aborted && !sseError) {
      // 首条消息后后端按 query 异步落库并填充标题；短轮询直到标题出现，刷新标题与排序
      refreshTitleUntilFilled(sessionId)
    }
  }
}

function handleStop() {
  abortController?.abort()
}

function scrollToBottom() {
  nextTick(() => {
    const el = listRef.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

function formatTraceShort(t: TraceInfo): string {
  const parts: string[] = []
  if (t.duration_ms != null) parts.push(`耗时 ${Math.round(t.duration_ms)}ms`)
  if (t.tokens?.total != null) parts.push(`${t.tokens.total} tokens`)
  return parts.join(' · ')
}

onMounted(async () => {
  await refreshSessions()
  if (sessions.value.length > 0) {
    await switchSession(sessions.value[0].id)
  }
})
</script>

<template>
  <div class="ai-chat-page">
    <!-- 左侧会话列表 -->
    <aside class="session-panel">
      <div class="session-header">
        <el-button type="primary" :icon="Plus" @click="handleCreateSession">新建会话</el-button>
      </div>
      <div v-loading="loadingSessions" class="session-list">
        <div v-if="sessions.length === 0" class="session-empty">暂无会话，点击「新建会话」开始</div>
        <div
          v-for="s in sessions"
          :key="s.id"
          class="session-item"
          :class="{ active: s.id === activeSessionId }"
          @click="switchSession(s.id)"
        >
          <span class="session-title" :title="s.title || '未命名会话'">{{ s.title || '未命名会话' }}</span>
          <el-button
            link
            type="danger"
            :icon="Delete"
            class="session-del"
            @click.stop="handleDeleteSession(s)"
          />
        </div>
      </div>
    </aside>

    <!-- 右侧对话区 -->
    <section class="chat-panel">
      <header class="chat-header">
        <span class="chat-title">{{ currentTitle }}</span>
        <el-select
          v-model="category"
          clearable
          filterable
          allow-create
          default-first-option
          placeholder="分类过滤（可选，全量检索）"
          size="small"
          class="category-select"
        >
          <el-option v-for="c in CATEGORY_OPTIONS" :key="c" :label="c" :value="c" />
        </el-select>
      </header>

      <div ref="listRef" v-loading="loadingMessages" class="message-list">
        <div v-if="messages.length === 0 && !loadingMessages" class="chat-empty">
          <el-icon><ChatDotRound /></el-icon>
          <p>向 AI 提问吧，基于你的知识库作答并给出引用溯源</p>
        </div>

        <template v-for="(m, i) in messages" :key="i">
          <div v-if="m.role === 'user'" class="msg-row user">
            <div class="bubble user-bubble">{{ m.content }}</div>
          </div>
          <div v-else class="msg-row assistant">
            <div class="bubble assistant-bubble" :class="{ error: m.error }">
              <MarkdownRenderer :content="m.content" />

              <!-- 引用溯源（仅流式回答实时展示；历史记录后端不落 citations） -->
              <div v-if="m.citations && m.citations.length" class="citations">
                <el-collapse>
                  <el-collapse-item :title="`引用来源（${m.citations.length}）`">
                    <div v-for="c in m.citations" :key="c.id" class="citation-item">
                      <div class="citation-meta">score {{ c.score?.toFixed(2) ?? '—' }} · {{ c.source }}</div>
                      <div class="citation-content">{{ c.content }}</div>
                    </div>
                  </el-collapse-item>
                </el-collapse>
              </div>

              <!-- 全链路可观测：耗时 + token，点击展开 traceId -->
              <div v-if="m.trace" class="trace-footer" @click="m.traceExpanded = !m.traceExpanded">
                <span>{{ formatTraceShort(m.trace) }}</span>
                <span class="trace-toggle">{{ m.traceExpanded ? '收起 traceId' : '查看 traceId' }}</span>
                <span v-if="m.traceExpanded" class="trace-id">traceId：{{ m.trace.trace_id || '—' }}</span>
              </div>
            </div>
          </div>
        </template>

        <div v-if="sending" class="typing">AI 正在生成…</div>
      </div>

      <footer class="chat-input">
        <el-input
          v-model="input"
          type="textarea"
          :rows="2"
          resize="none"
          placeholder="输入问题，回车发送，Shift+回车换行"
          @keydown.enter.exact.prevent="handleSend"
        />
        <div class="input-actions">
          <el-button v-if="sending" type="danger" plain @click="handleStop">停止生成</el-button>
          <el-button v-else type="primary" :icon="Promotion" :disabled="!input.trim()" @click="handleSend">发送</el-button>
        </div>
      </footer>
    </section>
  </div>
</template>

<style scoped>
.ai-chat-page {
  display: flex;
  height: calc(100vh - 100px); /* 100vh - 顶栏 60px - el-main 上下 padding 40px */
  background: #fff;
  border-radius: 6px;
  overflow: hidden;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
}
.session-panel {
  width: 260px;
  flex-shrink: 0;
  border-right: 1px solid #ebeef5;
  display: flex;
  flex-direction: column;
  background: #fafafa;
}
.session-header {
  padding: 12px;
  border-bottom: 1px solid #ebeef5;
}
.session-header .el-button {
  width: 100%;
}
.session-list {
  flex: 1;
  overflow-y: auto;
}
.session-item {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 10px 12px;
  cursor: pointer;
  border-bottom: 1px solid #f0f0f0;
}
.session-item:hover {
  background: #f0f2f5;
}
.session-item.active {
  background: #e6f4ff;
}
.session-title {
  flex: 1;
  font-size: 14px;
  color: #303133;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.session-del {
  flex-shrink: 0;
  padding: 2px;
}
.session-empty {
  padding: 40px 12px;
  text-align: center;
  color: #909399;
  font-size: 13px;
}
.chat-panel {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  border-bottom: 1px solid #ebeef5;
}
.chat-title {
  font-size: 15px;
  font-weight: 600;
  color: #303133;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.category-select {
  width: 220px;
  flex-shrink: 0;
}
.message-list {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
  background: #f5f7fa;
}
.chat-empty {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #909399;
  gap: 12px;
}
.chat-empty .el-icon {
  font-size: 40px;
}
.chat-empty p {
  margin: 0;
  font-size: 14px;
}
.msg-row {
  display: flex;
  margin-bottom: 16px;
}
.msg-row.user {
  justify-content: flex-end;
}
.msg-row.assistant {
  justify-content: flex-start;
}
.bubble {
  max-width: 72%;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 14px;
  line-height: 1.6;
  word-break: break-word;
}
.user-bubble {
  background: #409eff;
  color: #fff;
  border-top-right-radius: 2px;
  white-space: pre-wrap;
}
.assistant-bubble {
  background: #fff;
  color: #303133;
  border: 1px solid #ebeef5;
  border-top-left-radius: 2px;
}
.assistant-bubble.error {
  border-color: #f56c6c;
}
.citations {
  margin-top: 10px;
}
.citation-item {
  padding: 6px 0;
  border-bottom: 1px dashed #ebeef5;
}
.citation-item:last-child {
  border-bottom: none;
}
.citation-meta {
  font-size: 12px;
  color: #909399;
  margin-bottom: 4px;
}
.citation-content {
  font-size: 13px;
  color: #606266;
}
.trace-footer {
  margin-top: 8px;
  font-size: 12px;
  color: #909399;
  cursor: pointer;
  user-select: none;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.trace-toggle {
  color: #409eff;
}
.trace-id {
  color: #909399;
  word-break: break-all;
  flex-basis: 100%;
}
.typing {
  text-align: center;
  color: #909399;
  font-size: 13px;
  margin-top: 8px;
}
.chat-input {
  padding: 12px 16px;
  border-top: 1px solid #ebeef5;
  background: #fff;
}
.input-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 10px;
}
</style>
