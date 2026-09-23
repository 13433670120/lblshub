package com.devlog.entity;

import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;
import lombok.EqualsAndHashCode;

/**
 * 知识库文档实体，映射业务库 knowledge_file 表。
 * <p>
 * status 为文档解析状态机：PENDING 待解析 / PARSING 解析中 / DONE 已完成 / FAILED 失败；
 * chunkCount、errMsg 由解析流程回写（阶段四 Java 调用 Python AI 服务后落库）。
 */
@Data
@EqualsAndHashCode(callSuper = true)
@TableName("knowledge_file")
public class KnowledgeFile extends BaseEntity {

    /** 状态：待解析 */
    public static final String STATUS_PENDING = "PENDING";
    /** 状态：解析中 */
    public static final String STATUS_PARSING = "PARSING";
    /** 状态：已完成 */
    public static final String STATUS_DONE = "DONE";
    /** 状态：失败 */
    public static final String STATUS_FAILED = "FAILED";

    /** 所属用户 id */
    private Long userId;

    /** 文件名 */
    private String fileName;

    /** 文件存储路径（上传时由服务端生成） */
    private String filePath;

    /** 文件类型（扩展名，如 pdf/docx/md/txt） */
    private String fileType;

    /** 文件大小（字节） */
    private Long fileSize;

    /** 解析状态：PENDING/PARSING/DONE/FAILED */
    private String status;

    /** 解析后的分块数 */
    private Integer chunkCount;

    /** 解析失败原因 */
    private String errMsg;

    /** 元数据过滤分类（可空） */
    private String category;
}
