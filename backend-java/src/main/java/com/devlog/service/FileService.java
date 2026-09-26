package com.devlog.service;

import com.devlog.vo.KnowledgeFileVO;
import org.springframework.web.multipart.MultipartFile;

/**
 * 文件服务接口：本地文件上传与删除。
 * <p>
 * 上传成功后自动在 knowledge_file 表插入记录（状态待解析），供阶段三 AI 解析使用；
 * 删除时同步删除本地文件与数据库记录（数据库为逻辑删除）。
 */
public interface FileService {

    /** 上传文件到本地存储，并写入 knowledge_file 记录（状态待解析） */
    KnowledgeFileVO upload(Long userId, MultipartFile file, String category);

    /** 删除本地文件与数据库记录（数据库逻辑删除） */
    void delete(Long userId, Long id);
}
