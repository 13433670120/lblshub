package com.devlog.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.devlog.entity.DevLog;
import org.apache.ibatis.annotations.Mapper;

/**
 * 开发日志表 Mapper，继承 MyBatis-Plus BaseMapper 获得通用 CRUD 能力。
 */
@Mapper
public interface DevLogMapper extends BaseMapper<DevLog> {
}
