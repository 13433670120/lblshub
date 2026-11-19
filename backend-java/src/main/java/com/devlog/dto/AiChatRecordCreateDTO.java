package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import lombok.Data;

/**
 * AI 对话记录新增请求参数。
 */
@Data
@Schema(description = "AI 对话记录新增请求参数")
public class AiChatRecordCreateDTO {

    @Schema(description = "所属会话 id", example = "1")
    @NotNull(message = "会话 id 不能为空")
    private Long sessionId;

    @Schema(description = "用户提问", example = "如何配置 SpringBoot 多数据源？")
    @NotBlank(message = "提问不能为空")
    private String query;

    @Schema(description = "AI 回答（流式场景可先空，后续回写）", example = "配置多数据源需要...")
    private String answer;

    @Schema(description = "对话类型（英文枚举）：knowledge_qa/summary/log_generate/code_analysis/api_doc", example = "knowledge_qa")
    @NotBlank(message = "对话类型不能为空")
    @Size(max = 32, message = "对话类型长度不能超过 32")
    private String chatType;

    @Schema(description = "引用的知识库文档 id（可空）", example = "3")
    private Long docId;

    @Schema(description = "链路追踪 id（阶段四落库，可空）", example = "trace_abc123")
    @Size(max = 64, message = "traceId 长度不能超过 64")
    private String traceId;

    @Schema(description = "链路追踪详情 JSON（阶段四落库，可空）", example = "{\"retrieval_ms\":12,\"llm_ms\":340}")
    private String traceInfo;
}
