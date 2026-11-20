package com.devlog.client;

import com.devlog.common.ResultCode;
import com.devlog.common.TraceHeaders;
import com.devlog.exception.BusinessException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.http.codec.ServerSentEvent;
import org.springframework.stereotype.Component;
import org.springframework.web.reactive.function.client.ClientResponse;
import org.springframework.web.reactive.function.client.WebClient;
import org.springframework.web.reactive.function.client.WebClientRequestException;
import reactor.core.publisher.Flux;
import reactor.core.publisher.Mono;

import java.net.ConnectException;
import java.net.SocketTimeoutException;
import java.util.Map;
import java.util.concurrent.TimeoutException;
import java.util.function.Consumer;

/**
 * AI 服务调用客户端（阶段四第 1 轮底座，第 4 轮扩展 traceId 贯穿）。
 * <p>
 * 职责：统一 GET/POST 调用、响应解包（body 反序列化为 JsonNode）、错误转换。
 * <ul>
 *   <li>Python 返回 4xx/5xx → 解析其 Result.message，抛 {@link BusinessException}（不裸抛 500）。</li>
 *   <li>Python 连接失败 / 超时 → 抛 BusinessException(AI_SERVICE_UNAVAILABLE)（友好提示）。</li>
 *   <li>全程响应式（返回 Mono / Flux），不阻塞 Servlet 线程。</li>
 * </ul>
 * 本类只做调用底座，不含业务编排（业务编排在阶段四第 2 轮网关 Controller）。
 * <p>
 * 第 4 轮新增：{@link #postEntity(String, Object, String)} 返回响应头（读 Python 回写的
 * {@code X-Trace-Info} 落库）；{@link #streamChat(Map, String)} 携带 {@code X-Trace-Id} 请求头，
 * 把 Java 生成的 traceId 传给 Python 贯穿全链路。
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class AiServiceClient {

    private final WebClient aiWebClient;
    private final ObjectMapper objectMapper;

    /** 探活：GET /health */
    public Mono<JsonNode> health() {
        return get("/health");
    }

    /** 通用 GET，返回响应体（JSON 反序列化为 JsonNode） */
    public Mono<JsonNode> get(String path) {
        return aiWebClient.get()
                .uri(path)
                .retrieve()
                .onStatus(HttpStatusCode::isError, this::translateHttpError)
                .bodyToMono(JsonNode.class)
                .onErrorMap(this::isTransportError, this::translateTransportError);
    }

    /** 通用 POST（JSON body），返回响应体 */
    public Mono<JsonNode> post(String path, Object body) {
        return aiWebClient.post()
                .uri(path)
                .bodyValue(body)
                .retrieve()
                .onStatus(HttpStatusCode::isError, this::translateHttpError)
                .bodyToMono(JsonNode.class)
                .onErrorMap(this::isTransportError, this::translateTransportError);
    }

    /**
     * 通用 POST（JSON body），返回「响应体 + 响应头」（阶段四第 4 轮）。
     * <p>
     * 与非流式 AI 对话入口配合：携带 {@code X-Trace-Id} 请求头，并保留响应头，
     * 供上层读取 Python 回写的 {@code X-Trace-Info}（完整 traceInfo JSON）落库 {@code ai_chat_record.traceInfo}。
     * 错误转换口径与 {@link #post(String, Object)} 完全一致。
     */
    public Mono<ResponseEntity<JsonNode>> postEntity(String path, Object body, String traceId) {
        return aiWebClient.post()
                .uri(path)
                .headers(traceIdHeader(traceId))
                .bodyValue(body)
                .retrieve()
                .onStatus(HttpStatusCode::isError, this::translateHttpError)
                .toEntity(JsonNode.class)
                .onErrorMap(this::isTransportError, this::translateTransportError);
    }

    /** 通用 DELETE，返回响应体 */
    public Mono<JsonNode> delete(String path) {
        return aiWebClient.delete()
                .uri(path)
                .retrieve()
                .onStatus(HttpStatusCode::isError, this::translateHttpError)
                .bodyToMono(JsonNode.class)
                .onErrorMap(this::isTransportError, this::translateTransportError);
    }

    /** 通用 POST（SSE 流式）：以 {@link Flux} 逐块消费 Python 的 {@code text/event-stream} 响应。
     *  <p>
     *  与 {@link #post(String, Object)} 相同的错误转换口径：HTTP 4xx/5xx 转 BusinessException（取 Python
     *  Result.message），连接失败 / 超时转 BusinessException(AI_SERVICE_UNAVAILABLE)。流式响应里 Python 侧的
     *  业务错误以 {@code error} 事件下发（非异常），由上层透传；此处只负责传输层与 HTTP 层错误。
     *  <p>
     *  第 4 轮起携带 {@code X-Trace-Id} 请求头（Java 生成的 traceId 贯穿全链路）。
     *  读超时沿用全局 {@code responseTimeout}（当前 120s），足够覆盖「意图分类 + 检索 + 60s 流式生成」。
     */
    public Flux<ServerSentEvent<String>> streamChat(Map<String, Object> body, String traceId) {
        return aiWebClient.post()
                .uri("/api/ai/chat/stream")
                .accept(MediaType.TEXT_EVENT_STREAM)
                .headers(traceIdHeader(traceId))
                .bodyValue(body)
                .retrieve()
                .onStatus(HttpStatusCode::isError, this::translateHttpError)
                .bodyToFlux(new ParameterizedTypeReference<ServerSentEvent<String>>() {})
                .onErrorMap(this::isTransportError, this::translateTransportError);
    }

    /** 构造 {@code X-Trace-Id} 请求头；traceId 为空时不设置（Python 本地自生成）。 */
    private static Consumer<HttpHeaders> traceIdHeader(String traceId) {
        return headers -> {
            if (traceId != null && !traceId.isBlank()) {
                headers.set(TraceHeaders.TRACE_ID, traceId);
            }
        };
    }

    /** 把 Python 的 4xx/5xx 响应转成 BusinessException（取 Result.message 作为提示） */
    private Mono<BusinessException> translateHttpError(ClientResponse response) {
        return response.bodyToMono(String.class)
                .defaultIfEmpty("")
                .map(body -> new BusinessException(response.statusCode().value(), extractMessage(body)));
    }

    /** 判断是否为传输层错误（连接失败 / 超时），这类错误才降级为友好提示 */
    private boolean isTransportError(Throwable e) {
        if (e instanceof WebClientRequestException) {
            return true;
        }
        for (Throwable t = e; t != null; t = t.getCause()) {
            // 覆盖 ConnectException、SocketTimeoutException 及 netty 的 ConnectTimeout/ReadTimeout
            // 子类（netty ConnectTimeoutException 继承 ConnectException、ReadTimeoutException 继承 TimeoutException）
            if (t instanceof ConnectException
                    || t instanceof SocketTimeoutException
                    || t instanceof TimeoutException) {
                return true;
            }
        }
        return false;
    }

    /** 传输层错误 → BusinessException(AI_SERVICE_UNAVAILABLE)，不把连接堆栈暴露给前端 */
    private BusinessException translateTransportError(Throwable e) {
        log.warn("调用 AI 服务失败（连接/超时）：{}", e.getMessage());
        return new BusinessException(ResultCode.AI_SERVICE_UNAVAILABLE);
    }

    /** 从 Python Result JSON 里提取 message 字段，取不到用兜底文案 */
    private String extractMessage(String body) {
        if (body == null || body.isBlank()) {
            return "AI 服务返回错误";
        }
        try {
            JsonNode node = objectMapper.readTree(body);
            JsonNode message = node.get("message");
            if (message != null && message.isTextual() && !message.asText().isBlank()) {
                return message.asText();
            }
        } catch (Exception ignored) {
            // 非 JSON 响应体，走兜底文案
        }
        return "AI 服务返回错误";
    }
}
