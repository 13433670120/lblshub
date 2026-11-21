package com.devlog.config;

import io.netty.channel.ChannelOption;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.reactive.ReactorClientHttpConnector;
import org.springframework.web.reactive.function.client.ExchangeStrategies;
import org.springframework.web.reactive.function.client.WebClient;
import reactor.netty.http.client.HttpClient;
import reactor.netty.resources.ConnectionProvider;

import java.time.Duration;

/**
 * WebClient 配置：AI 服务响应式调用底座（阶段四第 1 轮）。
 * <p>
 * - Reactor Netty 连接池：复用连接、避免每次请求重建 TCP。
 * - 连接/读超时：避免 AI 服务不可用时请求无限等待。
 * - 最大响应字节：默认 16MB，避免 SSE 大响应被截断。
 * <p>
 * 注意：readTimeoutMs 通过 HttpClient.responseTimeout 实现，作用于「整个响应」。
 * 阶段四第 3 轮 SSE 流式透传复用了本 120s 超时（未单独放宽），第 5 轮评审确认安全：
 * 120s > Python LLM 60s 超时 + 意图分类/检索开销（约 2 倍余量），长流不会被误杀；
 * 未来若上调 Python LLM 超时，需同步评估本 readTimeoutMs 是否仍留有余量。
 */
@Configuration
public class WebClientConfig {

    @Bean
    public WebClient aiWebClient(AiServiceProperties props) {
        ConnectionProvider provider = ConnectionProvider.builder("ai-http-pool")
                .maxConnections(props.getPool().getMaxConnections())
                .pendingAcquireTimeout(Duration.ofMillis(props.getPool().getPendingAcquireTimeoutMs()))
                .maxIdleTime(Duration.ofSeconds(30))
                .build();

        HttpClient httpClient = HttpClient.create(provider)
                .option(ChannelOption.CONNECT_TIMEOUT_MILLIS, props.getConnectTimeoutMs())
                .responseTimeout(Duration.ofMillis(props.getReadTimeoutMs()));

        ExchangeStrategies strategies = ExchangeStrategies.builder()
                .codecs(codecs -> codecs.defaultCodecs().maxInMemorySize(props.getMaxResponseBytes()))
                .build();

        return WebClient.builder()
                .baseUrl(props.getBaseUrl())
                .clientConnector(new ReactorClientHttpConnector(httpClient))
                .exchangeStrategies(strategies)
                .build();
    }
}
