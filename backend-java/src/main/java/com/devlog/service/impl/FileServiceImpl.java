package com.devlog.service.impl;

import com.devlog.common.ResultCode;
import com.devlog.config.FileStorageProperties;
import com.devlog.entity.KnowledgeFile;
import com.devlog.exception.BusinessException;
import com.devlog.mapper.KnowledgeFileMapper;
import com.devlog.service.FileService;
import com.devlog.storage.LocalFileStorageService;
import com.devlog.vo.KnowledgeFileVO;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.UUID;

/**
 * 文件服务实现：本地文件存储 + knowledge_file 落库。
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class FileServiceImpl implements FileService {

    private final KnowledgeFileMapper knowledgeFileMapper;
    private final FileStorageProperties fileStorageProperties;
    private final LocalFileStorageService localFileStorageService;
    private final KnowledgeIngestAsyncService knowledgeIngestAsyncService;

    @Override
    public KnowledgeFileVO upload(Long userId, MultipartFile file, String category) {
        // 1. 空文件校验
        if (file == null || file.isEmpty()) {
            throw new BusinessException(ResultCode.PARAM_ERROR, "上传文件不能为空");
        }
        // 2. 文件名清洗（去掉浏览器伪造的路径前缀），并提取扩展名
        String originalFilename = sanitizeFilename(file.getOriginalFilename());
        if (!StringUtils.hasText(originalFilename)) {
            throw new BusinessException(ResultCode.PARAM_ERROR, "文件名不能为空");
        }
        // 文件名长度上限：file_name 列为 VARCHAR(255)，超长在插入前拦截，返回友好 400 而非 500
        if (originalFilename.length() > 255) {
            throw new BusinessException(ResultCode.PARAM_ERROR, "文件名长度不能超过 255 个字符");
        }
        String extension = extractExtension(originalFilename);
        // 3. 类型校验：扩展名必须在允许列表内
        if (!fileStorageProperties.getAllowedExtensions().contains(extension)) {
            throw new BusinessException(ResultCode.PARAM_ERROR,
                    "不支持的文件类型，仅支持：" + String.join("、", fileStorageProperties.getAllowedExtensions()));
        }
        // 4. 大小校验：超过业务上限直接拒绝
        if (file.getSize() > fileStorageProperties.getMaxSize()) {
            throw new BusinessException(ResultCode.PARAM_ERROR,
                    "文件大小不能超过 " + (fileStorageProperties.getMaxSize() / 1024 / 1024) + "MB");
        }
        // 5. 按日期分目录 + UUID 重命名存储，避免重名与碰撞
        String datePath = LocalDate.now().format(DateTimeFormatter.ofPattern("yyyy/MM/dd"));
        String storedName = UUID.randomUUID().toString().replace("-", "") + "." + extension;
        Path targetDir = Paths.get(fileStorageProperties.getBaseDir()).resolve(datePath).toAbsolutePath().normalize();
        try {
            Files.createDirectories(targetDir);
            file.transferTo(targetDir.resolve(storedName));
        } catch (IOException e) {
            log.error("文件存储失败：{}", originalFilename, e);
            throw new BusinessException(ResultCode.SERVER_ERROR, "文件上传失败，请稍后重试");
        }
        // 6. 落库 knowledge_file，状态待解析
        KnowledgeFile entity = new KnowledgeFile();
        entity.setUserId(userId);
        entity.setFileName(originalFilename);
        entity.setFilePath(datePath + "/" + storedName);
        entity.setFileType(extension);
        entity.setFileSize(file.getSize());
        entity.setStatus(KnowledgeFile.STATUS_PENDING);
        entity.setChunkCount(0);
        entity.setCategory(StringUtils.hasText(category) ? category.trim() : null);
        knowledgeFileMapper.insert(entity);
        // 落库后异步触发 Python 文档解析入库（PENDING → PARSING → DONE/FAILED，不阻塞上传接口）
        triggerIngestAsync(entity);
        return KnowledgeFileVO.from(entity);
    }

    @Override
    public void delete(Long userId, Long id) {
        KnowledgeFile entity = getOwnedFile(userId, id);
        // 先逻辑删除数据库记录，再尽力删除本地文件；本地删除失败仅告警，不阻断
        knowledgeFileMapper.deleteById(entity.getId());
        localFileStorageService.deleteByRelativePath(entity.getFilePath());
        // 异步清理向量库文档库分块（file 分支，失败仅告警不阻断）
        knowledgeIngestAsyncService.deleteFileAsync(entity.getUserId(), entity.getId());
    }

    /** 组装绝对路径 + 上传时间戳，异步触发文档解析入库（时间戳写入 metadata 供按时间过滤） */
    private void triggerIngestAsync(KnowledgeFile entity) {
        String absolutePath = localFileStorageService.resolveAbsolutePath(entity.getFilePath());
        long timestamp = entity.getCreateTime() == null
                ? System.currentTimeMillis() / 1000
                : entity.getCreateTime().atZone(ZoneId.systemDefault()).toEpochSecond();
        knowledgeIngestAsyncService.ingestFileAsync(
                entity.getUserId(), entity.getId(), absolutePath, entity.getFileType(), entity.getCategory(), timestamp);
    }

    /** 校验文件记录归属当前用户，返回文件记录 */
    private KnowledgeFile getOwnedFile(Long userId, Long id) {
        KnowledgeFile entity = knowledgeFileMapper.selectById(id);
        if (entity == null) {
            throw new BusinessException(ResultCode.NOT_FOUND, "文件不存在");
        }
        if (!entity.getUserId().equals(userId)) {
            throw new BusinessException(ResultCode.FORBIDDEN, "无权操作该文件");
        }
        return entity;
    }

    /** 去掉文件名里的路径前缀（浏览器可能传 C:\fakepath\xxx.pdf） */
    private String sanitizeFilename(String filename) {
        if (filename == null) {
            return null;
        }
        int idx = Math.max(filename.lastIndexOf('/'), filename.lastIndexOf('\\'));
        return idx >= 0 ? filename.substring(idx + 1) : filename;
    }

    /** 提取小写扩展名（不含点），无扩展名返回空串 */
    private String extractExtension(String filename) {
        int dot = filename.lastIndexOf('.');
        if (dot < 0 || dot == filename.length() - 1) {
            return "";
        }
        return filename.substring(dot + 1).toLowerCase(Locale.ROOT);
    }
}
