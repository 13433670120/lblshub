package com.devlog.service;

import com.baomidou.mybatisplus.extension.service.IService;
import com.devlog.dto.LoginDTO;
import com.devlog.dto.RegisterDTO;
import com.devlog.entity.User;
import com.devlog.vo.LoginVO;
import com.devlog.vo.UserVO;

/**
 * 用户服务接口：注册、登录、查询当前用户信息、按用户名查询。
 */
public interface UserService extends IService<User> {

    /** 注册新用户，用户名唯一，密码 BCrypt 加密存储 */
    UserVO register(RegisterDTO dto);

    /** 登录校验，成功返回 token 与用户信息 */
    LoginVO login(LoginDTO dto);

    /** 根据用户 id 查询用户信息（已做逻辑删除过滤） */
    UserVO getInfo(Long userId);

    /** 根据用户名查询用户，不存在返回 null */
    User getByUsername(String username);
}
