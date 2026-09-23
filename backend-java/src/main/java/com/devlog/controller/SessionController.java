package com.devlog.controller;

import com.devlog.common.Result;
import com.devlog.common.SecurityUtils;
import com.devlog.config.Knife4jConfig;
import com.devlog.dto.SessionCreateDTO;
import com.devlog.dto.SessionQueryDTO;
import com.devlog.service.SessionService;
import com.devlog.vo.PageResult;
import com.devlog.vo.SessionVO;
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

/**
 * AI 会话模块接口：创建、分页列表、删除。
 */
@Tag(name = "AI 会话模块", description = "AI 会话创建、分页查询、删除")
@RestController
@RequestMapping("/api/session")
@RequiredArgsConstructor
public class SessionController {

    private final SessionService sessionService;

    @Operation(summary = "创建会话", description = "创建 AI 会话，title 可空（不传由首条提问自动截断生成）。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @PostMapping
    public Result<SessionVO> create(@Valid @RequestBody SessionCreateDTO dto) {
        return Result.success(sessionService.create(SecurityUtils.getCurrentUserId(), dto));
    }

    @Operation(summary = "分页查询会话列表", description = "分页查询，支持标题关键字筛选。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @GetMapping
    public Result<PageResult<SessionVO>> page(@ParameterObject SessionQueryDTO query) {
        return Result.success(sessionService.page(SecurityUtils.getCurrentUserId(), query));
    }

    @Operation(summary = "删除会话", description = "逻辑删除会话，并级联逻辑删除该会话下的对话记录。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        sessionService.delete(SecurityUtils.getCurrentUserId(), id);
        return Result.success();
    }
}
