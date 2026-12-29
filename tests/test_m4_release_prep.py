from __future__ import annotations

import json
import re
import subprocess
import sys
import os
from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_release_files_are_reproducible_and_safe():
    """Keep the parent commit's release guard while updating the stage name."""
    root = Path(__file__).parents[1]
    script = (root / "scripts/verify_m4_e2e.py").read_text(encoding="utf-8")
    dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
    assert "DEEPSEEK_API_KEY" in script and "TestClient" in script
    # The implementation renamed the builder stage to the task's required
    # frontend-builder contract; this is the only changed expectation.
    assert "FROM node:22-alpine AS frontend-builder" in dockerfile
    assert "USER scenechoice" in dockerfile
    assert "HEALTHCHECK" in dockerfile


def test_verifier_accepts_custom_dist_and_checks_http_contract(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (assets / "app.js").write_text("console.log('fixture')", encoding="utf-8")
    (assets / "app.css").write_text("body { color: black; }", encoding="utf-8")
    (dist / "index.html").write_text(
        '<script type="module" src="/app/assets/app.js"></script>'
        '<link rel="stylesheet" href="/app/assets/app.css">',
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "scripts/verify_m4_e2e.py",
            "--skip-browser",
            "--dist-dir",
            str(dist),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "TEMP": str(tmp_path), "TMP": str(tmp_path)},
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "/app/assets" in result.stdout
    assert "/ui + /health" in result.stdout
    assert not list(tmp_path.glob("scenechoice-m4-*"))


def test_verifier_rejects_a_missing_referenced_asset(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(
        '<script type="module" src="/app/assets/missing.js"></script>',
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "scripts/verify_m4_e2e.py",
            "--skip-browser",
            "--dist-dir",
            str(dist),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "TEMP": str(tmp_path), "TMP": str(tmp_path)},
    )

    assert result.returncode != 0
    assert "missing referenced asset" in result.stderr
    assert not list(tmp_path.glob("scenechoice-m4-*"))


def test_verifier_exposes_the_three_reproducible_cli_controls() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/verify_m4_e2e.py", "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert re.search(r"--dist-dir\b", result.stdout)
    assert re.search(r"--skip-browser\b", result.stdout)
    assert re.search(r"--port\b", result.stdout)


def test_dockerfile_has_a_non_root_two_stage_runtime_contract() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"FROM node:22-alpine AS frontend-builder", dockerfile)
    assert "COPY --from=frontend-builder /src/frontend/dist ./frontend/dist" in dockerfile
    assert re.search(r"^USER\s+scenechoice\s*$", dockerfile, re.MULTILINE)
    assert "HEALTHCHECK" in dockerfile and "timeout=3" in dockerfile
    assert "python -m alembic upgrade head && python -m uvicorn app.main:app" in dockerfile
    assert "DEEPSEEK_API_KEY" not in dockerfile


def test_readme_documents_m4_entrypoints_and_release_commands() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in (
        "`/app`",
        "`/ui`",
        "npm run typecheck",
        "npm run build",
        "scripts/verify_m4_e2e.py --skip-browser",
        "docker build",
    ):
        assert needle in readme


def test_feature_list_is_valid_utf8_json_without_garbled_evidence() -> None:
    feature_list = ROOT / "docs/harness/feature_list.json"
    payload = json.loads(feature_list.read_text(encoding="utf-8"))
    assert isinstance(payload.get("features"), list)
    serialized = feature_list.read_text(encoding="utf-8")
    assert "??" not in serialized


def test_run_local_script_exposes_windows_startup_contract() -> None:
    script = (ROOT / "scripts/run_local.ps1").read_text(encoding="utf-8")
    for needle in ("-Port", "-BuildFrontend", "-CheckOnly", "pyvenv.cfg", "PYTHONPATH", "/app/", "/ui"):
        assert needle in script


def test_run_local_check_only_prints_both_entrypoints() -> None:
    import shutil

    shell = shutil.which("powershell") or shutil.which("pwsh")
    if not shell:
        import pytest

        pytest.skip("PowerShell is not installed in this environment")

    result = subprocess.run(
        [
            shell,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "scripts/run_local.ps1"),
            "-CheckOnly",
            "-Port",
            "8019",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "http://127.0.0.1:8019/app/" in output
    assert "http://127.0.0.1:8019/ui" in output
    assert "CHECK_ONLY_PASS" in output


def test_frontend_ending_and_manual_narration_contracts() -> None:
    player = (ROOT / "frontend/src/components/PlayerView.vue").read_text(encoding="utf-8")
    ending = (ROOT / "frontend/src/components/EndingCard.vue").read_text(encoding="utf-8")
    assert "!store.reachedEnding && !store.finished" in player
    assert "生成本回合旁白（调用一次模型）" in player
    assert "store.narrate(store.storyState?.last_sequence ?? 0)" in player
    assert "步事件" not in ending
    assert "completedEpisodes" in ending
    assert "共完成 {{ completedEpisodes }} 集" in ending


def test_m4_6_frontend_has_no_forbidden_rendering_or_browser_apis() -> None:
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in (ROOT / "frontend/src").rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_m4_6_frontend_contracts_cover_gallery_cards_narration_and_poster() -> None:
    narration = (ROOT / "frontend/src/utils/narrationFormat.ts").read_text(encoding="utf-8")
    poster = (ROOT / "frontend/src/utils/endingPoster.ts").read_text(encoding="utf-8")
    types = (ROOT / "frontend/src/types.ts").read_text(encoding="utf-8")
    ending = (ROOT / "frontend/src/components/EndingCard.vue").read_text(encoding="utf-8")
    player = (ROOT / "frontend/src/components/PlayerView.vue").read_text(encoding="utf-8")
    styles = (ROOT / "frontend/src/styles.css").read_text(encoding="utf-8")

    for needle in ("splitNarrationSegments", "NarrationSegment", "“", "」"):
        assert needle in narration
    for needle in ("UnlockedCharacterCard", "unlocked_character_cards", "hidden_truth"):
        assert needle in types
    for needle in ("本剧结局图鉴", "???", "掀开角色底牌", "保存结局海报", "aria-expanded"):
        assert needle in ending
    for needle in ("dialogue-quote", "unlocked-character-cards", "atmosphereClass", "splitNarrationSegments"):
        assert needle in player
    for needle in ("exportEndingPoster", "canvas.width = WIDTH", "750", "1200", "toBlob", "toDataURL"):
        assert needle in poster
    for needle in ("atmosphere-tense", "atmosphere-radiant", ".dialogue-quote"):
        assert needle in styles


def test_run_local_check_only_works_from_outside_repository(tmp_path: Path) -> None:
    import shutil

    shell = shutil.which("powershell") or shutil.which("pwsh")
    if not shell:
        import pytest

        pytest.skip("PowerShell is not installed in this environment")

    script = (ROOT / "scripts/run_local.ps1").read_text(encoding="utf-8")
    assert "Restore-ProbeEnvironment" in script
    assert "SCENECHOICE_DATABASE_URL" in script

    result = subprocess.run(
        [
            shell,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "scripts/run_local.ps1"),
            "-CheckOnly",
            "-Port",
            "8020",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "http://127.0.0.1:8020/app/" in output
    assert "http://127.0.0.1:8020/ui" in output
    assert "CHECK_ONLY_PASS" in output


def test_m5_1_frontend_minimal_theater_contracts() -> None:
    src = ROOT / "frontend/src"
    drawer = (src / "components/StoryDrawer.vue").read_text(encoding="utf-8")
    chronicle = (src / "utils/chronicle.ts").read_text(encoding="utf-8")
    api = (src / "api.ts").read_text(encoding="utf-8")
    store = (src / "stores/story.ts").read_text(encoding="utf-8")
    types = (src / "types.ts").read_text(encoding="utf-8")
    create = (src / "components/CreateView.vue").read_text(encoding="utf-8")
    player = (src / "components/PlayerView.vue").read_text(encoding="utf-8")
    ending = (src / "components/EndingCard.vue").read_text(encoding="utf-8")
    styles = (src / "styles.css").read_text(encoding="utf-8")

    assert "buildChronicle" in chronicle and "latestChoiceEcho" in chronicle
    assert drawer.strip() and "Escape" in drawer
    assert "forkStory" in api and "/fork" in api
    assert "forkFromEpisode" in store and "forking" in store
    assert "ForkStoryOutcome" in types and "CharacterPublicBlueprint" in types and "StoryStateChange" in types
    assert "写一句灵感，演完一部互动短剧。" in create
    assert "3 集短剧" in create and "5 集长剧" in create and "开拍" in create
    assert "StoryDrawer" in player and "progress-thread" in player and "2px" in styles
    assert "分叉重玩" in ending and "fromEpisode" in ending
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_p0_frontend_immersion_and_preset_contracts() -> None:
    src = ROOT / "frontend/src"
    player = (src / "components/PlayerView.vue").read_text(encoding="utf-8")
    narration = (src / "utils/narrationFormat.ts").read_text(encoding="utf-8")
    types = (src / "types.ts").read_text(encoding="utf-8")
    api = (src / "api.ts").read_text(encoding="utf-8")
    store = (src / "stores/story.ts").read_text(encoding="utf-8")
    create = (src / "components/CreateView.vue").read_text(encoding="utf-8")
    progress = (ROOT / "frontend/PROGRESS.md").read_text(encoding="utf-8")

    assert "objective-strip" not in player
    assert "consequence_hint" not in player
    assert "第一幕" in player and "开场引子" in player
    assert "narration-beat" in player and "splitNarrationBeats" in player
    assert "export function splitNarrationBeats" in narration
    assert "StoryPresetSummary" in types
    assert "listPresets" in api and "/api/stories/presets" in api and "status === 404" in api
    assert "startPreset" in api and "/start" in api
    assert "loadPresets" in store and "startPreset" in store
    assert "精选剧目" in create
    assert "一句话写自己的剧（约 15 秒生成专属剧本，消耗一次模型）" in create
    assert progress.strip()
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_puzzle3_api_key_storage_dialog_and_model_header_scope() -> None:
    src = ROOT / "frontend/src"
    storage = (src / "utils/apiKeyStorage.ts").read_text(encoding="utf-8")
    dialog = (src / "components/ApiKeyDialog.vue").read_text(encoding="utf-8")
    api = (src / "api.ts").read_text(encoding="utf-8")
    app = (src / "App.vue").read_text(encoding="utf-8")
    store = (src / "stores/story.ts").read_text(encoding="utf-8")
    assert "sessionStorage" in storage and "localStorage" in storage
    assert "clearStoredApiKey" in storage and "removeItem(STORAGE_KEY)" in storage
    for needle in ('type="password"', 'autocomplete="off"', 'spellcheck="false"', "Escape", "清除密钥", "服务端不落库不记日志"):
        assert needle in dialog
    assert '"X-DeepSeek-API-Key"' in api
    create_chunk = api[api.index("createStory"):api.index("storyDetail")]
    narration_chunk = api[api.index("narration:"):api.index("forkStory")]
    assert api.count("modelHeaders()") == 2
    assert "modelHeaders()" in create_chunk and "modelHeaders()" in narration_chunk
    for name in ("listStories", "listPresets", "startPreset", "storyDetail", "storyState", "play", "forkStory"):
        start = api.index(f"  {name}:")
        next_method = re.search(r"\n  [A-Za-z][A-Za-z0-9]*:\s", api[start + 3:])
        end = start + 3 + next_method.start() if next_method else len(api)
        chunk = api[start:end]
        assert "modelHeaders()" not in chunk and "X-DeepSeek-API-Key" not in chunk, name
    for needle in ("50301", "errorNeedsApiKey", "填写我的 DeepSeek Key", "429", "42901"):
        assert needle in app or needle in store
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_checker_ui_and_hidden_route_contracts() -> None:
    src = ROOT / "frontend/src"
    types = (src / "types.ts").read_text(encoding="utf-8")
    api = (src / "api.ts").read_text(encoding="utf-8")
    drawer = (src / "components/StoryDrawer.vue").read_text(encoding="utf-8")
    ending = (src / "components/EndingCard.vue").read_text(encoding="utf-8")
    dialog_path = src / "components/BlueprintCheckerDialog.vue"
    dialog = dialog_path.read_text(encoding="utf-8")
    create = (src / "components/CreateView.vue").read_text(encoding="utf-8")
    assert dialog_path.exists()
    for needle in ("PathStep", "DeadEndSample", "ReachableEndingSummary", "MetricCoverageSummary", "CheckStoryPlanData"):
        assert needle in types
    assert "checkBlueprint" in api and "/api/story-plans/check" in api
    check_start = api.index("checkBlueprint:")
    check_chunk = api[check_start:]
    assert "modelHeaders()" not in check_chunk and '"X-DeepSeek-API-Key"' not in check_chunk
    for needle in ("全路径体检", "运行全路径体检", "metric_coverage", "dead_end_count", "unreachable_ending_ids"):
        assert needle in drawer
    for needle in ("查看隐藏结局最短路线", "sample_path", "hit_rate", "从第 2 集分叉试这条线", "checkStory"):
        assert needle in ending
    for needle in ("JSON.parse", "运行全路径仿真", "validator_issues", "dead_end_samples", "metric_coverage", "Escape", "overflow"):
        assert needle in dialog
    assert "蓝图体检" in create
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_story_check_get_contract_has_no_model_key_header() -> None:
    src = ROOT / "frontend/src"
    api = (src / "api.ts").read_text(encoding="utf-8")
    drawer = (src / "components/StoryDrawer.vue").read_text(encoding="utf-8")
    ending = (src / "components/EndingCard.vue").read_text(encoding="utf-8")
    dialog = (src / "components/BlueprintCheckerDialog.vue").read_text(encoding="utf-8")
    assert "checkStory" in api and "/api/stories/${encodeURIComponent(publicId)}/check" in api
    check_start = api.index("checkStory:")
    assert "modelHeaders()" not in api[check_start:]
    assert '"X-DeepSeek-API-Key"' not in api[check_start:]
    assert "api.checkStory(props.storyState.public_id)" in drawer
    assert "api.checkStory(props.publicId)" in ending
    assert "event.key === \"Escape\" && props.open" in dialog


def test_theatre_atmosphere_and_checker_roadmap_contracts() -> None:
    src = ROOT / "frontend/src"
    avatar = (src / "components/CharacterAvatar.vue").read_text(encoding="utf-8")
    roadmap = (src / "components/BranchRoadmapSvg.vue").read_text(encoding="utf-8")
    sound = (src / "utils/soundCue.ts").read_text(encoding="utf-8")
    types = (src / "types.ts").read_text(encoding="utf-8")
    create = (src / "components/CreateView.vue").read_text(encoding="utf-8")
    drawer = (src / "components/StoryDrawer.vue").read_text(encoding="utf-8")
    player = (src / "components/PlayerView.vue").read_text(encoding="utf-8")
    ending = (src / "components/EndingCard.vue").read_text(encoding="utf-8")
    api = (src / "api.ts").read_text(encoding="utf-8")
    assert "<svg" in avatar and "charCodeAt" in avatar and "character-avatar" in avatar
    assert "spoilerSafe" in roadmap and "待解锁" in roadmap and "choiceLabel" in roadmap
    assert "AudioContext" in sound and "sc-sound-enabled" in sound and "enabled: boolean" in sound
    assert "mood?: string" in types and "accent_color?: string" in types
    assert "presetMood" in create and "presetStyle" in create and "preset-mood" in create
    assert "BranchRoadmapSvg" in drawer and "spoiler-safe" in drawer
    assert "exportStory" in drawer and "status === 404" in drawer
    assert "CharacterAvatar" in player and "CharacterAvatar" in ending
    assert "exportStory" in api and "/export" in api
    export_start = api.index("exportStory:")
    assert "modelHeaders()" not in api[export_start:] and '"X-DeepSeek-API-Key"' not in api[export_start:]
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_performance_upgrade_contracts() -> None:
    src = ROOT / "frontend/src"
    intertitle = (src / "components/EpisodeIntertitle.vue").read_text(encoding="utf-8")
    tension = (src / "components/TensionBar.vue").read_text(encoding="utf-8")
    narration = (src / "utils/narrationFormat.ts").read_text(encoding="utf-8")
    player = (src / "components/PlayerView.vue").read_text(encoding="utf-8")
    styles = (src / "styles.css").read_text(encoding="utf-8")
    assert "EpisodeIntertitle" in player and "intertitleEpisode" in player and "intertitle" in intertitle
    assert "clearTimer" in intertitle and "prefers-reduced-motion" in styles
    assert "TensionBar" in player and "15" in tension and "clearInterval" in tension
    assert "对方正在等你回答" in tension and "resetKey" in tension
    assert "splitNarrationDialogueBeats" in narration and "identifyDialogueSpeaker" in narration
    assert "dialogue-bubble" in player and "CharacterAvatar" in player
    assert "playSoundCue(\"intertitle\"" in player
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_clue_bag_and_ai_repair_contracts() -> None:
    src = ROOT / "frontend/src"
    types = (src / "types.ts").read_text(encoding="utf-8")
    player = (src / "components/PlayerView.vue").read_text(encoding="utf-8")
    drawer = (src / "components/StoryDrawer.vue").read_text(encoding="utf-8")
    ending = (src / "components/EndingCard.vue").read_text(encoding="utf-8")
    roadmap = (src / "components/BranchRoadmapSvg.vue").read_text(encoding="utf-8")
    dialog = (src / "components/BlueprintCheckerDialog.vue").read_text(encoding="utf-8")
    repair = (src / "utils/blueprintRepair.ts").read_text(encoding="utf-8")
    api = (src / "api.ts").read_text(encoding="utf-8")
    assert "CollectedClue" in types and "ClueProgress" in types and "collected_clues" in types and "clue_progress" in types
    assert "获得线索" in player and "clueToast" in player and "clearTimeout" in player
    assert "证物袋" in drawer and "collectedClues" in drawer
    assert "线索回收" in ending and "clueProgress" in ending
    assert "select-issue" in roadmap and "roadmap-clickable" in roadmap and "dead_end" in roadmap
    assert "setSelectionRange" in dialog and "✨ AI 一键修复死路" in dialog and "repairBlueprint" in dialog
    assert "/api/story-plans/repair" in repair and "X-DeepSeek-API-Key" in repair and "getActiveApiKey" in repair
    assert "exportStory" in api
    export_start = api.index("exportStory:")
    assert "modelHeaders()" not in api[export_start:]
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_share_link_and_launch_route_contracts() -> None:
    src = ROOT / "frontend/src"
    share = (src / "utils/shareLink.ts").read_text(encoding="utf-8")
    app = (src / "App.vue").read_text(encoding="utf-8")
    store = (src / "stores/story.ts").read_text(encoding="utf-8")
    ending = (src / "components/EndingCard.vue").read_text(encoding="utf-8")
    drawer = (src / "components/StoryDrawer.vue").read_text(encoding="utf-8")
    create = (src / "components/CreateView.vue").read_text(encoding="utf-8")
    assert "buildStoryShareUrl" in share and "buildPresetShareUrl" in share and "readLaunchTarget" in share
    assert "history.replaceState" in share and "?story=" in share and "?preset=" in share
    assert "copyShareUrl" in share and "clipboard" in share and "alert(" not in share
    assert "readLaunchTarget" in app and "syncStoryUrl(null)" in app
    assert "syncStoryUrl(publicId)" in store and "syncStoryUrl(null)" in store
    assert "复制分享链接" in ending and "buildStoryShareUrl" in ending
    assert "复制分享链接" in drawer and "buildStoryShareUrl" in drawer
    assert "复制分享链接" in create and "buildPresetShareUrl" in create and "click.stop" in create
    assert "<article" in create and "class=\"preset-card\"" in create
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_o1_theatre_home_hero_search_and_safety_contracts() -> None:
    src = ROOT / "frontend/src"
    create = (src / "components/CreateView.vue").read_text(encoding="utf-8")
    styles = (src / "styles.css").read_text(encoding="utf-8")
    assert "featured-hero" in create and "activePreset" in create
    assert "上一部主推剧" in create and "下一部主推剧" in create
    assert "立即开演" in create and "store.startPreset(activePreset.id)" in create
    assert 'type="search"' in create and 'aria-label="搜索剧目"' in create
    for label in ("全部", "进行中", "已通关"):
        assert label in create
    assert "没有匹配的剧目" in create
    assert "filteredPresets" in create and "filteredStories" in create
    assert ".featured-hero" in styles and ".status-filters" in styles
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_o2_keyboard_shortcuts_and_pace_contracts() -> None:
    src = ROOT / "frontend/src"
    app = (src / "App.vue").read_text(encoding="utf-8")
    player = (src / "components/PlayerView.vue").read_text(encoding="utf-8")
    styles = (src / "styles.css").read_text(encoding="utf-8")
    assert "sc-pace" in app and "cyclePace" in app and "pace" in app
    for needle in ("keydown", "removeEventListener", "INPUT", "TEXTAREA", "isContentEditable", "choice-key", "drawerOpen.value = !drawerOpen.value", "intertitleEpisode.value = null"):
        assert needle in player
    for label in ("标准", "快进", "瞬显"):
        assert label in player
    assert "--beat-delay" in player
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_o3_inspiration_capsules_and_checker_tools_contracts() -> None:
    src = ROOT / "frontend/src"
    create = (src / "components/CreateView.vue").read_text(encoding="utf-8")
    dialog = (src / "components/BlueprintCheckerDialog.vue").read_text(encoding="utf-8")
    styles = (src / "styles.css").read_text(encoding="utf-8")
    for label in ("悬疑 · 暴雨孤岛", "职场 · 晋升前夜", "科幻 · 末班循环", "都市 · 遗产博弈"):
        assert label in create
    assert "applyInspiration" in create and "inspirationInput.value?.focus()" in create
    assert "格式化 JSON" in dialog and "JSON.stringify(JSON.parse(rawJson.value), null, 2)" in dialog
    assert "清空" in dialog and "clearChecker" in dialog
    assert "从当前存档导入" in dialog and "currentBlueprint" in dialog
    assert "inspiration-capsule" in styles and "checker-toolbar" in styles
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_o4_ending_share_text_and_theatre_achievement_contracts() -> None:
    src = ROOT / "frontend/src"
    share = (src / "utils/shareLink.ts").read_text(encoding="utf-8")
    ending = (src / "components/EndingCard.vue").read_text(encoding="utf-8")
    create = (src / "components/CreateView.vue").read_text(encoding="utf-8")
    assert "buildEndingShareText" in share and "copyText" in share
    assert "复制战绩" in ending and "战绩已复制" in ending
    assert "已开演" in create and "已通关" in create and "achievement-pill" in create
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_o5_recap_and_ending_poster_clue_contracts() -> None:
    src = ROOT / "frontend/src"
    player = (src / "components/PlayerView.vue").read_text(encoding="utf-8")
    poster = (src / "utils/endingPoster.ts").read_text(encoding="utf-8")
    ending = (src / "components/EndingCard.vue").read_text(encoding="utf-8")
    assert "前情提要" in player and "aria-expanded" in player and "buildChronicle" in player
    assert "伏笔回收" in poster and "clueProgress" in poster and "clueProgress: props.clueProgress" in ending
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_o6_starred_items_and_drawer_shortcuts_contracts() -> None:
    src = ROOT / "frontend/src"
    create = (src / "components/CreateView.vue").read_text(encoding="utf-8")
    drawer = (src / "components/StoryDrawer.vue").read_text(encoding="utf-8")
    assert "sc-starred-items" in create and "aria-pressed" in create and "收藏" in create
    assert "@click.stop" in create and "快捷键：1/2/3 选幕 · B 剧本抽屉 · Space 跳过幕卡" in drawer
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_o7_json_file_import_and_markdown_notes_contracts() -> None:
    src = ROOT / "frontend/src"
    dialog = (src / "components/BlueprintCheckerDialog.vue").read_text(encoding="utf-8")
    drawer = (src / "components/StoryDrawer.vue").read_text(encoding="utf-8")
    assert "导入 .json 文件" in dialog and "512 * 1024" in dialog and "512KB" in dialog
    assert 'accept=".json,application/json"' in dialog and "FileReader" in dialog
    assert "复制剧情笔记" in drawer and "笔记已复制" in drawer and "copyText" in drawer
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_o8_skeleton_and_sequel_draft_contracts() -> None:
    src = ROOT / "frontend/src"
    player = (src / "components/PlayerView.vue").read_text(encoding="utf-8")
    store = (src / "stores/story.ts").read_text(encoding="utf-8")
    ending = (src / "components/EndingCard.vue").read_text(encoding="utf-8")
    create = (src / "components/CreateView.vue").read_text(encoding="utf-8")
    styles = (src / "styles.css").read_text(encoding="utf-8")
    assert "编剧正在执笔" in player and "narration-skeleton" in player and "skeleton-breathe" in styles and "prefers-reduced-motion" in styles
    assert "同题材再拍" in ending and "draftInspiration" in store and "store.draftInspiration = null" in create
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_o9_streaming_narration_contracts() -> None:
    src = ROOT / "frontend/src"
    stream = (src / "utils/narrationStream.ts").read_text(encoding="utf-8")
    store = (src / "stores/story.ts").read_text(encoding="utf-8")
    player = (src / "components/PlayerView.vue").read_text(encoding="utf-8")
    styles = (src / "styles.css").read_text(encoding="utf-8")
    assert "/narration/stream" in stream and "text/event-stream" in stream and "404" in stream and "405" in stream and "api.narration" in stream
    assert "AbortSignal" in stream and "streamNarration" in store and "streaming" in store
    assert "stream-cursor" in player and "prefers-reduced-motion" in styles
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"


def test_o10_safe_area_focus_and_back_to_top_contracts() -> None:
    src = ROOT / "frontend/src"
    styles = (src / "styles.css").read_text(encoding="utf-8")
    player = (src / "components/PlayerView.vue").read_text(encoding="utf-8")
    assert "env(safe-area-inset-bottom)" in styles and ":focus-visible" in styles
    assert "回到顶部" in player and "scrollY > 320" in player and "prefers-reduced-motion" in player
    forbidden = ("v-html", "innerHTML", "insertAdjacentHTML", "alert(", "document.write", "secret")
    for path in src.rglob("*"):
        if path.is_file():
            source = path.read_text(encoding="utf-8").lower()
            for needle in forbidden:
                assert needle not in source, f"{needle} found in {path}"
