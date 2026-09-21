package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;
import org.springframework.format.annotation.DateTimeFormat;

import java.time.LocalDateTime;

/**
 * 开发日志分页查询参数。
 */
@Data
@Schema(description = "开发日志分页查询参数")
public class DevLogQueryDTO {

    @Schema(description = "页码，从 1 开始", example = "1")
    private Integer pageNum = 1;

    @Schema(description = "每页条数（上限 500）", example = "10")
    private Integer pageSize = 10;

    @Schema(description = "日志类型筛选：学习/开发/问题", example = "开发")
    private String type;

    @Schema(description = "标签 id 筛选（筛选含该标签的日志）", example = "1")
    private Long tagId;

    @Schema(description = "起始时间（含），格式 yyyy-MM-dd HH:mm:ss", example = "2026-09-01 00:00:00")
    @DateTimeFormat(pattern = "yyyy-MM-dd HH:mm:ss")
    private LocalDateTime startTime;

    @Schema(description = "结束时间（含），格式 yyyy-MM-dd HH:mm:ss", example = "2026-09-30 23:59:59")
    @DateTimeFormat(pattern = "yyyy-MM-dd HH:mm:ss")
    private LocalDateTime endTime;
}
