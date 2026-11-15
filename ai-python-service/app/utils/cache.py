"""Redis 结果缓存（第 7 轮工程治理 - 稳定性）。

热点问题结果缓存：相同请求（同 chat_type + 同输入 + 同检索过滤 + 同配置指纹）
第二次进来直接返回缓存结果，跳过检索 + LLM，降低 API 成本与响应延迟。

设计要点：

- 缓存的是「最终结果」（含引用溯源 citations / 结构化 meta / 历史报错 related_errors），
  命中即整体跳过，收益最大（既省 LLM token 也省本地检索耗时）。
- key 由 chat_type + 请求参数 + 配置指纹（模型 / 温度 / max_tokens / Prompt 模板 / 检索开关 /
  报错库开关）做 md5 摘要，改 config.yaml 热加载后这些值变化 -> key 自动变化 -> 旧缓存自然失效，不会错配。
- Redis 不可用（未启动 / 连接失败）时静默降级为「直连」：get 返回 None（视为未命中）、
  set 跳过，服务不因缓存故障而 500（缓存是加速手段，不是正确性依赖）。
- 只缓存非流式接口结果；SSE 流式逐 token 输出，缓存需整体缓冲违背流式初衷，故不缓存流式。

用法：
    from app.utils import cache

    key = cache.build_key("knowledge_qa", {"query": query, "tags": tags})
    c = cache.get_result_cache()          # None 表示缓存被禁用
    result = cache.cached_or_compute(c, key, compute, from_dict)
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import asdict
from typing import Any, Callable

from app.config import get_settings
from app.utils import fallback

logger = logging.getLogger(__name__)


def build_key(chat_type: str, params: dict[str, Any]) -> str:
    """构造缓存 key：chat_type + 请求参数 + 配置指纹，md5 摘要后带前缀返回。

    配置指纹折叠「会影响输出」的配置：llm 的 model/temperature/max_tokens、Prompt 模板、
    检索参数（retrieval）、报错库参数（error_log）、向量库（chroma）、本地模型（models）。
    retrieval / error_log / prompts / chroma / models 整体 model_dump 入指纹（均无敏感字段，
    永不再漏字段），llm 只手写影响输出的三项（不整块，避免 api_key 进入签名）。这些值随
    config.yaml 热加载变化时 key 自动变化，从而避免返回旧配置（含旧 Prompt / 旧检索参数 /
    旧向量库 / 旧模型）下生成、或检索参数错配的过期结果。
    """
    cfg = get_settings()
    signature = {
        "chat_type": chat_type,
        "params": params,
        "config": {
            # llm 只手写影响输出的三项；不整块 model_dump()，避免 api_key 进入指纹签名
            "llm": {
                "model": cfg.llm.model,
                "temperature": cfg.llm.temperature,
                "max_tokens": cfg.llm.max_tokens,
            },
            # Prompt 模板整体入指纹：热改任何 prompt 后旧缓存自然失效，不与第 6 轮热加载冲突
            "prompts": cfg.prompts.model_dump(),
            # 检索 / 报错库参数整块入指纹（均无敏感字段）：改 recall_top_n / chunk_size /
            # bm25_weight / vector_weight / rrf_k / enable_vector / summary_query 等任一
            # 影响检索输出的参数，key 都会变，避免「调参却命中旧配置结果」
            "retrieval": cfg.retrieval.model_dump(),
            "error_log": cfg.error_log.model_dump(),
            # 向量库 / 模型配置整块入指纹：换 collection（检索别的库）或换 embedding/reranker
            # 模型（向量语义全变）时，key 变化，避免命中旧库 / 旧模型检索的缓存
            "chroma": cfg.chroma.model_dump(),
            "models": cfg.models.model_dump(),
        },
    }
    # sort_keys 保证 dict 键顺序不影响 key；default=str 兜底非 JSON 原生类型（如 None/枚举）
    raw = json.dumps(signature, sort_keys=True, ensure_ascii=False, default=str)
    digest = hashlib.md5(raw.encode("utf-8")).hexdigest()
    return f"{cfg.cache.key_prefix}:{chat_type}:{digest}"


class ResultCache:
    """Redis 结果缓存封装（懒连接 + 故障降级）。

    连接在首次使用时才建立（惰性，避免启动即依赖 Redis）；连接失败时标记不可用，
    后续请求直接跳过缓存（fail-open），不会为每次请求反复重连 / ping 刷屏。
    """

    def __init__(self) -> None:
        self._client: redis.Redis | None = None
        self._url: str | None = None
        self._unavailable = False

    def _conn(self) -> redis.Redis | None:
        """返回可用的 Redis 连接；不可用返回 None（调用方按「未命中 / 跳过」处理）。"""
        if self._unavailable:
            return None
        url = get_settings().cache.url
        if self._client is not None and self._url == url:
            return self._client
        # redis 包惰性导入：即便环境缺 redis 包、且 cache.enabled=false，服务 import 也不受影响
        # （配合模块级 `from __future__ import annotations`，下方类型标注不会在运行期求值）。
        import redis

        try:
            client = redis.Redis.from_url(
                url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            client.ping()
            self._client = client
            self._url = url
            return client
        except Exception as exc:  # noqa: BLE001 - 缓存故障降级，不向上抛
            logger.warning("Redis 不可用，结果缓存降级为直连：%s", exc)
            self._unavailable = True
            self._client = None
            return None

    def get(self, key: str) -> dict[str, Any] | None:
        """读缓存：命中返回反序列化 dict，未命中 / 读取异常返回 None。"""
        conn = self._conn()
        if conn is None:
            return None
        try:
            raw = conn.get(key)
            return json.loads(raw) if raw else None
        except Exception as exc:  # noqa: BLE001
            logger.warning("Redis 读取失败：%s", exc)
            return None

    def set(self, key: str, value: dict[str, Any]) -> None:
        """写缓存（带 TTL），故障时静默跳过（写失败不影响主流程返回）。"""
        conn = self._conn()
        if conn is None:
            return
        try:
            conn.set(key, json.dumps(value, ensure_ascii=False, default=str), ex=get_settings().cache.ttl)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Redis 写入失败：%s", exc)


_cache_instance: ResultCache | None = None


def get_result_cache() -> ResultCache | None:
    """返回全局唯一 ResultCache；配置 ``cache.enabled=false`` 时返回 None（调用方据此跳过缓存）。"""
    global _cache_instance
    if not get_settings().cache.enabled:
        return None
    if _cache_instance is None:
        _cache_instance = ResultCache()
    return _cache_instance


def cached_or_compute(
    cache: ResultCache | None,
    key: str,
    compute: Callable[[], Any],
    from_dict: Callable[[dict], Any],
):
    """命中缓存直接返回；否则 ``compute()`` 出数据类结果、序列化写缓存并返回。

    参数：
        cache: ``get_result_cache()`` 的结果，None 表示缓存禁用，此时等价于直接 ``compute()``。
        key: ``build_key()`` 生成的缓存 key。
        compute: 无参闭包，产出最终结果数据类（dataclass）。
        from_dict: 把缓存里的 dict 还原为数据类的函数（通常 ``lambda d: XxxResult(**d)``）。

    缓存值统一用 ``dataclasses.asdict`` 序列化，与数据类字段一一对应，还原无歧义。

    降级不缓存：compute 内部若发生 LLM 降级（兜底提示 / 检索结果兜底），跳过写缓存，
    避免把「AI 暂不可用」的兜底结果缓存 TTL 时长，导致 LLM 恢复后仍返回旧兜底。
    """
    if cache is not None:
        cached = cache.get(key)
        if cached is not None:
            try:
                return from_dict(cached)
            except Exception as exc:  # noqa: BLE001 - 缓存结构不匹配（如升级后数据类字段变了）视为未命中，落到 compute 重算
                logger.warning("缓存反序列化失败，视为未命中 key=%s：%s", key, exc)
    fallback.reset_degraded()
    result = compute()
    if cache is not None and not fallback.is_degraded():
        cache.set(key, asdict(result))
    return result


def cached_str(cache: ResultCache | None, key: str, compute: Callable[[], str]) -> str:
    """缓存「纯文本结果」的便捷封装（生成类链路 log_generate / api_doc 返回 str 用）。

    文本结果包成 ``{"content": text}`` 落缓存，与其它数据类结果统一走 dict 存储；
    cache 为 None 时等价于直接 ``compute()``。降级结果同样跳过写缓存。
    """
    if cache is not None:
        cached = cache.get(key)
        if cached is not None:
            try:
                text = cached.get("content")
                if text:
                    return text
            except Exception as exc:  # noqa: BLE001 - 缓存结构不匹配视为未命中，落到 compute 重算
                logger.warning("缓存反序列化失败，视为未命中 key=%s：%s", key, exc)
    fallback.reset_degraded()
    text = compute()
    if cache is not None and not fallback.is_degraded():
        cache.set(key, {"content": text})
    return text
