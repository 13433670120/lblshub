package com.devlog.controller;

import com.devlog.common.Result;
import com.devlog.common.SecurityUtils;
import com.devlog.config.Knife4jConfig;
import com.devlog.dto.KnowledgeFileCreateDTO;
import com.devlog.dto.KnowledgeFileQueryDTO;
import com.devlog.dto.KnowledgeFileStatusDTO;
import com.devlog.service.KnowledgeFileService;
import com.devlog.vo.KnowledgeFileVO;
import com.devlog.vo.PageResult;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springdoc.core.annotations.ParameterObject;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 知识库文档模块接口：新增、解析状态回写、删除、分页、详情。
 */
@Tag(name = "知识库文档模块", description = "知识库文档增删查、解析状态回写、分页筛选")
@RestController
@RequestMapping("/api/knowledge-file")
@RequiredArgsConstructor
public class KnowledgeFileController {

    private final KnowledgeFileService knowledgeFileService;

    @Operation(summary = "新增文档记录", description = "新增知识库文档记录，status 不传默认待解析（PENDING）。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @PostMapping
    public Result<KnowledgeFileVO> create(@Valid @RequestBody KnowledgeFileCreateDTO dto) {
        return Result.success(knowledgeFileService.create(SecurityUtils.getCurrentUserId(), dto));
    }

    @Operation(summary = "更新解析状态", description = "解析流程回写状态，可同时回写分块数 chunkCount 与失败原因 errMsg。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @PutMapping("/{id}/status")
    public Result<KnowledgeFileVO> updateStatus(@PathVariable Long id, @Valid @RequestBody KnowledgeFileStatusDTO dto) {
        return Result.success(knowledgeFileService.updateStatus(SecurityUtils.getCurrentUserId(), id, dto));
    }

    @Operation(summary = "删除文档", description = "逻辑删除知识库文档记录。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        knowledgeFileService.delete(SecurityUtils.getCurrentUserId(), id);
        return Result.success();
    }

    @Operation(summary = "查询文档详情", description = "按 id 查询知识库文档详情。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @GetMapping("/{id}")
    public Result<KnowledgeFileVO> detail(@PathVariable Long id) {
        return Result.success(knowledgeFileService.getDetail(SecurityUtils.getCurrentUserId(), id));
    }

    @Operation(summary = "分页查询文档", description = "分页查询，支持文件名/类型/状态/分类筛选。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @GetMapping
    public Result<PageResult<KnowledgeFileVO>> page(@ParameterObject KnowledgeFileQueryDTO query) {
        return Result.success(knowledgeFileService.page(SecurityUtils.getCurrentUserId(), query));
    }
}
