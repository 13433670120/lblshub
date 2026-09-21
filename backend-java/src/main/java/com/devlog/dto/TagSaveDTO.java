package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import lombok.Data;

/**
 * 标签新增/编辑请求参数。
 */
@Data
@Schema(description = "标签新增/编辑请求参数")
public class TagSaveDTO {

    @Schema(description = "标签名称（同一用户下唯一）", example = "SpringBoot")
    @NotBlank(message = "标签名不能为空")
    @Size(max = 64, message = "标签名长度不能超过 64")
    private String name;
}
