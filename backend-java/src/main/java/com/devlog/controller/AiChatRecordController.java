package com.devlog.controller;

import com.devlog.common.Result;
import com.devlog.common.SecurityUtils;
import com.devlog.config.Knife4jConfig;
import com.devlog.dto.AiChatRecordCreateDTO;
import com.devlog.dto.AiChatRecordQueryDTO;
import com.devlog.service.AiChatRecordService;
import com.devlog.vo.AiChatRecordVO;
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
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/**
 * AI 对话记录模块接口：新增、删除、分页历史、按会话查询对话列表。
 */
@Tag(name = "AI 对话记录模块", description = "AI 对话记录新增、删除、分页历史、按会话查询")
@RestController
@RequestMapping("/api/ai-chat-record")
@RequiredArgsConstructor
public class AiChatRecordController {

    private final AiChatRecordService aiChatRecordService;

    @Operation(summary = "新增对话记录", description = "新增 AI 对话记录；会话标题为空时取首条 query 截断填充。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @PostMapping
    public Result<AiChatRecordVO> create(@Valid @RequestBody AiChatRecordCreateDTO dto) {
        return Result.success(aiChatRecordService.create(SecurityUtils.getCurrentUserId(), dto));
    }

    @Operation(summary = "删除对话记录", description = "逻辑删除 AI 对话记录。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        aiChatRecordService.delete(SecurityUtils.getCurrentUserId(), id);
        return Result.success();
    }

    @Operation(summary = "分页查询对话历史", description = "分页查询，支持会话 id / 对话类型筛选。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @GetMapping
    public Result<PageResult<AiChatRecordVO>> page(@ParameterObject AiChatRecordQueryDTO query) {
        return Result.success(aiChatRecordService.page(SecurityUtils.getCurrentUserId(), query));
    }

    @Operation(summary = "按会话查询对话列表", description = "按会话 id 查询对话记录，按时间正序还原完整对话顺序。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @GetMapping("/session/{sessionId}")
    public Result<List<AiChatRecordVO>> listBySession(@PathVariable Long sessionId) {
        return Result.success(aiChatRecordService.listBySession(SecurityUtils.getCurrentUserId(), sessionId));
    }
}
