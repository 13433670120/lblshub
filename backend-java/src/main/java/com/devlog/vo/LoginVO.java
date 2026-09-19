package com.devlog.vo;

import lombok.Data;

/**
 * 登录返回体：token + 用户信息。
 */
@Data
public class LoginVO {

    /** JWT 令牌，后续请求放入 Authorization: Bearer <token> */
    private String token;

    /** 用户信息 */
    private UserVO user;
}
