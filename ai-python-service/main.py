"""兼容入口：保留 ``uvicorn main:app`` 启动方式。

实际应用定义在 app/main.py，推荐统一使用 ``uvicorn app.main:app --reload``。
"""
from app.main import app  # noqa: F401
