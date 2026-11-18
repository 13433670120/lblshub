package com.devlog.storage;

import com.devlog.config.FileStorageProperties;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import org.springframework.util.StringUtils;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;

/**
 * 本地文件存储组件：负责 upload/ 目录下物理文件的删除。
 * <p>
 * 与业务 service 层分离：service 走 interface + impl 约定，本组件是纯基础设施 @Component，无需接口。
 * 只提供「尽力删除」——删除失败仅告警不抛异常，避免影响数据库逻辑删除主流程。
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class LocalFileStorageService {

    private final FileStorageProperties fileStorageProperties;

    /**
     * 按相对路径解析本地文件的绝对路径（供 Python 文档解析读取物理文件）。
     * 相对存储根目录 upload 的相对路径；null/空/路径越界返回 null（调用方据此判空跳过解析）。
     */
    public String resolveAbsolutePath(String relativePath) {
        if (!StringUtils.hasText(relativePath)) {
            return null;
        }
        Path baseDir = Paths.get(fileStorageProperties.getBaseDir()).toAbsolutePath().normalize();
        Path target = baseDir.resolve(relativePath).normalize();
        // 路径穿越防御：解析后必须仍位于存储根目录内，否则跳过
        if (!target.startsWith(baseDir)) {
            log.warn("跳过解析，文件路径越界：{}", relativePath);
            return null;
        }
        return target.toString();
    }

    /**
     * 按相对路径删除本地文件。
     * null/空路径直接返回；路径越界（含 ../ 穿越、绝对路径指向根目录外）跳过并告警；失败仅告警。
     */
    public void deleteByRelativePath(String relativePath) {
        // 防御：filePath 可为空（纯元数据记录），hasText 同时挡住 null 与空白串，避免 resolve(null) 抛 NPE
        if (!StringUtils.hasText(relativePath)) {
            return;
        }
        try {
            Path baseDir = Paths.get(fileStorageProperties.getBaseDir()).toAbsolutePath().normalize();
            Path target = baseDir.resolve(relativePath).normalize();
            // 路径穿越防御：解析后必须仍位于存储根目录内，否则跳过
            if (!target.startsWith(baseDir)) {
                log.warn("跳过删除，文件路径越界：{}", relativePath);
                return;
            }
            Files.deleteIfExists(target);
        } catch (IOException e) {
            log.warn("本地文件删除失败：{}", relativePath, e);
        }
    }
}
