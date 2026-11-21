"""知识库入库 / 删除接口的请求 / 响应模型（阶段四第 2 轮 B / C）。

- ``LogIngestRequest``：日志入库请求（写日志库 ``dev_log_knowledge``）。
- ``FileIngestRequest``：文档解析入库请求（写文档库 ``knowledge_doc``）。
- ``IngestResponse``：入库响应（返回实际写入的分块数）。
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints


class LogIngestRequest(BaseModel):
    """日志入库请求。

    ``log_id`` 即删除定位字段 ``source_id``；``timestamp`` 为 epoch 秒（Java 侧把 create_time 转换后传入）。
    """

    log_id: int = Field(..., description="业务库 dev_log 主键（删除定位字段 source_id）", example=1)
    user_id: int = Field(..., description="数据归属用户 id（向量库 userId 隔离维度）", example=1)
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = Field(default="", description="日志标题", example="完成用户模块开发")
    content: Annotated[str, StringConstraints(strip_whitespace=True)] = Field(default="", description="日志正文", example="今天完成了用户注册、登录与 JWT 鉴权联调……")
    log_type: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32)] = Field(default="", description="日志类型：学习/开发/问题", example="开发")
    tags: list[str] = Field(default_factory=list, description="标签名列表（多标签按标签冗余入库）", example=["java", "springboot"])
    timestamp: int = Field(..., description="创建时间戳（epoch 秒）", example=1750000000)


class FileIngestRequest(BaseModel):
    """文档解析入库请求（写文档库 ``knowledge_doc``）。

    - ``doc_id`` 即删除定位字段 ``source_id``。
    - ``file_path`` 为**绝对路径**（Java 侧把 baseDir 解析出的绝对路径与相对文件名拼接后传入，Python 侧直接读、不做路径拼接）。
    - ``timestamp`` 为 epoch 秒（上传时间，Java 侧把 create_time 转换后传入），写入 metadata 供知识库问答按时间过滤。
    """

    doc_id: int = Field(..., description="业务库 knowledge_file 主键（删除定位字段 source_id）", example=5)
    user_id: int = Field(..., description="数据归属用户 id（向量库 userId 隔离维度）", example=1)
    file_path: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(..., description="物理文件绝对路径", example="D:/devlog/upload/2026/09/28/3f2c8a1b.pdf")
    file_type: Literal["pdf", "docx", "md", "txt"] = Field(..., description="文件类型（扩展名）", example="pdf")
    category: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=64)] = Field(default=None, description="文档分类（可选）", example="后端")
    timestamp: int = Field(..., description="上传时间戳（epoch 秒）", example=1750000000)


class IngestResponse(BaseModel):
    """入库响应。"""

    chunk_count: int = Field(..., description="实际写入的分块数", example=5)


class RebuildResponse(BaseModel):
    """清空知识库（重建索引前置步骤）响应。

    阶段四第 5 轮：Python 只负责「清空 + 刷新 BM25」，真正的全量重放由 Java
    逐条调 ``ingest-log`` / ``ingest-file`` 完成，故这里只回清空的分块数。
    """

    deleted_count: int = Field(..., description="清空的分块数（清空前 collection 的 count）", example=20)
