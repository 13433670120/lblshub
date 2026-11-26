import { defineStore } from 'pinia'
import { ref } from 'vue'

// AI 日志生成「一键回填」跨页传递草稿：AiTools 生成结构化日志 markdown 后写入本 store，
// 跳转到日志页；LogList 挂载时消费并打开新增弹窗、回填 content（title/type/status 仍需用户手填）。
// 用 store 而非路由 query 传参，避免长 markdown 撑爆 URL 且内容可见性可控。

export const useLogDraftStore = defineStore('logDraft', () => {
  const content = ref('')
  const pending = ref(false)

  /** 写入待回填的日志内容并标记待消费 */
  function setDraft(text: string) {
    content.value = text
    pending.value = true
  }

  /** 消费回填内容（读取后清空，避免重复回填到下一次新增） */
  function consume(): string {
    const text = content.value
    content.value = ''
    pending.value = false
    return text
  }

  return { content, pending, setDraft, consume }
})
