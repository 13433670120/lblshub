package com.devlog.entity;

import com.baomidou.mybatisplus.annotation.FieldFill;
import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import lombok.Data;

import java.io.Serializable;
import java.time.LocalDateTime;

/**
 * 实体公共基类，所有业务实体继承本类，统一主键、时间戳与逻辑删除字段。
 * 说明：deleted 逻辑删除由 application-dev.yml 中 mybatis-plus 的 logic-delete-field 全局配置接管。
 */
@Data
//`implements Serializable` 是**标记接口**，告诉 JVM 这个类的对象**支持序列化**
//序列化：把 Java 对象 → 字节数组（可以存文件、放 Redis、网络传输）
public class BaseEntity implements Serializable {
    // serialVersionUID` 是**序列化版本号**，专门给 JDK 原生序列化用的
    private static final long serialVersionUID = 1L;

    /** 主键，数据库自增 */
    @TableId(type = IdType.AUTO)
    private Long id;

    /** 创建时间，插入时自动填充 */
    @TableField(fill = FieldFill.INSERT)
    private LocalDateTime createTime;

    /** 更新时间，插入/更新时自动填充 */
    @TableField(fill = FieldFill.INSERT_UPDATE)
    private LocalDateTime updateTime;

    /** 逻辑删除标记：0 未删除，1 已删除 */
    private Integer deleted;
}
