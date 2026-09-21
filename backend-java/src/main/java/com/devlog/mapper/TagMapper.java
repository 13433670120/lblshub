package com.devlog.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.devlog.entity.Tag;
import org.apache.ibatis.annotations.Mapper;

/**
 * 标签表 Mapper，继承 MyBatis-Plus BaseMapper 获得通用 CRUD 能力。
 */
@Mapper
public interface TagMapper extends BaseMapper<Tag> {
}
