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

    /** AI 服务基础地址（Python FastAPI，默认本地 8000）。
     *  用 127.0.0.1 而非 localhost：Windows 下 localhost 优先解析 IPv6，Python 只监听 IPv4 会连不上。 */
    private String baseUrl = "http://127.0.0.1:8000";

    /** 建连超时（毫秒） */
    private int connectTimeoutMs = 3000;

    /** 读超时（毫秒）。需覆盖「文档解析入库」首次加载 Embedding 模型 + 大 PDF 解析的场景，
     *  与 FileIngestClient 的 block(120s) 对齐；非流式 LLM 生成由 Python 侧 60s 超时 + 降级保证更早返回。 */
    private int readTimeoutMs = 120000;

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
