package com.devlog.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import com.devlog.common.ResultCode;
import com.devlog.dto.AiChatRecordCreateDTO;
import com.devlog.dto.AiChatRecordQueryDTO;
import com.devlog.entity.AiChatRecord;
import com.devlog.entity.Session;
import com.devlog.exception.BusinessException;
import com.devlog.mapper.AiChatRecordMapper;
import com.devlog.mapper.SessionMapper;
import com.devlog.service.AiChatRecordService;
import com.devlog.vo.AiChatRecordVO;
import com.devlog.vo.PageResult;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.StringUtils;

import java.util.List;

/**
 * AI 对话记录服务实现。
 */
@Service
@RequiredArgsConstructor
public class AiChatRecordServiceImpl extends ServiceImpl<AiChatRecordMapper, AiChatRecord> implements AiChatRecordService {

    /** 会话标题自动截断长度 */
    private static final int SESSION_TITLE_MAX = 50;

    private final SessionMapper sessionMapper;

    @Override
    @Transactional(rollbackFor = Exception.class)
    public AiChatRecordVO create(Long userId, AiChatRecordCreateDTO dto) {
        // 校验会话归属，同时用于后续标题自动填充
        Session session = getOwnedSession(userId, dto.getSessionId());

        AiChatRecord record = new AiChatRecord();
        record.setUserId(userId);
        record.setSessionId(dto.getSessionId());
        record.setQuery(dto.getQuery());
        record.setAnswer(dto.getAnswer());
        record.setChatType(dto.getChatType());
        record.setDocId(dto.getDocId());
        record.setTraceId(dto.getTraceId());
        record.setTraceInfo(dto.getTraceInfo());
        save(record);

        // 会话标题为空时，取首条 query 截断填充
        if (!StringUtils.hasText(session.getTitle())) {
            String query = dto.getQuery().trim();
            session.setTitle(query.length() > SESSION_TITLE_MAX ? query.substring(0, SESSION_TITLE_MAX) : query);
            sessionMapper.updateById(session);
        }
        return AiChatRecordVO.from(record);
    }

    @Override
    public void delete(Long userId, Long id) {
        AiChatRecord record = getOwnedRecord(userId, id);
        removeById(record.getId());
    }

    @Override
    public PageResult<AiChatRecordVO> page(Long userId, AiChatRecordQueryDTO query) {
        long pageNum = query.getPageNum() == null || query.getPageNum() < 1 ? 1 : query.getPageNum();
        long pageSize = query.getPageSize() == null || query.getPageSize() < 1 ? 10 : query.getPageSize();
        pageSize = Math.min(pageSize, 500);

        LambdaQueryWrapper<AiChatRecord> wrapper = new LambdaQueryWrapper<>();
        wrapper.eq(AiChatRecord::getUserId, userId);
        wrapper.eq(query.getSessionId() != null, AiChatRecord::getSessionId, query.getSessionId());
        wrapper.eq(StringUtils.hasText(query.getChatType()), AiChatRecord::getChatType, query.getChatType());
        wrapper.orderByDesc(AiChatRecord::getCreateTime);

        Page<AiChatRecord> result = this.page(new Page<>(pageNum, pageSize), wrapper);
        return PageResult.from(result, result.getRecords().stream().map(AiChatRecordVO::from).toList());
    }

    @Override
    public List<AiChatRecordVO> listBySession(Long userId, Long sessionId) {
        // 校验会话归属，防止通过他人会话 id 越权查看对话
        getOwnedSession(userId, sessionId);
        LambdaQueryWrapper<AiChatRecord> wrapper = new LambdaQueryWrapper<>();
        wrapper.eq(AiChatRecord::getUserId, userId);
        wrapper.eq(AiChatRecord::getSessionId, sessionId);
        // 按时间正序，还原完整对话顺序
        wrapper.orderByAsc(AiChatRecord::getCreateTime);
        return this.list(wrapper).stream().map(AiChatRecordVO::from).toList();
    }

    /** 校验记录归属当前用户，返回记录实体 */
    private AiChatRecord getOwnedRecord(Long userId, Long id) {
        AiChatRecord record = getById(id);
        if (record == null) {
            throw new BusinessException(ResultCode.NOT_FOUND, "对话记录不存在");
        }
        if (!record.getUserId().equals(userId)) {
            throw new BusinessException(ResultCode.FORBIDDEN, "无权操作该对话记录");
        }
        return record;
    }

    /** 校验会话归属当前用户，返回会话实体 */
    private Session getOwnedSession(Long userId, Long sessionId) {
        Session session = sessionMapper.selectById(sessionId);
        if (session == null) {
            throw new BusinessException(ResultCode.NOT_FOUND, "会话不存在");
        }
        if (!session.getUserId().equals(userId)) {
            throw new BusinessException(ResultCode.FORBIDDEN, "无权操作该会话");
        }
        return session;
    }
}
