package com.devlog.entity;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;
import lombok.EqualsAndHashCode;

/**
 * 用户实体，映射业务库 user 表。
 * 注意：user 是 PostgreSQL 保留字，表名需用双引号包裹（\"user\"），否则 SQL 解析报错。
 */
@Data
@EqualsAndHashCode(callSuper = true)
@TableName("\"user\"")
public class User extends BaseEntity {

    /** 登录用户名（唯一） */
    private String username;

    /** 密码（BCrypt 加密后存储，禁止存明文） */
    private String password;

    /** 昵称 */
    private String nickname;

    /** 邮箱 */
    private String email;

    /** 角色，如 USER / ADMIN */
    private String role;
}
