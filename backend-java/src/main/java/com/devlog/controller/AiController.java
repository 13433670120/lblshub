package com.devlog.controller;

import com.devlog.client.AiChatRequestMapper;
import com.devlog.client.AiServiceClient;
import com.devlog.common.Result;
import com.devlog.config.Knife4jConfig;
import com.devlog.dto.AiChatRequestDTO;
import com.devlog.dto.CodeArchiveDTO;
import com.fasterxml.jackson.databind.JsonNode;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * AI 网关模块（阶段四第 2 轮）。
 * <p>
 * 对外统一 AI 入口，纯转发 Python AI 微服务，不实现任何 RAG/向量检索/LLM 逻辑（遵守 CLAUDE.md 第 1、2 条）。
 * 本轮为「纯转发」：字段收敛后调用 Python，把其 {@code data} 原样透传；SSE 流式（第 3 轮）、
 * traceId 落库（第 4 轮）、降级兜底（第 5 轮）在后续轮次实现。
 * <ul>
 *   <li>{@code POST /api/ai/chat}：统一对话入口，chatType 路由 5 条链路（待办 #11 字段映射）。</li>
 *   <li>{@code POST /api/ai/code-analysis/archive}：代码分析确认归档（待办 #8）。</li>
 *   <li>{@code GET /api/ai/code-analysis/stats}：高频错误统计（待办 #8）。</li>
 * </ul>
 * <p>
 * 说明：本控制器返回同步 {@link Result}（对 {@link AiServiceClient} 返回的 Mono 调 {@code .block()}），
 * 而非直接返回 {@code Mono}。原因：MVC 下返回 Mono 会触发异步分发，异步线程丢失 Spring Security 的
 * SecurityContext，导致携带有效 token 仍被误判 401。非流式场景客户端本就等待完整结果，同步阻塞
 * Servlet 线程可接受（WebClient 底层仍是非阻塞 IO）；第 3 轮 SSE 流式再改用响应式透传并单独处理安全上下文。
 */
@Tag(name = "AI 网关模块", description = "统一 AI 入口，纯转发 Python AI 服务")
@RestController
@RequestMapping("/api/ai")
@RequiredArgsConstructor
public class AiController {

    private final AiServiceClient aiServiceClient;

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
