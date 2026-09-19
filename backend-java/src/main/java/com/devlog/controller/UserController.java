package com.devlog.controller;

import com.devlog.common.Result;
import com.devlog.common.SecurityUtils;
import com.devlog.dto.LoginDTO;
import com.devlog.dto.RegisterDTO;
import com.devlog.service.UserService;
import com.devlog.vo.LoginVO;
import com.devlog.vo.UserVO;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 用户模块接口：注册、登录、查询当前登录用户信息。
 */
@RestController
@RequestMapping("/api/user")
@RequiredArgsConstructor
public class UserController {

    private final UserService userService;

    /** 注册新用户 */
    @PostMapping("/register")
    public Result<UserVO> register(@Valid @RequestBody RegisterDTO dto) {
        return Result.success(userService.register(dto));
    }

    /** 登录，返回 token 与用户信息 */
    @PostMapping("/login")
    public Result<LoginVO> login(@Valid @RequestBody LoginDTO dto) {
        return Result.success(userService.login(dto));
    }

    /** 获取当前登录用户信息（需携带 token） */
    @GetMapping("/info")
    public Result<UserVO> info() {
        return Result.success(userService.getInfo(SecurityUtils.getCurrentUserId()));
    }
}
