package com.devlog.controller;

import com.devlog.common.Result;
import com.devlog.common.SecurityUtils;
import com.devlog.config.Knife4jConfig;
import com.devlog.dto.TagQueryDTO;
import com.devlog.dto.TagSaveDTO;
import com.devlog.service.TagService;
import com.devlog.vo.PageResult;
import com.devlog.vo.TagVO;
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
 * 标签模块接口：增删改查、分页查询。
 */
@Tag(name = "标签模块", description = "标签增删改查、分页查询")
@RestController
@RequestMapping("/api/tag")
@RequiredArgsConstructor
public class TagController {

    private final TagService tagService;

    @Operation(summary = "新增标签", description = "新增标签，同一用户下名称唯一。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @PostMapping
    public Result<TagVO> create(@Valid @RequestBody TagSaveDTO dto) {
        return Result.success(tagService.create(SecurityUtils.getCurrentUserId(), dto));
    }

    @Operation(summary = "修改标签", description = "修改标签名称。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @PutMapping("/{id}")
    public Result<TagVO> update(@PathVariable Long id, @Valid @RequestBody TagSaveDTO dto) {
        return Result.success(tagService.update(SecurityUtils.getCurrentUserId(), id, dto));
    }

    @Operation(summary = "删除标签", description = "逻辑删除标签，并解除其与所有日志的关联。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        tagService.delete(SecurityUtils.getCurrentUserId(), id);
        return Result.success();
    }

    @Operation(summary = "查询标签详情", description = "按 id 查询标签详情。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @GetMapping("/{id}")
    public Result<TagVO> detail(@PathVariable Long id) {
        return Result.success(tagService.getDetail(SecurityUtils.getCurrentUserId(), id));
    }

    @Operation(summary = "分页查询标签", description = "分页查询，支持名称关键字筛选。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @GetMapping
    public Result<PageResult<TagVO>> page(@ParameterObject TagQueryDTO query) {
        return Result.success(tagService.page(SecurityUtils.getCurrentUserId(), query));
    }
}
