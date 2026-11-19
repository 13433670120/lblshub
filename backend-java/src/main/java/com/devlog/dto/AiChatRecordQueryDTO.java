package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

/**
 * AI 对话记录分页查询参数。
 */
@Data
@Schema(description = "AI 对话记录分页查询参数")
public class AiChatRecordQueryDTO {

    @Schema(description = "页码，从 1 开始", example = "1")
    private Integer pageNum = 1;

    @Schema(description = "每页条数（上限 500）", example = "10")
    private Integer pageSize = 10;

    @Schema(description = "会话 id 筛选（可空）", example = "1")
    private Long sessionId;

    @Schema(description = "对话类型筛选（英文枚举，可空）", example = "knowledge_qa")
    private String chatType;
}
