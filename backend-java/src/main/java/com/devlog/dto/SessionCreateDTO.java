package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.Size;
import lombok.Data;

/**
 * AI 会话创建请求参数。
 */
@Data
@Schema(description = "AI 会话创建请求参数")
public class SessionCreateDTO {

    @Schema(description = "会话标题（可空，不传则由首条提问自动截断生成）", example = "SpringBoot 配置问题")
    @Size(max = 100, message = "标题长度不能超过 100")
    private String title;
}
