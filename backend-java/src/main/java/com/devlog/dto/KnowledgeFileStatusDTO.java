package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import lombok.Data;

/**
 * 知识库文档解析状态更新请求参数（解析流程回写状态/分块数/失败原因）。
 */
@Data
@Schema(description = "知识库文档解析状态更新请求参数")
public class KnowledgeFileStatusDTO {

    @Schema(description = "解析状态", example = "DONE")
    @NotBlank(message = "状态不能为空")
    @Pattern(regexp = "PENDING|PARSING|DONE|FAILED", message = "状态只能为：PENDING/PARSING/DONE/FAILED")
    private String status;

    @Schema(description = "分块数（可选，解析完成时回写）", example = "12")
    @Min(value = 0, message = "分块数不能为负数")
    private Integer chunkCount;

    @Schema(description = "解析失败原因（可选，失败时回写）", example = "PDF 解析超时")
    @Size(max = 500, message = "失败原因长度不能超过 500")
    private String errMsg;
}
