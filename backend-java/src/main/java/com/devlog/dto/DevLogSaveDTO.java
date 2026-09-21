package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import lombok.Data;

import java.util.List;

/**
 * 开发日志新增/编辑请求参数。
 */
@Data
@Schema(description = "开发日志新增/编辑请求参数")
public class DevLogSaveDTO {

    @Schema(description = "日志标题", example = "完成用户模块开发")
    @NotBlank(message = "标题不能为空")
    @Size(max = 200, message = "标题长度不能超过 200")
    private String title;

    @Schema(description = "日志正文内容", example = "今天完成了用户注册、登录与 JWT 鉴权联调...")
    @NotBlank(message = "内容不能为空")
    private String content;

    @Schema(description = "日志类型：学习/开发/问题", example = "开发")
    @NotBlank(message = "类型不能为空")
    @Pattern(regexp = "学习|开发|问题", message = "类型只能为：学习/开发/问题")
    private String type;

    @Schema(description = "发布状态：DRAFT 草稿 / PUBLISHED 已发布（不传或传空默认草稿）", example = "PUBLISHED")
    @Pattern(regexp = "^(DRAFT|PUBLISHED)?$", message = "状态只能为：DRAFT/PUBLISHED")
    private String status;

    @Schema(description = "关联标签 id 列表（可空，标签须为当前用户自己的）", example = "[1, 2]")
    private List<Long> tagIds;
}
