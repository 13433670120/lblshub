package com.devlog.config;

import com.baomidou.mybatisplus.core.handlers.MetaObjectHandler;
import org.apache.ibatis.reflection.MetaObject;
import org.springframework.stereotype.Component;

import java.time.LocalDateTime;

/**
 * MyBatis-Plus 字段自动填充：插入时填充 createTime / updateTime，更新时填充 updateTime。
 */
@Component
public class MyMetaObjectHandler implements MetaObjectHandler {

    @Override
    public void insertFill(MetaObject metaObject) {
        this.strictInsertFill(metaObject, "createTime", LocalDateTime.class, LocalDateTime.now());
        this.strictInsertFill(metaObject, "updateTime", LocalDateTime.class, LocalDateTime.now());
    }

    @Override
    public void updateFill(MetaObject metaObject) {
        // 更新时强制刷新 updateTime 为当前时间。
        // 不用 strictUpdateFill：它只在字段为 null 时填充，而 updateById(已加载实体) 时
        // updateTime 非空会被跳过，导致「更新时间」不刷新。这里用 setFieldValByName 直接覆盖。
        this.setFieldValByName("updateTime", LocalDateTime.now(), metaObject);
    }
}
