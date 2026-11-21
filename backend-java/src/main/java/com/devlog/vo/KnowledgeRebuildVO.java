package com.devlog.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.AllArgsConstructor;
import lombok.Data;
import lombok.NoArgsConstructor;

/**
 * 知识库重建索引结果返回体（阶段四第 5 轮）。
 * <p>
 * 记录一次「清空 + 全量重放」的概要：清空的分块数（来自 Python clear 接口）、
 * 尝试重放的记录条数（业务库全量条数）与成功重放的记录条数（日志=ingest 未抛异常；
 * 文档=最终状态 DONE）。单条失败按既有「失败仅告警 / FAILED」策略处理，不影响本次重建整体返回。
 */
@Data
@NoArgsConstructor
@AllArgsConstructor
@Schema(description = "知识库重建索引结果")
public class KnowledgeRebuildVO {

    @Schema(description = "重建的知识库类型：log 日志库 / file 文档库", example = "log")
    private String sourceType;

    @Schema(description = "清空的分块数（清空前向量库分块总数）", example = "20")
    private Integer deletedCount;

    @Schema(description = "尝试重放的记录条数（业务库全量非删除条数）", example = "35")
    private Integer attemptedCount;

    @Schema(description = "成功重放的记录条数", example = "33")
    private Integer succeededCount;
}
