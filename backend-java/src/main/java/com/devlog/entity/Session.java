package com.devlog.entity;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;
import lombok.EqualsAndHashCode;

/**
 * AI 会话实体，映射业务库 session 表。
 * <p>
 * title 为会话标题，默认取该会话首条 query 截断生成；
 * 说明：session 在 PostgreSQL 中为非保留关键字，可直接作表名（不同于保留字 user 需双引号包裹）。
 */
@Data
@EqualsAndHashCode(callSuper = true)
@TableName("session")
public class Session extends BaseEntity {

    /** 所属用户 id */
    private Long userId;

    /** 会话标题（默认取首条 query 截断） */
    private String title;
}
