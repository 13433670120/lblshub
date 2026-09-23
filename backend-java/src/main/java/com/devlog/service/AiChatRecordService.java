package com.devlog.service;

import com.baomidou.mybatisplus.extension.service.IService;
import com.devlog.dto.AiChatRecordCreateDTO;
import com.devlog.dto.AiChatRecordQueryDTO;
import com.devlog.entity.AiChatRecord;
import com.devlog.vo.AiChatRecordVO;
import com.devlog.vo.PageResult;

import java.util.List;

/**
 * AI 对话记录服务接口：记录新增、删除、分页历史、按会话查询对话列表。
 */
public interface AiChatRecordService extends IService<AiChatRecord> {

    /** 新增对话记录，会话标题为空时取首条 query 截断填充 */
    AiChatRecordVO create(Long userId, AiChatRecordCreateDTO dto);

    /** 删除对话记录（逻辑删除） */
    void delete(Long userId, Long id);

    /** 分页查询历史，支持会话 id / 对话类型筛选 */
    PageResult<AiChatRecordVO> page(Long userId, AiChatRecordQueryDTO query);

    /** 按会话 id 查询对话列表（按时间正序，还原完整对话顺序） */
    List<AiChatRecordVO> listBySession(Long userId, Long sessionId);
}
