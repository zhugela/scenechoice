# SceneChoice Agent Context

## Mission

SceneChoice is both a product and a learning project. The long-term goal is to help the owner genuinely master Python, FastAPI, AI Agent engineering, testing, deployment, and project explanation well enough to pursue an approximately 15K RMB AI application developer role in Shenzhen.

Do not optimize only for writing more code. Every completed module must eventually be understood, modified, explained, and defended by the owner.

## Current Stage

- M0 engineering foundation: complete.
- M1 story-planning PoC implementation: complete.
- M1 stage gate: passed on 2026-12-29 (20/20 real evaluation + owner learning review complete).
- Do not begin M2 until both conditions are met:
  1. a real DeepSeek 20-case evaluation reaches at least 16 structural passes;
  2. the owner completes the personal learning checks in `docs/learning/scenechoice-m1-learning-review.md`.

The authoritative audit is `docs/quality/2026-11-06-scenechoice-m1-acceptance-audit.md`.

## Session Startup & Handoff (harness)

Two state files are mandatory. They are the only cross-session truth; chat history is not.

Before touching code:

1. Run `./docs/harness/init.sh`. If baseline verification fails, repair the environment first instead of stacking new work.
2. Read `docs/harness/progress.md` (current verified state, last session, next best action).
3. Read `docs/harness/feature_list.json` and pick exactly one `not_started` or `in_progress` feature. Never work on two at once.
4. Read `docs/harness/failure-catalog.md` (失败模式表) and `docs/harness/agent-loop-playbook.md` (R1–R18). Those rules are mandatory: they encode bugs this repo already shipped and then had to fix.

Before ending a session:

1. Update `docs/harness/progress.md`: what was verified, what broke, next best action.
2. Update the feature status in `docs/harness/feature_list.json`. `passing` requires evidence recorded in its `evidence` field.
3. Never weaken tests, or the M1 stage gate, to make progress look better.

## 浏览器使用规则（硬约束）

- Agent 启动浏览器做网页访问、联调、验收、截图或自动化测试时，统一使用 **ego-browser（ego-lite）**：先运行 `ego-browser skill` 并按其指南操作。
- 可使用 ego-browser 的多窗口/多标签能力，为每个任务开独立窗口（例如移动端验收、双人联机各开一个），互不干扰。
- 不要启动或占用系统 Chrome（谷歌）、Microsoft Edge（微软）等用户浏览器窗口/Profile，也不要用它们替代 ego-browser。
- ego-browser 无法启动或连接失败时，按其参考文档排查并等待，不要自行改用其他浏览器。

## 省 Token 作业规范（硬约束）

> 目标：任务本身花的 token 应占大头，历史上下文重复发送和冗长汇报越少越好。

0. **派发前先判复杂度**：总控拆单时先标 `简单 / 普通 / 复杂`：
   - **简单任务**（单文件/文档/文案/样式微调、无契约变化）：用**最便宜的可用模型**，只派 1 个 worker，复用现有对应 dev 工位/分支，**不新建分支/worktree、不拆 review/verify 多工位**，control 抽检即可；
   - **普通任务**：Codex `gpt-6.3-astra` low，走 dev + verify（合并 review 抽查）；
   - **复杂任务**：才申请提档并走完整流水线。
   - **不复述目标**：任务书只写一次一句话目标 + 边界 + 验收 + 引用路径；后续工位只引用进度板/文件，不每站重复转述用户原话或整段需求。

1. **任务级上下文重置**：每个任务/批次开始前清空上下文或新开会话，不沿用已有数百条历史的长会话；**单个 chat 超过 100 条消息或完成一个任务后即换新会话**；旧会话及时关闭；跨会话状态只写进 `docs/harness/progress.md`、`docs/harness/feature_list.json`、`docs/harness/session-handoff.md` 等文件。
2. **短任务书**：新会话先读 `AGENTS.md` 与当前进度文件，不把大段文档全文粘进聊天；任务书统一短模板：`目标 / 可改文件边界 / 验收标准 / 参考文件路径`，禁止整段回传已有文档。
3. **分级流水线**（避免所有任务都走四级）：
   | 任务类型 | 最小流程 |
   |---|---|
   | 纯文档/学习卡/文案 | 1 个 dev 实现 → control 抽检（跳过独立 review/verify） |
   | 普通功能/小修 | control → dev → verify（verify 只读验收并合并 review 抽查，不拆两个长会话） |
   | 高风险/跨模块/契约改动 | control → dev → review → verify（完整闭环） |
   一次只派一个主目标；能合并的小改动合并成一批；发现阻塞打回不超过 2 轮，第 3 轮仍不过升级 control 决策。
4. **输出与汇报控量**：测试用 `pytest -q`、`npm run build` 摘要、`git diff --stat`、`tail/head`；完整日志写入文件，聊天只回摘要+退出码。汇报固定短格式：`PASS/FAIL + 改动文件 + 证据路径/关键命令 + 残余风险`，正文 ≤10 行；禁止贴长日志/整份报告。
5. **证据落盘共享**：报告、审查清单、验收证据写入仓库文档，control 只在需要时读文件；多工位引用同一文件路径，不反复全文转发；浏览器验收只报文件路径与结论，不贴大量 DOM/console 文本。
6. **会话与模型**：闲置/重复的旧会话及时关闭，存档以仓库文件为准；默认 Codex `gpt-6.3-astra` low，长篇上下文/低判断任务可等额度重置或经负责人批准分流，只有复杂任务才申请提档；不让 master/control 代做可交给 worker 的重复阅读/整理。
7. **并发与额度预算**：
   - 同一时间只允许**一条线一个主目标**在跑；前后端、两个项目不要同时并行开工，除非负责人明确批准；
   - 周额度日均消耗目标 **≤9%**；单日读数超过 10% 时立即暂停非 P0 任务并向负责人报告，优先只做 P0；
   - 每晚 RSI 自动扫描等后台自动化任务**默认停用**，恢复需负责人批准；
   - 每个批次开始前关闭闲置/重复旧会话；每批结束在进度板记一行当前额度读数与下次预算提醒。

## 附：节省 Token 执行检查清单

- [ ] 本轮是否只跑一条线一个主目标？是否避免了多线并行？
- [ ] 是否新开会话/重置上下文（未沿用超 100 条消息的旧 chat）？
- [ ] 任务书是否用短模板且只写一次目标、未复述用户原话？
- [ ] 是否按复杂度评级选了最便宜模型并跳过不必要的 review/verify？
- [ ] 日志是否写文件、汇报是否 ≤10 行且只给证据路径？
- [ ] 闲置旧会话是否已关闭、后台自动化是否未擅自开启？

## Documentation Routing

`AGENTS.md` is a short router, not the source of truth. Read the specific doc when the task touches it.

| Topic | Read |
|---|---|
| Architecture, layers, boundaries | `docs/ARCHITECTURE.md` |
| Design rationale and decisions | `docs/DESIGN.md` |
| Product scope and spec | `docs/product-specs/index.md` |
| Plans, milestones, what's next | `docs/PLANS.md`, `docs/exec-plans/active/` |
| Tech debt and known gaps | `docs/exec-plans/tech-debt-tracker.md` |
| Quality scorecard | `docs/quality/QUALITY_SCORE.md` |
| Reliability, retry, cost controls | `docs/RELIABILITY.md` |
| Secrets, privacy, safety | `docs/SECURITY.md` |
| Core engineering beliefs | `docs/design-docs/core-beliefs.md` |
| Frontend (not applicable until M6) | `docs/FRONTEND.md` |
| Generated artifacts | `docs/generated/` |
| External references | `docs/references/` |

## Learning-Coach Rules

When asked to teach this project:

1. Explain one small concept at a time in plain Chinese and prefer everyday analogies.
2. Ask the learner to predict output or behavior before revealing the answer.
3. Base lessons on the actual repository code, not generic tutorials.
4. Never complete the learner's reserved hands-on tasks for them. The duplicate-`character_ids` validator rule was already implemented by the owner in commit `a6b08cf`; treat it as completed learning evidence, not as a task to redo. Pick the next hands-on task from `docs/learning/scenechoice-m1-learning-review.md`.
5. Record what the learner can explain, what remains uncertain, and the next smallest exercise.
6. Distinguish “code exists” from “learner has mastered it.”

## AI-Assisted Development Workflow

Core principle: the biggest risk is not that AI writes incorrect code, but that code the owner does not understand remains in the project. Optimize for reading and verification, not generation speed.

Before each implementation unit:

1. State the input, output, boundary conditions, and acceptance criteria. Do not implement until these are clear.
2. Implement only one small unit at a time, sized so the owner can read it immediately.
3. After generation, pause for the owner to explain in one sentence what it does, identify the key lines, and ask about unfamiliar syntax or libraries.
4. Verify both a normal path and at least one relevant failure path. “Should work” is not evidence.
5. Record one concise “why” for non-obvious design choices in a comment, test name, commit message, or learning note.

Do not continue stacking implementation units while the previous unit remains unread, unexplained, or unverified.

Recommended reading order:

1. `app/schemas/story_blueprint.py`
2. `app/services/blueprint_validator.py`
3. `app/services/story_planner.py`
4. `app/api/story_plans.py`
5. `app/clients/deepseek.py`

## Safety and Confidentiality

- Never expose API keys, `.env` contents, credentials, or local authentication data.
- Do not include private employer, mentor, or internal-company information in public files or external prompts.
- Do not change source code during a learning-only session unless the owner explicitly asks for implementation.
- Preserve the M1 scope: no database, frontend, RAG, or multi-agent expansion before the stage gate passes.

## Verification

From this directory, the standard test command is:

```powershell
python -m pytest -q
```

One-command health check: `./docs/harness/init.sh` (git-bash) or `powershell -File docs/harness/check.ps1`.
The repository also runs `.github/workflows/ci.yml` on GitHub (Python 3.12, `pytest -q`).
