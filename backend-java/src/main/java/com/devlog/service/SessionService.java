package com.devlog.service;

import com.baomidou.mybatisplus.extension.service.IService;
import com.devlog.dto.SessionCreateDTO;
import com.devlog.dto.SessionQueryDTO;
import com.devlog.entity.Session;
import com.devlog.vo.PageResult;
import com.devlog.vo.SessionVO;

/**
 * AI 会话服务接口：会话创建、删除、分页查询。
 */
public interface SessionService extends IService<Session> {

    /** 创建会话，标题可空（由首条提问自动截断生成） */
    SessionVO create(Long userId, SessionCreateDTO dto);

    /** 删除会话（逻辑删除），并级联逻辑删除其对话记录 */
    void delete(Long userId, Long id);

    /** 分页查询会话列表，支持标题关键字筛选 */
    PageResult<SessionVO> page(Long userId, SessionQueryDTO query);
}
