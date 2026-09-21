package com.devlog.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.baomidou.mybatisplus.extension.service.impl.ServiceImpl;
import com.devlog.common.ResultCode;
import com.devlog.dto.DevLogQueryDTO;
import com.devlog.dto.DevLogSaveDTO;
import com.devlog.entity.DevLog;
import com.devlog.entity.DevLogTag;
import com.devlog.entity.Tag;
import com.devlog.exception.BusinessException;
import com.devlog.mapper.DevLogMapper;
import com.devlog.mapper.DevLogTagMapper;
import com.devlog.mapper.TagMapper;
import com.devlog.service.DevLogService;
import com.devlog.vo.DevLogVO;
import com.devlog.vo.PageResult;
import com.devlog.vo.TagVO;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.StringUtils;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

/**
 * 开发日志服务实现。
 */
@Service
@RequiredArgsConstructor
public class DevLogServiceImpl extends ServiceImpl<DevLogMapper, DevLog> implements DevLogService {

    private final DevLogTagMapper devLogTagMapper;
    private final TagMapper tagMapper;

    @Override
    @Transactional(rollbackFor = Exception.class)
    public DevLogVO create(Long userId, DevLogSaveDTO dto) {
        DevLog log = new DevLog();
        log.setUserId(userId);
        log.setTitle(dto.getTitle());
        log.setContent(dto.getContent());
        log.setType(dto.getType());
        // 状态不传默认草稿
        log.setStatus(StringUtils.hasText(dto.getStatus()) ? dto.getStatus() : DevLog.STATUS_DRAFT);
        save(log);
        saveRelations(log.getId(), userId, dto.getTagIds());
        return buildVO(log);
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public DevLogVO update(Long userId, Long id, DevLogSaveDTO dto) {
        DevLog log = getOwnedLog(userId, id);
        log.setTitle(dto.getTitle());
        log.setContent(dto.getContent());
        log.setType(dto.getType());
        if (StringUtils.hasText(dto.getStatus())) {
            log.setStatus(dto.getStatus());
        }
        updateById(log);
        // 重建关联：先逻辑删除旧关联，再按最新标签列表重插
        devLogTagMapper.delete(new LambdaQueryWrapper<DevLogTag>().eq(DevLogTag::getLogId, log.getId()));
        saveRelations(log.getId(), userId, dto.getTagIds());
        return buildVO(log);
    }

    @Override
    @Transactional(rollbackFor = Exception.class)
    public void delete(Long userId, Long id) {
        DevLog log = getOwnedLog(userId, id);
        removeById(log.getId());
        // 同步逻辑删除该日志的标签关联，避免残留
        devLogTagMapper.delete(new LambdaQueryWrapper<DevLogTag>().eq(DevLogTag::getLogId, log.getId()));
    }

    @Override
    public DevLogVO getDetail(Long userId, Long id) {
        return buildVO(getOwnedLog(userId, id));
    }

    @Override
    public PageResult<DevLogVO> page(Long userId, DevLogQueryDTO query) {
        long pageNum = query.getPageNum() == null || query.getPageNum() < 1 ? 1 : query.getPageNum();
        long pageSize = query.getPageSize() == null || query.getPageSize() < 1 ? 10 : query.getPageSize();
        pageSize = Math.min(pageSize, 500);

        LambdaQueryWrapper<DevLog> wrapper = new LambdaQueryWrapper<>();
        // 数据权限：只能查自己的日志
        wrapper.eq(DevLog::getUserId, userId);
        wrapper.eq(StringUtils.hasText(query.getType()), DevLog::getType, query.getType());
        wrapper.ge(query.getStartTime() != null, DevLog::getCreateTime, query.getStartTime());
        wrapper.le(query.getEndTime() != null, DevLog::getCreateTime, query.getEndTime());
        // 按标签筛选：子查询取含该标签的日志 id（apply 用 {0} 占位符做参数绑定，防 SQL 注入）
        if (query.getTagId() != null) {
            wrapper.apply("id IN (SELECT log_id FROM dev_log_tag WHERE tag_id = {0} AND deleted = 0)", query.getTagId());
        }
        wrapper.orderByDesc(DevLog::getCreateTime);

        Page<DevLog> result = this.page(new Page<>(pageNum, pageSize), wrapper);
        return PageResult.from(result, buildVOList(result.getRecords()));
    }

    /** 校验日志归属当前用户，返回日志实体 */
    private DevLog getOwnedLog(Long userId, Long id) {
        DevLog log = getById(id);
        if (log == null) {
            throw new BusinessException(ResultCode.NOT_FOUND, "日志不存在");
        }
        if (!log.getUserId().equals(userId)) {
            throw new BusinessException(ResultCode.FORBIDDEN, "无权操作该日志");
        }
        return log;
    }

    /** 校验标签存在且归属当前用户，批量插入关联记录 */
    private void saveRelations(Long logId, Long userId, List<Long> tagIds) {
        if (tagIds == null || tagIds.isEmpty()) {
            return;
        }
        List<Long> distinct = tagIds.stream().distinct().toList();
        List<Tag> tags = tagMapper.selectBatchIds(distinct);
        if (tags.size() != distinct.size()) {
            throw new BusinessException(ResultCode.PARAM_ERROR, "存在不存在的标签");
        }
        for (Tag tag : tags) {
            if (!tag.getUserId().equals(userId)) {
                throw new BusinessException(ResultCode.FORBIDDEN, "不能关联他人的标签");
            }
        }
        for (Long tagId : distinct) {
            DevLogTag relation = new DevLogTag();
            relation.setLogId(logId);
            relation.setTagId(tagId);
            devLogTagMapper.insert(relation);
        }
    }

    /** 查询单条日志的标签列表（用于详情） */
    private List<TagVO> getTagsByLogId(Long logId) {
        List<DevLogTag> relations = devLogTagMapper.selectList(
                new LambdaQueryWrapper<DevLogTag>().eq(DevLogTag::getLogId, logId));
        if (relations.isEmpty()) {
            return Collections.emptyList();
        }
        List<Long> tagIds = relations.stream().map(DevLogTag::getTagId).distinct().toList();
        // selectBatchIds 已做逻辑删除过滤，已删除标签不会出现
        return tagMapper.selectBatchIds(tagIds).stream().map(TagVO::from).toList();
    }

    /** 构造单条 VO（含标签） */
    private DevLogVO buildVO(DevLog log) {
        DevLogVO vo = DevLogVO.from(log);
        vo.setTags(getTagsByLogId(log.getId()));
        return vo;
    }

    /** 批量构造 VO（含标签），一次查出全部关联避免 N+1 */
    private List<DevLogVO> buildVOList(List<DevLog> logs) {
        if (logs == null || logs.isEmpty()) {
            return Collections.emptyList();
        }
        List<Long> logIds = logs.stream().map(DevLog::getId).toList();
        List<DevLogTag> relations = devLogTagMapper.selectList(
                new LambdaQueryWrapper<DevLogTag>().in(DevLogTag::getLogId, logIds));
        Map<Long, Tag> tagMap = Collections.emptyMap();
        if (!relations.isEmpty()) {
            List<Long> tagIds = relations.stream().map(DevLogTag::getTagId).distinct().toList();
            tagMap = tagMapper.selectBatchIds(tagIds).stream()
                    .collect(Collectors.toMap(Tag::getId, t -> t));
        }
        // 组装 logId -> 标签列表 映射
        Map<Long, List<TagVO>> logTagMap = new HashMap<>();
        for (DevLogTag relation : relations) {
            Tag tag = tagMap.get(relation.getTagId());
            if (tag != null) {
                logTagMap.computeIfAbsent(relation.getLogId(), k -> new ArrayList<>())
                        .add(TagVO.from(tag));
            }
        }
        List<DevLogVO> vos = new ArrayList<>(logs.size());
        for (DevLog log : logs) {
            DevLogVO vo = DevLogVO.from(log);
            vo.setTags(logTagMap.getOrDefault(log.getId(), Collections.emptyList()));
            vos.add(vo);
        }
        return vos;
    }
}
