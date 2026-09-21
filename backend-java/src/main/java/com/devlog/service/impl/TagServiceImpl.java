package com.devlog.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import com.devlog.common.ResultCode;
import com.devlog.dto.TagQueryDTO;
import com.devlog.dto.TagSaveDTO;
import com.devlog.entity.DevLogTag;
import com.devlog.entity.Tag;
import com.devlog.exception.BusinessException;
import com.devlog.mapper.DevLogTagMapper;
import com.devlog.mapper.TagMapper;
import com.devlog.service.TagService;
import com.devlog.vo.PageResult;
import com.devlog.vo.TagVO;
import lombok.RequiredArgsConstructor;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.StringUtils;

/**
 * 标签服务实现。
 */
@Service
@RequiredArgsConstructor
public class TagServiceImpl extends ServiceImpl<TagMapper, Tag> implements TagService {

    private final DevLogTagMapper devLogTagMapper;

    @Override
    public TagVO create(Long userId, TagSaveDTO dto) {
        String name = dto.getName().trim();
        if (existsByName(userId, name)) {
            throw new BusinessException(ResultCode.PARAM_ERROR, "标签名已存在");
        }
        Tag tag = new Tag();
        tag.setUserId(userId);
        tag.setName(name);
        try {
            save(tag);
        } catch (DuplicateKeyException e) {
            // 并发下「先查后插」存在竞态，数据库唯一索引兜底，转友好提示
            throw new BusinessException(ResultCode.PARAM_ERROR, "标签名已存在");
        }
        return TagVO.from(tag);
    }

    @Override
    public TagVO update(Long userId, Long id, TagSaveDTO dto) {
        Tag tag = getOwnedTag(userId, id);
        String name = dto.getName().trim();
        // 改名且新名已存在时拦截（同名不改不报错）
        if (!tag.getName().equals(name) && existsByName(userId, name)) {
            throw new BusinessException(ResultCode.PARAM_ERROR, "标签名已存在");
        }
        tag.setName(name);
        try {
            updateById(tag);
        } catch (DuplicateKeyException e) {
            throw new BusinessException(ResultCode.PARAM_ERROR, "标签名已存在");
        }
        return TagVO.from(tag);
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void delete(Long userId, Long id) {
        Tag tag = getOwnedTag(userId, id);
        removeById(tag.getId());
        // 同步解除该标签与所有日志的关联，避免残留
        devLogTagMapper.delete(new LambdaQueryWrapper<DevLogTag>().eq(DevLogTag::getTagId, tag.getId()));
    }

    @Override
    public TagVO getDetail(Long userId, Long id) {
        return TagVO.from(getOwnedTag(userId, id));
    }

    @Override
    public PageResult<TagVO> page(Long userId, TagQueryDTO query) {
        long pageNum = query.getPageNum() == null || query.getPageNum() < 1 ? 1 : query.getPageNum();
        long pageSize = query.getPageSize() == null || query.getPageSize() < 1 ? 10 : query.getPageSize();
        pageSize = Math.min(pageSize, 500);

        LambdaQueryWrapper<Tag> wrapper = new LambdaQueryWrapper<>();
        wrapper.eq(Tag::getUserId, userId);
        wrapper.like(StringUtils.hasText(query.getName()), Tag::getName, query.getName());
        wrapper.orderByDesc(Tag::getCreateTime);

        Page<Tag> result = this.page(new Page<>(pageNum, pageSize), wrapper);
        return PageResult.from(result, result.getRecords().stream().map(TagVO::from).toList());
    }

    /** 同一用户下是否已存在同名标签 */
    private boolean existsByName(Long userId, String name) {
        return lambdaQuery().eq(Tag::getUserId, userId).eq(Tag::getName, name).count() > 0;
    }

    /** 校验标签归属当前用户，返回标签实体 */
    private Tag getOwnedTag(Long userId, Long id) {
        Tag tag = getById(id);
        if (tag == null) {
            throw new BusinessException(ResultCode.NOT_FOUND, "标签不存在");
        }
        if (!tag.getUserId().equals(userId)) {
            throw new BusinessException(ResultCode.FORBIDDEN, "无权操作该标签");
        }
        return tag;
    }
}
