package com.devlog.vo;

import com.devlog.entity.User;
import lombok.Data;
import org.springframework.beans.BeanUtils;

import java.time.LocalDateTime;

/**
 * 用户信息返回体，不含密码等敏感字段。
 */
@Data
public class UserVO {

    private Long id;
    private String username;
    private String nickname;
    private String email;
    private String role;
    private LocalDateTime createTime;

    /** 从实体拷贝同名字段构造 VO，屏蔽 password 字段 */
    public static UserVO from(User user) {
        UserVO vo = new UserVO();
        BeanUtils.copyProperties(user, vo);
        return vo;
    }
}
