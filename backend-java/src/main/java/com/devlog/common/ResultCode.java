package com.devlog.common;

import lombok.Getter;

/**
 * 统一状态码枚举。
 * code 与 HTTP 状态码语义对齐，便于前端与接口文档理解。
 */
@Getter
public enum ResultCode {

    SUCCESS(200, "操作成功"),
    PARAM_ERROR(400, "参数错误"),
    UNAUTHORIZED(401, "未登录或登录已过期"),
    FORBIDDEN(403, "无权限访问"),
    NOT_FOUND(404, "资源不存在"),
    SERVER_ERROR(500, "服务器内部错误"),
    AI_SERVICE_UNAVAILABLE(503, "AI 服务暂不可用，请稍后再试");

    private final Integer code;
    private final String message;

    ResultCode(Integer code, String message) {
        this.code = code;
        this.message = message;
    }
}
