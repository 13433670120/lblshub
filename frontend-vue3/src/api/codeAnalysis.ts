import request from './request'
import type { CodeArchivePayload, CodeArchiveResult, ErrorStat } from '@/types'

// 代码问题分析「自增强报错知识库」接口（对应 backend-java：/api/ai/code-analysis）。
// 分析接口本身只读不写（走统一入口 /api/ai/chat，chatType=code_analysis）；只有「确认归档」才真正写库，
// 按 error_type 归并 count 累加，保证库内是用户确认过的高质量案例，形成「越用越准」闭环。

/** 确认归档：用户确认分析正确后调用，按 error_type 归并、count 累加。 */
export function archiveCodeAnalysis(data: CodeArchivePayload): Promise<CodeArchiveResult> {
  // 请求示例：{ code: 'java.lang.NullPointerException\n    at ...', errorType: 'NullPointerException',
  //             fingerprint: '空指针：对象未判空', rootCause: '对象为 null 时未判空', solution: '调用前判空' }
  // 响应示例：{ fingerprint: '空指针：对象未判空', error_type: 'NullPointerException', count: 3,
  //             root_cause: '对象为 null 时未判空', solution: '调用前判空' }
  return request.post<CodeArchiveResult>('/ai/code-analysis/archive', data)
}

/** 高频错误统计：按异常类型聚合出现次数，用于展示「报错知识库」命中热度。 */
export function getCodeAnalysisStats(): Promise<ErrorStat[]> {
  // 响应示例：[{ error_type: 'NullPointerException', count: 3 }, { error_type: '超时', count: 1 }]
  return request.get<ErrorStat[]>('/ai/code-analysis/stats')
}
