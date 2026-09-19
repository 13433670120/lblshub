package com.devlog;

import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.autoconfigure.security.servlet.UserDetailsServiceAutoConfiguration;

/**
 * 后端业务服务启动类。
 * 排除 UserDetailsServiceAutoConfiguration：本项目使用纯 JWT 鉴权，不需要内存 UserDetailsService，
 * 否则启动时会自动生成一个无用的默认用户密码（开发噪声）。
 */
@SpringBootApplication(exclude = UserDetailsServiceAutoConfiguration.class)
@MapperScan("com.devlog.mapper")
public class BackendJavaApplication {

    public static void main(String[] args) {
        SpringApplication.run(BackendJavaApplication.class, args);
    }
}
