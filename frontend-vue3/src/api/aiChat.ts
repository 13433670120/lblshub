import { ElMessage } from 'element-plus'
import router from '@/router'
import request from './request'
import type { AiChatResponse, ChatType } from '@/types'

// AI 网关统一入口（对应 backend-java：/api/ai/chat 与 /api/ai/chat/stream）。
// 流式接口返回 text/event-stream，EventSource 仅支持 GET，必须用 fetch 流式读取 + 手动解析 SSE 行。

/** 请求体：与后端 AiChatRequestDTO 对齐（camelCase，字段均按链路选填） */
export interface AiChatRequestBody {
  chatType?: ChatType | ''
  query?: string
  code?: string
  description?: string
  sessionId?: number
  period?: 'week' | 'month'
  focus?: string
  tags?: string[]
  logType?: string
  category?: string
  startTime?: number
  endTime?: number
}

/** SSE 事件名（与 Java/Python 约定一致：meta/related_errors/citations → delta → trace → done，异常 error） */
export type SseEventName = 'meta' | 'related_errors' | 'citations' | 'delta' | 'trace' | 'done' | 'error'

/** 解析后的单个 SSE 事件：event 为事件名，data 为原始 JSON 字符串 */
export interface SseEvent {
  event: SseEventName
  data: string
}

/** 把一段以空行分隔的 SSE 事件块解析为事件对象；非 data/event 事件返回 null */
function parseSseBlock(block: string): SseEvent | null {
  let event: SseEventName | null = null
  const dataLines: string[] = []
  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) {
      event = line.slice('event:'.length).trim() as SseEventName
    } else if (line.startsWith('data:')) {
      // SSE 规范：data: 后允许跟单个空格，统一剥掉一层空格
      dataLines.push(line.slice('data:'.length).replace(/^ /, ''))
    }
  }
  if (!event || dataLines.length === 0) return null
  return { event, data: dataLines.join('\n') }
}

/** 从非 2xx 响应体里尽量提取友好错误信息（后端 Result JSON 或纯文本） */
async function extractErrorMessage(resp: Response): Promise<string> {
  const text = await resp.text().catch(() => '')
  if (!text) return `请求失败（HTTP ${resp.status}）`
  try {
    const json = JSON.parse(text)
    return json?.message || `请求失败（HTTP ${resp.status}）`
  } catch {
    return text || `请求失败（HTTP ${resp.status}）`
  }
}

/**
 * 同步调用 AI 网关（POST /api/ai/chat），返回归一化结果（含 content/citations/meta/related_errors）。
 * 用于需要完整结果回填/复制的生成类链路（log_generate/api_doc）与复盘总结（summary）。
 * 走 axios 拦截器（统一注入 token + 解包 Result），无流式需求。
 *
 * 请求示例：{ chatType: 'log_generate', description: '今天写了用户登录接口，联调通过' }
 * 响应示例：{ chat_type: 'log_generate', content: '## 工作内容\n…', citations: null, meta: {}, related_errors: [] }
 */
export async function chatAi(body: AiChatRequestBody): Promise<AiChatResponse> {
  // 生成类链路（log_generate/api_doc/summary）LLM 生成较慢，放宽 axios 默认 30s 超时到 2 分钟；
  // 流式 code_analysis/knowledge_qa 走裸 fetch，不受 axios timeout 限制。
  return request.post<AiChatResponse>('/ai/chat', body, { timeout: 120000 })
}

/**
 * 流式调用 AI 网关（POST /api/ai/chat/stream），手动解析 SSE 逐事件回调。
 * 不走 axios：需要流式读取 body + 通过 AbortController 中止，axios 拦截器会先把整个响应读完。
 *
 * @param body  请求体（camelCase）
 * @param onEvent 每解析到一个 SSE 事件回调一次（含 meta/related_errors/citations/delta/trace/done/error）
 * @param signal AbortSignal，用于「停止生成」
 */
export async function streamAiChat(
  body: AiChatRequestBody,
  onEvent: (event: SseEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const token = localStorage.getItem('token')
  const resp = await fetch('/api/ai/chat/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {})
    },
    body: JSON.stringify(body),
    signal
  })

  if (!resp.ok || !resp.body) {
    // 流式接口走裸 fetch、不经 axios 拦截器，这里补齐 401 统一登出跳转，保持全站行为一致
    if (resp.status === 401) {
      localStorage.removeItem('token')
      localStorage.removeItem('userInfo')
      ElMessage.error('登录已过期，请重新登录')
      if (router.currentRoute.value.path !== '/login') {
        router.replace('/login')
      }
    }
    throw new Error(await extractErrorMessage(resp))
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  // 逐块读取并按「空行分隔」切分 SSE 事件（跨块事件由 buffer 累积，避免被 chunk 边界截断）
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')

    let sep: number
    while ((sep = buffer.indexOf('\n\n')) !== -1) {
      const block = buffer.slice(0, sep)
      buffer = buffer.slice(sep + 2)
      const event = parseSseBlock(block)
      if (event) onEvent(event)
    }
  }

  // 流结束时若还有未解析的残留块（个别服务端末条事件不带结尾空行），补一次解析
  if (buffer.trim()) {
    const event = parseSseBlock(buffer)
    if (event) onEvent(event)
  }
}
