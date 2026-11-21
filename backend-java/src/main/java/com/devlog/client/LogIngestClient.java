package com.devlog.client;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 日志知识库入库客户端（阶段四第 2 轮 B）。
 * <p>
 * 封装「日志 → Python 向量库」的同步触发：新增 / 编辑调 {@code ingest-log}，删除调 {@code delete}。
 * 遵循「失败仅告警不阻断日志 CRUD」：任何异常（连接失败 / 超时 / 返回错误）都只记 warn 日志，
 * 不向上抛，保证 AI 服务不可用时日志仍可正常增删改查（向量库一致性靠后续「重建索引」兜底）。
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class LogIngestClient {

    /** 单次同步调用的等待上限，避免 AI 服务卡死时拖垮日志 CRUD */
    private static final Duration TIMEOUT = Duration.ofSeconds(30);

    private final AiServiceClient aiServiceClient;

    /** 日志入库：同步调用 Python {@code POST /api/ai/knowledge/ingest-log}。
     *  <p>
     *  返回是否成功（供阶段四第 5 轮重建索引统计 succeededCount）；失败仅告警不阻断日志 CRUD，
     *  向量库一致性靠后续「重建索引」兜底。
     */
    public boolean ingestLog(Long logId, String title, String content, String logType, List<String> tags, long timestamp) {
        // 手动蛇形映射（log_id / log_type），与 AiChatRequestMapper 约定一致
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("log_id", logId);
        body.put("title", title);
        body.put("content", content);
        body.put("log_type", logType);
        body.put("tags", tags == null ? List.of() : tags);
        body.put("timestamp", timestamp);
        try {
            aiServiceClient.post("/api/ai/knowledge/ingest-log", body).block(TIMEOUT);
            return true;
        } catch (Exception e) {
            log.warn("日志 {} 向量库入库失败（不影响日志 CRUD）：{}", logId, e.getMessage());
            return false;
        }
    }

    /** 日志删除：同步调用 Python {@code DELETE /api/ai/knowledge/log/{logId}} */
    public void deleteLog(Long logId) {
        try {
            aiServiceClient.delete("/api/ai/knowledge/log/" + logId).block(TIMEOUT);
        } catch (Exception e) {
            log.warn("日志 {} 向量库删除失败（不影响日志 CRUD）：{}", logId, e.getMessage());
        }
    }
}
