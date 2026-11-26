import request from './request'
import type { AiChatRecord } from '@/types'

// AI 对话记录模块接口（对应 backend-java：/api/ai-chat-record）

/** 按会话查询对话列表（后端按时间正序，还原完整对话顺序） */
export function listAiChatRecordBySession(sessionId: number): Promise<AiChatRecord[]> {
  return request.get<AiChatRecord[]>(`/ai-chat-record/session/${sessionId}`)
}
