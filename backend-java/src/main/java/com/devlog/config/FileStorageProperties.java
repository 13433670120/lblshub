package com.devlog.config;

import lombok.Getter;
import lombok.Setter;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * 文件上传配置：本地存储路径、单文件大小限制、允许类型。
 * <p>
 * 配置项位于 application.yml 的 file.upload 下，运行期由 Spring 自动绑定，
 * 调整路径/大小/类型无需改动代码（字段已给出默认值，缺省也可用）。
 */
@Getter
@Setter
@Component
@ConfigurationProperties(prefix = "file.upload")
public class FileStorageProperties {

    /** 本地文件存储根目录（相对运行目录，运行期解析为绝对路径） */
    private String baseDir = "upload";

    /** 单文件大小上限（字节），默认 10MB */
    private long maxSize = 10 * 1024 * 1024L;

    /** 允许的文件扩展名（不含点，小写） */
    private List<String> allowedExtensions = List.of("pdf", "docx", "md", "txt");
}
