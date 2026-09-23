package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

/**
 * 知识库文档分页查询参数。
 */
@Data
@Schema(description = "知识库文档分页查询参数")
public class KnowledgeFileQueryDTO {

    @Schema(description = "页码，从 1 开始", example = "1")
    private Integer pageNum = 1;

    @Schema(description = "每页条数（上限 500）", example = "10")
    private Integer pageSize = 10;

    @Schema(description = "文件名关键字筛选（模糊匹配，可空）", example = "Spring")
    private String fileName;

    @Schema(description = "文件类型筛选（可空）", example = "md")
    private String fileType;

    @Schema(description = "解析状态筛选（可空）", example = "DONE")
    private String status;

    @Schema(description = "分类筛选（可空）", example = "后端")
    private String category;
}
