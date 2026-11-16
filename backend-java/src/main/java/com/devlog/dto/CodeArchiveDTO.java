package com.devlog.dto;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import lombok.Data;

/**
 * 代码问题分析确认归档请求参数（阶段四第 2 轮，待办 #8）。
 * <p>
 * 对应 Python 侧 {@code POST /api/ai/code-analysis/archive}。用户确认分析正确后由前端提交，
 * 按 error_type 归并、count 累加，形成「越用越准」的自增强报错知识库。分析接口本身只读不写，
 * 只有本接口才真正归档，保证库内是高质量案例。
 * <p>
 * 字段保持驼峰命名（errorType/rootCause），以自然接收前端/客户端的驼峰 JSON；转发给 Python 时
 * 再通过 {@code AiChatRequestMapper.buildArchiveBody} 拼成 snake_case（error_type/root_cause）。
 * 注意：不要在此处用 {@code @JsonProperty} 做蛇形映射——它会同时影响反序列化，导致驼峰入参匹配不上。
 */
@Data
@Schema(description = "代码分析确认归档请求参数")
public class CodeArchiveDTO {

    @Schema(description = "原始报错文本", example = "java.lang.NullPointerException\n    at com.demo.UserService.login(UserService.java:42)")
    @NotBlank(message = "报错文本不能为空")
    @Size(max = 20000, message = "报错文本长度不能超过 20000")
    private String code;

    @Schema(description = "异常类型（分析接口返回，可空；不传则由 Python 从报错文本正则提取）", example = "NullPointerException")
    @Size(max = 128, message = "异常类型长度不能超过 128")
    private String errorType;

    @Schema(description = "错误指纹（分析接口返回，可空）", example = "空指针：对象未判空")
    @Size(max = 255, message = "错误指纹长度不能超过 255")
    private String fingerprint;

    @Schema(description = "根因（分析接口返回，可空）", example = "对象为 null 时未判空")
    @Size(max = 1000, message = "根因长度不能超过 1000")
    private String rootCause;

    @Schema(description = "解决方案（分析接口返回，可空）", example = "调用前判空或用 Optional 兜底")
    @Size(max = 2000, message = "解决方案长度不能超过 2000")
    private String solution;
}
