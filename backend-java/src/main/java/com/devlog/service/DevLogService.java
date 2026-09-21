package com.devlog.service;

import com.baomidou.mybatisplus.extension.service.IService;
import com.devlog.dto.DevLogQueryDTO;
import com.devlog.dto.DevLogSaveDTO;
import com.devlog.entity.DevLog;
import com.devlog.vo.DevLogVO;
import com.devlog.vo.PageResult;

/**
 * 开发日志服务接口：日志增删改查、分页筛选、标签关联维护。
 */
public interface DevLogService extends IService<DevLog> {

    /** 新增日志，并同步维护标签关联 */
    DevLogVO create(Long userId, DevLogSaveDTO dto);

    /** 修改日志，并重建标签关联 */
    DevLogVO update(Long userId, Long id, DevLogSaveDTO dto);

    /** 删除日志（逻辑删除），并同步删除标签关联 */
    void delete(Long userId, Long id);

    /** 按 id 查询日志详情（含标签列表） */
    DevLogVO getDetail(Long userId, Long id);

    /** 分页查询，支持类型/标签/时间范围筛选 */
    PageResult<DevLogVO> page(Long userId, DevLogQueryDTO query);
}
