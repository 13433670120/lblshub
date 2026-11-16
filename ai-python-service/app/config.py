"""配置中心。

职责：统一加载两份配置并合并为单一 Settings 对象，业务代码一律通过
``get_settings()`` 读取，禁止在业务代码中硬编码密钥或参数（遵守 CLAUDE.md 第 5 条）。

- ``.env``（敏感 / 环境相关）：由 pydantic-settings 的 BaseSettings 加载，
  承载 LLM_API_KEY / LLM_BASE_URL / CHROMA_DB_PATH / 服务 host/port 等。
- ``config.yaml``（结构化非敏感参数）：LLM 模型参数、检索参数、本地模型路径等，
  纳入 Git 版本管理，便于第 6 轮「改配置不重启」的调优闭环。

优先级：环境变量 / .env  >  config.yaml  >  代码内置默认值
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# 路径基准：app/config.py -> app/ -> ai-python-service/
BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
CONFIG_YAML_PATH = PROJECT_DIR / "config.yaml"
ENV_FILE_PATH = PROJECT_DIR / ".env"


class LLMSettings(BaseModel):
    """LLM 供应商参数（OpenAI 兼容协议，可切换 DeepSeek / Claude 等）。"""

    base_url: str = "https://api.deepseek.com"
    api_key: str = ""          # 仅来自 .env，绝不写入 config.yaml
    model: str = "deepseek-chat"
    temperature: float = 0.7
    max_tokens: int = 2048
    timeout: float = 60.0


class ChromaSettings(BaseModel):
    """ChromaDB 向量库参数。"""

    persist_dir: str = "./chroma_db"
    collection_name: str = "dev_log_knowledge"       # 日志库（复盘总结检索源）
    doc_collection_name: str = "knowledge_doc"        # 知识文档库（知识库问答检索源）


class RetrievalSettings(BaseModel):
    """检索链路参数（第 3 轮混合检索 + RRF 融合 + 重排使用）。"""

    top_k: int = 5
    recall_top_n: int = 30
    rerank_top_n: int = 5
    chunk_size: int = 500
    chunk_overlap: int = 50
    bm25_weight: float = 0.15
    vector_weight: float = 0.5
    rrf_k: int = 60
    # 各环节开关：默认全开（混合检索 + 重排）；第 5 轮评估据此逐项对比
    enable_vector: bool = True
    enable_bm25: bool = True
    enable_rerank: bool = True
    # 复盘总结（第 4A 轮）：关闭重排、放宽返回条数以追求时间范围覆盖
    summary_top_k: int = 20
    summary_query: str = "开发日志 技术总结 问题复盘 学习笔记"


class PromptSettings(BaseModel):
    """5 条功能链路的 Prompt 模板（第 4A 轮，全部外置到 config.yaml，禁止硬编码）。

    模板占位符用 ``{key}`` 表示，由 ``app.core.prompts.render_prompt`` 替换；
    模板中其余花括号（如 JSON / 代码示例里的 {}）原样保留，不会被误替换。
    """

    knowledge_qa_system: str = ""
    knowledge_qa_user: str = ""
    summary_system: str = ""
    summary_user: str = ""
    log_generate_system: str = ""
    log_generate_user: str = ""
    code_analysis_system: str = ""
    code_analysis_user: str = ""
    error_extract_system: str = ""
    error_extract_user: str = ""
    api_doc_system: str = ""
    api_doc_user: str = ""
    # 意图分类（第 4B 轮）：统一入口未显式指定 chatType 时，用 LLM 分类 5 类意图
    intent_classify_system: str = ""
    intent_classify_user: str = ""


class ErrorLogSettings(BaseModel):
    """报错归档库参数（code-analysis 检索增强使用）。

    独立于知识库的 ChromaDB collection，按「异常类型 error_type」合并同类报错并累计出现次数，
    是 code-analysis「高频统计 + 自增强」的数据底座。
    """

    collection_name: str = "code_error_log"
    top_k: int = 3
    # 是否启用历史检索；false 时 code-analysis 退化为纯 LLM，供评估对比「纯LLM vs 检索增强」
    enable_history: bool = True


class RouterSettings(BaseModel):
    """意图路由参数（第 4B 轮，统一入口 /api/ai/chat 使用）。

    LLM 分类 5 类意图时用低温，追求分类稳定；分类解析失败时回退到兜底链路
    （默认 knowledge_qa，即核心 RAG 问答，最安全的默认）。
    """

    temperature: float = 0.0
    fallback_type: str = "knowledge_qa"


class ModelSettings(BaseModel):
    """本地 Embedding / Rerank 模型路径与加载参数（第 2 轮使用）。"""

    embedding_model_name: str = "BAAI/bge-m3"
    embedding_model_path: str = "D:/Python/models/bge-m3"
    reranker_model_name: str = "BAAI/bge-reranker-v2-m3"
    reranker_model_path: str = "D:/Python/models/bge-reranker-v2-m3"
    device: str = "cuda"
    dtype: str = "fp16"


class ServiceSettings(BaseModel):
    """服务运行参数。"""

    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"


class CacheSettings(BaseModel):
    """Redis 结果缓存参数（第 7 轮工程治理，热点问题降本提速）。

    - ``url`` 属环境相关，默认走 ``redis://localhost:6379/0``，可被 .env 的 ``REDIS_URL`` 覆盖；
    - ``enabled`` / ``ttl`` / ``key_prefix`` 属非敏感结构化参数，写入 config.yaml。
    """

    enabled: bool = True
    url: str = "redis://localhost:6379/0"
    ttl: int = 3600                      # 缓存有效期（秒），超时自动失效
    key_prefix: str = "ai:cache"         # Redis key 前缀，与其他数据隔离


class FallbackSettings(BaseModel):
    """LLM 降级参数（第 7 轮工程治理，LLM 超时 / 报错自动降级不抛 500）。

    各类链路的兜底话术外置到 config.yaml，保持「配置化」一致性，禁止硬编码在代码里。
    """

    enabled: bool = True
    retrieval_note: str = "AI 服务暂时不可用，以下为检索到的相关片段，供参考："
    generation_note: str = "AI 服务暂时不可用，无法生成内容，请稍后重试。"
    analysis_note: str = "AI 服务暂时不可用，无法完成代码分析，请稍后重试。"
    stream_note: str = "（AI 服务中断，请稍后重试。）"


class CircuitBreakerSettings(BaseModel):
    """LLM 熔断参数（连续失败短路，避免 LLM 整体故障时每个请求白等 timeout）。

    与 cache 的 fail-open（连接失败短路）对称，补齐「缓存熔断 + LLM 熔断 + 降级」的稳定性闭环。
    """

    enabled: bool = True
    failure_threshold: int = 3       # 连续失败 N 次打开熔断
    cooldown_seconds: float = 30.0   # 熔断冷却时间，之后半开放一个探测请求验证恢复


class Settings(BaseModel):
    """顶层配置聚合，业务代码统一通过 get_settings() 访问。

    各子配置均带 default_factory：config.yaml 或 .env 缺失某项时，
    回退到子配置内置默认值，避免启动即抛 ValidationError。
    """

    llm: LLMSettings = Field(default_factory=LLMSettings)
    chroma: ChromaSettings = Field(default_factory=ChromaSettings)
    retrieval: RetrievalSettings = Field(default_factory=RetrievalSettings)
    prompts: PromptSettings = Field(default_factory=PromptSettings)
    error_log: ErrorLogSettings = Field(default_factory=ErrorLogSettings)
    router: RouterSettings = Field(default_factory=RouterSettings)
    models: ModelSettings = Field(default_factory=ModelSettings)
    service: ServiceSettings = Field(default_factory=ServiceSettings)
    cache: CacheSettings = Field(default_factory=CacheSettings)
    fallback: FallbackSettings = Field(default_factory=FallbackSettings)
    circuit: CircuitBreakerSettings = Field(default_factory=CircuitBreakerSettings)


class _EnvSettings(BaseSettings):
    """从 .env / 环境变量读取的敏感与环境相关配置。

    字段为扁平 key（如 llm_api_key），加载后在 _env_overrides 阶段映射到嵌套结构。
    pydantic-settings 会同时读取 .env 文件与实际环境变量（后者优先）。
    """

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""
    chroma_db_path: str = ""
    redis_url: str = ""
    ai_service_host: str = ""
    ai_service_port: int | None = None


def _load_yaml() -> dict[str, Any]:
    """读取 config.yaml（不存在时返回空字典，走代码默认值）。"""
    if not CONFIG_YAML_PATH.exists():
        return {}
    with CONFIG_YAML_PATH.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _env_overrides(env: _EnvSettings) -> dict[str, Any]:
    """把扁平的 env 字段映射为嵌套结构，仅保留显式设置的项（空值不覆盖 yaml）。"""
    overrides: dict[str, Any] = {}

    llm: dict[str, Any] = {}
    if env.llm_api_key:
        llm["api_key"] = env.llm_api_key
    if env.llm_base_url:
        llm["base_url"] = env.llm_base_url
    if env.llm_model:
        llm["model"] = env.llm_model
    if llm:
        overrides["llm"] = llm

    if env.chroma_db_path:
        overrides["chroma"] = {"persist_dir": env.chroma_db_path}

    if env.redis_url:
        overrides["cache"] = {"url": env.redis_url}

    service: dict[str, Any] = {}
    if env.ai_service_host:
        service["host"] = env.ai_service_host
    if env.ai_service_port is not None:
        service["port"] = env.ai_service_port
    if service:
        overrides["service"] = service

    return overrides


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """递归合并字典，override 优先（嵌套字典逐层合并，其余整值替换）。"""
    result = dict(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


# 配置缓存：存 config.yaml 的 mtime_ns 与对应 Settings 对象。
# 不用 functools.lru_cache（那会永久缓存），改用 mtime 检测实现「改配置不重启」热加载。
_cache: dict[str, Any] = {"mtime": None, "settings": None}
# 重建 Settings 的互斥锁：并发请求在同一时刻检测到 mtime 变化时，只让一个线程重建，
# 其余线程拿到锁后二次检查发现已是最新，直接复用，避免重复解析 YAML（结果虽等价但浪费 IO）。
_cache_lock = threading.Lock()


def _config_mtime() -> int | None:
    """返回 config.yaml 的修改时间戳（纳秒），文件不存在返回 None。"""
    try:
        return CONFIG_YAML_PATH.stat().st_mtime_ns
    except OSError:
        return None


def get_settings() -> Settings:
    """读取并合并配置；config.yaml 的 mtime 变化时自动重载（改配置不重启）。

    每次调用只做一次 ``stat``（廉价）；仅在 mtime 变化时才重新解析 YAML + .env
    并重建 Settings 对象，平时直接返回缓存对象。因此业务代码每次调用
    ``get_settings()`` 都能拿到最新配置，检索 TopN / 重排数量 / Prompt 模板 /
    模型参数等改完 config.yaml 即时生效，无需重启服务。

    并发安全：采用双检锁——热路径（mtime 未变）不加锁直接返回缓存；仅在需要重建时
    才加锁，并在锁内二次检查，避免多个线程重复重建。
    """
    mtime = _config_mtime()
    if _cache.get("settings") is not None and _cache.get("mtime") == mtime:
        return _cache["settings"]

    with _cache_lock:
        if _cache.get("settings") is None or _cache.get("mtime") != mtime:
            yaml_data = _load_yaml()
            env = _EnvSettings()
            merged = _deep_merge(yaml_data, _env_overrides(env))
            _cache["settings"] = Settings(**merged)
            _cache["mtime"] = mtime
    return _cache["settings"]
