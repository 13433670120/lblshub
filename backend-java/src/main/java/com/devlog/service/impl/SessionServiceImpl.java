package com.devlog.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import com.devlog.common.ResultCode;
import com.devlog.dto.SessionCreateDTO;
import com.devlog.dto.SessionQueryDTO;
import com.devlog.entity.AiChatRecord;
import com.devlog.entity.Session;
import com.devlog.exception.BusinessException;
import com.devlog.mapper.AiChatRecordMapper;
import com.devlog.mapper.SessionMapper;
import com.devlog.service.SessionService;
import com.devlog.vo.PageResult;
import com.devlog.vo.SessionVO;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.StringUtils;

/**
 * AI 会话服务实现。
 */
@Service
@RequiredArgsConstructor
public class SessionServiceImpl extends ServiceImpl<SessionMapper, Session> implements SessionService {

    private final AiChatRecordMapper aiChatRecordMapper;

    @Override
    public SessionVO create(Long userId, SessionCreateDTO dto) {
        Session session = new Session();
        session.setUserId(userId);
        // 标题可空，由首条提问自动截断填充
        session.setTitle(StringUtils.hasText(dto.getTitle()) ? dto.getTitle().trim() : null);
        save(session);
        return SessionVO.from(session);
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void delete(Long userId, Long id) {
        Session session = getOwnedSession(userId, id);
        removeById(session.getId());
        // 级联逻辑删除该会话下的对话记录，避免残留孤儿数据
        aiChatRecordMapper.delete(new LambdaQueryWrapper<AiChatRecord>().eq(AiChatRecord::getSessionId, session.getId()));
    }

    @Override
    public PageResult<SessionVO> page(Long userId, SessionQueryDTO query) {
        long pageNum = query.getPageNum() == null || query.getPageNum() < 1 ? 1 : query.getPageNum();
        long pageSize = query.getPageSize() == null || query.getPageSize() < 1 ? 10 : query.getPageSize();
        pageSize = Math.min(pageSize, 500);

        LambdaQueryWrapper<Session> wrapper = new LambdaQueryWrapper<>();
        wrapper.eq(Session::getUserId, userId);
        wrapper.like(StringUtils.hasText(query.getTitle()), Session::getTitle, query.getTitle());
        wrapper.orderByDesc(Session::getUpdateTime);

        Page<Session> result = this.page(new Page<>(pageNum, pageSize), wrapper);
        return PageResult.from(result, result.getRecords().stream().map(SessionVO::from).toList());
    }

    /** 校验会话归属当前用户，返回会话实体 */
    private Session getOwnedSession(Long userId, Long id) {
        Session session = getById(id);
        if (session == null) {
            throw new BusinessException(ResultCode.NOT_FOUND, "会话不存在");
        }
        if (!session.getUserId().equals(userId)) {
            throw new BusinessException(ResultCode.FORBIDDEN, "无权操作该会话");
        }
        return session;
    }
}
