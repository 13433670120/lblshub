package com.devlog.service.impl;

import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import com.devlog.common.JwtUtil;
import com.devlog.common.ResultCode;
import com.devlog.dto.LoginDTO;
import com.devlog.dto.RegisterDTO;
import com.devlog.entity.User;
import com.devlog.exception.BusinessException;
import com.devlog.mapper.UserMapper;
import com.devlog.service.UserService;
import com.devlog.vo.LoginVO;
import com.devlog.vo.UserVO;
import lombok.RequiredArgsConstructor;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

/**
 * 用户服务实现。
 */
@Service
@RequiredArgsConstructor
public class UserServiceImpl extends ServiceImpl<UserMapper, User> implements UserService {

    private final PasswordEncoder passwordEncoder;
    private final JwtUtil jwtUtil;

    @Override
    public UserVO register(RegisterDTO dto) {
        // 用户名唯一性校验：数据库有唯一约束兜底，这里提前给友好提示
        if (getByUsername(dto.getUsername()) != null) {
            throw new BusinessException(ResultCode.PARAM_ERROR, "用户名已存在");
        }
        User user = new User();
        user.setUsername(dto.getUsername());
        // 密码加密存储，不落明文
        user.setPassword(passwordEncoder.encode(dto.getPassword()));
        user.setNickname(dto.getNickname());
        user.setEmail(dto.getEmail());
        user.setRole("USER");
        try {
            save(user);
        } catch (DuplicateKeyException e) {
            // 并发下「先查后插」存在竞态窗口，唯一约束兜底，转友好提示而非 500
            throw new BusinessException(ResultCode.PARAM_ERROR, "用户名已存在");
        }
        return UserVO.from(user);
    }

    @Override
    public LoginVO login(LoginDTO dto) {
        User user = getByUsername(dto.getUsername());
        // 统一返回「用户名或密码错误」，不区分到底哪个错，避免暴露用户名是否存在
        if (user == null || !passwordEncoder.matches(dto.getPassword(), user.getPassword())) {
            throw new BusinessException(ResultCode.UNAUTHORIZED, "用户名或密码错误");
        }
        LoginVO vo = new LoginVO();
        vo.setToken(jwtUtil.generateToken(user.getId(), user.getUsername()));
        vo.setUser(UserVO.from(user));
        return vo;
    }

    @Override
    public UserVO getInfo(Long userId) {
        // getById 已受逻辑删除过滤，被删除的用户查不到
        User user = getById(userId);
        if (user == null) {
            throw new BusinessException(ResultCode.NOT_FOUND, "用户不存在");
        }
        return UserVO.from(user);
    }

    @Override
    public User getByUsername(String username) {
        return lambdaQuery().eq(User::getUsername, username).one();
    }
}
