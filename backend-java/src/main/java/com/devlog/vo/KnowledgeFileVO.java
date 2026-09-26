package com.devlog.vo;

import com.devlog.entity.KnowledgeFile;
import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;
import org.springframework.beans.BeanUtils;

import java.time.LocalDateTime;

/**
 * 知识库文档返回体。
 */
@Data
@Schema(description = "知识库文档返回体")
public class KnowledgeFileVO {

    @Schema(description = "文档 id")
    private Long id;

    @Schema(description = "文件名")
    private String fileName;

    @Schema(description = "文件存储路径（相对存储根目录 upload 的相对路径）")
    private String filePath;

    @Schema(description = "文件类型（扩展名）")
    private String fileType;

    @Schema(description = "文件大小（字节）")
    private Long fileSize;

    @Schema(description = "解析状态：PENDING/PARSING/DONE/FAILED")
    private String status;

    @Schema(description = "分块数")
    private Integer chunkCount;

    @Schema(description = "解析失败原因")
    private String errMsg;

    @Schema(description = "元数据过滤分类")
    private String category;

    @Schema(description = "创建时间")
    private LocalDateTime createTime;

    @Schema(description = "更新时间")
    private LocalDateTime updateTime;

    /** 从实体拷贝同名字段构造 VO */
    public static KnowledgeFileVO from(KnowledgeFile file) {
        KnowledgeFileVO vo = new KnowledgeFileVO();
        BeanUtils.copyProperties(file, vo);
        return vo;
    }
}
