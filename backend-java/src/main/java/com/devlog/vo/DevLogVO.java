package com.devlog.vo;

import com.devlog.entity.DevLog;
import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;
import org.springframework.beans.BeanUtils;

import java.time.LocalDateTime;
import java.util.List;

/**
 * 开发日志返回体，含关联标签列表。
 */
@Data
@Schema(description = "开发日志返回体（含标签列表）")
public class DevLogVO {

    @Schema(description = "日志 id")
    private Long id;

    @Schema(description = "标题")
    private String title;

    @Schema(description = "正文内容")
    private String content;

    @Schema(description = "类型：学习/开发/问题")
    private String type;

    @Schema(description = "状态：DRAFT 草稿 / PUBLISHED 已发布")
    private String status;

    @Schema(description = "创建时间")
    private LocalDateTime createTime;

    @Schema(description = "更新时间")
    private LocalDateTime updateTime;

    @Schema(description = "关联标签列表")
    private List<TagVO> tags;

    /** 从实体拷贝同名字段构造 VO（tags 由调用方另行填充） */
    public static DevLogVO from(DevLog log) {
        DevLogVO vo = new DevLogVO();
        BeanUtils.copyProperties(log, vo);
        return vo;
    }
}
