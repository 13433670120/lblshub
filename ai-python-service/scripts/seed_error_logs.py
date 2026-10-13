"""报错归档库冷启动种子脚本。

灌入若干典型报错案例（含异常类型 error_type / 指纹 / 根因 / 解决方案），让 code-analysis
一上来就能检索到历史、体现「高频统计」效果。其中两条 NPE 使用相同 error_type，
演示「同类错误归并 + count 累加」。error_type 用正则可提取的英文类名，保证与生产归档归并键一致。

运行（在 ai-python-service 目录下，使用 ai_log311 环境）：
    conda run -n ai_log311 python scripts/seed_error_logs.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# 保证 `app` 包可被导入（脚本运行时 sys.path[0] 是 scripts/，非项目根）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.retrieval.error_store import get_error_log_store

# 典型报错案例：error_type / fingerprint / root_cause / solution / 报错特征文本
# error_type 用正则可提取的英文类名（与生产归档的归并键一致）；fingerprint 仅作展示描述
# 注意前两条 NPE 的 error_type 相同，用于演示「不同报错 → 同一 error_type → count 累加」
SEED_ERRORS = [
    {
        "error_type": "NullPointerException",
        "fingerprint": "空指针：对象未判空",
        "root_cause": "对象为 null 时未判空，直接调用其方法",
        "solution": "调用前判空或用 Optional 兜底，明确对象来源",
        "code": "java.lang.NullPointerException\n    at UserService.login(UserService.java:42)",
    },
    {
        "error_type": "NullPointerException",
        "fingerprint": "空指针：对象未判空",
        "root_cause": "从 Map 取值后未判空直接使用",
        "solution": "取值后判空，或用 getOrDefault 兜底",
        "code": "java.lang.NullPointerException\n    at OrderService.calc(OrderService.java:88)",
    },
    {
        "error_type": "SocketTimeoutException",
        "fingerprint": "超时：外部调用响应超时",
        "root_cause": "外部接口未设超时，请求阻塞导致超时",
        "solution": "给外部调用设超时与熔断，异步化非核心调用",
        "code": "SocketTimeoutException: Read timed out\n    at HttpURLConnection.getInputStream(...)",
    },
    {
        "error_type": "IllegalArgumentException",
        "fingerprint": "参数错误：入参非法",
        "root_cause": "入参未校验，非法值传入下游导致异常",
        "solution": "入参加校验注解，边界值单测覆盖",
        "code": "IllegalArgumentException: pageNum must be positive",
    },
    {
        "error_type": "SQLSyntaxErrorException",
        "fingerprint": "SQL 语法错误：字段不存在",
        "root_cause": "SQL 字段名与表结构不一致或拼写错误",
        "solution": "核对表结构，用 MyBatis 日志打印实际执行 SQL",
        "code": "SQLSyntaxErrorException: Unknown column 'user_nam' in 'field list'",
    },
]


def main() -> None:
    store = get_error_log_store()
    store.reset()  # 幂等：先清空再灌，重复运行得到一致结果
    for e in SEED_ERRORS:
        result = store.archive(
            e["error_type"], e["fingerprint"], e["root_cause"], e["solution"], e["code"],
        )
        print(f"已归档 error_type={result['error_type']!r} count={result['count']}")

    print("\n高频错误统计：")
    for s in store.stats():
        print(f"  {s['error_type']}: {s['count']} 次")
    print("\n种子灌入完成")


if __name__ == "__main__":
    main()
