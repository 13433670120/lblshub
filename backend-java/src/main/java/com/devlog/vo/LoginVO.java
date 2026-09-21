package com.devlog.vo;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;

/**
 * 登录返回体：token + 用户信息。
 */
@Data
@Schema(description = "登录返回体")
public class LoginVO {

    /** JWT 令牌，后续请求放入 Authorization: Bearer <token> */
    @Schema(description = "JWT 令牌，后续请求放入 Authorization: Bearer <token>", example = "eyJhbGciOiJIUzI1NiJ9...")
    private String token;

    /** 用户信息 */
    @Schema(description = "用户信息")
    private UserVO user;
}
