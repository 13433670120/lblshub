// 时间格式化工具：后端 LocalDateTime 默认序列化为 ISO-8601（yyyy-MM-ddTHH:mm:ss），
// 个别场景可能空格分隔，这里统一做「去 T + 截断」的容错展示，避免依赖单一格式。

/** 格式化为 yyyy-MM-dd HH:mm */
export function formatDateTime(value?: string | null): string {
  if (!value) return ''
  return value.replace('T', ' ').slice(0, 16)
}

/** 只取日期部分 yyyy-MM-dd（用于时间线按日期分组） */
export function formatDate(value?: string | null): string {
  if (!value) return ''
  return value.slice(0, 10)
}
