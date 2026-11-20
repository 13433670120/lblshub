package com.devlog.service.impl;

import com.devlog.dto.AiChatRecordCreateDTO;
import com.devlog.exception.BusinessException;
import com.devlog.service.AiChatRecordService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import reactor.core.publisher.Mono;
import reactor.core.scheduler.Schedulers;

/**
 * AI 对话记录旁路落库（阶段四第 4 轮）。
 * <p>
 * 同步 / 流式两个 AI 入口共用：把一次 AI 请求 / 响应完整写入 {@code ai_chat_record}
 * （sessionId / query / answer / chatType / docId / traceId / traceInfo），
 * 并复用 {@link AiChatRecordService#create} 的会话归属校验 + 会话标题自动填充。
 * <ul>
 *   <li><b>旁路异步</b>：在 boundedElastic 线程执行阻塞式 DB 写，不阻塞 AI 响应（流式已在响应流上、同步已在主响应后）。</li>
 *   <li><b>失败仅告警</b>：落库异常只记日志，不抛给调用方、不影响 AI 响应正常返回（遵守阶段四「落库是旁路」要求）。</li>
 *   <li><b>sessionId 缺失</b>：直接跳过并告警（{@code ai_chat_record.session_id} NOT NULL，无会话不落库）。</li>
 * </ul>
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class AiChatRecordPersistService {

    private final AiChatRecordService aiChatRecordService;

    /**
     * 旁路异步落库一条 AI 对话记录。
     *
     * @param userId    当前登录用户 id（用于会话归属校验 + 记录归属）
     * @param sessionId 所属会话 id（可空；为空则跳过落库）
     * @param query     用户提问（收敛后的主输入）
     * @param answer    AI 回答（流式为完整 answer，同步为 data.content）
     * @param chatType  实际命中链路类型（英文枚举）
     * @param docId     引用的知识库文档 id（仅 knowledge_qa 有意义，可空）
     * @param traceId   全链路 traceId（Java 生成）
     * @param traceInfo 全链路 traceInfo JSON（各阶段耗时 / 召回条数 / token 用量）
     */
    public void saveAsync(Long userId, Long sessionId, String query, String answer, String chatType,
                          Long docId, String traceId, String traceInfo) {
        if (sessionId == null) {
            log.warn("AI 对话未携带 sessionId，跳过落库（仅返回 AI 内容）");
            return;
        }
        Mono.fromRunnable(() -> {
            try {
                AiChatRecordCreateDTO record = new AiChatRecordCreateDTO();
                record.setSessionId(sessionId);
                record.setQuery(query == null ? "" : query);
                record.setAnswer(answer);
                record.setChatType(chatType);
                record.setDocId(docId);
                record.setTraceId(traceId);
                record.setTraceInfo(traceInfo);
                aiChatRecordService.create(userId, record);
            } catch (BusinessException e) {
                // 会话归属校验失败（越权 sessionId 等）单独记告警，便于区分「权限拒绝」与「DB 失败」
                log.warn("AI 对话落库被拒绝（sessionId={}，code={}）：{}", sessionId, e.getCode(), e.getMessage());
            } catch (Exception e) {
                log.warn("AI 对话落库失败（sessionId={}）：{}", sessionId, e.getMessage());
            }
        }).subscribeOn(Schedulers.boundedElastic()).subscribe();
    }
}
