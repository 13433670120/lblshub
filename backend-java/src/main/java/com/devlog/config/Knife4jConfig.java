package com.devlog.config;

import io.swagger.v3.oas.models.Components;
import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Contact;
import io.swagger.v3.oas.models.info.Info;
import io.swagger.v3.oas.models.security.SecurityScheme;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * Knife4j / OpenAPI3 接口文档配置。
 * <p>
 * 说明：Knife4j 4.x 基于 springdoc-openapi，通过声明 {@link OpenAPI} Bean 提供项目信息与安全方案。
 * 这里注册 HTTP Bearer 鉴权方案，供需要 token 的接口在文档页右上角「Authorize」按钮统一填入，
 * 填写后请求会自动携带 Authorization: Bearer &lt;token&gt; 请求头。
 */
@Configuration
public class Knife4jConfig {

    /** 鉴权方案名称，与控制器上 {@code @SecurityRequirement(name = "BearerAuth")} 对应 */
    public static final String SECURITY_SCHEME_NAME = "BearerAuth";

    @Bean
    public OpenAPI openAPI() {
        return new OpenAPI()
                .info(new Info()
                        .title("个人工作日志与文档管理平台 - 后端业务接口")
                        .description("面向开发者的 AI 赋能式个人工作管理平台，Java 业务服务接口文档。\n"
                                + "鉴权方式：登录/注册免鉴权，其余接口需在右上角 Authorize 填入登录返回的 token。")
                        .version("1.0.0")
                        .contact(new Contact().name("devlog")))
                .components(new Components().addSecuritySchemes(SECURITY_SCHEME_NAME,
                        new SecurityScheme()
                                .type(SecurityScheme.Type.HTTP)
                                .scheme("bearer")
                                .bearerFormat("JWT")
                                .description("登录接口返回的 JWT token（无需 Bearer 前缀，直接粘贴）")));
    }
}
