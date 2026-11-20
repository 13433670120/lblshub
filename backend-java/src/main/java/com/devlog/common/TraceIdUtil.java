package com.devlog.common;

import java.util.UUID;

/**
 * 全链路 traceId 生成工具（阶段四第 4 轮）。
 * <p>
 * 一次 AI 请求在 Java 侧生成唯一 traceId，通过 {@code X-Trace-Id} 请求头传给 Python，
 * Python 复用该 id 记录查询 / 召回 / 重排 / LLM 各阶段耗时，实现 Java→Python 全链路贯穿。
 * 生成口径与 Python {@code tracing.new_trace} 的 {@code uuid4().hex[:16]} 保持一致（16 位十六进制）。
 */
public final class TraceIdUtil {

    private TraceIdUtil() {
    }

    /** 生成 16 位十六进制 traceId。 */
    public static String generate() {
        return UUID.randomUUID().toString().replace("-", "").substring(0, 16);
    }
}
