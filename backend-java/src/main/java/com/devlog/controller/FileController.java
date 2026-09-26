package com.devlog.controller;

import com.devlog.common.Result;
import com.devlog.common.SecurityUtils;
import com.devlog.config.Knife4jConfig;
import com.devlog.service.FileService;
import com.devlog.vo.KnowledgeFileVO;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.Parameter;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

/**
 * 文件上传模块接口：上传文件、删除文件。
 * <p>
 * 上传成功后自动在 knowledge_file 表插入记录（状态待解析），供阶段三 AI 解析使用；
 * 删除时同步删除本地文件与数据库记录（数据库逻辑删除）。
 */
@Tag(name = "文件上传模块", description = "本地文件上传与删除")
@RestController
@RequestMapping("/api/file")
@RequiredArgsConstructor
public class FileController {

    private final FileService fileService;

    @Operation(summary = "上传文件", description = "上传文件到本地存储，自动在知识库文档表插入记录（状态待解析）。支持 pdf/docx/md/txt，上限 10MB。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @PostMapping(value = "/upload", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public Result<KnowledgeFileVO> upload(
            // file 为必填参数：@Parameter(required=true) 让文档标必填星号；
            // @RequestParam(required=false) 是技术兜底，让「缺 file」的请求进入业务层
            // 统一返回友好 400，而不是被 Spring 直接拦截
            @Parameter(description = "上传的文件（支持 pdf/docx/md/txt）", required = true)
            @RequestParam(value = "file", required = false) MultipartFile file,
            @Parameter(description = "元数据过滤分类（可空）")
            @RequestParam(value = "category", required = false) String category) {
        return Result.success(fileService.upload(SecurityUtils.getCurrentUserId(), file, category));
    }

    @Operation(summary = "删除文件", description = "删除本地文件并逻辑删除数据库记录（文件删除的标准入口；知识库模块的删除也会同步清理本地文件）。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @DeleteMapping("/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        fileService.delete(SecurityUtils.getCurrentUserId(), id);
        return Result.success();
    }
}
