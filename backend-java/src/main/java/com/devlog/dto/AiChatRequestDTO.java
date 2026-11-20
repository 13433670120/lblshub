package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import lombok.Data;

import java.util.List;

/**
 * AI 网关统一入口请求参数（阶段四第 2 轮）。
 * <p>
 * 对应 Python 侧统一入口 {@code POST /api/ai/chat}。Java 只做字段收敛后转发，不实现任何
 * RAG/LLM 逻辑（遵守 CLAUDE.md 第 1、2 条）。
 * <ul>
 *   <li>{@code chatType}：显式指定链路直连；不传/传空走 Python 的 LLM 意图分类。</li>
 *   <li>{@code query/code/description}：三选一收敛到 query（待办 #11）——
 *     code_analysis/api_doc 用 {@code code}，log_generate 用 {@code description}。</li>
 *   <li>{@code sessionId}：AI 对话落库使用（阶段四第 3 轮流式 + 第 4 轮同步）；不携带时仅返回 AI 内容不落库。</li>
 * </ul>
 */
@Data
@Schema(description = "AI 网关统一入口请求参数")
public class AiChatRequestDTO {

    @Schema(description = "链路类型：knowledge_qa/summary/log_generate/code_analysis/api_doc；不传走意图分类",
            example = "knowledge_qa")
    @Pattern(regexp = "^(knowledge_qa|summary|log_generate|code_analysis|api_doc)?$",
            message = "chatType 只能为：knowledge_qa/summary/log_generate/code_analysis/api_doc")
    private String chatType;

    @Schema(description = "统一主输入：问答问题/工作描述/报错文本/接口代码（与 code/description 三选一，本字段优先）",
            example = "SpringBoot 多数据源怎么配置")
    @Size(max = 20000, message = "query 长度不能超过 20000")
    private String query;

    @Schema(description = "兼容字段：code_analysis/api_doc 的报错文本或接口代码，query 为空时收敛到 query",
            example = "java.lang.NullPointerException\n    at com.demo.UserService.login(UserService.java:42)")
    @Size(max = 20000, message = "code 长度不能超过 20000")
    private String code;

    @Schema(description = "兼容字段：log_generate 的工作描述，query 为空时收敛到 query",
            example = "今天写了用户登录接口，联调通过，踩了一个 JWT 过期时间配置的坑")
    @Size(max = 2000, message = "description 长度不能超过 2000")
    private String description;

    @Schema(description = "所属会话 id（同步/流式对话落库使用；不传则仅返回 AI 内容不落库，可空）", example = "1")
    private Long sessionId;

    @Schema(description = "复盘周期：week 周 / month 月（summary 使用，不传默认 week）", example = "week")
    @Pattern(regexp = "^(week|month)?$", message = "period 只能为：week/month")
    private String period;

    @Schema(description = "复盘关注点（summary 使用，可空）", example = "Java")
    @Size(max = 500, message = "focus 长度不能超过 500")
    private String focus;

    @Schema(description = "标签过滤（summary 使用，可空）", example = "[\"java\"]")
    private List<String> tags;

    @Schema(description = "日志分类过滤（summary 使用，可空：学习/开发/问题）", example = "开发")
    @Size(max = 32, message = "logType 长度不能超过 32")
    private String logType;

    @Schema(description = "文档分类过滤（knowledge_qa 使用，可空）", example = "后端")
    @Size(max = 64, message = "category 长度不能超过 64")
    private String category;

    @Schema(description = "起始时间戳，epoch 秒（检索类使用，可空）", example = "1750000000")
    private Long startTime;

    @Schema(description = "结束时间戳，epoch 秒（检索类使用，可空）", example = "1760000000")
    private Long endTime;
}
