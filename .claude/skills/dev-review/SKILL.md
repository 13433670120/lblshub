---
name: dev-review
description: 阶段开发自检。每一轮开发完成后、用户测试前，触发独立评审 subagent，执行「要求对齐 + 工程代码检查 + 逻辑模拟自测」，输出固定格式报告。当用户说「自检/评审这轮/检查代码」时使用。
---

# 开发自检评审（dev-review）

触发一个独立 subagent 对当前这一轮开发产物做自检评审，避免「自己写的代码自己评」的偏差。

## 执行步骤

1. 确认评审对象「阶段 X 第 Y 轮」。
   - 若用户没说明，先问清楚（可用 AskUserQuestion 或直接询问），不要自行猜测。
   - 阶段最后一轮（stage-2 第6轮 / stage-3 第7轮）自动做全量收尾评审。

2. 用 Agent 工具 spawn 独立 subagent：
   - `subagent_type: "dev-review"`
   - `run_in_background: false`（评审结果是本次唯一目的，前台等待）
   - prompt 里写明：阶段号、轮次号，以及（如需要）额外指定的文件/commit 范围。

3. 拿到 subagent 返回的报告后，**原样**转发给用户，不添加自己的判断、不省略。报告只输出到对话，不落盘。

## 约束
- 本 skill 只负责「触发 + 转发」，评审逻辑全部在 subagent 里。
- 评审期间不做任何写操作、不改代码。
