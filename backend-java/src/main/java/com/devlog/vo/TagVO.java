package com.devlog.vo;

import com.devlog.entity.Tag;
import io.swagger.v3.oas.annotations.media.Schema;
import lombok.Data;
import org.springframework.beans.BeanUtils;

import java.time.LocalDateTime;

/**
 * 标签返回体。
 */
@Data
@Schema(description = "标签返回体")
public class TagVO {

    @Schema(description = "标签 id")
    private Long id;

    @Schema(description = "标签名称")
    private String name;

    @Schema(description = "创建时间")
    private LocalDateTime createTime;

    /** 从实体拷贝同名字段构造 VO */
    public static TagVO from(Tag tag) {
        TagVO vo = new TagVO();
        BeanUtils.copyProperties(tag, vo);
        return vo;
    }
}
