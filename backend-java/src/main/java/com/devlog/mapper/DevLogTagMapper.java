package com.devlog.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.devlog.entity.DevLogTag;
import org.apache.ibatis.annotations.Mapper;

/**
 * 日志-标签关联表 Mapper。
 * 关联记录由 DevLog/Tag 模块内部维护，不对外暴露独立 CRUD 接口。
 */
@Mapper
public interface DevLogTagMapper extends BaseMapper<DevLogTag> {
}
