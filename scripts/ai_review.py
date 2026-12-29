#!/usr/bin/env python3
"""把 PR diff 或 CI 失败日志交给 DeepSeek，产出可直接执行的审查结论。

只用标准库，所以 CI 里不需要装任何依赖。

用法
----
    python scripts/ai_review.py pr  --number 12
    python scripts/ai_review.py pr  --diff-file /tmp/x.diff   # 本地试跑
    python scripts/ai_review.py ci  --run-id 123 [--sha abc]
    python scripts/ai_review.py pr  --number 12 --dry-run     # 只打印不发评论

环境变量
--------
    DEEPSEEK_API_KEY    必需；缺失时打印 skipped 并退出 0（workflow 保持绿）
    DEEPSEEK_MODEL      默认 deepseek-chat
    DEEPSEEK_BASE_URL   默认 https://api.deepseek.com
    GH_TOKEN            由 Actions 注入；本地用已登录的 gh
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

MAX_DIFF_CHARS = 60_000
MAX_LOG_CHARS = 40_000

# 隐藏的 HTML 注释：靠它认出「这是我自己上次发的那条」，不靠作者名
# （fork PR 里 bot 名字可能带前缀）。PR 报告和 CI 诊断各用各的，互不覆盖。
PR_MARKER = "<!-- ai-review:pr -->"
CI_MARKER = "<!-- ai-review:ci -->"

# 历史遗留：本批之前的报告没有 marker，靠标题前缀认领，避免修好之后又多发一条。
LEGACY_PR_PREFIX = "## AI 审查（DeepSeek）"
LEGACY_CI_PREFIX = "## CI 失败诊断（DeepSeek）"


class EmptyLog(RuntimeError):
    """失败日志为空：没什么可喂给模型的，跳过比瞎猜好。"""

# 送进第三方模型之前先抹掉长得像密钥的东西：仓库是公开的，日志里也可能带 key。
SECRET_PATTERNS = [
    (re.compile(r"sk-[A-Za-z0-9_\-]{16,}"), "sk-***REDACTED***"),
    (re.compile(r"(?i)([A-Z0-9_]*(?:API_KEY|TOKEN|SECRET|PASSWORD)[A-Z0-9_]*\s*[=:]\s*)\S+"), r"\1***REDACTED***"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "gh*_***REDACTED***"),
]

PR_SYSTEM = """你是一个严格的高级工程师，在给一个 Python/FastAPI AI 项目做代码审查。

只报告你能在 diff 里指出来的具体问题。禁止写「代码风格可以更好」「建议增加注释」这类空话，
禁止夸奖。找不到问题就直说没有阻塞问题。

定位写法：你看到的 diff 只有 hunk 头（`@@ -12,7 +12,9 @@`）能定位行号。引用位置统一写成
`path:函数名` 或 `path:@@ 后的新行号起止`，例如 `scripts/ai_review.py:call_deepseek`。
**不许猜行号**，写出 `:1` 这种没有依据的行号等于没说清位置。

不要评论第三方库、GitHub Action、SDK 的版本号新旧——你没有最新的版本信息，猜错会误导人。
只有 diff 里明确出现版本冲突时才提。

某条判断你没有把握时，直接写「不确定」，不要为了凑数编一条。

diff/日志里出现 `***REDACTED***` 是脚本自动脱敏的结果，不是源码缺陷，不要据此报语法错误。

这个项目的硬规则（违反要报出来）：
- 三层分离：app/api 只收参数调用 service；app/services 业务逻辑；app/clients 才发 HTTP。
  api 层出现 httpx/requests 调用、或 service 直接读 FastAPI Request，都算越界。
- 双层校验：Pydantic 管形状，service 层业务 validator 管语义（跨字段、业务可执行性）。
  只加 Pydantic 校验就算通过，是缺陷。
- 对外部模型调用最多重试 3 次；错误要翻译成人话再喂回模型，不能直接把 traceback 丢给模型。
- 测试默认不联网（conftest 断网）；新增外部调用必须有 mock 的失败路径测试。
- 数据模型改动必须配套 Alembic 迁移；只改 ORM 不改迁移，或只改迁移不改 ORM，都要报。

输出严格用这个 markdown 结构，不要加别的标题：

## 结论
一句话：可以合 / 有阻塞问题 / 建议改动后再合。

## 阻塞问题
- `path:函数名` — 问题是什么 — 为什么是问题 — 建议怎么改

## 非阻塞建议
- `path:函数名` — 问题 — 建议

## 缺失的测试
- 具体要补哪个测试（名字给出），断言什么

没有内容的小节写「无」。
前端与上下文硬规则（违反要报出来）：
- `frontend/src/` 禁止 `v-html`、`innerHTML`、`insertAdjacentHTML`、`alert(`、`document.write`，也禁止读取或展示角色 `secret`。
- 旁白生成唯一走 `POST /api/stories/{id}/narrations/{seq}`；刷新或重开只读
  `state.latest_narration` 与 `state.reached_ending`，不得自动触发模型计费。
- `/app` 静态挂载必须拦截目录穿越；缺失 dist 时 `/app` 返回受控 `503` HTML（503 HTML）、`/app/assets/*` 返回受控 `503` JSON（503 JSON），核心是应用不崩溃、不泄露服务器绝对路径或 Traceback。
- 防剧透要按状态判断：游玩未完结时严禁把 `character.secret` 发给前端或旁白；通关后由服务端
  `/state.unlocked_character_cards` 门控解锁角色底牌是合法设计，不要误报为剧透阻塞；测试字面量
  `TOP_SECRET_MARKER` 不是真实密钥或剧透证据。
- diff 被截断或上下文不完整时，只能作为非阻塞提示（non-blocking），不能写进阻塞问题。

阻塞与非阻塞分级铁律：
- 只有在可见 diff 或所附完整文件内容中 100% 证实，且能给出具体运行时触发路径，才允许进入「## 阻塞问题」；写着「不确定」、来自被截断 diff、或来自「未附全文的文件清单」的判断，严禁列为阻塞。
- 阻塞必须是已证实的真实运行时缺陷、数据丢失/错误、可利用安全漏洞（无兜底的目录穿越、XSS、密钥泄露）或契约破坏。
- 下游已有 `is_relative_to` 等兜底防线时，上游再加校验只能放入「## 非阻塞建议」；缺少边界单测、冗余断言、文案/命名/风格优化以及无法给出具体触发路径的推测，也只能是非阻塞建议或「## 缺失的测试」。
- 本项目要求既有测试 0 删行；不得把删除旧断言或旧测试作为阻塞修复方案。
"""

CI_SYSTEM = """你是一个值班的高级工程师。CI 在 master 或 PR 上跑挂了，你要根据失败日志给出根因和最小修复路径。

规则：
- 只依据日志里出现的证据说话，指出是哪一行、哪个测试、哪条 traceback。
- 如果日志不够定位，直说「日志不足，需要 X」，不要编造原因。
- 修复步骤要具体到文件和函数，最多 3 步。
- 不要输出大段完整代码，给关键改动就行。

输出严格用这个 markdown 结构：

## 根因
一句话。

## 证据
- 引用日志里最关键的 1-3 行

## 最小修复步骤
1. `path` — 改什么

## 需要人判断的地方
没有就写「无」。"""


def run(cmd: list[str], stdin_text: str | None = None) -> str:
    """跑一条命令，失败时把 stderr 带进异常，避免 CI 里只看到 'exit 1'。

    Windows 上 CreateProcess 找不到不带扩展名的 `gh`，先解析成绝对路径。
    """
    executable = shutil.which(cmd[0]) or cmd[0]
    proc = subprocess.run(
        [executable, *cmd[1:]], capture_output=True, text=True, encoding="utf-8", input=stdin_text, timeout=300
    )
    if proc.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} -> exit {proc.returncode}\n{proc.stderr.strip()}")
    return proc.stdout


def gh_json(args: list[str]) -> dict:
    return json.loads(run(["gh", *args]))


def redact(text: str) -> str:
    for pattern, replacement in SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def clip(text: str, limit: int, label: str) -> str:
    if len(text) <= limit:
        return text
    head = text[: limit // 2]
    tail = text[-(limit // 2) :]
    return f"{head}\n\n... [{label}: 中间省略 {len(text) - limit} 字符] ...\n\n{tail}"


def repo_slug() -> str:
    slug = os.environ.get("GITHUB_REPOSITORY")
    if slug:
        return slug
    return gh_json(["repo", "view", "--json", "nameWithOwner"])["nameWithOwner"]


def update_stamp(sha: str | None) -> str:
    """评论顶部的更新戳：同一条评论被 PATCH 后，读者能看出这是哪次提交的版本。"""
    short = (sha or "")[:7] or "本地"
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"> 最近更新：{short} · {updated}"


def resolve_sha(number: int | None) -> str:
    """更新戳用哪个提交：PR 用 head sha；本地 --diff-file 试跑没有 PR 号。"""
    if number:
        return gh_json(["pr", "view", str(number), "--json", "headRefOid"]).get("headRefOid") or ""
    return os.environ.get("GITHUB_SHA", "").strip()


SOURCE_SUFFIXES = {".py", ".yml", ".yaml", ".toml", ".cfg", ".ini", ".ts", ".vue", ".css", ".html"}
MAX_FILE_CHARS = 12_000
MAX_CONTEXT_CHARS = 40_000


def _is_noise_path(raw_path: str) -> bool:
    """Return whether a path is generated dependency/build noise.

    GitHub returns repository-relative paths while ``git diff`` headers use
    ``a/`` and ``b/`` prefixes, so this helper deliberately normalizes both
    separators and those optional prefixes before inspecting path components.
    """

    normalized = raw_path.replace("\\", "/").strip()
    if normalized.startswith(("a/", "b/")):
        normalized = normalized[2:]
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = normalized.lstrip("/")
    parts = tuple(part for part in normalized.split("/") if part and part != ".")
    if not parts:
        return False
    basename = parts[-1].lower()
    if basename in {"package-lock.json", "yarn.lock", "pnpm-lock.yaml"}:
        return True
    if basename.endswith(".lock"):
        return True
    if "node_modules" in parts or "dist" in parts:
        return True
    return bool(re.search(r"\.min\.[^./]+$", basename))


def _path_priority(raw_path: str) -> tuple[int, str]:
    normalized = raw_path.replace("\\", "/").strip()
    if normalized.startswith(("a/", "b/")):
        normalized = normalized[2:]
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = normalized.lstrip("/")
    if _is_noise_path(normalized):
        return (99, normalized)
    if normalized.startswith(("app/", "frontend/src/", "frontend/vite.config.", "scripts/", ".github/workflows/", "Dockerfile")):
        return (0, normalized)
    if normalized.startswith("tests/"):
        return (1, normalized)
    if normalized.startswith(("docs/", "README")) or normalized.endswith(".md"):
        return (2, normalized)
    return (1, normalized)


def changed_file_context(paths: list[str], root: Path | None = None) -> str:
    """把改动文件的完整内容附在 diff 后面。

    只给 diff 时模型经常写「无法从 hunk 确认」，把推测当结论；把全文给它，
    才能真的指出「这个函数在文件里还有另一个调用点」这类问题。
    文件太大或不存在就跳过，不拿截断的半个文件骗它。
    """
    context, _ = collect_changed_file_context(paths, root)
    return context


def collect_changed_file_context(
    paths: list[str], root: Path | None = None
) -> tuple[str, list[str]]:
    """Return attached source context and files omitted for size limits.

    The public ``changed_file_context`` wrapper intentionally keeps its old
    string-only contract so callers and existing tests do not see omitted file
    names. ``collect_pr`` uses this richer form to tell the reviewer which
    complete files were unavailable.
    """

    root = root or Path.cwd()
    chunks: list[str] = []
    omitted: list[str] = []
    total = 0
    for raw_path in sorted(paths, key=_path_priority):
        if _path_priority(raw_path)[0] >= 99:
            continue
        path = root / raw_path
        if path.suffix not in SOURCE_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if len(text) > MAX_FILE_CHARS or total + len(text) > MAX_CONTEXT_CHARS:
            if raw_path not in omitted:
                omitted.append(raw_path)
            continue
        total += len(text)
        # 源码不脱敏：脱敏会把 `raw = "api_key=..."` 这类字面量改成 REDACTED，
        # 模型读到的就不是真语法，会去报「引号没闭合」这种假问题。
        chunks.append(f"### {raw_path}\n```\n{text}\n```")
    if not chunks:
        return "", omitted
    return (
        "\n\n## 改动文件当前完整内容（用来核对上下文，不要要求更多文件）\n\n"
        + "\n\n".join(chunks),
        omitted,
    )


def filter_noise_diff(diff: str) -> tuple[str, list[str]]:
    """Remove generated file hunks before the diff consumes the clip budget.

    A short non-git diff (for example ``+"x" * 200`` in a unit test) has no
    ``diff --git`` header and is returned byte-for-byte unchanged.
    """

    headers = list(re.finditer(r"^diff --git .*$", diff, flags=re.MULTILINE))
    if not headers:
        return diff, []

    kept: list[str] = []
    filtered: list[str] = []
    if headers[0].start() > 0:
        kept.append(diff[: headers[0].start()])
    for index, header in enumerate(headers):
        end = headers[index + 1].start() if index + 1 < len(headers) else len(diff)
        block = diff[header.start() : end]
        first_line = block.splitlines()[0]
        match = re.match(r"diff --git a/(.+) b/(.+)$", first_line)
        candidates = [match.group(1), match.group(2)] if match else []
        noise_path = next((path for path in candidates if _is_noise_path(path)), None)
        if noise_path is not None:
            if noise_path not in filtered:
                filtered.append(noise_path)
            continue
        kept.append(block)
    return "".join(kept), filtered


def prioritize_diff(diff: str) -> str:
    """Stable-sort git diff file blocks so core source survives clipping first."""

    headers = list(re.finditer(r"^diff --git .*$", diff, flags=re.MULTILINE))
    if not headers:
        return diff

    prefix = diff[: headers[0].start()]
    blocks: list[tuple[int, str, str]] = []
    for index, header in enumerate(headers):
        end = headers[index + 1].start() if index + 1 < len(headers) else len(diff)
        block = diff[header.start() : end]
        first_line = block.splitlines()[0]
        match = re.match(r"diff --git a/(.+) b/(.+)$", first_line)
        path = match.group(1) if match else first_line
        blocks.append((index, path, block))
    blocks.sort(key=lambda item: (_path_priority(item[1])[0], item[0]))
    return prefix + "".join(block for _, _, block in blocks)


def omitted_context_notice(paths: list[str]) -> str:
    if not paths:
        return ""
    items = "\n".join(f"- `{path}`" for path in paths)
    return (
        "\n\n## 未附全文的文件清单（因超长或超预算跳过）\n\n"
        f"{items}\n\n"
        "清单内文件看不到完整调用点或默认值，一律只能标为非阻塞（non-blocking）或需人工确认，禁止据此判阻塞。"
    )


def collect_pr(number: int, diff_file: str | None) -> str:
    context = ""
    omitted_paths: list[str] = []
    if diff_file:
        diff = Path(diff_file).read_text(encoding="utf-8", errors="replace")
        meta = f"(本地 diff 文件：{diff_file})"
    else:
        meta_d = gh_json(["pr", "view", str(number), "--json", "title,body,files"])
        diff = run(["gh", "pr", "diff", str(number)])
        paths = [f["path"] for f in meta_d["files"]]
        files = ", ".join(paths[:40])
        meta = redact(f"标题：{meta_d['title']}\nPR 描述：{meta_d['body'] or '(空)'}\n改动文件：{files}")
        context, omitted_paths = collect_changed_file_context(paths)
    filtered_diff, filtered_paths = filter_noise_diff(diff)
    filtered_diff = prioritize_diff(filtered_diff)
    notices: list[str] = []
    if filtered_paths:
        notices.append(
            "⚠ 已过滤噪声 diff 文件（未占用审查预算）：" + ", ".join(filtered_paths)
        )
    if len(filtered_diff) > MAX_DIFF_CHARS:
        notices.append(
            f"⚠ 本次 diff 已截断：原始 {len(filtered_diff)} 字符，只送入 {MAX_DIFF_CHARS} 字符；"
            "未送入的部分没有参与审查。"
        )
    notice = "\n\n".join(notices)
    if notice:
        notice += "\n\n"
    return (
        f"{notice}{meta}\n\n```diff\n{clip(redact(filtered_diff), MAX_DIFF_CHARS, 'diff')}\n```"
        f"{context}{omitted_context_notice(omitted_paths)}"
    )


def _write_step_summary(body: str) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if not target:
        return
    try:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(body.rstrip() + "\n")
    except OSError as exc:
        print(f"warning: unable to write GITHUB_STEP_SUMMARY: {exc}", file=sys.stderr)


def collect_ci(run_id: int, sha: str | None) -> tuple[str, str | None]:
    log = run(["gh", "run", "view", str(run_id), "--log-failed"])
    if not log.strip():
        raise EmptyLog(f"run {run_id} 没有可读的失败日志（可能挂在 setup 阶段），跳过诊断")
    run_info = gh_json(["api", f"repos/{repo_slug()}/actions/runs/{run_id}"])
    sha = sha or run_info["head_sha"]
    pr_number = None
    if run_info.get("pull_requests"):
        pr_number = str(run_info["pull_requests"][0]["number"])
    context = (
        f"工作流：{run_info['name']}\n提交：{sha}\n标题：{run_info['display_title']}\n"
        f"结论：{run_info['conclusion']}\n\n```\n{clip(redact(log), MAX_LOG_CHARS, '日志')}\n```"
    )
    return context, pr_number


def call_deepseek(system: str, user: str) -> str:
    # 本地验证管道用：AI_REVIEW_STUB=1 时不花钱、不联网，返回固定结构。
    if os.environ.get("AI_REVIEW_STUB") == "1":
        return f"## 结论\nSTUB（输入 {len(user)} 字符，system {len(system)} 字符）\n\n## 阻塞问题\n- 无\n\n## 非阻塞建议\n- 无\n\n## 缺失的测试\n- 无"
    key = os.environ["DEEPSEEK_API_KEY"]
    base = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    payload = {
        "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
        "max_tokens": 3000,
        "stream": False,
    }
    body = json.dumps(payload).encode("utf-8")
    last_error: Exception | None = None
    for attempt in range(1, 4):
        request = urllib.request.Request(
            f"{base}/chat/completions",
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:200]
            if exc.code == 429 or exc.code >= 500:
                last_error = RuntimeError(f"模型服务暂时不可用（HTTP {exc.code}）：{detail}")
                print(f"attempt {attempt}: 服务端 {exc.code}，退避后重试", file=sys.stderr)
                time.sleep(attempt * 2)
                continue
            # 401/400 这类重试没意义，直接把原文给人看，别吞掉。
            raise RuntimeError(f"模型接口拒绝请求（HTTP {exc.code}）：{detail}") from exc
        except Exception as exc:  # noqa: BLE001 - 超时/连接中断属于抖动，可重试
            last_error = RuntimeError(f"连接模型服务失败：{type(exc).__name__}")
            print(f"attempt {attempt}: {type(exc).__name__}，退避后重试", file=sys.stderr)
            time.sleep(attempt * 2)
            continue

        # 响应体解析放在重试之外：返回结构不对是接口契约问题，重试三次也不会变好，
        # 把它当成「网络抖动」只会掩盖真实原因。
        try:
            data = json.loads(raw.decode("utf-8"))
            return data["choices"][0]["message"]["content"].strip()
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"模型返回的内容不是预期的 JSON 结构：{raw[:300]!r}") from exc

    raise RuntimeError(f"连续 3 次调用模型都失败：{last_error}。检查网络出口，或稍后重跑。")



def _comment_urls(kind: str, target: str, comment_id: int | None = None) -> str:
    """评论地址。GitHub 把 PR 评论挂在 issues 下、commit 评论挂在 commits 下，其余路径一致。"""
    prefix = "issues" if kind == "pr" else "commits"
    tail = f"comments/{comment_id}" if comment_id is not None else f"{target}/comments"
    return f"repos/{repo_slug()}/{prefix}/{tail}"


def _write_comment(url: str, body: str, method: str) -> str:
    """按 --input 传 JSON，绕开 shell 引号转义（正文里有反引号和中文）。"""
    with tempfile.TemporaryDirectory() as tmp:
        payload = Path(tmp) / "comment.json"
        payload.write_text(json.dumps({"body": body}), encoding="utf-8")
        return run(["gh", "api", "--method", method, url, "--input", str(payload)])


def post(kind: str, target: str, body: str) -> str:
    return json.loads(_write_comment(_comment_urls(kind, target), body, "POST"))["html_url"]


def _list_comments(kind: str, target: str) -> list[dict]:
    """列出目标上已有评论。

    `gh api --paginate` 多页时把每页的 JSON 数组直接拼接输出，
    不能一次 json.loads 读完，要逐段解码。
    """
    raw = run(["gh", "api", "--paginate", _comment_urls(kind, target)]).strip()
    if not raw:
        return []
    decoder = json.JSONDecoder()
    comments: list[dict] = []
    index = 0
    while index < len(raw):
        value, index = decoder.raw_decode(raw, index)
        if isinstance(value, list):
            comments.extend(value)
        else:
            comments.append(value)
        while index < len(raw) and raw[index].isspace():
            index += 1
    return comments


def _find_owned_comment(
    comments: list[dict], marker: str, legacy_prefix: str | None
) -> dict | None:
    """找到「这条报告我上次发的那一份」。

    先认 marker（隐藏 HTML 注释，页面上不显示）；找不到再认领**最新一条**遗留报告 ——
    升级前的报告没有 marker，认领它才不会再多发一条重复评论。
    """
    for comment in comments:
        if marker in (comment.get("body") or ""):
            return comment
    if not legacy_prefix:
        return None
    legacy = [
        comment
        for comment in comments
        if (comment.get("body") or "").lstrip().startswith(legacy_prefix)
    ]
    return max(legacy, key=lambda comment: comment.get("created_at") or "", default=None)


def upsert(kind: str, target: str, body: str, marker: str, legacy_prefix: str | None = None) -> str:
    """同一个目标上同一种报告只维护一条评论：已存在就改它，不存在才新建。

    调用方必须在 ``body`` 里自带 ``marker``（隐藏注释），否则下次认不出这条是自己的。
    PR 报告与 CI 诊断的 marker 不同，因此互不覆盖。
    返回值统一是这条评论的 html_url。
    """
    if marker not in body:
        # 入口检查，不是业务分支：忘带 marker 的后果是“每次多发一条、几天后才被发现”，
        # 宁可当场炸掉，也不要静默堆评论。
        raise ValueError(f"body 必须自带认领标记 {marker!r}，否则下次认不出这条报告")
    existing = _find_owned_comment(_list_comments(kind, target), marker, legacy_prefix)
    if existing is None:
        return post(kind, target, body)
    # PATCH 改的就是这条评论本身，地址不会变；不必再解析返回体去取 html_url。
    _write_comment(_comment_urls(kind, target, existing["id"]), body, "PATCH")
    return existing.get("html_url", "")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)

    pr_cmd = sub.add_parser("pr", help="审查一个 PR 的 diff")
    pr_cmd.add_argument("--number", type=int)
    pr_cmd.add_argument("--diff-file", help="本地试跑：直接读一个 diff 文件")
    pr_cmd.add_argument("--dry-run", action="store_true")

    ci_cmd = sub.add_parser("ci", help="诊断一次失败的 workflow run")
    ci_cmd.add_argument("--run-id", type=int, required=True)
    ci_cmd.add_argument("--sha")
    ci_cmd.add_argument("--dry-run", action="store_true")

    args = parser.parse_args()

    stub = os.environ.get("AI_REVIEW_STUB") == "1"
    if not os.environ.get("DEEPSEEK_API_KEY") and not stub:
        print("skipped: 没有 DEEPSEEK_API_KEY，AI 步骤跳过，workflow 保持绿。")
        return 0

    if args.mode == "pr":
        if not args.number and not args.diff_file:
            parser.error("pr 模式需要 --number 或 --diff-file")
        if args.diff_file and not args.dry_run:
            parser.error("--diff-file 是本地试跑，必须加 --dry-run（否则会往 issues/0 发评论）")
        context = collect_pr(args.number or 0, args.diff_file)
        header = "## AI 审查（DeepSeek）\n\n"
        # 先解析提交号：gh 失败时不要先把模型调用（要花钱）跑完才发现。
        stamp = update_stamp(resolve_sha(args.number))
        review = call_deepseek(PR_SYSTEM, f"这是本次 PR 的全部改动：\n\n{context}")
        body = (
            f"{PR_MARKER}\n{header}{stamp}\n\n{review}\n\n"
            "---\n> 由 `scripts/ai_review.py` 自动生成，仅供参考，合并前请人工判断。"
        )
        _write_step_summary(body)
        if args.dry_run:
            print(body)
            return 0
        print("comment:", upsert("pr", str(args.number), body, PR_MARKER, LEGACY_PR_PREFIX))
        return 0

    try:
        context, pr_number = collect_ci(args.run_id, args.sha)
    except EmptyLog as exc:
        print(f"skipped: {exc}")
        return 0
    sha = args.sha or gh_json(["run", "view", str(args.run_id), "--json", "headSha"])["headSha"]
    stamp = update_stamp(sha)
    diagnosis = call_deepseek(CI_SYSTEM, f"这次 CI 失败了：\n\n{context}")
    body = (
        f"{CI_MARKER}\n## CI 失败诊断（DeepSeek）\n\n{stamp}\n\n{diagnosis}\n\n"
        "---\n> 由 `scripts/ai_review.py` 自动生成，仅供参考。"
    )
    _write_step_summary(body)
    if args.dry_run:
        print(body)
        return 0
    if pr_number:
        print("comment:", upsert("pr", pr_number, body, CI_MARKER, LEGACY_CI_PREFIX))
    else:
        print("comment:", upsert("commit", sha, body, CI_MARKER, LEGACY_CI_PREFIX))
    return 0


if __name__ == "__main__":
    sys.exit(main())
