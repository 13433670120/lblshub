package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import lombok.Data;

/**
 * 知识库文档新增请求参数。
 */
@Data
@Schema(description = "知识库文档新增请求参数")
public class KnowledgeFileCreateDTO {

    @Schema(description = "文件名", example = "SpringBoot原理.md")
    @NotBlank(message = "文件名不能为空")
    @Size(max = 255, message = "文件名长度不能超过 255")
    private String fileName;

    @Schema(description = "文件存储路径：相对存储根目录 upload 的相对路径（可空，纯元数据记录可不传；文件由 /api/file/upload 上传后回填）", example = "2026/09/26/3f2c8a1b9d0e4f5a6b7c8d9e0f1a2b3c.pdf")
    @Size(max = 500, message = "文件路径长度不能超过 500")
    private String filePath;

    @Schema(description = "文件类型（扩展名）", example = "md")
    @NotBlank(message = "文件类型不能为空")
    @Size(max = 32, message = "文件类型长度不能超过 32")
    private String fileType;

    @Schema(description = "文件大小（字节，可空，默认 0）", example = "1024")
    @Min(value = 0, message = "文件大小不能为负数")
    private Long fileSize;

    @Schema(description = "解析状态：PENDING 待解析 / PARSING 解析中 / DONE 已完成 / FAILED 失败（不传默认待解析）", example = "PENDING")
    @Pattern(regexp = "^(PENDING|PARSING|DONE|FAILED)?$", message = "状态只能为：PENDING/PARSING/DONE/FAILED")
    private String status;

    @Schema(description = "元数据过滤分类（可空）", example = "后端")
    @Size(max = 64, message = "分类长度不能超过 64")
    private String category;
}
