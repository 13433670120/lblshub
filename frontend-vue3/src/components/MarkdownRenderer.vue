<script setup lang="ts">
import { computed } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'

// 通用 Markdown 渲染组件：marked 转 HTML → DOMPurify 消毒（防 AI 输出注入脚本）。
// 阶段五第 2 轮（日志正文）与第 4 轮（AI 回复）复用；代码高亮在第 4 轮接入 highlight.js 增强。
const props = defineProps<{
  /** markdown 源文本 */
  content: string
}>()

// 渲染后的安全 HTML：先 marked.parse 转 HTML，再 DOMPurify.sanitize 去除脚本/事件属性
const html = computed(() => {
  if (!props.content) return ''
  const raw = marked.parse(props.content, { async: false }) as string
  return DOMPurify.sanitize(raw)
})
</script>

<template>
  <!-- v-html 渲染安全 HTML（scoped 下用 :deep 命中注入的元素） -->
  <div class="md-render" v-html="html" />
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
