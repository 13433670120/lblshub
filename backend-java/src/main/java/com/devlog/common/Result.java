package com.devlog.common;

import lombok.Data;

/**
 * 统一返回体，所有接口统一返回该结构。
 *
 * @param <T> 业务数据类型
 */
@Data
public class Result<T> {

    private Integer code;

    private String message;

    private T data;

    public Result() {
    }

    public Result(Integer code, String message, T data) {
        this.code = code;
        this.message = message;
        this.data = data;
    }

    public static <T> Result<T> success() {
        return new Result<>(ResultCode.SUCCESS.getCode(), ResultCode.SUCCESS.getMessage(), null);
    }

    public static <T> Result<T> success(T data) {
        return new Result<>(ResultCode.SUCCESS.getCode(), ResultCode.SUCCESS.getMessage(), data);
    }

    public static <T> Result<T> success(String message, T data) {
        return new Result<>(ResultCode.SUCCESS.getCode(), message, data);
    }

    public static <T> Result<T> fail(ResultCode resultCode) {
        return new Result<>(resultCode.getCode(), resultCode.getMessage(), null);
    }

    public static <T> Result<T> fail(Integer code, String message) {
        return new Result<>(code, message, null);
    }

    /**
     * 快速构造失败返回，默认 code = 500（SERVER_ERROR）。
     * 业务类错误请使用 {@link #fail(ResultCode)} 或 {@link #fail(Integer, String)} 指定具体状态码。
     */
    public static <T> Result<T> fail(String message) {
        return new Result<>(ResultCode.SERVER_ERROR.getCode(), message, null);
    }
}
