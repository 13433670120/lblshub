package com.devlog.client;

import com.fasterxml.jackson.databind.JsonNode;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 文档知识库入库客户端（阶段四第 2 轮 C）。
 * <p>
 * 封装「文档 → Python 向量库」的 HTTP 调用：{@code ingest-file} 解析入库、{@code delete} 删除清理。
 * <ul>
 *   <li>{@link #ingestFile}：解析入库，失败<b>向上抛</b>（供异步层捕获并回写 {@code FAILED + errMsg}）。</li>
 *   <li>{@link #deleteFile}：删除清理，失败仅告警不阻断（文档删除与向量库一致性靠重建索引兜底）。</li>
 * </ul>
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class FileIngestClient {

    /** 单次解析入库的等待上限；与 ai-service.read-timeout-ms（120s）对齐，覆盖首次加载 Embedding 模型 + 大文档解析 */
    private static final Duration TIMEOUT = Duration.ofSeconds(120);

    private final AiServiceClient aiServiceClient;

    /** 文档解析入库：POST /api/ai/knowledge/ingest-file，返回 chunk_count；失败抛异常（不吞） */
    public int ingestFile(Long userId, Long docId, String absolutePath, String fileType, String category, long timestamp) {
        // 手动蛇形映射（doc_id / file_path / file_type / user_id），与 AiChatRequestMapper 约定一致
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("doc_id", docId);
        body.put("user_id", userId);
        body.put("file_path", absolutePath);
        body.put("file_type", fileType);
        body.put("category", category);
        body.put("timestamp", timestamp);
        JsonNode resp = aiServiceClient.post("/api/ai/knowledge/ingest-file", body).block(TIMEOUT);
        if (resp == null || resp.get("data") == null) {
            throw new IllegalStateException("AI 服务返回为空");
        }
        return resp.path("data").path("chunk_count").asInt(0);
    }

    /** 文档删除：DELETE /api/ai/knowledge/file/{docId}?user_id={userId}；失败仅告警不阻断 */
    public void deleteFile(Long userId, Long docId) {
        try {
            aiServiceClient.delete("/api/ai/knowledge/file/" + docId + "?user_id=" + userId).block(TIMEOUT);
        } catch (Exception e) {
            log.warn("文档 {} 向量库删除失败（不影响文档删除）：{}", docId, e.getMessage());
        }
    }
}
