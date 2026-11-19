package com.devlog.service.impl;

import com.devlog.client.AiChatRequestMapper;
import com.devlog.client.AiServiceClient;
import com.devlog.dto.AiChatRecordCreateDTO;
import com.devlog.dto.AiChatRequestDTO;
import com.devlog.exception.BusinessException;
import com.devlog.service.AiChatRecordService;
import com.devlog.service.AiChatStreamService;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.codec.ServerSentEvent;
import org.springframework.stereotype.Service;
import reactor.core.publisher.Flux;
import reactor.core.publisher.Mono;
import reactor.core.publisher.SignalType;
import reactor.core.scheduler.Schedulers;

import java.util.Map;

/**
 * {@link AiChatStreamService} 实现（阶段四第 3 轮）。
 * <p>
 * 职责：消费 Python 的 SSE 流 → 逐事件透传给调用方 → 流正常结束后把完整 answer 落库。
 * <ul>
 *   <li><b>全程响应式</b>：返回 {@link Flux}&lt;{@link ServerSentEvent}&gt;，逐块透传，不先把内容聚合成完整字符串。</li>
 *   <li><b>累加与透传并行</b>：{@code delta} 事件既透传又累加 answer；{@code trace} 事件捕获实际 chatType / traceId
 *       （chatType 用于落库，traceId 供后续轮次与可观测）；其余事件（meta/related_errors/citations/done）原样透传。</li>
 *   <li><b>流结束落库</b>：{@code doFinally} 在 {@code ON_COMPLETE} 时把 answer 写入 {@code ai_chat_record}，
 *       走 boundedElastic 线程旁路执行，不阻塞响应流；仅当请求携带 sessionId 才落库（表 session_id NOT NULL），
 *       无 sessionId 则只流式返回并告警。</li>
 *   <li><b>中断处理</b>：调用方断开时 Spring 取消 Flux 订阅，自动向上游 WebClient/Netty 传播取消；
 *       {@code doOnCancel} 仅记录日志便于观测。</li>
 *   <li><b>异常不静默断开</b>：上游 Java 层异常（连接失败/超时/HTTP 错误）经 {@code onErrorResume} 转成一条
 *       {@code error} SSE 事件发给调用方，而非直接断流。</li>
 * </ul>
 * 落库是旁路：失败仅告警，不影响流式响应正常返回（遵守阶段四「落库失败不阻断 AI 响应」要求）。
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class AiChatStreamServiceImpl implements AiChatStreamService {

    private final AiServiceClient aiServiceClient;
    private final AiChatRecordService aiChatRecordService;
    private final ObjectMapper objectMapper;

    @Override
    public Flux<ServerSentEvent<String>> stream(AiChatRequestDTO dto, Long userId) {
        Map<String, Object> body = AiChatRequestMapper.buildChatBody(dto);
        String query = AiChatRequestMapper.resolveQuery(dto);
        Long sessionId = dto.getSessionId();
        // chatType 已由 DTO @Pattern 英文枚举白名单约束；buildChatBody 只做 blankToNull 归一，缺省时落库回退用
        String requestedChatType = (String) body.get("chat_type");

        StreamState state = new StreamState();

        return aiServiceClient.streamChat(body)
                .doOnNext(event -> accumulate(event, state))
                .onErrorResume(e -> {
                    // Java 层异常（连接失败/超时/HTTP 4xx/5xx）：标记失败跳过落库，并下发 error 事件给调用方
                    state.errorSeen = true;
                    log.warn("AI 流式调用失败，traceId={}：{}", state.traceId, e.getMessage());
                    return Flux.just(errorEvent(friendlyMessage(e)));
                })
                .doOnCancel(() -> log.info("调用方断开连接，取消 AI 上游流，traceId={}", state.traceId))
                .doFinally(signal -> saveIfComplete(signal, state, userId, sessionId, query, requestedChatType));
    }

    /** 处理单个 SSE 事件：delta 累加 answer，trace 捕获 chatType/traceId，error 标记失败；其余原样透传。 */
    private void accumulate(ServerSentEvent<String> event, StreamState state) {
        String eventName = event.event();
        String data = event.data();
        if ("delta".equals(eventName)) {
            String content = extractDeltaContent(data);
            if (content != null) {
                state.answer.append(content);
            }
        } else if ("trace".equals(eventName)) {
            captureTrace(data, state);
        } else if ("error".equals(eventName)) {
            // Python 侧业务错误以 error 事件下发（流仍正常结束），标记跳过落库
            state.errorSeen = true;
        }
    }

    /** 从 delta 事件 data（{@code {"content":"增量文本"}}）提取增量文本，解析失败返回 null。 */
    private String extractDeltaContent(String data) {
        try {
            JsonNode node = objectMapper.readTree(data);
            JsonNode content = node.get("content");
            return content != null && content.isTextual() ? content.asText() : null;
        } catch (Exception e) {
            log.debug("解析 delta 事件失败：{}", data);
            return null;
        }
    }

    /** 从 trace 事件 data（完整 traceInfo JSON）捕获实际 chatType 与 traceId。 */
    private void captureTrace(String data, StreamState state) {
        try {
            JsonNode node = objectMapper.readTree(data);
            JsonNode chatType = node.get("chat_type");
            JsonNode traceId = node.get("trace_id");
            if (chatType != null && chatType.isTextual()) {
                state.chatType = chatType.asText();
            }
            if (traceId != null && traceId.isTextual()) {
                state.traceId = traceId.asText();
            }
        } catch (Exception e) {
            log.debug("解析 trace 事件失败：{}", data);
        }
    }

    /** 构造一条 error SSE 事件，data 为 {@code {"message":"..."}}（与 Python 侧事件约定对齐）。 */
    private ServerSentEvent<String> errorEvent(String message) {
        String json = "{\"message\":\"AI 服务调用失败\"}";
        try {
            json = objectMapper.writeValueAsString(Map.of("message", message));
        } catch (Exception ignored) {
            // 理论上不会发生（Map<String,String> 一定可序列化），兜底固定文案
        }
        return ServerSentEvent.<String>builder().event("error").data(json).build();
    }

    /** 把异常转为友好提示：BusinessException 用其 message（已由 AiServiceClient 统一翻译），其余用兜底文案。 */
    private String friendlyMessage(Throwable e) {
        if (e instanceof BusinessException be) {
            return be.getMessage();
        }
        log.warn("AI 流式调用异常：{}", e.toString());
        return "AI 服务调用失败，请稍后再试";
    }

    /** 流正常结束（且无 error 事件）时，旁路异步落库；无 sessionId 则跳过并告警。 */
    private void saveIfComplete(SignalType signal, StreamState state, Long userId, Long sessionId,
                                String query, String requestedChatType) {
        if (signal != SignalType.ON_COMPLETE || state.errorSeen) {
            return;
        }
        if (sessionId == null) {
            log.warn("AI 流式对话未携带 sessionId，跳过落库（仅返回流式内容）");
            return;
        }
        String chatType = state.chatType != null ? state.chatType : requestedChatType;
        String answer = state.answer.toString();
        // 旁路落库：boundedElastic 线程执行阻塞式 DB 写，不阻塞响应流；subscribe 即触发，失败已在 safeSave 内吞掉
        Mono.fromRunnable(() -> safeSave(userId, sessionId, query, answer, chatType))
                .subscribeOn(Schedulers.boundedElastic())
                .subscribe();
    }

    /** 落库（在 boundedElastic 线程执行）：复用 create 走会话归属校验 + 会话标题自动填充，失败仅告警。 */
    private void safeSave(Long userId, Long sessionId, String query, String answer, String chatType) {
        try {
            AiChatRecordCreateDTO record = new AiChatRecordCreateDTO();
            record.setSessionId(sessionId);
            record.setQuery(query == null ? "" : query);
            record.setAnswer(answer);
            record.setChatType(chatType);
            aiChatRecordService.create(userId, record);
        } catch (Exception e) {
            log.warn("AI 流式对话落库失败（sessionId={}）：{}", sessionId, e.getMessage());
        }
    }

    /** 流式累加状态：一次请求一个实例，不跨请求共享。 */
    private static class StreamState {
        /** 完整 answer（delta 增量累加） */
        final StringBuilder answer = new StringBuilder();
        /** 实际命中链路类型（来自 trace 事件，英文枚举值） */
        String chatType;
        /** 全链路 traceId（来自 trace 事件，供后续轮次与可观测使用） */
        String traceId;
        /** 是否已出现 error（Python error 事件或 Java 层异常），true 时跳过落库 */
        boolean errorSeen;
    }
}
