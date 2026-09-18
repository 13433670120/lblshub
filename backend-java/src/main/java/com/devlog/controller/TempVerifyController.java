package com.devlog.controller;

import com.devlog.common.Result;
import com.devlog.common.ResultCode;
import com.devlog.exception.BusinessException;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 第1轮临时验证接口：仅用于验证统一返回体与全局异常处理，验证完成后移除。
 * 不属于业务模块，后续轮次会删除。
 */
@RestController
public class TempVerifyController {

    /** 验证统一成功返回 */
    @GetMapping("/hello")
    public Result<String> hello() {
        return Result.success("后端工程化底座搭建完成");
    }

    /** 验证全局异常处理器 */
    @GetMapping("/error-demo")
    public Result<Void> errorDemo() {
        throw new BusinessException(ResultCode.PARAM_ERROR, "这是一个用于验证全局异常处理的业务异常");
    }
}
