<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { CopyDocument, DocumentAdd, Promotion, Refresh } from '@element-plus/icons-vue'
import MarkdownRenderer from '@/components/MarkdownRenderer.vue'
import { chatAi, streamAiChat, type SseEvent } from '@/api/aiChat'
import { archiveCodeAnalysis, getCodeAnalysisStats } from '@/api/codeAnalysis'
import { useLogDraftStore } from '@/stores/logDraft'
import type {
  Citation,
  CodeAnalysisMeta,
  ErrorStat,
  RelatedError,
  TraceInfo
} from '@/types'

// AI 工具页（阶段五第 5 轮）：四个 tab 承载三条生成类链路 + 一条检索类链路（复盘总结），
// 复用统一 AI 网关入口（chatType 区分），不另造接口。
// 日志生成 / 接口文档 / 复盘总结走同步 /api/ai/chat（需完整结果回填/复制）；代码分析走流式（分析较慢，体验好）。

const router = useRouter()
const logDraftStore = useLogDraftStore()

const activeTab = ref<'summary' | 'log_generate' | 'code_analysis' | 'api_doc'>('summary')

// ---------- 通用：全文复制（结果区标题栏「复制」按钮，复用剪贴板写入逻辑） ----------
async function copyText(text: string): Promise<boolean> {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      return false
    }
  }
  try {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.style.position = 'fixed'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(ta)
    return ok
  } catch {
    return false
  }
}

async function copyFull(text: string) {
  if (!text) return
  const ok = await copyText(text)
  if (ok) ElMessage.success('已复制')
  else ElMessage.error('复制失败')
}

/** epoch 秒 → yyyy-MM-dd（复盘 meta 的时间范围展示） */
function formatEpoch(sec?: number): string {
  if (sec == null) return ''
  const d = new Date(sec * 1000)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

// ---------- Tab 1：复盘总结（检索类，同步） ----------
const summaryForm = reactive({
  period: 'week' as 'week' | 'month',
  focus: '',
  logType: ''
})
const summaryLoading = ref(false)
const summaryResult = ref('')
const summaryCitations = ref<Citation[]>([])
const summaryMeta = ref<Record<string, unknown> | null>(null)

async function runSummary() {
  if (summaryLoading.value) return
  summaryLoading.value = true
  summaryResult.value = ''
  summaryCitations.value = []
  summaryMeta.value = null
  try {
    const res = await chatAi({
      chatType: 'summary',
      period: summaryForm.period,
      ...(summaryForm.focus.trim() ? { focus: summaryForm.focus.trim() } : {}),
      ...(summaryForm.logType ? { logType: summaryForm.logType } : {})
    })
    summaryResult.value = res.content
    summaryCitations.value = res.citations || []
    summaryMeta.value = res.meta
  } catch {
    // 错误已由响应拦截器统一提示
  } finally {
    summaryLoading.value = false
  }
}

/** 复盘 meta 的一行说明：周期 + 时间范围 + 关注点 */
function summaryMetaLine(): string {
  const m = summaryMeta.value
  if (!m) return ''
  const parts: string[] = []
  if (typeof m.period === 'string') parts.push(`周期 ${m.period === 'week' ? '近 7 天' : '近 30 天'}`)
  const start = typeof m.start_time === 'number' ? formatEpoch(m.start_time) : ''
  const end = typeof m.end_time === 'number' ? formatEpoch(m.end_time) : ''
  if (start || end) parts.push(`${start} ~ ${end}`)
  if (typeof m.focus === 'string' && m.focus) parts.push(`关注点：${m.focus}`)
  return parts.join(' · ')
}

// ---------- Tab 2：日志生成（生成类，同步） ----------
const logGenDesc = ref('')
const logGenLoading = ref(false)
const logGenResult = ref('')

async function runLogGenerate() {
  const desc = logGenDesc.value.trim()
  if (!desc || logGenLoading.value) return
  logGenLoading.value = true
  logGenResult.value = ''
  try {
    const res = await chatAi({ chatType: 'log_generate', description: desc })
    logGenResult.value = res.content
  } catch {
    // 错误已由响应拦截器统一提示
  } finally {
    logGenLoading.value = false
  }
}

/** 一键回填到日志新增表单：写入草稿 store → 跳日志页，LogList 挂载时消费并打开新增弹窗 */
function backfillToLog() {
  if (!logGenResult.value) return
  logDraftStore.setDraft(logGenResult.value)
  router.push('/logs')
}

// ---------- Tab 3：代码分析（检索增强类，流式） ----------
const codeInput = ref('')
const codeStreaming = ref(false)
const codeResult = ref('')
const codeMeta = ref<CodeAnalysisMeta | null>(null)
const codeRelated = ref<RelatedError[]>([])
const codeTrace = ref<TraceInfo | null>(null)
let codeAbortController: AbortController | null = null

async function runCodeAnalysis() {
  const code = codeInput.value.trim()
  if (!code || codeStreaming.value) return
  codeResult.value = ''
  codeMeta.value = null
  codeRelated.value = []
  codeTrace.value = null
  archiveResult.value = ''
  codeStreaming.value = true

  const controller = new AbortController()
  codeAbortController = controller
  let aborted = false

  try {
    await streamAiChat(
      { chatType: 'code_analysis', code },
      (e: SseEvent) => {
        switch (e.event) {
          case 'meta': {
            try {
              codeMeta.value = JSON.parse(e.data) as CodeAnalysisMeta
            } catch {
              // meta 解析失败仅影响「确认归档」入参回填，不阻断主分析
            }
            break
          }
          case 'related_errors': {
            try {
              codeRelated.value = JSON.parse(e.data) as RelatedError[]
            } catch {
              // 历史报错解析失败不阻断主分析
            }
            break
          }
          case 'delta': {
            try {
              const parsed = JSON.parse(e.data)
              if (typeof parsed.content === 'string') codeResult.value += parsed.content
            } catch {
              // 忽略单个 delta 解析失败
            }
            break
          }
          case 'trace': {
            try {
              codeTrace.value = JSON.parse(e.data) as TraceInfo
            } catch {
              // trace 解析失败仅影响可观测展示
            }
            break
          }
          case 'error': {
            try {
              const msg = JSON.parse(e.data).message
              codeResult.value = codeResult.value || ''
              codeResult.value += `\n\n_（${msg || 'AI 服务调用失败'}）_`
            } catch {
              codeResult.value += '\n\n_（AI 服务调用失败）_'
            }
            break
          }
          // citations / done：code_analysis 链路无需额外处理
        }
      },
      controller.signal
    )
  } catch (err) {
    if ((err as Error).name === 'AbortError') aborted = true
    else codeResult.value = codeResult.value || (err as Error).message || 'AI 服务调用失败'
  } finally {
    if (aborted) codeResult.value += '\n\n_（已停止生成）_'
    codeStreaming.value = false
    codeAbortController = null
  }
}

function stopCode() {
  codeAbortController?.abort()
}

// 代码分析「确认归档」+ 高频统计
const archiveLoading = ref(false)
const archiveResult = ref('')
const stats = ref<ErrorStat[]>([])
const statsLoading = ref(false)

async function loadStats() {
  statsLoading.value = true
  try {
    stats.value = await getCodeAnalysisStats()
  } catch {
    // 错误已由响应拦截器统一提示
  } finally {
    statsLoading.value = false
  }
}

/** 归档可用性：分析完成 + meta 含 error_type（缺失则禁归档，避免空 root_cause/solution 污染报错库） */
const canArchive = computed(
  () => !!codeResult.value && !codeStreaming.value && !!codeMeta.value?.error_type
)

/** 确认归档：把本次报错的 error_type/fingerprint/root_cause/solution 写入自增强报错库 */
async function archiveCode() {
  const meta = codeMeta.value
  if (!codeInput.value.trim() || archiveLoading.value) return
  // 双保险：按钮已按 canArchive 禁用，此处再守卫一次，防止 meta 缺失时提交空字段
  if (!meta?.error_type) {
    ElMessage.warning('分析元信息缺失，暂无法归档')
    return
  }
  archiveLoading.value = true
  try {
    const res = await archiveCodeAnalysis({
      code: codeInput.value.trim(),
      errorType: meta.error_type,
      fingerprint: meta.fingerprint,
      rootCause: meta.root_cause,
      solution: meta.solution
    })
    archiveResult.value = `已归档：${res.error_type}（累计 ${res.count} 次）`
    ElMessage.success('归档成功')
    loadStats() // 归档后刷新高频统计，count 应 +1
  } catch {
    // 错误已由响应拦截器统一提示
  } finally {
    archiveLoading.value = false
  }
}

/** 代码分析 trace 一行说明：耗时 + token */
function codeTraceLine(): string {
  const t = codeTrace.value
  if (!t) return ''
  const parts: string[] = []
  if (t.duration_ms != null) parts.push(`耗时 ${Math.round(t.duration_ms)}ms`)
  if (t.tokens?.total != null) parts.push(`${t.tokens.total} tokens`)
  return parts.join(' · ')
}

// ---------- Tab 4：接口文档（生成类，同步） ----------
const apiDocCode = ref('')
const apiDocLoading = ref(false)
const apiDocResult = ref('')

async function runApiDoc() {
  const code = apiDocCode.value.trim()
  if (!code || apiDocLoading.value) return
  apiDocLoading.value = true
  apiDocResult.value = ''
  try {
    const res = await chatAi({ chatType: 'api_doc', code })
    apiDocResult.value = res.content
  } catch {
    // 错误已由响应拦截器统一提示
  } finally {
    apiDocLoading.value = false
  }
}

// 切换到代码分析 tab 时刷新高频统计，保证展示最新命中热度
function handleTabChange(name: string | number) {
  if (name === 'code_analysis') loadStats()
}
</script>

<template>
  <div class="ai-tools-page">
    <el-tabs v-model="activeTab" @tab-change="handleTabChange">
      <!-- ==================== 复盘总结 ==================== -->
      <el-tab-pane label="复盘总结" name="summary">
        <div class="tool-form card">
          <el-form label-width="80px">
            <el-form-item label="周期">
              <el-radio-group v-model="summaryForm.period">
                <el-radio-button value="week">本周</el-radio-button>
                <el-radio-button value="month">本月</el-radio-button>
              </el-radio-group>
            </el-form-item>
            <el-form-item label="关注点">
              <el-input v-model="summaryForm.focus" placeholder="可选，如：Java / 多线程 / 数据库" clearable />
            </el-form-item>
            <el-form-item label="日志分类">
              <el-select v-model="summaryForm.logType" placeholder="全部类型" clearable style="width: 200px">
                <el-option label="学习" value="学习" />
                <el-option label="开发" value="开发" />
                <el-option label="问题" value="问题" />
              </el-select>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :icon="Promotion" :loading="summaryLoading" @click="runSummary">
                生成复盘
              </el-button>
            </el-form-item>
          </el-form>
        </div>

        <div v-loading="summaryLoading" class="tool-result card">
          <div v-if="summaryResult" class="result-head">
            <span class="result-meta">{{ summaryMetaLine() }}</span>
            <el-button link type="primary" :icon="CopyDocument" @click="copyFull(summaryResult)">复制</el-button>
          </div>
          <el-empty v-if="!summaryResult && !summaryLoading" description="按周/月对开发日志做检索汇总，输出技术成长总结、问题汇总与改进建议" />
          <MarkdownRenderer v-if="summaryResult" :content="summaryResult" />

          <div v-if="summaryCitations.length" class="citations">
            <el-collapse>
              <el-collapse-item :title="`引用来源（${summaryCitations.length}）`">
                <div v-for="c in summaryCitations" :key="c.id" class="citation-item">
                  <div class="citation-meta">score {{ c.score?.toFixed(2) ?? '—' }} · {{ c.source }}</div>
                  <div class="citation-content">{{ c.content }}</div>
                </div>
              </el-collapse-item>
            </el-collapse>
          </div>
        </div>
      </el-tab-pane>

      <!-- ==================== 日志生成 ==================== -->
      <el-tab-pane label="日志生成" name="log_generate">
        <div class="tool-form card">
          <el-form label-width="80px">
            <el-form-item label="工作描述">
              <el-input
                v-model="logGenDesc"
                type="textarea"
                :rows="5"
                maxlength="2000"
                show-word-limit
                placeholder="输入今天的简短工作描述，AI 生成规范化结构化开发日志（工作内容/技术点/问题总结/后续计划）"
              />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :icon="Promotion" :loading="logGenLoading" :disabled="!logGenDesc.trim()" @click="runLogGenerate">
                生成日志
              </el-button>
            </el-form-item>
          </el-form>
        </div>

        <div v-loading="logGenLoading" class="tool-result card">
          <div v-if="logGenResult" class="result-head">
            <span class="result-meta">生成物为 Markdown，回填后 title / 类型 / 状态仍需手填</span>
            <div class="result-actions">
              <el-button link type="primary" :icon="DocumentAdd" @click="backfillToLog">回填到日志表单</el-button>
              <el-button link type="primary" :icon="CopyDocument" @click="copyFull(logGenResult)">复制</el-button>
            </div>
          </div>
          <el-empty v-if="!logGenResult && !logGenLoading" description="输入工作描述，一键生成结构化日志并可回填到日志表单" />
          <MarkdownRenderer v-if="logGenResult" :content="logGenResult" />
        </div>
      </el-tab-pane>

      <!-- ==================== 代码分析 ==================== -->
      <el-tab-pane label="代码分析" name="code_analysis">
        <el-row :gutter="16">
          <el-col :span="16">
            <div class="tool-form card">
              <el-form label-width="80px">
                <el-form-item label="报错文本">
                  <el-input
                    v-model="codeInput"
                    type="textarea"
                    :rows="6"
                    placeholder="粘贴报错信息 / 异常堆栈，AI 检索历史同类报错后输出原因、定位、修复方案与规避建议"
                  />
                </el-form-item>
                <el-form-item>
                  <el-button v-if="codeStreaming" type="danger" plain @click="stopCode">停止生成</el-button>
                  <el-button v-else type="primary" :icon="Promotion" :loading="codeStreaming" :disabled="!codeInput.trim()" @click="runCodeAnalysis">
                    开始分析
                  </el-button>
                </el-form-item>
              </el-form>
            </div>
          </el-col>

          <el-col :span="8">
            <div class="stats card">
              <div class="stats-head">
                <span>高频报错统计</span>
                <el-button link type="primary" :icon="Refresh" @click="loadStats" />
              </div>
              <div v-loading="statsLoading" class="stats-body">
                <el-empty v-if="!statsLoading && stats.length === 0" :image-size="60" description="暂无归档记录" />
                <div v-for="s in stats" :key="s.error_type" class="stats-item">
                  <span class="stats-type">{{ s.error_type }}</span>
                  <el-tag size="small" type="danger">{{ s.count }} 次</el-tag>
                </div>
              </div>
            </div>
          </el-col>
        </el-row>

        <div v-loading="codeStreaming" class="tool-result card">
          <div v-if="codeResult" class="result-head">
            <span v-if="codeMeta?.error_type" class="result-meta">
              <el-tag size="small" type="danger">{{ codeMeta.error_type }}</el-tag>
              <span v-if="codeMeta.fingerprint" class="fingerprint">{{ codeMeta.fingerprint }}</span>
            </span>
            <span v-else class="result-meta">{{ codeTraceLine() }}</span>
          </div>
          <el-empty v-if="!codeResult && !codeStreaming" description="粘贴报错/异常堆栈，AI 结合历史同类报错经验输出分析" />
          <MarkdownRenderer v-if="codeResult" :content="codeResult" />

          <!-- 历史同类报错：命中高频次数，体现「自增强报错知识库」越用越准 -->
          <div v-if="codeRelated.length" class="related">
            <div class="related-title">历史同类报错（{{ codeRelated.length }}）</div>
            <div v-for="(r, i) in codeRelated" :key="i" class="related-item">
              <div class="related-meta">
                <el-tag size="small" type="danger">{{ r.error_type }}</el-tag>
                <span class="related-fp">{{ r.fingerprint }}</span>
                <el-tag size="small" type="warning">出现过 {{ r.count }} 次</el-tag>
              </div>
              <div class="related-text"><b>根因：</b>{{ r.root_cause }}</div>
              <div class="related-text"><b>方案：</b>{{ r.solution }}</div>
            </div>
          </div>

          <div v-if="codeResult && !codeStreaming" class="archive-bar">
            <el-button
              type="success"
              :icon="DocumentAdd"
              :loading="archiveLoading"
              :disabled="!canArchive"
              @click="archiveCode"
            >
              确认归档
            </el-button>
            <span v-if="archiveResult" class="archive-result">{{ archiveResult }}</span>
            <span v-else class="archive-hint">
              {{ canArchive ? '确认分析正确后归档，同类报错命中次数 +1' : '分析元信息缺失，暂无法归档' }}
            </span>
          </div>

          <div v-if="codeTrace" class="trace-footer">{{ codeTraceLine() }}</div>
        </div>
      </el-tab-pane>

      <!-- ==================== 接口文档 ==================== -->
      <el-tab-pane label="接口文档" name="api_doc">
        <div class="tool-form card">
          <el-form label-width="80px">
            <el-form-item label="接口代码">
              <el-input
                v-model="apiDocCode"
                type="textarea"
                :rows="5"
                maxlength="20000"
                show-word-limit
                placeholder="粘贴接口代码或接口描述（如：GET /api/user/list?pageNum=1 返回分页用户列表），生成标准化接口文档"
              />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :icon="Promotion" :loading="apiDocLoading" :disabled="!apiDocCode.trim()" @click="runApiDoc">
                生成文档
              </el-button>
            </el-form-item>
          </el-form>
        </div>

        <div v-loading="apiDocLoading" class="tool-result card">
          <div v-if="apiDocResult" class="result-head">
            <span class="result-meta">功能说明 / 请求方式与路径 / 请求参数 / 返回值 / 调用示例</span>
            <el-button link type="primary" :icon="CopyDocument" @click="copyFull(apiDocResult)">复制</el-button>
          </div>
          <el-empty v-if="!apiDocResult && !apiDocLoading" description="粘贴接口代码/描述，生成标准化接口文档" />
          <MarkdownRenderer v-if="apiDocResult" :content="apiDocResult" />
        </div>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<style scoped>
.ai-tools-page {
  padding: 8px;
}
.card {
  background: #fff;
  border-radius: 6px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
}
.tool-form {
  padding: 16px 16px 0;
  margin-bottom: 16px;
}
.tool-result {
  padding: 16px;
  min-height: 200px;
}
.result-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
  padding-bottom: 8px;
  border-bottom: 1px solid #ebeef5;
}
.result-meta {
  font-size: 12px;
  color: #909399;
  display: flex;
  align-items: center;
  gap: 6px;
}
.result-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}
.fingerprint {
  color: #606266;
}

/* 复盘总结引用溯源 */
.citations {
  margin-top: 12px;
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

/* 代码分析：高频统计侧栏 */
.stats {
  padding: 12px 16px;
}
.stats-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 8px;
}
.stats-body {
  max-height: 240px;
  overflow-y: auto;
}
.stats-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 0;
  border-bottom: 1px solid #f0f0f0;
}
.stats-item:last-child {
  border-bottom: none;
}
.stats-type {
  font-size: 13px;
  color: #606266;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

/* 代码分析：历史同类报错 */
.related {
  margin-top: 16px;
}
.related-title {
  font-size: 14px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 8px;
}
.related-item {
  padding: 10px 12px;
  border: 1px solid #ebeef5;
  border-radius: 6px;
  margin-bottom: 8px;
  background: #fafbfc;
}
.related-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}
.related-fp {
  font-size: 13px;
  color: #303133;
  font-weight: 500;
  flex: 1;
}
.related-text {
  font-size: 13px;
  color: #606266;
  line-height: 1.6;
}

/* 代码分析：确认归档栏 */
.archive-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
  padding-top: 12px;
  border-top: 1px solid #ebeef5;
}
.archive-result {
  font-size: 13px;
  color: #67c23a;
}
.archive-hint {
  font-size: 12px;
  color: #909399;
}
.trace-footer {
  margin-top: 8px;
  font-size: 12px;
  color: #909399;
}
</style>
