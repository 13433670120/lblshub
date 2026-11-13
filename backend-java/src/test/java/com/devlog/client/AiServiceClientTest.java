package com.devlog.client;

import com.devlog.common.ResultCode;
import com.devlog.exception.BusinessException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Assumptions;
import org.junit.jupiter.api.Test;
import org.springframework.web.reactive.function.client.WebClient;

import java.net.InetSocketAddress;
import java.net.Socket;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * AiServiceClient 单元测试（阶段四第 1 轮验证）。
 * <p>
 * 两条路径：
 * <ul>
 *   <li>错误路径（确定性，无需 Python）：连接被拒 → BusinessException(AI_SERVICE_UNAVAILABLE)。</li>
 *   <li>成功路径（需 Python 在 8000 端口运行，否则自动跳过）：GET /health 返回 status=ok。</li>
 * </ul>
 */
class AiServiceClientTest {

    @Test
    void connectionRefused_mapsToBusinessException() {
        AiServiceClient client = new AiServiceClient(
                WebClient.builder().baseUrl("http://localhost:1").build(),
                new ObjectMapper());

        assertThatThrownBy(() -> client.get("/health").block())
                .isInstanceOf(BusinessException.class)
                .satisfies(ex -> assertThat(((BusinessException) ex).getCode())
                        .isEqualTo(ResultCode.AI_SERVICE_UNAVAILABLE.getCode()));
    }

    @Test
    void health_returnsOk_whenPythonUp() {
        Assumptions.assumeTrue(pythonReachable(), "跳过：Python AI 服务未在 8000 端口启动");

        AiServiceClient client = new AiServiceClient(
                WebClient.builder().baseUrl("http://localhost:8000").build(),
                new ObjectMapper());

        JsonNode body = client.health().block();
        assertThat(body).isNotNull();
        assertThat(body.path("status").asText()).isEqualTo("ok");
    }

    /** 探测 Python 服务是否在 8000 端口可达（500ms 内连不上视为未启动） */
    private static boolean pythonReachable() {
        try (Socket socket = new Socket()) {
            socket.connect(new InetSocketAddress("localhost", 8000), 500);
            return true;
        } catch (Exception e) {
            return false;
        }
    }
}
