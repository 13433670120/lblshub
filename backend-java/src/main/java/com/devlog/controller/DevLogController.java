package com.devlog.controller;

import com.devlog.common.Result;
import com.devlog.common.SecurityUtils;
import com.devlog.config.Knife4jConfig;
import com.devlog.dto.DevLogQueryDTO;
import com.devlog.dto.DevLogSaveDTO;
import com.devlog.service.DevLogService;
import com.devlog.vo.DevLogVO;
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
 * 开发日志模块接口：增删改查、分页筛选（类型/标签/时间范围）、标签关联维护。
 */
@Tag(name = "开发日志模块", description = "开发日志增删改查、分页筛选、标签关联")
@RestController
@RequestMapping("/api/dev-log")
@RequiredArgsConstructor
public class DevLogController {

    private final DevLogService devLogService;

    @Operation(summary = "新增日志", description = "新增开发日志，可同时关联标签；status 不传默认草稿。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @PostMapping
    public Result<DevLogVO> create(@Valid @RequestBody DevLogSaveDTO dto) {
        return Result.success(devLogService.create(SecurityUtils.getCurrentUserId(), dto));
    }

    @Operation(summary = "修改日志", description = "修改日志内容并重建标签关联。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @PutMapping("/{id}")
    public Result<DevLogVO> update(@PathVariable Long id, @Valid @RequestBody DevLogSaveDTO dto) {
        return Result.success(devLogService.update(SecurityUtils.getCurrentUserId(), id, dto));
    }

    @Operation(summary = "删除日志", description = "逻辑删除日志，并同步删除其标签关联。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        devLogService.delete(SecurityUtils.getCurrentUserId(), id);
        return Result.success();
    }

    @Operation(summary = "查询日志详情", description = "按 id 查询日志详情（含标签列表）。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @GetMapping("/{id}")
    public Result<DevLogVO> detail(@PathVariable Long id) {
        return Result.success(devLogService.getDetail(SecurityUtils.getCurrentUserId(), id));
    }

    @Operation(summary = "分页查询日志", description = "分页查询，支持类型、标签、时间范围筛选。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @GetMapping
    public Result<PageResult<DevLogVO>> page(@ParameterObject DevLogQueryDTO query) {
        return Result.success(devLogService.page(SecurityUtils.getCurrentUserId(), query));
    }
}
