<script setup lang="ts">
import { computed } from 'vue'
import { Marked, type Tokens } from 'marked'
import DOMPurify from 'dompurify'
import hljs from 'highlight.js'
import 'highlight.js/styles/atom-one-dark.css'

// 通用 Markdown 渲染组件：marked 转 HTML → DOMPurify 消毒（防 AI 输出注入脚本）→ v-html。
// 阶段五第 2 轮（日志正文）与第 4 轮（AI 回复）复用；第 4 轮接入 highlight.js 代码高亮 + 复制按钮。
const props = defineProps<{
  /** markdown 源文本 */
  content: string
}>()

// 局部 Marked 实例：只在本组件生效，避免 marked.use 修改全局单例 renderer（模块级副作用）
const md = new Marked()
md.use({
  renderer: {
    code({ text, lang }: Tokens.Code): string {
      // 语言名白名单校验：非 hljs 已注册语言统一按 plaintext 处理，避免非法 lang 注入 class
      const language = lang && hljs.getLanguage(lang) ? lang : 'plaintext'
      const highlighted = hljs.highlight(text, { language }).value
      return `<div class="code-block"><button type="button" class="code-copy">复制</button><pre><code class="hljs language-${language}">${highlighted}</code></pre></div>`
    }
  }
})

// 渲染后的安全 HTML：先 marked.parse 转 HTML，再 DOMPurify.sanitize 去除脚本/事件属性
const html = computed(() => {
  if (!props.content) return ''
  const raw = md.parse(props.content, { async: false }) as string
  return DOMPurify.sanitize(raw)
})

// 代码复制：事件委托到根元素，命中 .code-copy 时复制同级 <code> 的纯文本
async function onCopyClick(e: MouseEvent) {
  const btn = (e.target as HTMLElement).closest('.code-copy') as HTMLButtonElement | null
  if (!btn) return
  const code = btn.parentElement?.querySelector('code')
  if (!code) return
  const ok = await copyText(code.textContent || '')
  btn.textContent = ok ? '已复制' : '复制失败'
  setTimeout(() => {
    btn.textContent = '复制'
  }, 1500)
}

// 剪贴板写入：优先 navigator.clipboard，非安全上下文用 textarea + execCommand 兜底；失败返回 false 不外抛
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
</script>

<template>
  <!-- v-html 渲染安全 HTML（scoped 下用 :deep 命中注入的元素） -->
  <div class="md-render" v-html="html" @click="onCopyClick" />
</template>

<style scoped>
/* 日志正文 / AI 回复的 Markdown 排版样式，保证表格/列表/代码块/标题正确展示 */
.md-render {
  font-size: 14px;
  line-height: 1.7;
  color: #303133;
  word-break: break-word;
}
.md-render :deep(h1),
.md-render :deep(h2),
.md-render :deep(h3),
.md-render :deep(h4),
.md-render :deep(h5),
.md-render :deep(h6) {
  margin: 16px 0 8px;
  font-weight: 600;
  line-height: 1.4;
  color: #1f2d3d;
}
.md-render :deep(h1) { font-size: 24px; }
.md-render :deep(h2) { font-size: 20px; padding-bottom: 6px; border-bottom: 1px solid #ebeef5; }
.md-render :deep(h3) { font-size: 17px; }
.md-render :deep(h4) { font-size: 15px; }
.md-render :deep(p) { margin: 8px 0; }
.md-render :deep(ul),
.md-render :deep(ol) { padding-left: 24px; margin: 8px 0; }
.md-render :deep(li) { margin: 4px 0; }
.md-render :deep(blockquote) {
  margin: 12px 0;
  padding: 8px 14px;
  border-left: 4px solid #dcdfe6;
  background: #f8f9fb;
  color: #606266;
}
.md-render :deep(code) {
  padding: 2px 5px;
  border-radius: 4px;
  background: #f0f1f3;
  font-family: 'Consolas', 'Monaco', 'Courier New', monospace;
  font-size: 13px;
  color: #c7254e;
}
.md-render :deep(pre) {
  margin: 12px 0;
  padding: 12px 14px;
  border-radius: 6px;
  background: #282c34;
  overflow-x: auto;
}
.md-render :deep(pre code) {
  padding: 0;
  background: transparent;
  color: #abb2bf;
  font-size: 13px;
}
/* 代码块容器：承载「复制」按钮，margin 从 pre 上移到容器，便于按钮绝对定位对齐 */
.md-render :deep(.code-block) {
  position: relative;
  margin: 12px 0;
}
.md-render :deep(.code-block pre) {
  margin: 0;
}
.md-render :deep(.code-copy) {
  position: absolute;
  top: 6px;
  right: 8px;
  padding: 2px 10px;
  font-size: 12px;
  line-height: 1.5;
  color: #abb2bf;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.15);
  border-radius: 4px;
  cursor: pointer;
  transition: background 0.2s;
}
.md-render :deep(.code-copy:hover) {
  background: rgba(255, 255, 255, 0.18);
}
.md-render :deep(table) {
  border-collapse: collapse;
  margin: 12px 0;
  width: 100%;
}
.md-render :deep(th),
.md-render :deep(td) {
  border: 1px solid #ebeef5;
  padding: 6px 12px;
  text-align: left;
}
.md-render :deep(th) {
  background: #f5f7fa;
  font-weight: 600;
}
.md-render :deep(hr) {
  border: none;
  border-top: 1px solid #ebeef5;
  margin: 16px 0;
}
.md-render :deep(a) {
  color: #409eff;
  text-decoration: none;
}
.md-render :deep(a:hover) { text-decoration: underline; }
.md-render :deep(img) { max-width: 100%; }
</style>
