package com.devlog.entity;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;
import lombok.EqualsAndHashCode;

/**
 * 日志-标签关联实体，映射业务库 dev_log_tag 表（多对多中间表）。
 * <p>
 * logId + tagId 唯一约束（部分唯一索引，仅约束未删除记录）。
 * 该关联随日志新增/编辑由 DevLog 模块统一维护，不单独暴露 CRUD 接口。
 */
@Data
@EqualsAndHashCode(callSuper = true)
@TableName("dev_log_tag")
public class DevLogTag extends BaseEntity {

    /** 日志 id */
    private Long logId;

    /** 标签 id */
    private Long tagId;
}
