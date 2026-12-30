---
name: agent-dispatch
description: 总控动态派活路由规则（省钱版）。frontend/control 或 backend/control 默认统一使用 Codex GPT-6.3-Astra（low）担任总控，并统筹 dev/review/verify；只有负责人明确批准时才启用 Antigravity 或 Claude/DeepSeek 等计费模型。
---

# 总控派活路由（默认统一 Codex·省钱模式）

> 适用角色：`frontend/control`、`backend/control`（均由 Codex `gpt-6.3-astra` low 担任总控）。

总原则：**默认全部用 Codex（GPT-6.3-Astra low），控制成本**。GPT 订阅额度每日重置，常规任务直接使用 Codex；不主动调用 Antigravity（Gemini）或 Claude（DeepSeek）等计费模型，除非负责人明确要求切换或批准。

## 路由判据

| 工作区 | 默认执行 Agent | 模型/档位 | 职责 |
|---|---|---|---|
| `*/control` | `codex` | gpt-6.3-astra (low) | 总控：拆单、定验收口径、派活、协调合并、维护进度板 |
| `*/dev` | `codex` | gpt-6.3-astra (low) | 实现功能、修 Bug、自跑测试 |
| `*/review` | `codex` | gpt-6.3-astra (low) | 只读审查 diff，输出阻塞/建议/可忽略三级清单 |
| `*/verify` | `codex` | gpt-6.3-astra (low) | 只读独立验收，实跑测试/构建/浏览器/变异验证并给出原始证据 |

## 派发前复杂度评判（省 Token 必做）
1. 总控拆单时先标 `简单 / 普通 / 复杂` 并写一句理由；
2. **简单任务**（单文件/文档/学习卡/文案/样式微调、无契约变化）：用**最便宜的可用模型**（按负责人当前成本策略，可启用 Claude/DeepSeek 或额度更充裕的模型），只派 1 个 worker，复用现有对应 dev 工位/分支，**不新建分支/worktree、不拆 review/verify 多工位**，control 抽检即可；
3. **普通任务**：Codex `gpt-6.3-astra` low，走 dev + verify（合并 review 抽查）；
4. **复杂任务**：才申请提档并走完整 dev+review+verify；
5. **不复述目标**：任务书只写一次一句话目标 + 边界 + 验收 + 引用路径；后续工位只引用进度板/文件，不每站重复转述用户原话或整段需求。

## 省 Token 派单与验收规范
1. **上下文重置**：每个新任务/批次派发时，要求执行工位重置上下文或新开会话，只读 `AGENTS.md` 和当前进度文件，不沿用数百条历史的长会话；
2. **短任务书模板**：总控派单统一写 `目标 / 可改文件边界 / 验收标准 / 参考文件路径`，禁止粘贴大段文档全文或历史对话；
3. **分级流水线**：纯文档/学习卡/文案 → 1 个 dev + control 抽检（跳过独立 review/verify）；普通功能/小修 → dev + verify（verify 合并 review 抽查）；高风险/跨模块/契约改动 → dev + review + verify 完整闭环；一次只派一个主目标，小改动合并成批，阻塞打回不超过 2 轮；
4. **汇报控量**：命令用 `pytest -q`/`git diff --stat`/`tail/head`，完整日志写文件；汇报固定 `PASS/FAIL + 改动文件 + 证据路径/关键命令 + 残余风险`（≤10 行），长报告落盘共享，不反复全文转发；
5. **会话清理**：闲置/重复旧会话及时关闭，存档以仓库文件为准；默认 Codex `gpt-6.3-astra` low，复杂任务才向负责人申请提档。
6. **并发与额度预算**：同一时间只允许一条线一个主目标在跑，前后端/两个项目不并行开工（负责人明确批准除外）；周额度日均消耗目标 ≤9%，单日读数超过 10% 立即暂停非 P0 任务并报告负责人；每晚 RSI 等后台自动化默认停用（恢复需负责人批准）；单个 chat 超过 100 条消息或任务完成即换新会话，批次开始前关闭闲置/重复旧会话。

## 升级与例外
1. 默认所有工位统一 Codex `gpt-6.3-astra` low；确有复杂架构/疑难根因时先由总控拆解，必要时向负责人申请批准后再改用 Antigravity 或高推理档；
2. 简单任务按「派发前复杂度评判」可调用最便宜的可用模型；除此之外不主动启用 Claude/DeepSeek 等额外会话，除非负责人明确指派；
3. 无论由谁实现，完成后一律走独立的 `review` 与 `verify` 验收闭环，不采信实现方自述。
