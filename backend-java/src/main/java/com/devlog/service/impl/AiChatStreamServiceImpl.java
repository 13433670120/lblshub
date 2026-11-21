package com.devlog.service.impl;

import com.devlog.client.AiChatRequestMapper;
import com.devlog.client.AiServiceClient;
import com.devlog.common.TraceIdUtil;
import com.devlog.dto.AiChatRequestDTO;
import com.devlog.exception.BusinessException;
import com.devlog.service.AiChatStreamService;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.codec.ServerSentEvent;
import org.springframework.stereotype.Service;
import reactor.core.publisher.Flux;
import reactor.core.publisher.SignalType;

import java.util.Map;

/**
 * {@link AiChatStreamService} 实现（阶段四第 3 轮 + 第 4 轮）。
 * <p>
 * 职责：消费 Python 的 SSE 流 → 逐事件透传给调用方 → 流正常结束后把完整 answer 旁路落库。
 * <ul>
 *   <li><b>全程响应式</b>：返回 {@link Flux}&lt;{@link ServerSentEvent}&gt;，逐块透传，不先把内容聚合成完整字符串。</li>
 *   <li><b>累加与透传并行</b>：{@code delta} 事件既透传又累加 answer；{@code trace} 事件捕获完整 traceInfo 与
 *       chatType；{@code citations} 事件捕获首个 {@code source_id} 作为 docId（仅 knowledge_qa 落库）；
 *       其余事件（meta/related_errors/citations/done）原样透传。</li>
 *   <li><b>traceId 贯穿</b>（第 4 轮）：Java 生成唯一 traceId，经 {@code X-Trace-Id} 请求头传给 Python，
 *       Python 复用并在 {@code trace} 事件回传；落库时以 Java 生成的 traceId 为准（即使 Python 未回传也能落）。</li>
 *   <li><b>流结束落库</b>：{@code doFinally} 在 {@code ON_COMPLETE} 时把完整记录（sessionId/query/answer/chatType/
 *       docId/traceId/traceInfo）交给 {@link AiChatRecordPersistService} 旁路落库；无 sessionId 只流式返回。</li>
 *   <li><b>中断处理</b>：调用方断开时 Spring 取消 Flux 订阅，自动向上游传播取消；{@code doOnCancel} 仅记日志。</li>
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
    private final AiChatRecordPersistService aiChatRecordPersistService;
    private final ObjectMapper objectMapper;

    @Override
    public Flux<ServerSentEvent<String>> stream(AiChatRequestDTO dto, Long userId) {
        Map<String, Object> body = AiChatRequestMapper.buildChatBody(dto, userId);
        String query = AiChatRequestMapper.resolveQuery(dto);
        Long sessionId = dto.getSessionId();
        // chatType 已由 DTO @Pattern 英文枚举白名单约束；buildChatBody 只做 blankToNull 归一，缺省时落库回退用
        String requestedChatType = (String) body.get("chat_type");
        String traceId = TraceIdUtil.generate();

        StreamState state = new StreamState();
        state.traceId = traceId;

        return aiServiceClient.streamChat(body, traceId)
                .doOnNext(event -> accumulate(event, state))
                .onErrorResume(e -> {
                    // Java 层异常（连接失败/超时/HTTP 4xx/5xx）：标记失败跳过落库，并下发 error 事件给调用方
                    state.errorSeen = true;
                    log.warn("AI 流式调用失败，traceId={}：{}", traceId, e.getMessage());
                    return Flux.just(errorEvent(friendlyMessage(e)));
                })
                .doOnCancel(() -> log.info("调用方断开连接，取消 AI 上游流，traceId={}", traceId))
                .doFinally(signal -> saveIfComplete(signal, state, userId, sessionId, query, requestedChatType));
    }

    /** 处理单个 SSE 事件：delta 累加 answer，trace 捕获 traceInfo/chatType，citations 捕获 docId，error 标记失败。 */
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
        } else if ("citations".equals(eventName)) {
            captureCitations(data, state);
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

    /** 从 trace 事件 data（完整 traceInfo JSON）保存原始 JSON 作为 traceInfo 落库，并捕获实际 chatType。 */
    private void captureTrace(String data, StreamState state) {
        state.traceInfo = data;
        try {
            JsonNode node = objectMapper.readTree(data);
            JsonNode chatType = node.get("chat_type");
            if (chatType != null && chatType.isTextual() && !chatType.asText().isBlank()) {
                state.chatType = chatType.asText();
            }
        } catch (Exception e) {
            log.debug("解析 trace 事件失败：{}", data);
        }
    }

    /** 从 citations 事件 data（{@code [{..., metadata:{source_id}}] }）捕获首个 source_id 作为 docId。 */
    private void captureCitations(String data, StreamState state) {
        try {
            JsonNode node = objectMapper.readTree(data);
            if (node.isArray()) {
                state.docId = extractFirstDocId(node);
            }
        } catch (Exception e) {
            log.debug("解析 citations 事件失败：{}", data);
        }
    }

    /** 从 citations JSON 数组里取首个数字型 {@code metadata.source_id}，取不到返回 null。 */
    private Long extractFirstDocId(JsonNode citations) {
        for (JsonNode citation : citations) {
            JsonNode sourceId = citation.path("metadata").path("source_id");
            if (sourceId.isNumber()) {
                return sourceId.asLong();
            }
        }
        return null;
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

    /** 流正常结束（且无 error 事件）时，把完整记录交给旁路落库服务；无 sessionId 由其跳过并告警。 */
    private void saveIfComplete(SignalType signal, StreamState state, Long userId, Long sessionId,
                                String query, String requestedChatType) {
        if (signal != SignalType.ON_COMPLETE || state.errorSeen) {
            return;
        }
        String chatType = state.chatType != null ? state.chatType : requestedChatType;
        // docId 仅对 knowledge_qa（文档库问答）有意义；summary 的 citations 来自日志库，其 source_id 是日志 id
        Long docId = "knowledge_qa".equals(chatType) ? state.docId : null;
        aiChatRecordPersistService.saveAsync(
                userId, sessionId, query, state.answer.toString(), chatType, docId, state.traceId, state.traceInfo);
    }

    /** 流式累加状态：一次请求一个实例，不跨请求共享。 */
    private static class StreamState {
        /** 完整 answer（delta 增量累加） */
        final StringBuilder answer = new StringBuilder();
        /** 实际命中链路类型（来自 trace 事件，英文枚举值） */
        String chatType;
        /** 全链路 traceId（Java 生成，贯穿 Java→Python） */
        String traceId;
        /** 完整 traceInfo JSON（来自 trace 事件，落库 trace_info 字段） */
        String traceInfo;
        /** 引用的知识库文档 id（来自 citations 首个 source_id，仅 knowledge_qa 落库） */
        Long docId;
        /** 是否已出现 error（Python error 事件或 Java 层异常），true 时跳过落库 */
        boolean errorSeen;
    }
}
