package com.devlog.entity;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;
import lombok.EqualsAndHashCode;

/**
 * AI 对话记录实体，映射业务库 ai_chat_record 表。
 * <p>
 * traceId / traceInfo 为全链路可观测字段，阶段四由 Java 调用 Python AI 服务后落库；
 * traceInfo 存 JSON 字符串（查询/召回/重排/LLM 各阶段耗时与 token 用量）。
 */
@Data
@EqualsAndHashCode(callSuper = true)
@TableName("ai_chat_record")
public class AiChatRecord extends BaseEntity {

    /** 所属用户 id */
    private Long userId;

    /** 所属会话 id（关联 session 表） */
    private Long sessionId;

    /** 用户提问 */
    private String query;

    /** AI 回答 */
    private String answer;

    /** 对话类型（落库统一为英文枚举值，与 Python ChatType 一致：knowledge_qa/summary/log_generate/code_analysis/api_doc） */
    private String chatType;

    /** 引用的知识库文档 id（可空） */
    private Long docId;

    /** 链路追踪 id（阶段四落库） */
    private String traceId;

    /** 链路追踪详情 JSON（阶段四落库） */
    private String traceInfo;
}
