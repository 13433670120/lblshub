package com.devlog.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import com.devlog.common.ResultCode;
import com.devlog.dto.KnowledgeFileCreateDTO;
import com.devlog.dto.KnowledgeFileQueryDTO;
import com.devlog.dto.KnowledgeFileStatusDTO;
import com.devlog.entity.KnowledgeFile;
import com.devlog.exception.BusinessException;
import com.devlog.mapper.KnowledgeFileMapper;
import com.devlog.service.KnowledgeFileService;
import com.devlog.storage.LocalFileStorageService;
import com.devlog.vo.KnowledgeFileVO;
import com.devlog.vo.PageResult;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;

/**
 * 知识库文档服务实现。
 */
@Service
@RequiredArgsConstructor
public class KnowledgeFileServiceImpl extends ServiceImpl<KnowledgeFileMapper, KnowledgeFile> implements KnowledgeFileService {

    private final LocalFileStorageService localFileStorageService;
    private final KnowledgeIngestAsyncService knowledgeIngestAsyncService;

    @Override
    public KnowledgeFileVO create(Long userId, KnowledgeFileCreateDTO dto) {
        KnowledgeFile file = new KnowledgeFile();
        file.setUserId(userId);
        file.setFileName(dto.getFileName());
        file.setFilePath(dto.getFilePath());
        file.setFileType(dto.getFileType());
        file.setFileSize(dto.getFileSize() == null ? 0L : dto.getFileSize());
        // 状态不传默认待解析，新记录无解析失败原因与分块数
        file.setStatus(StringUtils.hasText(dto.getStatus()) ? dto.getStatus() : KnowledgeFile.STATUS_PENDING);
        file.setChunkCount(0);
        file.setCategory(dto.getCategory());
        save(file);
        return KnowledgeFileVO.from(file);
    }

    @Override
    public KnowledgeFileVO updateStatus(Long userId, Long id, KnowledgeFileStatusDTO dto) {
        KnowledgeFile file = getOwnedFile(userId, id);
        file.setStatus(dto.getStatus());
        if (dto.getChunkCount() != null) {
            file.setChunkCount(dto.getChunkCount());
        }
        // 失败状态回写 errMsg，非失败状态清空历史失败原因，避免状态与原因不一致
        if (KnowledgeFile.STATUS_FAILED.equals(dto.getStatus())) {
            file.setErrMsg(dto.getErrMsg());
        } else {
            file.setErrMsg(null);
        }
        updateById(file);
        return KnowledgeFileVO.from(file);
    }

    @Override
    public void delete(Long userId, Long id) {
        KnowledgeFile file = getOwnedFile(userId, id);
        String filePath = file.getFilePath();
        // 先逻辑删库（source of truth），再尽力删除本地物理文件；本地删除失败仅告警不阻断
        removeById(file.getId());
        localFileStorageService.deleteByRelativePath(filePath);
        // 异步清理向量库文档库分块（file 分支，失败仅告警不阻断）
        knowledgeIngestAsyncService.deleteFileAsync(file.getUserId(), file.getId());
    }

    @Override
    public KnowledgeFileVO getDetail(Long userId, Long id) {
        return KnowledgeFileVO.from(getOwnedFile(userId, id));
    }

    @Override
    public PageResult<KnowledgeFileVO> page(Long userId, KnowledgeFileQueryDTO query) {
        long pageNum = query.getPageNum() == null || query.getPageNum() < 1 ? 1 : query.getPageNum();
        long pageSize = query.getPageSize() == null || query.getPageSize() < 1 ? 10 : query.getPageSize();
        pageSize = Math.min(pageSize, 500);

        LambdaQueryWrapper<KnowledgeFile> wrapper = new LambdaQueryWrapper<>();
        wrapper.eq(KnowledgeFile::getUserId, userId);
        wrapper.like(StringUtils.hasText(query.getFileName()), KnowledgeFile::getFileName, query.getFileName());
        wrapper.eq(StringUtils.hasText(query.getFileType()), KnowledgeFile::getFileType, query.getFileType());
        wrapper.eq(StringUtils.hasText(query.getStatus()), KnowledgeFile::getStatus, query.getStatus());
        wrapper.eq(StringUtils.hasText(query.getCategory()), KnowledgeFile::getCategory, query.getCategory());
        wrapper.orderByDesc(KnowledgeFile::getCreateTime);

        Page<KnowledgeFile> result = this.page(new Page<>(pageNum, pageSize), wrapper);
        return PageResult.from(result, result.getRecords().stream().map(KnowledgeFileVO::from).toList());
    }

    /** 校验文档归属当前用户，返回文档实体 */
    private KnowledgeFile getOwnedFile(Long userId, Long id) {
        KnowledgeFile file = getById(id);
        if (file == null) {
            throw new BusinessException(ResultCode.NOT_FOUND, "文档不存在");
        }
        if (!file.getUserId().equals(userId)) {
            throw new BusinessException(ResultCode.FORBIDDEN, "无权操作该文档");
        }
        return file;
    }
}
