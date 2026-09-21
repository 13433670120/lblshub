package com.devlog.service;

import com.baomidou.mybatisplus.extension.service.IService;
import com.devlog.dto.TagQueryDTO;
import com.devlog.dto.TagSaveDTO;
import com.devlog.entity.Tag;
import com.devlog.vo.PageResult;
import com.devlog.vo.TagVO;

/**
 * 标签服务接口：标签增删改查、分页查询。
 */
public interface TagService extends IService<Tag> {

    /** 新增标签，同一用户下名称唯一 */
    TagVO create(Long userId, TagSaveDTO dto);

    /** 修改标签名称 */
    TagVO update(Long userId, Long id, TagSaveDTO dto);

    /** 删除标签（逻辑删除），并解除与日志的关联 */
    void delete(Long userId, Long id);

    /** 按 id 查询标签详情 */
    TagVO getDetail(Long userId, Long id);

    /** 分页查询，支持名称关键字筛选 */
    PageResult<TagVO> page(Long userId, TagQueryDTO query);
}
