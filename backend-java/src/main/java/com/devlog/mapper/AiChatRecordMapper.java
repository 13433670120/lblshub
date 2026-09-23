package com.devlog.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.devlog.entity.AiChatRecord;
import org.apache.ibatis.annotations.Mapper;

/**
 * AI 对话记录表 Mapper，继承 MyBatis-Plus BaseMapper 获得通用 CRUD 能力。
 */
@Mapper
public interface AiChatRecordMapper extends BaseMapper<AiChatRecord> {
}
