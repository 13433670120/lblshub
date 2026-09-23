package com.devlog.service;

import com.baomidou.mybatisplus.extension.service.IService;
import com.devlog.dto.KnowledgeFileCreateDTO;
import com.devlog.dto.KnowledgeFileQueryDTO;
import com.devlog.dto.KnowledgeFileStatusDTO;
import com.devlog.entity.KnowledgeFile;
import com.devlog.vo.KnowledgeFileVO;
import com.devlog.vo.PageResult;

/**
 * 知识库文档服务接口：文档增删查、解析状态回写、分页筛选。
 */
public interface KnowledgeFileService extends IService<KnowledgeFile> {

    /** 新增文档记录，状态默认待解析 */
    KnowledgeFileVO create(Long userId, KnowledgeFileCreateDTO dto);

    /** 更新解析状态（可同时回写分块数/失败原因） */
    KnowledgeFileVO updateStatus(Long userId, Long id, KnowledgeFileStatusDTO dto);

    /** 删除文档（逻辑删除） */
    void delete(Long userId, Long id);

    /** 按 id 查询文档详情 */
    KnowledgeFileVO getDetail(Long userId, Long id);

    /** 分页查询，支持文件名/类型/状态/分类筛选 */
    PageResult<KnowledgeFileVO> page(Long userId, KnowledgeFileQueryDTO query);
}
