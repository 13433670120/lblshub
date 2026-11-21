package com.devlog.service.impl;

import com.baomidou.mybatisplus.core.toolkit.Wrappers;
import com.devlog.client.FileIngestClient;
import com.devlog.client.LogIngestClient;
import com.devlog.config.AsyncConfig;
import com.devlog.entity.KnowledgeFile;
import com.devlog.mapper.KnowledgeFileMapper;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.scheduling.annotation.Async;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.util.List;

/**
 * AI 知识库入库 / 删除异步入口（阶段四第 2 轮 C，处理待办 #11）。
 * <p>
 * 日志与文档共用 {@code aiIngestExecutor} 线程池：把「调 Python 向量库」从主业务线程剥离，
 * 避免 AI 服务不可用时日志 / 文件 CRUD 被同步 {@code block(30s)} 拖慢。
 * <ul>
 *   <li>日志入库 / 删除：委托 {@link LogIngestClient}（其内部已「失败仅告警不阻断」）。</li>
 *   <li>文档解析入库：先置 {@code PARSING} → 调 Python → 成功回写 {@code DONE + chunkCount}，
 *       失败回写 {@code FAILED + errMsg}（异步，不阻塞上传接口）。</li>
 * </ul>
 * 状态回写直接用 {@link KnowledgeFileMapper}（不依赖 KnowledgeFileService），
 * 避免与 {@code KnowledgeFileServiceImpl} 形成循环依赖。
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class KnowledgeIngestAsyncService {

    private final LogIngestClient logIngestClient;
    private final FileIngestClient fileIngestClient;
    private final KnowledgeFileMapper knowledgeFileMapper;

    /** 日志入库（异步）：新增 / 编辑后触发 */
    @Async(AsyncConfig.AI_INGEST_EXECUTOR)
    public void ingestLogAsync(Long userId, Long logId, String title, String content, String logType, List<String> tags, long timestamp) {
        logIngestClient.ingestLog(userId, logId, title, content, logType, tags, timestamp);
    }

    /** 日志删除（异步）：删除后清理向量库对应分块 */
    @Async(AsyncConfig.AI_INGEST_EXECUTOR)
    public void deleteLogAsync(Long userId, Long logId) {
        logIngestClient.deleteLog(userId, logId);
    }

    /** 文档解析入库（异步）：PARSING → 调 Python → DONE/FAILED */
    @Async(AsyncConfig.AI_INGEST_EXECUTOR)
    public void ingestFileAsync(Long userId, Long docId, String absolutePath, String fileType, String category, long timestamp) {
        ingestFileSync(userId, docId, absolutePath, fileType, category, timestamp);
    }

    /**
     * 文档解析入库（同步核心）：PARSING → 调 Python → DONE/FAILED。
     * <p>
     * 从 {@link #ingestFileAsync} 拆出同步核心，供阶段四第 5 轮「重建索引」逐条重放文档时复用；
     * 非 {@code @Async}，调用方（重建服务）直接同步执行。
     * 返回是否入库成功（最终状态 DONE）；跳过 / FAILED 返回 false，供重建统计 succeededCount。
     */
    public boolean ingestFileSync(Long userId, Long docId, String absolutePath, String fileType, String category, long timestamp) {
        // 上传后立即删除等场景：记录已逻辑删除则跳过，避免向向量库写入孤儿块
        if (knowledgeFileMapper.selectById(docId) == null) {
            log.info("文档 {} 已删除，跳过解析入库", docId);
            return false;
        }
        // 绝对路径解析失败（路径为空 / 越界）直接回写 FAILED，避免以 file_path=null 调 Python
        if (absolutePath == null || absolutePath.isBlank()) {
            log.warn("文档 {} 文件路径无效，跳过解析", docId);
            updateStatus(docId, KnowledgeFile.STATUS_FAILED, 0, "文件路径无效");
            return false;
        }
        updateStatus(docId, KnowledgeFile.STATUS_PARSING, 0, null);
        try {
            int chunkCount = fileIngestClient.ingestFile(userId, docId, absolutePath, fileType, category, timestamp);
            updateStatus(docId, KnowledgeFile.STATUS_DONE, chunkCount, null);
            return true;
        } catch (Exception e) {
            String errMsg = e.getMessage() == null || e.getMessage().isBlank() ? "文档解析失败" : e.getMessage();
            log.warn("文档 {} 解析入库失败：{}", docId, errMsg);
            updateStatus(docId, KnowledgeFile.STATUS_FAILED, 0, errMsg);
            return false;
        }
    }

    /** 文档删除（异步）：删除后清理文档库对应分块 */
    @Async(AsyncConfig.AI_INGEST_EXECUTOR)
    public void deleteFileAsync(Long userId, Long docId) {
        fileIngestClient.deleteFile(userId, docId);
    }

    /** 回写 knowledge_file 解析状态：显式 SET，chunkCount / errMsg 可置 0 / null，并刷新 update_time 便于观测 */
    private void updateStatus(Long docId, String status, Integer chunkCount, String errMsg) {
        knowledgeFileMapper.update(null, Wrappers.<KnowledgeFile>lambdaUpdate()
                .eq(KnowledgeFile::getId, docId)
                .set(KnowledgeFile::getStatus, status)
                .set(KnowledgeFile::getChunkCount, chunkCount)
                .set(KnowledgeFile::getErrMsg, errMsg)
                .set(KnowledgeFile::getUpdateTime, LocalDateTime.now()));
    }
}
