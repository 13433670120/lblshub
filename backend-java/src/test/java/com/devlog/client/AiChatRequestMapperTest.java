package com.devlog.client;

import com.devlog.dto.AiChatRequestDTO;
import com.devlog.dto.CodeArchiveDTO;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * AiChatRequestMapper 单元测试（阶段四第 2 轮）。
 * <p>
 * 锁定字段收敛口径（待办 #11）：query/code/description 收敛到 query、chatType 空串归一 null、
 * 蛇形映射（logType→log_type）、period 缺省补 week。
 */
class AiChatRequestMapperTest {

    @Test
    void query优先于code和description() {
        AiChatRequestDTO dto = new AiChatRequestDTO();
        dto.setQuery("  问题  ");
        dto.setCode("报错文本");
        dto.setDescription("工作描述");

        assertThat(AiChatRequestMapper.resolveQuery(dto)).isEqualTo("问题");
    }

    @Test
    void query为空时code兜底() {
        AiChatRequestDTO dto = new AiChatRequestDTO();
        dto.setQuery("  ");
        dto.setCode("java.lang.NullPointerException");

        assertThat(AiChatRequestMapper.resolveQuery(dto)).isEqualTo("java.lang.NullPointerException");
    }

    @Test
    void query和code都为空时description兜底() {
        AiChatRequestDTO dto = new AiChatRequestDTO();
        dto.setDescription("今天写了登录接口");

        assertThat(AiChatRequestMapper.resolveQuery(dto)).isEqualTo("今天写了登录接口");
    }

    @Test
    void 全部为空时query返回空串() {
        AiChatRequestDTO dto = new AiChatRequestDTO();

        assertThat(AiChatRequestMapper.resolveQuery(dto)).isEmpty();
    }

    @Test
    void 构建请求体字段映射与默认值正确() {
        AiChatRequestDTO dto = new AiChatRequestDTO();
        dto.setChatType(" code_analysis ");
        dto.setCode("NullPointerException");
        dto.setLogType("开发");
        dto.setCategory("后端");
        dto.setStartTime(1750000000L);
        dto.setEndTime(1760000000L);
        dto.setTags(List.of("java"));

        Map<String, Object> body = AiChatRequestMapper.buildChatBody(dto, 1L);

        assertThat(body.get("chat_type")).isEqualTo("code_analysis");
        assertThat(body.get("user_id")).isEqualTo(1L);
        assertThat(body.get("query")).isEqualTo("NullPointerException");
        assertThat(body.get("period")).isEqualTo("week"); // 缺省补 week
        assertThat(body.get("log_type")).isEqualTo("开发");
        assertThat(body.get("category")).isEqualTo("后端");
        assertThat(body.get("start_time")).isEqualTo(1750000000L);
        assertThat(body.get("end_time")).isEqualTo(1760000000L);
        assertThat(body.get("tags")).isEqualTo(List.of("java"));
    }

    @Test
    void chatType空串归一为null走意图分类() {
        AiChatRequestDTO dto = new AiChatRequestDTO();
        dto.setChatType("  ");
        dto.setQuery("帮我总结本周开发日志");

        Map<String, Object> body = AiChatRequestMapper.buildChatBody(dto, 1L);

        assertThat(body.get("chat_type")).isNull();
    }

    @Test
    void 归档请求体驼峰转蛇形() {
        CodeArchiveDTO dto = new CodeArchiveDTO();
        dto.setCode("java.lang.NullPointerException");
        dto.setErrorType("NullPointerException");
        dto.setFingerprint("空指针");
        dto.setRootCause("对象未判空");
        dto.setSolution("判空兜底");

        Map<String, Object> body = AiChatRequestMapper.buildArchiveBody(dto);

        assertThat(body.get("code")).isEqualTo("java.lang.NullPointerException");
        assertThat(body.get("error_type")).isEqualTo("NullPointerException");
        assertThat(body.get("fingerprint")).isEqualTo("空指针");
        assertThat(body.get("root_cause")).isEqualTo("对象未判空");
        assertThat(body.get("solution")).isEqualTo("判空兜底");
    }
}
