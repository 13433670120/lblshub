package com.devlog.exception;

import com.devlog.common.Result;
import com.devlog.common.ResultCode;
import jakarta.validation.ConstraintViolation;
import jakarta.validation.ConstraintViolationException;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.validation.BindException;
import org.springframework.validation.FieldError;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.multipart.MaxUploadSizeExceededException;
import org.springframework.web.reactive.function.client.WebClientRequestException;

/**
 * 全局异常处理器，统一将异常转换为 Result 返回，避免异常堆栈直接暴露给前端。
 */
@Slf4j
@RestControllerAdvice
public class GlobalExceptionHandler {

    @ExceptionHandler(BusinessException.class)
    public Result<Void> handleBusinessException(BusinessException e) {
        log.warn("业务异常：{}", e.getMessage());
        return Result.fail(e.getCode(), e.getMessage());
    }

    /** @RequestBody 反序列化失败（JSON 格式错误 / 编码错误 / 字段类型不匹配） */
    @ExceptionHandler(HttpMessageNotReadableException.class)
    public Result<Void> handleHttpMessageNotReadable(HttpMessageNotReadableException e) {
        log.warn("请求体解析失败：{}", e.getMessage());
        return Result.fail(ResultCode.PARAM_ERROR.getCode(), "请求体格式不正确");
    }

    /** @RequestBody + @Valid 校验失败 */
    @ExceptionHandler(MethodArgumentNotValidException.class)
    public Result<Void> handleMethodArgumentNotValid(MethodArgumentNotValidException e) {
        String message = firstErrorMessage(e.getBindingResult().getFieldErrors());
        log.warn("参数校验异常：{}", message);
        return Result.fail(ResultCode.PARAM_ERROR.getCode(), message);
    }

    /** @ModelAttribute / 表单参数校验失败 */
    @ExceptionHandler(BindException.class)
    public Result<Void> handleBindException(BindException e) {
        String message = firstErrorMessage(e.getBindingResult().getFieldErrors());
        log.warn("参数绑定异常：{}", message);
        return Result.fail(ResultCode.PARAM_ERROR.getCode(), message);
    }

    /** @RequestParam / @PathVariable 上 @Validated 校验失败 */
    @ExceptionHandler(ConstraintViolationException.class)
    public Result<Void> handleConstraintViolation(ConstraintViolationException e) {
        String message = e.getConstraintViolations().stream()
                .findFirst()
                .map(ConstraintViolation::getMessage)
                .orElse(ResultCode.PARAM_ERROR.getMessage());
        log.warn("参数校验异常：{}", message);
        return Result.fail(ResultCode.PARAM_ERROR.getCode(), message);
    }

    /** 查询参数/路径参数类型不匹配（如 pageNum=abc） */
    @ExceptionHandler(MethodArgumentTypeMismatchException.class)
    public Result<Void> handleTypeMismatch(MethodArgumentTypeMismatchException e) {
        log.warn("参数类型不匹配：{}", e.getMessage());
        return Result.fail(ResultCode.PARAM_ERROR.getCode(), "参数 " + e.getName() + " 格式不正确");
    }

    /** 文件上传超过系统硬上限（spring.servlet.multipart.max-file-size） */
    @ExceptionHandler(MaxUploadSizeExceededException.class)
    public Result<Void> handleMaxUploadSizeExceeded(MaxUploadSizeExceededException e) {
        log.warn("上传文件超过系统限制：{}", e.getMessage());
        return Result.fail(ResultCode.PARAM_ERROR.getCode(), "上传文件超过系统允许的最大限制");
    }

    /** AI 服务连接/超时（阶段四：Python 不可用时友好降级，不暴露连接堆栈） */
    @ExceptionHandler(WebClientRequestException.class)
    public Result<Void> handleWebClientRequestException(WebClientRequestException e) {
        log.warn("AI 服务请求失败：{}", e.getMessage());
        return Result.fail(ResultCode.AI_SERVICE_UNAVAILABLE);
    }

    /** 兜底异常，记录完整堆栈便于排查 */
    @ExceptionHandler(Exception.class)
    public Result<Void> handleException(Exception e) {
        log.error("系统异常", e);
        return Result.fail(ResultCode.SERVER_ERROR);
    }

    private String firstErrorMessage(java.util.List<FieldError> fieldErrors) {
        return fieldErrors.stream()
                .findFirst()
                .map(this::resolveMessage)
                .orElse(ResultCode.PARAM_ERROR.getMessage());
    }

    /** 提取友好错误文案：类型转换失败（如 pageNum=abc）转中文提示，其余用校验注解自带文案 */
    private String resolveMessage(FieldError error) {
        if ("typeMismatch".equals(error.getCode())) {
            return "参数 " + error.getField() + " 格式不正确";
        }
        return error.getDefaultMessage();
    }
}
