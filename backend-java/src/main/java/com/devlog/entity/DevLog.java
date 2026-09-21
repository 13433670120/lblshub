package com.devlog.entity;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;
import lombok.EqualsAndHashCode;

/**
 * 开发日志实体，映射业务库 dev_log 表。
 * <p>
 * type 区分日志类型（学习/开发/问题），「分类」由此字段承担；
 * status 区分发布状态（DRAFT 草稿 / PUBLISHED 已发布），控制是否进入时间线展示与 AI 复盘。
 */
@Data
@EqualsAndHashCode(callSuper = true)
@TableName("dev_log")
public class DevLog extends BaseEntity {

    /** 日志类型：学习 */
    public static final String TYPE_LEARN = "学习";
    /** 日志类型：开发 */
    public static final String TYPE_DEV = "开发";
    /** 日志类型：问题 */
    public static final String TYPE_BUG = "问题";

    /** 状态：草稿 */
    public static final String STATUS_DRAFT = "DRAFT";
    /** 状态：已发布 */
    public static final String STATUS_PUBLISHED = "PUBLISHED";

    /** 所属用户 id */
    private Long userId;

    /** 日志标题 */
    private String title;

    /** 日志正文内容 */
    private String content;

    /** 日志类型：学习/开发/问题 */
    private String type;

    /** 发布状态：DRAFT 草稿 / PUBLISHED 已发布 */
    private String status;
}
