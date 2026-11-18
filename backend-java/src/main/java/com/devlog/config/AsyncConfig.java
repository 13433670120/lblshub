package com.devlog.config;

import lombok.extern.slf4j.Slf4j;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableAsync;
import org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor;

import java.util.concurrent.Executor;

/**
 * 异步任务配置：为 AI 知识库入库 / 删除提供独立线程池（阶段四第 2 轮 C，处理待办 #11）。
 * <p>
 * 日志与文档入库共用本线程池，把「调 Python 向量库」从日志 / 文件 CRUD 主线程剥离，
 * 避免 AI 服务不可用时主业务响应被 {@code block(30s)} 拖慢。
 * <ul>
 *   <li>独立线程池 + 有界队列：任务攒在队列里，不阻塞调用方。</li>
 *   <li>线程池 + 队列都满时丢弃并告警（不阻断 CRUD；向量库一致性靠后续「重建索引」兜底）。</li>
 *   <li>{@code waitForTasksToCompleteOnShutdown=false}：应用关闭不等待后台入库任务跑完。</li>
 * </ul>
 */
@Slf4j
@Configuration
@EnableAsync
public class AsyncConfig {

    /** 独立线程池 bean 名，供 {@code @Async("aiIngestExecutor")} 引用 */
    public static final String AI_INGEST_EXECUTOR = "aiIngestExecutor";

    @Bean(name = AI_INGEST_EXECUTOR)
    public Executor aiIngestExecutor() {
        ThreadPoolTaskExecutor executor = new ThreadPoolTaskExecutor();
        executor.setCorePoolSize(2);
        executor.setMaxPoolSize(4);
        executor.setQueueCapacity(500);
        executor.setThreadNamePrefix("ai-ingest-");
        executor.setWaitForTasksToCompleteOnShutdown(false);
        // 满则丢弃并告警：宁可在极端压力下漏同步（可重建索引恢复），也不能反压拖垮日志 / 文件 CRUD
        executor.setRejectedExecutionHandler((r, e) ->
                log.warn("AI 入库任务被拒绝（线程池已满），已丢弃，可依赖重建索引兜底"));
        executor.initialize();
        return executor;
    }
}
