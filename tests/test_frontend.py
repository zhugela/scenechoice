"""The M3 minimal frontend is served by the app itself, so it needs its own test.

Two failure modes worth guarding: the file silently missing from the package
(404 in production, green tests everywhere else) and the route returning JSON
because a later edit "simplified" it back into an API endpoint.
"""

from fastapi.testclient import TestClient

from app.main import create_app


def test_ui_page_is_served_from_the_package() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/ui")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    body = response.text
    # 页面上必须真的接上这几个接口，否则它只是个空壳。
    assert "幕择 SceneChoice" in body
    assert "/api/stories" in body
    # 断言到具体用法，避免只出现同名字样就通过（AI 审查提的这条）
    assert "storyState.latest_narration" in body
    assert "<script>" in body


def test_root_redirects_to_the_ui() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/", follow_redirects=False)

    assert response.status_code in (302, 307)
    assert response.headers["location"] == "/ui"


def test_ui_requests_narration_with_post() -> None:
    with TestClient(create_app()) as client:
        body = client.get("/ui").text

    path = "`/api/stories/${state.story.public_id}/narrations/${sequence}`"
    assert f"api.post({path})" in body
    assert f"api.get({path})" not in body
    assert "POST /api/stories/{id}/narrations/{seq}" in body


def test_ui_renders_reached_ending_separately_as_text() -> None:
    with TestClient(create_app()) as client:
        body = client.get("/ui").text

    assert 'id="ending"' in body
    assert '$("ending").replaceChildren()' in body
    render = body.split("function render() {", 1)[1].split("function renderNarration", 1)[0]
    assert "storyState.reached_ending" in render
    assert 'const card = $("ending")' in render
    assert "title.textContent" in render
    assert "ending.title" in render and "ending.category" in render
    assert "summary.textContent = ending.summary" in render
    assert "card.append(title, summary)" in render
    assert "insertAdjacentHTML" not in body
    assert "outcome.ending_key" not in body


def test_ui_renders_narration_meta_with_text_content_only() -> None:
    with TestClient(create_app()) as client:
        body = client.get("/ui").text

    assert "innerHTML" not in body
    assert "insertAdjacentHTML" not in body
    narration_fn = body.split("function renderNarration(narration) {", 1)[1].split(
        "async function play(", 1
    )[0]
    assert "meta.textContent" in narration_fn
    assert "narration.sequence" in narration_fn
    assert "narration.model" in narration_fn
    assert "text.textContent = narration.text" in narration_fn
    assert "box.replaceChildren(meta, text)" in narration_fn


def test_ui_includes_mobile_viewport_meta() -> None:
    with TestClient(create_app()) as client:
        body = client.get("/ui").text

    head = body.split("<head>", 1)[1].split("</head>", 1)[0]
    assert '<meta name="viewport" content="width=device-width, initial-scale=1"' in head


def test_ui_preserves_ending_card_and_narration_containers() -> None:
    with TestClient(create_app()) as client:
        body = client.get("/ui").text

    assert '<section id="ending" class="objective" hidden></section>' in body
    assert '<div id="narration"></div>' in body
    assert '$("ending")' in body
    assert '$("narration")' in body


def test_ui_render_returns_early_without_story_state() -> None:
    import re

    with TestClient(create_app()) as client:
        body = client.get("/ui").text

    assert re.search(
        r"function\s+render\s*\(\s*\)\s*\{\s*"
        r"if\s*\(\s*!\s*state\.storyState\s*\)\s*\{?\s*return\b",
        body,
    )


def test_ui_guards_incomplete_stories_and_empty_api_responses() -> None:
    with TestClient(create_app()) as client:
        body = client.get("/ui").text

    render = body.split("function render() {", 1)[1].split("function renderNarration", 1)[0]
    guard = "if (!state.story || !state.storyState) return;"
    assert guard in render
    assert render.index(guard) < render.index("storyState.reached_ending")
    assert "if (!response.ok || !body || body.code !== 0)" in body


def test_ui_links_to_the_new_vertical_app() -> None:
    with TestClient(create_app()) as client:
        body = client.get("/ui").text

    assert '<a class="new-ui-link" href="/app/">新版竖屏界面（/app）</a>' in body
