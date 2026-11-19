package com.devlog.controller;

import com.devlog.client.AiChatRequestMapper;
import com.devlog.client.AiServiceClient;
import com.devlog.common.Result;
import com.devlog.common.SecurityUtils;
import com.devlog.config.Knife4jConfig;
import com.devlog.dto.AiChatRequestDTO;
import com.devlog.dto.CodeArchiveDTO;
import com.devlog.service.impl.AiChatStreamService;
import com.fasterxml.jackson.databind.JsonNode;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.MediaType;
import org.springframework.http.codec.ServerSentEvent;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import reactor.core.publisher.Flux;

/**
 * AI 网关模块（阶段四第 2 / 3 轮）。
 * <p>
 * 对外统一 AI 入口，纯转发 Python AI 微服务，不实现任何 RAG/向量检索/LLM 逻辑（遵守 CLAUDE.md 第 1、2 条）。
 * 第 2 轮为「纯转发」：字段收敛后调用 Python，把其 {@code data} 原样透传。
 * <ul>
 *   <li>{@code POST /api/ai/chat}：统一对话入口（同步），chatType 路由 5 条链路（待办 #11 字段映射）。</li>
 *   <li>{@code POST /api/ai/chat/stream}：统一对话入口（SSE 流式，第 3 轮），委托 {@link AiChatStreamService} 逐块透传 + 流结束落库。</li>
 *   <li>{@code POST /api/ai/code-analysis/archive}：代码分析确认归档（待办 #8）。</li>
 *   <li>{@code GET /api/ai/code-analysis/stats}：高频错误统计（待办 #8）。</li>
 * </ul>
 * <p>
 * 说明：同步入口返回 {@link Result}（对 {@link AiServiceClient} 返回的 Mono 调 {@code .block()}），
 * 而非直接返回 {@code Mono}。原因：MVC 下返回 Mono 会触发异步分发，异步线程丢失 Spring Security 的
 * SecurityContext，导致携带有效 token 仍被误判 401。非流式场景客户端本就等待完整结果，同步阻塞
 * Servlet 线程可接受（WebClient 底层仍是非阻塞 IO）。流式入口（第 3 轮）改用响应式 {@link Flux} 透传，
 * 在返回流之前同步取出 userId 传入下游，避免异步线程再依赖 SecurityContext。
 */
@Tag(name = "AI 网关模块", description = "统一 AI 入口，纯转发 Python AI 服务")
@RestController
@RequestMapping("/api/ai")
@RequiredArgsConstructor
public class AiController {

    private final AiServiceClient aiServiceClient;
    private final AiChatStreamService aiChatStreamService;

    @Operation(summary = "AI 统一对话入口",
            description = "接收 chatType + query/参数，字段收敛后转发 Python POST /api/ai/chat，返回归一化结果。"
                    + " chatType 不传时由 Python LLM 意图分类。"
                    + " 响应 data：{chat_type, content, citations, meta, related_errors}。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @PostMapping("/chat")
    public Result<JsonNode> chat(@Valid @RequestBody AiChatRequestDTO dto) {
        JsonNode resp = aiServiceClient.post("/api/ai/chat", AiChatRequestMapper.buildChatBody(dto)).block();
        return Result.success(resp == null ? null : resp.get("data"));
    }

    @Operation(summary = "AI 统一对话入口（SSE 流式）",
            description = "流式转发 Python POST /api/ai/chat/stream，逐块透传 SSE 事件"
                    + "（meta/related_errors/citations → 若干 delta → trace → done；异常时 error），不先聚合。"
                    + " 流正常结束后把完整 answer 写入 ai_chat_record（需携带 sessionId，否则仅流式返回不落库）。"
                    + " 请求体同 /api/ai/chat。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @PostMapping(value = "/chat/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public Flux<ServerSentEvent<String>> chatStream(@Valid @RequestBody AiChatRequestDTO dto) {
        // 关键：在响应式流返回前同步取 userId，避免异步线程丢失 SecurityContext（阶段四第 2 轮注释已说明该坑）
        Long userId = SecurityUtils.getCurrentUserId();
        return aiChatStreamService.stream(dto, userId);
    }

    @Operation(summary = "代码分析确认归档",
            description = "转发 Python POST /api/ai/code-analysis/archive，按 error_type 归并、count 累加。"
                    + " 响应 data：{fingerprint, error_type, count, root_cause, solution}。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @PostMapping("/code-analysis/archive")
    public Result<JsonNode> archive(@Valid @RequestBody CodeArchiveDTO dto) {
        JsonNode resp = aiServiceClient.post("/api/ai/code-analysis/archive",
                AiChatRequestMapper.buildArchiveBody(dto)).block();
        return Result.success(resp == null ? null : resp.get("data"));
    }

    @Operation(summary = "代码分析高频统计",
            description = "转发 Python GET /api/ai/code-analysis/stats，按异常类型聚合出现次数。"
                    + " 响应 data：[{error_type, count}]。")
    @SecurityRequirement(name = Knife4jConfig.SECURITY_SCHEME_NAME)
    @GetMapping("/code-analysis/stats")
    public Result<JsonNode> stats() {
        JsonNode resp = aiServiceClient.get("/api/ai/code-analysis/stats").block();
        return Result.success(resp == null ? null : resp.get("data"));
    }
}
