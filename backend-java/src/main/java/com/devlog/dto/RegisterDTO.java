package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import lombok.Data;

/**
 * 注册请求参数。
 */
@Data
@Schema(description = "注册请求参数")
public class RegisterDTO {

    @Schema(description = "用户名（唯一，3-32 位）", example = "zhangsan")
    @NotBlank(message = "用户名不能为空")
    @Size(min = 3, max = 32, message = "用户名长度需在 3-32 之间")
    private String username;

    @Schema(description = "密码（6-64 位）", example = "123456")
    @NotBlank(message = "密码不能为空")
    @Size(min = 6, max = 64, message = "密码长度需在 6-64 之间")
    private String password;

    @Schema(description = "昵称（最多 32 位）", example = "张三")
    @NotBlank(message = "昵称不能为空")
    @Size(max = 32, message = "昵称长度不能超过 32")
    private String nickname;

    /** 邮箱可选，填了才校验格式 */
    @Schema(description = "邮箱（可选）", example = "zhangsan@example.com")
    @Email(message = "邮箱格式不正确")
    private String email;
}
