package com.devlog.client;

import com.devlog.dto.AiChatRequestDTO;
import com.devlog.dto.CodeArchiveDTO;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * AI 网关请求体映射器（阶段四第 2 轮）。
 * <p>
 * 把 Java 网关请求体映射为 Python 侧对应接口的请求体。字段收敛规则：
 * <ul>
 *   <li><b>query 收编</b>（待办 #11）：{@code query/code/description} 三选一收敛到 {@code query}，
 *       code 供 code_analysis/api_doc、description 供 log_generate；优先级 query &gt; code &gt; description。</li>
 *   <li><b>chatType</b>：空串/空白归一为 null（交给 Python 走 LLM 意图分类）。</li>
 *   <li><b>蛇形映射</b>：logType → log_type、startTime → start_time、endTime → end_time。</li>
 *   <li><b>period</b>：Python 端为必填 Literal，缺省补 week（不能传 null）。</li>
 *   <li>sessionId 本轮不转发（第 4 轮落库使用）。</li>
 * </ul>
 * 无状态纯函数，便于单元测试锁定映射口径。
 */
public final class AiChatRequestMapper {

    private AiChatRequestMapper() {
    }

    /** 构建转发给 Python /api/ai/chat 的请求体。user_id 由调用方（已鉴权的当前用户）传入。 */
    public static Map<String, Object> buildChatBody(AiChatRequestDTO dto, Long userId) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("chat_type", blankToNull(dto.getChatType()));
        body.put("user_id", userId);
        body.put("query", resolveQuery(dto));
        body.put("period", resolvePeriod(dto.getPeriod()));
        body.put("focus", blankToNull(dto.getFocus()));
        body.put("tags", dto.getTags());
        body.put("log_type", blankToNull(dto.getLogType()));
        body.put("category", blankToNull(dto.getCategory()));
        body.put("start_time", dto.getStartTime());
        body.put("end_time", dto.getEndTime());
        return body;
    }

    /** 构建转发给 Python /api/ai/code-analysis/archive 的请求体（驼峰 → snake_case）。 */
    public static Map<String, Object> buildArchiveBody(CodeArchiveDTO dto) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("code", dto.getCode());
        body.put("error_type", dto.getErrorType());
        body.put("fingerprint", dto.getFingerprint());
        body.put("root_cause", dto.getRootCause());
        body.put("solution", dto.getSolution());
        return body;
    }

    /** 收敛主输入到 query：query 优先，其次 code（code_analysis/api_doc），最后 description（log_generate）；全空返回空串。 */
    public static String resolveQuery(AiChatRequestDTO dto) {
        String query = blankToNull(dto.getQuery());
        if (query != null) {
            return query;
        }
        String code = blankToNull(dto.getCode());
        if (code != null) {
            return code;
        }
        String description = blankToNull(dto.getDescription());
        return description == null ? "" : description;
    }

    /** period 缺省补 week（Python 端 Literal 不接受 null）。 */
    private static String resolvePeriod(String period) {
        String p = blankToNull(period);
        return p == null ? "week" : p;
    }

    /** trim 后空白串归一为 null。 */
    private static String blankToNull(String s) {
        if (s == null) {
            return null;
        }
        String trimmed = s.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }
}
