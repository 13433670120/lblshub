package com.devlog.common;

/**
 * 全链路 traceId 相关请求头 / 响应头名常量（阶段四第 4 轮）。
 * <p>
 * Java 侧统一引用，避免 {@code "X-Trace-Id"} / {@code "X-Trace-Info"} 字符串散落各处造成拼写漂移。
 * 与 Python 侧 {@code app/main.py} trace 中间件约定一致：
 * <ul>
 *   <li>{@code X-Trace-Id}：请求头，Java 生成 traceId 传给 Python 复用。</li>
 *   <li>{@code X-Trace-Info}：响应头（仅非流式），Python 回写完整 traceInfo JSON，供 Java 落库。</li>
 * </ul>
 */
public final class TraceHeaders {

    /** 请求头：Java 生成的全链路 traceId，传给 Python 复用（贯穿 Java→Python） */
    public static final String TRACE_ID = "X-Trace-Id";

    /** 响应头：Python 回写的完整 traceInfo JSON（仅非流式），供 Java 落库 ai_chat_record.trace_info */
    public static final String TRACE_INFO = "X-Trace-Info";

    private TraceHeaders() {
    }
}
