"""知识库入库 / 删除接口的请求 / 响应模型（阶段四第 2 轮 B）。

- ``LogIngestRequest``：日志入库请求（写日志库 ``dev_log_knowledge``）。
- ``IngestResponse``：入库响应（返回实际写入的分块数）。
"""
from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class LogIngestRequest(BaseModel):
    """日志入库请求。

    ``log_id`` 即删除定位字段 ``source_id``；``timestamp`` 为 epoch 秒（Java 侧把 create_time 转换后传入）。
    """

    log_id: int = Field(..., description="业务库 dev_log 主键（删除定位字段 source_id）", example=1)
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = Field(default="", description="日志标题", example="完成用户模块开发")
    content: Annotated[str, StringConstraints(strip_whitespace=True)] = Field(default="", description="日志正文", example="今天完成了用户注册、登录与 JWT 鉴权联调……")
    log_type: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32)] = Field(default="", description="日志类型：学习/开发/问题", example="开发")
    tags: list[str] = Field(default_factory=list, description="标签名列表（多标签按标签冗余入库）", example=["java", "springboot"])
    timestamp: int = Field(..., description="创建时间戳（epoch 秒）", example=1750000000)


class IngestResponse(BaseModel):
    """入库响应。"""

    chunk_count: int = Field(..., description="实际写入的分块数", example=5)
