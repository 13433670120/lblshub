package com.devlog.vo;

import com.devlog.entity.AiChatRecord;
import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;
import org.springframework.beans.BeanUtils;

import java.time.LocalDateTime;

/**
 * AI 对话记录返回体。
 */
@Data
@Schema(description = "AI 对话记录返回体")
public class AiChatRecordVO {

    @Schema(description = "记录 id")
    private Long id;

    @Schema(description = "所属会话 id")
    private Long sessionId;

    @Schema(description = "用户提问")
    private String query;

    @Schema(description = "AI 回答")
    private String answer;

    @Schema(description = "对话类型")
    private String chatType;

    @Schema(description = "引用的知识库文档 id")
    private Long docId;

    @Schema(description = "链路追踪 id")
    private String traceId;

    @Schema(description = "链路追踪详情 JSON")
    private String traceInfo;

    @Schema(description = "创建时间")
    private LocalDateTime createTime;

    @Schema(description = "更新时间")
    private LocalDateTime updateTime;

    /** 从实体拷贝同名字段构造 VO */
    public static AiChatRecordVO from(AiChatRecord record) {
        AiChatRecordVO vo = new AiChatRecordVO();
        BeanUtils.copyProperties(record, vo);
        return vo;
    }
}
