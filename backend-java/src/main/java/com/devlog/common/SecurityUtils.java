package com.devlog.common;

import com.devlog.exception.BusinessException;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;

/**
 * 安全上下文工具：从 SecurityContext 取出当前登录用户 id。
 * 后续业务做「用户只能操作自己的数据」权限过滤时，统一从这里取 userId。
 */
public class SecurityUtils {

    private SecurityUtils() {
    }

    /** 获取当前登录用户 id，未登录抛出未授权异常 */
    public static Long getCurrentUserId() {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        // JwtAuthenticationFilter 中 principal 存的是 userId（Long）
        if (authentication == null || !authentication.isAuthenticated()
                || !(authentication.getPrincipal() instanceof Long userId)) {
            throw new BusinessException(ResultCode.UNAUTHORIZED);
        }
        return userId;
    }
}
