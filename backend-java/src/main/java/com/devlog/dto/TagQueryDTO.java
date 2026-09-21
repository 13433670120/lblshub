package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

/**
 * 标签分页查询参数。
 */
@Data
@Schema(description = "标签分页查询参数")
public class TagQueryDTO {

    @Schema(description = "页码，从 1 开始", example = "1")
    private Integer pageNum = 1;

    @Schema(description = "每页条数（上限 500）", example = "10")
    private Integer pageSize = 10;

    @Schema(description = "标签名关键字筛选（模糊匹配，可空）", example = "Spring")
    private String name;
}
