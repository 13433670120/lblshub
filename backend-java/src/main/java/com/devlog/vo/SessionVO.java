package com.devlog.vo;

import com.devlog.entity.Session;
import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;
import org.springframework.beans.BeanUtils;

import java.time.LocalDateTime;

/**
 * AI 会话返回体。
 */
@Data
@Schema(description = "AI 会话返回体")
public class SessionVO {

    @Schema(description = "会话 id")
    private Long id;

    @Schema(description = "会话标题")
    private String title;

    @Schema(description = "创建时间")
    private LocalDateTime createTime;

    @Schema(description = "更新时间")
    private LocalDateTime updateTime;

    /** 从实体拷贝同名字段构造 VO */
    public static SessionVO from(Session session) {
        SessionVO vo = new SessionVO();
        BeanUtils.copyProperties(session, vo);
        return vo;
    }
}
