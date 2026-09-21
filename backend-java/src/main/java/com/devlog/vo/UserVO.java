package com.devlog.vo;

import com.devlog.entity.User;
import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;
import org.springframework.beans.BeanUtils;

import java.time.LocalDateTime;

/**
 * 用户信息返回体，不含密码等敏感字段。
 */
@Data
@Schema(description = "用户信息返回体（不含密码）")
public class UserVO {

    @Schema(description = "用户 id")
    private Long id;

    @Schema(description = "用户名")
    private String username;

    @Schema(description = "昵称")
    private String nickname;

    @Schema(description = "邮箱")
    private String email;

    @Schema(description = "角色，如 USER / ADMIN")
    private String role;

    @Schema(description = "创建时间")
    private LocalDateTime createTime;

    /** 从实体拷贝同名字段构造 VO，屏蔽 password 字段 */
    public static UserVO from(User user) {
        UserVO vo = new UserVO();
        BeanUtils.copyProperties(user, vo);
        return vo;
    }
}
