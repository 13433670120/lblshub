package com.devlog.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.devlog.client.AiServiceClient;
import com.devlog.client.LogIngestClient;
import com.devlog.common.ResultCode;
import com.devlog.entity.DevLog;
import com.devlog.entity.DevLogTag;
import com.devlog.entity.KnowledgeFile;
import com.devlog.entity.Tag;
import com.devlog.exception.BusinessException;
import com.devlog.mapper.DevLogMapper;
import com.devlog.mapper.DevLogTagMapper;
import com.devlog.mapper.KnowledgeFileMapper;
import com.devlog.mapper.TagMapper;
import com.devlog.storage.LocalFileStorageService;
import com.devlog.vo.KnowledgeRebuildVO;
import com.fasterxml.jackson.databind.JsonNode;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

import java.time.Duration;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.List;
import java.util.Map;

/**
 * 知识库重建索引服务（阶段四第 5 轮，处理待办 #12）。
 * <p>
 * 补上「入库/删除失败仅告警」留下的自愈手段：当 AI 服务不可用期间的漏增 / 漏改 / 漏删
 * 导致向量库与业务库不一致时，通过本服务「先清空 + 从业务库全量重放」恢复一致。
 * <ul>
 *   <li>日志库：清空 {@code dev_log_knowledge} → 遍历 {@code dev_log} 逐条调 {@code ingest-log}（含标签冗余）。</li>
 *   <li>文档库：清空 {@code knowledge_doc} → 遍历 {@code knowledge_file} 逐条调 {@code ingest-file}
 *       （复用 {@link KnowledgeIngestAsyncService#ingestFileSync} 的状态机，物理文件缺失回写 FAILED）。</li>
 * </ul>
 * 说明：重建为全局操作（重放业务库全部非删除记录），当前向量库无 userId 隔离，故不做按用户过滤；
 * 待阶段五补齐 userId 隔离后需同步重估本入口的按用户维度。
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class KnowledgeRebuildService {

    /** 单次清空调用的等待上限，与其它入库客户端保持一致 */
    private static final Duration CLEAR_TIMEOUT = Duration.ofSeconds(30);

    private final AiServiceClient aiServiceClient;
    private final LogIngestClient logIngestClient;
    private final KnowledgeIngestAsyncService knowledgeIngestAsyncService;
    private final DevLogMapper devLogMapper;
    private final DevLogTagMapper devLogTagMapper;
    private final TagMapper tagMapper;
    private final KnowledgeFileMapper knowledgeFileMapper;
    private final LocalFileStorageService localFileStorageService;

    /** 重建日志库：清空 dev_log_knowledge → 全量重放 dev_log（逐条 ingest-log，含标签冗余）。 */
    public KnowledgeRebuildVO rebuildLogLibrary() {
        int deleted = clearLibrary("log");
        List<DevLog> logs = devLogMapper.selectList(null);
        int succeeded = 0;
        for (DevLog log : logs) {
            if (logIngestClient.ingestLog(log.getId(), log.getTitle(), log.getContent(), log.getType(),
                    resolveTagNames(log.getId()), toEpochSecond(log.getCreateTime()))) {
                succeeded++;
            }
        }
        log.info("日志库重建完成：清空 {} 块，重放 {}/{} 条成功", deleted, succeeded, logs.size());
        return new KnowledgeRebuildVO("log", deleted, logs.size(), succeeded);
    }

    /** 重建文档库：清空 knowledge_doc → 全量重放 knowledge_file（逐条 ingest-file，复用状态机）。 */
    public KnowledgeRebuildVO rebuildFileLibrary() {
        int deleted = clearLibrary("file");
        List<KnowledgeFile> files = knowledgeFileMapper.selectList(null);
        int succeeded = 0;
        for (KnowledgeFile file : files) {
            String absolutePath = localFileStorageService.resolveAbsolutePath(file.getFilePath());
            if (knowledgeIngestAsyncService.ingestFileSync(
                    file.getId(), absolutePath, file.getFileType(), file.getCategory(), toEpochSecond(file.getCreateTime()))) {
                succeeded++;
            }
        }
        log.info("文档库重建完成：清空 {} 块，重放 {}/{} 条成功", deleted, succeeded, files.size());
        return new KnowledgeRebuildVO("file", deleted, files.size(), succeeded);
    }

    /** 调用 Python 清空对应知识库（sourceType ∈ {log, file}），返回清空的分块数。清空失败向上抛，中止重建。 */
    private int clearLibrary(String sourceType) {
        JsonNode resp = aiServiceClient.post("/api/ai/knowledge/rebuild/" + sourceType, Map.of())
                .block(CLEAR_TIMEOUT);
        if (resp == null) {
            throw new BusinessException(ResultCode.AI_SERVICE_UNAVAILABLE, "清空知识库失败：AI 服务返回为空");
        }
        return resp.path("data").path("deleted_count").asInt(0);
    }

    /** 解析日志标签名列表（入库用；标签已删除或不存在时自动跳过，去重）。与 DevLogServiceImpl 口径一致。 */
    private List<String> resolveTagNames(Long logId) {
        List<Long> tagIds = devLogTagMapper.selectList(
                        new LambdaQueryWrapper<DevLogTag>().eq(DevLogTag::getLogId, logId))
                .stream().map(DevLogTag::getTagId).distinct().toList();
        if (tagIds.isEmpty()) {
            return List.of();
        }
        return tagMapper.selectBatchIds(tagIds).stream().map(Tag::getName).distinct().toList();
    }

    /** LocalDateTime 转 epoch 秒（入库 metadata.timestamp 用），空时回退当前时间。 */
    private long toEpochSecond(LocalDateTime time) {
        return time == null ? System.currentTimeMillis() / 1000 : time.atZone(ZoneId.systemDefault()).toEpochSecond();
    }
}
