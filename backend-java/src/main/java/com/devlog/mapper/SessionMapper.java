package com.devlog.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.devlog.entity.Session;
import org.apache.ibatis.annotations.Mapper;

/**
 * AI 会话表 Mapper，继承 MyBatis-Plus BaseMapper 获得通用 CRUD 能力。
 */
@Mapper
public interface SessionMapper extends BaseMapper<Session> {
}
