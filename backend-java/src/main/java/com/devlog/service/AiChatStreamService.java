package com.devlog.service;

import com.devlog.dto.AiChatRequestDTO;
import org.springframework.http.codec.ServerSentEvent;
import reactor.core.publisher.Flux;

/**
 * AI 对话 SSE 流式透传服务接口（阶段四第 3 轮）。
 * <p>
 * 消费 Python 的 SSE 流并逐事件透传给调用方，流正常结束后把完整 answer 旁路落库 {@code ai_chat_record}。
 * 只做转发 + 累加 + 落库，不实现任何 RAG / 向量检索 / LLM 逻辑（遵守 CLAUDE.md 第 1、2 条）。
 */
public interface AiChatStreamService {

    /**
     * 流式透传 AI 对话：消费 Python SSE → 逐事件透传 + 累加 answer → 流结束旁路落库。
     *
     * @param dto    网关统一入口请求参数（sessionId / chatType / query 等）
     * @param userId 当前登录用户 id（在返回流之前同步取出，避免异步线程依赖 SecurityContext）
     * @return SSE 事件流（meta/related_errors/citations/delta/trace/done/error），逐块输出不聚合
     */
    Flux<ServerSentEvent<String>> stream(AiChatRequestDTO dto, Long userId);
}
