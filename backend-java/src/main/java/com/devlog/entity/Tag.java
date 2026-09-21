package com.devlog.entity;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;
import lombok.EqualsAndHashCode;

/**
 * 标签实体，映射业务库 tag 表。
 * <p>
 * tag 为纯标签表，「分类」由 dev_log.type 承担，二者勿混淆。
 * 同一用户下标签名唯一（数据库 (user_id, name) 部分唯一索引兜底）。
 */
@Data
@EqualsAndHashCode(callSuper = true)
@TableName("tag")
public class Tag extends BaseEntity {

    /** 所属用户 id */
    private Long userId;

    /** 标签名称（同一用户下唯一） */
    private String name;
}
