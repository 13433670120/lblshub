package com.devlog.config;

import lombok.Getter;
import lombok.Setter;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

/**
 * AI 服务（Python 微服务）调用配置：base-url、连接/读超时、最大响应字节、连接池。
 * <p>
 * 配置项位于 application.yml 的 ai-service 下，全部外置、禁止硬编码（遵守 CLAUDE.md 第 5 条）。
 * 字段均给出默认值，缺失某项也能正常启动。
 */
@Getter
@Setter
@Component
@ConfigurationProperties(prefix = "ai-service")
public class AiServiceProperties {

    /** AI 服务基础地址（Python FastAPI，默认本地 8000） */
    private String baseUrl = "http://localhost:8000";

    /** 建连超时（毫秒） */
    private int connectTimeoutMs = 3000;

    /** 读超时（毫秒，非流式 LLM 生成可能较慢） */
    private int readTimeoutMs = 60000;

    /** 最大响应字节（默认 16MB，避免 SSE 大响应被截断） */
    private int maxResponseBytes = 16 * 1024 * 1024;

    /** Reactor Netty 连接池参数 */
    private Pool pool = new Pool();

    @Getter
    @Setter
    public static class Pool {
        /** 连接池最大连接数 */
        private int maxConnections = 200;
        /** 连接池满时等待获取连接的超时（毫秒） */
        private int pendingAcquireTimeoutMs = 5000;
    }
}
