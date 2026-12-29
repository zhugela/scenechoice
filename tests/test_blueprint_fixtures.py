"""高覆盖蓝图 fixtures 测试（清理 tech-debt-tracker #3）。

此前大多数测试只复用同一份 3 集单指标结局的 fixture；这里补充：
- 5 集、4 角色、4 结局、双指标联合条件且展示顺序与 priority 不一致的蓝图；
- 最小文本长度（1 字符）与精确 eq/gt 边界条件蓝图；
- 最大文本长度（所有字段顶格 max_length，含多字节中文）与 +1 超限拒收蓝图；
并端到端覆盖 StoryBlueprint → BlueprintValidator → save/load_blueprint → play_engine → load_story_state。
"""

from __future__ import annotations

from collections.abc import Generator
from copy import deepcopy

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base, Episode, StoryStateChange, StoryStatus
from app.schemas.story_blueprint import StoryBlueprint
from app.services.blueprint_validator import BlueprintValidator
from app.services.play_engine import StoryFinished, advance_story
from app.services.story_store import load_blueprint, load_story_state, save_blueprint


def five_episode_dual_metric_blueprint() -> dict:
    """5 集、4 角色、4 结局（双指标联合条件，展示顺序与 priority 倒序）的完整合法蓝图。"""
    episodes = [
        {
            "number": 1,
            "objective": "第 1 集：在断电事故后迅速稳住观测站团队",
            "conflict": "公开故障真相还是独自隐瞒抢修",
            "character_ids": ["lead", "medic"],
            "required_events": ["主电源跳闸", "发现异常日志"],
            "cliffhanger": "备用电池里出现被人为改动的记录",
            "resolution": None,
            "choices": [
                {
                    "id": "e1_cooperate",
                    "text": "向全队通报故障细节并分工抢修",
                    "intent": "建立信任",
                    "effects": [
                        {"metric_id": "trust", "delta": 10},
                        {"metric_id": "sanity", "delta": 5},
                    ],
                    "consequence_hint": "团队凝聚但短期暴露了风险",
                },
                {
                    "id": "e1_solo",
                    "text": "封锁日志并独自处理电路",
                    "intent": "压下消息",
                    "effects": [
                        {"metric_id": "trust", "delta": -15},
                        {"metric_id": "sanity", "delta": -10},
                    ],
                    "consequence_hint": "猜疑滋生且精神承压",
                },
            ],
        },
        {
            "number": 2,
            "objective": "第 2 集：追查篡改备用电池的内部人",
            "conflict": "是否把怀疑对象告诉队医和工程师",
            "character_ids": ["lead", "medic", "engineer"],
            "required_events": ["比对门禁时间", "审阅维修清单"],
            "cliffhanger": "通讯天线在暴雪中被强行切断",
            "resolution": None,
            "choices": [
                {
                    "id": "e2_share",
                    "text": "把门禁记录摊在桌面共同复核",
                    "intent": "透明协作",
                    "effects": [
                        {"metric_id": "trust", "delta": 10},
                        {"metric_id": "sanity", "delta": 5},
                    ],
                    "consequence_hint": "排除误会并稳住大家心态",
                },
                {
                    "id": "e2_conceal",
                    "text": "私下扣留门禁卡暗中监视",
                    "intent": "单线查案",
                    "effects": [
                        {"metric_id": "trust", "delta": -15},
                        {"metric_id": "sanity", "delta": -10},
                    ],
                    "consequence_hint": "同事反感且孤立感加剧",
                },
            ],
        },
        {
            "number": 3,
            "objective": "第 3 集：在暴雪窗口期修复外部通讯天线",
            "conflict": "独自冒寒连续作业还是轮班撤回休整",
            "character_ids": ["lead", "engineer", "director"],
            "required_events": ["风速突破阈值", "天线主轴结冰", "氧气余量告警"],
            "cliffhanger": "主管在频道里发出要求销毁样本的加密指令",
            "resolution": None,
            "choices": [
                {
                    "id": "e3_overtime",
                    "text": "咬牙顶着暴雪连续焊完主轴",
                    "intent": "透支换进度",
                    "effects": [
                        {"metric_id": "trust", "delta": 15},
                        {"metric_id": "sanity", "delta": -25},
                    ],
                    "consequence_hint": "赢得敬佩但神经逼近极限",
                },
                {
                    "id": "e3_retreat",
                    "text": "优先全员撤回舱内等待下一个窗口",
                    "intent": "保全精力",
                    "effects": [
                        {"metric_id": "trust", "delta": -10},
                        {"metric_id": "sanity", "delta": 15},
                    ],
                    "consequence_hint": "任务延期引发抱怨但恢复冷静",
                },
            ],
        },
        {
            "number": 4,
            "objective": "第 4 集：直面主管的加密指令与样本去留",
            "conflict": "正面硬刚主管还是稳步搜集联署证据",
            "character_ids": ["lead", "medic", "engineer", "director"],
            "required_events": ["破译加密指令", "锁定实验样本"],
            "cliffhanger": "撤离直升机提前给出最后十分钟登机通牒",
            "resolution": None,
            "choices": [
                {
                    "id": "e4_confront",
                    "text": "在全站广播里公开与主管对峙",
                    "intent": "正面决裂",
                    "effects": [
                        {"metric_id": "trust", "delta": 15},
                        {"metric_id": "sanity", "delta": -20},
                    ],
                    "consequence_hint": "站稳道义高地但情绪极度透支",
                },
                {
                    "id": "e4_stabilize",
                    "text": "安抚队员并完成双人备份签字",
                    "intent": "稳健留证",
                    "effects": [
                        {"metric_id": "trust", "delta": 5},
                        {"metric_id": "sanity", "delta": 10},
                    ],
                    "consequence_hint": "各方逐步站队且情绪稳定",
                },
            ],
        },
        {
            "number": 5,
            "objective": "第 5 集：决定携带样本撤离还是放弃证据保命",
            "conflict": "最后十分钟内的信任与意志终极考验",
            "character_ids": ["lead", "medic", "engineer", "director"],
            "required_events": ["全员集结停机坪", "提交最终样本箱"],
            "cliffhanger": None,
            "resolution": "暴雪停歇，观测站全员随直升机离开并交出最终记录",
            "choices": [
                {
                    "id": "e5_resolve",
                    "text": "全员护送样本箱并同步公开备份",
                    "intent": "守住底线",
                    "effects": [
                        {"metric_id": "trust", "delta": 10},
                        {"metric_id": "sanity", "delta": 10},
                    ],
                    "consequence_hint": "彼此托付完成最后一步",
                },
                {
                    "id": "e5_collapse",
                    "text": "扔下样本箱在混乱中抢先登机",
                    "intent": "彻底放弃",
                    "effects": [
                        {"metric_id": "trust", "delta": -30},
                        {"metric_id": "sanity", "delta": -30},
                    ],
                    "consequence_hint": "团队信任和心理防线双双崩塌",
                },
            ],
        },
    ]

    return {
        "title": "极夜观测站五日谈",
        "logline": "极地观测站断电后，队长在五集内查明破坏者并守住团队信任与理智。",
        "genre": "极地悬疑",
        "theme": "真相、信任与清醒的代价",
        "episode_count": 5,
        "characters": [
            {
                "id": "lead",
                "name": "沈航",
                "role": "观测站代理队长",
                "goal": "带全员平安撤离并带回真实样本",
                "secret": "三年前曾在同类事故中签过妥协协议",
                "personality": ["克制", "固执", "担责"],
            },
            {
                "id": "medic",
                "name": "林岚",
                "role": "随队心理与急救医生",
                "goal": "防止极夜高压下出现失控伤亡",
                "secret": "早就察觉站内镇静剂库存异常",
                "personality": ["冷静", "敏锐"],
            },
            {
                "id": "engineer",
                "name": "周锐",
                "role": "电力与通讯工程师",
                "goal": "保住主备供电与对外联络",
                "secret": "偷偷留了一份原始系统镜像",
                "personality": ["直爽", "硬气"],
            },
            {
                "id": "director",
                "name": "顾明",
                "role": "项目驻站主管",
                "goal": "在撤离前抹平实验事故痕迹",
                "secret": "亲手下令改动了备用电池日志",
                "personality": ["老练", "功利"],
            },
        ],
        "metrics": [
            {
                "id": "trust",
                "name": "团队信任",
                "description": "队员是否愿意把背后交给队长",
                "initial_value": 50,
                "low_label": "分崩离析",
                "high_label": "生死相托",
            },
            {
                "id": "sanity",
                "name": "心理防线",
                "description": "极夜高压下的情绪与判断稳定度",
                "initial_value": 50,
                "low_label": "精神透支",
                "high_label": "清醒如初",
            },
        ],
        "episodes": episodes,
        # 故意按 priority 倒序 [4, 3, 2, 1] 摆放，同时验证展示顺序保留与优先级判定
        "endings": [
            {
                "id": "quiet_drift",
                "title": "风雪余生",
                "summary": "全员安全返航，但真相和裂痕都被留在了极夜里。",
                "category": "mixed",
                "conditions": [
                    {"metric_id": "trust", "operator": "gte", "value": 0},
                    {"metric_id": "sanity", "operator": "lte", "value": 100},
                ],
                "priority": 4,
            },
            {
                "id": "hollow_victory",
                "title": "燃尽换真相",
                "summary": "你赢得了全队信任并带回真相，但自己彻底耗干了心力。",
                "category": "mixed",
                "conditions": [
                    {"metric_id": "trust", "operator": "gte", "value": 70},
                    {"metric_id": "sanity", "operator": "lt", "value": 60},
                ],
                "priority": 3,
            },
            {
                "id": "dual_collapse",
                "title": "极夜失控",
                "summary": "信任与理智同时跌破底线，样本遗失，团队在沉默中解散。",
                "category": "low",
                "conditions": [
                    {"metric_id": "trust", "operator": "lte", "value": 30},
                    {"metric_id": "sanity", "operator": "lte", "value": 30},
                ],
                "priority": 2,
            },
            {
                "id": "dual_triumph",
                "title": "破晓同归",
                "summary": "你守住了全队信任也保住了清醒，样本完整公开，无人掉队。",
                "category": "high",
                "conditions": [
                    {"metric_id": "trust", "operator": "gte", "value": 70},
                    {"metric_id": "sanity", "operator": "gte", "value": 60},
                ],
                "priority": 1,
            },
        ],
    }


def min_boundary_text_blueprint() -> dict:
    """所有文本字段均为 min_length=1、初始值在 0/100 边界、结局覆盖 eq/gt 的最小蓝图。"""
    episodes = []
    for number in range(1, 4):
        episodes.append(
            {
                "number": number,
                "objective": "目",
                "conflict": "冲",
                "character_ids": ["a"],
                "required_events": ["事"],
                "cliffhanger": "悬" if number < 3 else None,
                "resolution": "结" if number == 3 else None,
                "choices": [
                    {
                        "id": f"c{number}_a",
                        "text": "甲",
                        "intent": "升",
                        "effects": [
                            {"metric_id": "m1", "delta": 30},
                            {"metric_id": "m2", "delta": -10},
                        ],
                        "consequence_hint": "变",
                    },
                    {
                        "id": f"c{number}_b",
                        "text": "乙",
                        "intent": "稳",
                        "effects": [
                            {"metric_id": "m1", "delta": -10},
                            {"metric_id": "m2", "delta": 30},
                        ],
                        "consequence_hint": "守",
                    },
                ],
            }
        )

    return {
        "title": "剧",
        "logline": "引",
        "genre": "类",
        "theme": "题",
        "episode_count": 3,
        "characters": [
            {
                "id": "a",
                "name": "甲",
                "role": "角",
                "goal": "愿",
                "secret": "秘",
                "personality": ["冷"],
            },
            {
                "id": "b",
                "name": "乙",
                "role": "配",
                "goal": "利",
                "secret": "藏",
                "personality": ["热"],
            },
        ],
        "metrics": [
            {
                "id": "m1",
                "name": "衡",
                "description": "述",
                "initial_value": 0,
                "low_label": "低",
                "high_label": "高",
            },
            {
                "id": "m2",
                "name": "稳",
                "description": "描",
                "initial_value": 100,
                "low_label": "弱",
                "high_label": "强",
            },
        ],
        "episodes": episodes,
        "endings": [
            {
                "id": "zero_pin",
                "title": "零",
                "summary": "底",
                "category": "low",
                "conditions": [
                    {"metric_id": "m1", "operator": "eq", "value": 0},
                    {"metric_id": "m2", "operator": "eq", "value": 100},
                ],
                "priority": 1,
            },
            {
                "id": "high_pin",
                "title": "满",
                "summary": "顶",
                "category": "high",
                "conditions": [
                    {"metric_id": "m1", "operator": "gt", "value": 80},
                    {"metric_id": "m2", "operator": "gte", "value": 70},
                ],
                "priority": 2,
            },
            {
                "id": "mid_pin",
                "title": "中",
                "summary": "平",
                "category": "mixed",
                "conditions": [
                    {"metric_id": "m1", "operator": "gt", "value": 0},
                    {"metric_id": "m2", "operator": "lt", "value": 100},
                ],
                "priority": 3,
            },
        ],
    }


def max_boundary_text_blueprint() -> dict:
    """5 集、4 角色、每个字符串字段均顶格达到 max_length（含中文字符）的极限边界蓝图。"""
    episodes = []
    for number in range(1, 6):
        episodes.append(
            {
                "number": number,
                "objective": "目" * 200,
                "conflict": "冲" * 200,
                "character_ids": ["char_1", "char_2", "char_3", "char_4"],
                "required_events": ["事件一", "事件二", "事件三"],
                "cliffhanger": ("悬" * 200) if number < 5 else None,
                "resolution": ("收" * 300) if number == 5 else None,
                "choices": [
                    {
                        "id": f"ep{number}_push",
                        "text": "选" * 120,
                        "intent": "意" * 120,
                        "effects": [
                            {"metric_id": "alpha", "delta": 30},
                            {"metric_id": "beta", "delta": 15},
                        ],
                        "consequence_hint": "果" * 200,
                    },
                    {
                        "id": f"ep{number}_pull",
                        "text": "退" * 120,
                        "intent": "避" * 120,
                        "effects": [
                            {"metric_id": "alpha", "delta": -30},
                            {"metric_id": "beta", "delta": -15},
                        ],
                        "consequence_hint": "危" * 200,
                    },
                ],
            }
        )

    return {
        "title": "标" * 60,
        "logline": "概" * 200,
        "genre": "类" * 40,
        "theme": "题" * 100,
        "episode_count": 5,
        "characters": [
            {
                "id": f"char_{idx}",
                "name": "名" * 30,
                "role": "职" * 80,
                "goal": "志" * 200,
                "secret": "密" * 200,
                "personality": ["沉稳", "敏锐", "果断"],
            }
            for idx in range(1, 5)
        ],
        "metrics": [
            {
                "id": "alpha",
                "name": "甲" * 30,
                "description": "述" * 150,
                "initial_value": 50,
                "low_label": "低" * 30,
                "high_label": "高" * 30,
            },
            {
                "id": "beta",
                "name": "乙" * 30,
                "description": "明" * 150,
                "initial_value": 50,
                "low_label": "弱" * 30,
                "high_label": "强" * 30,
            },
        ],
        "episodes": episodes,
        "endings": [
            {
                "id": "end_low",
                "title": "低" * 60,
                "summary": "沉" * 300,
                "category": "low",
                "conditions": [
                    {"metric_id": "alpha", "operator": "eq", "value": 0},
                    {"metric_id": "beta", "operator": "lte", "value": 20},
                ],
                "priority": 1,
            },
            {
                "id": "end_high",
                "title": "高" * 60,
                "summary": "胜" * 300,
                "category": "high",
                "conditions": [
                    {"metric_id": "alpha", "operator": "eq", "value": 100},
                    {"metric_id": "beta", "operator": "gte", "value": 80},
                ],
                "priority": 2,
            },
            {
                "id": "end_mixed",
                "title": "中" * 60,
                "summary": "稳" * 300,
                "category": "mixed",
                "conditions": [
                    {"metric_id": "alpha", "operator": "gt", "value": 0},
                    {"metric_id": "alpha", "operator": "lt", "value": 100},
                ],
                "priority": 3,
            },
        ],
    }


@pytest.fixture
def session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        yield factory
    finally:
        engine.dispose()


def _save(factory: sessionmaker[Session], data: dict) -> tuple[str, StoryBlueprint]:
    blueprint = StoryBlueprint.model_validate(data)
    assert BlueprintValidator().validate(blueprint) == []
    with factory() as session:
        story = save_blueprint(session, blueprint)
        return story.public_id, blueprint


@pytest.mark.parametrize(
    "builder",
    [
        pytest.param(five_episode_dual_metric_blueprint, id="5ep-dual-metric"),
        pytest.param(min_boundary_text_blueprint, id="min-boundary-text"),
        pytest.param(max_boundary_text_blueprint, id="max-boundary-text"),
    ],
)
def test_all_high_coverage_fixtures_pass_schema_validator_and_db_roundtrip(
    session_factory: sessionmaker[Session], builder
) -> None:
    public_id, original = _save(session_factory, builder())

    with session_factory() as session:
        restored = load_blueprint(session, public_id)

    assert restored == original


@pytest.mark.parametrize(
    ("choices", "expected_metrics", "expected_ending", "expected_category"),
    [
        pytest.param(
            ("e1_cooperate", "e2_share", "e3_retreat", "e4_stabilize", "e5_resolve"),
            {"trust": 75, "sanity": 95},
            "dual_triumph",
            "high",
            id="high-dual-metric-beats-catchall-by-priority",
        ),
        pytest.param(
            ("e1_solo", "e2_conceal", "e3_retreat", "e4_confront", "e5_collapse"),
            {"trust": 0, "sanity": 0},
            "dual_collapse",
            "low",
            id="low-dual-metric-with-zero-clamping",
        ),
        pytest.param(
            ("e1_cooperate", "e2_share", "e3_overtime", "e4_confront", "e5_resolve"),
            {"trust": 100, "sanity": 25},
            "hollow_victory",
            "mixed",
            id="mixed-high-trust-low-sanity-with-100-clamping",
        ),
        pytest.param(
            ("e1_cooperate", "e2_conceal", "e3_retreat", "e4_stabilize", "e5_resolve"),
            {"trust": 50, "sanity": 80},
            "quiet_drift",
            "mixed",
            id="mixed-fallback-ending",
        ),
    ],
)
def test_five_episode_dual_metric_full_playthrough_paths(
    session_factory: sessionmaker[Session],
    choices: tuple[str, ...],
    expected_metrics: dict[str, int],
    expected_ending: str,
    expected_category: str,
) -> None:
    public_id, _ = _save(session_factory, five_episode_dual_metric_blueprint())

    outcomes = []
    with session_factory() as session:
        for episode_num, choice_key in enumerate(choices, start=1):
            outcome = advance_story(session, public_id, choice_key)
            outcomes.append(outcome)
            assert outcome.episode_number == episode_num
            if episode_num < 5:
                assert outcome.story_status == StoryStatus.IN_PROGRESS.value
                assert outcome.next_episode_number == episode_num + 1
                assert outcome.ending_key is None
            else:
                assert outcome.story_status == StoryStatus.COMPLETED.value
                assert outcome.next_episode_number is None

    final = outcomes[-1]
    assert final.metrics == expected_metrics
    assert final.ending_key == expected_ending

    # 校验 5 集全部落成 completed、事件序号严格连续、load_story_state 准确返回已达成结局
    with session_factory() as session:
        episodes = list(
            session.scalars(
                select(Episode)
                .join(Episode.story)
                .where(Episode.story.has(public_id=public_id))
                .order_by(Episode.number)
            )
        )
        assert [(ep.number, ep.status) for ep in episodes] == [
            (1, "completed"),
            (2, "completed"),
            (3, "completed"),
            (4, "completed"),
            (5, "completed"),
        ]

        changes = list(
            session.scalars(
                select(StoryStateChange)
                .join(StoryStateChange.story)
                .where(StoryStateChange.story.has(public_id=public_id))
                .order_by(StoryStateChange.sequence)
            )
        )
        assert [c.sequence for c in changes] == list(range(1, len(changes) + 1))
        assert changes[-1].sequence == final.sequence

        snapshot = load_story_state(session, public_id, change_limit=1)
        assert snapshot is not None
        assert snapshot.reached_ending is not None
        assert snapshot.reached_ending.key == expected_ending
        assert snapshot.reached_ending.category == expected_category

        # 完结后再推进必须拒收
        with pytest.raises(StoryFinished):
            advance_story(session, public_id, "e5_resolve")


def test_min_boundary_blueprint_reaches_exact_eq_0_and_100_endings(
    session_factory: sessionmaker[Session],
) -> None:
    # 全部选乙：m1 从 0 每次 -10 夹在 0，m2 从 100 每次 +30 夹在 100 → 精准命中 eq 0 & eq 100
    low_id, _ = _save(session_factory, min_boundary_text_blueprint())
    with session_factory() as session:
        for choice in ("c1_b", "c2_b", "c3_b"):
            low_outcome = advance_story(session, low_id, choice)
    assert low_outcome.metrics == {"m1": 0, "m2": 100}
    assert low_outcome.ending_key == "zero_pin"

    # 全部选甲：m1 = 0+30*3 = 90 (>80)，m2 = 100-10*3 = 70 (>=70) → 精准命中高结局边界
    high_id, _ = _save(session_factory, min_boundary_text_blueprint())
    with session_factory() as session:
        for choice in ("c1_a", "c2_a", "c3_a"):
            high_outcome = advance_story(session, high_id, choice)
    assert high_outcome.metrics == {"m1": 90, "m2": 70}
    assert high_outcome.ending_key == "high_pin"

    # 混合选择：m1 = 0+30-10+30 = 50 (>0)，m2 = 100-10+30-10 = 90 (<100) → 命中混合结局
    mid_id, _ = _save(session_factory, min_boundary_text_blueprint())
    with session_factory() as session:
        for choice in ("c1_a", "c2_b", "c3_a"):
            mid_outcome = advance_story(session, mid_id, choice)
    assert mid_outcome.metrics == {"m1": 50, "m2": 90}
    assert mid_outcome.ending_key == "mid_pin"


def test_max_boundary_text_five_episode_playthrough_end_to_end(
    session_factory: sessionmaker[Session],
) -> None:
    """所有字段顶格 max_length（含中文多字节）且 5 集通关，确保 ORM/SQLite 无截断或约束异常。"""
    public_id, _ = _save(session_factory, max_boundary_text_blueprint())

    with session_factory() as session:
        for ep in range(1, 6):
            outcome = advance_story(session, public_id, f"ep{ep}_push")
        snapshot = load_story_state(session, public_id, change_limit=5)

    assert outcome.story_status == StoryStatus.COMPLETED.value
    assert outcome.metrics == {"alpha": 100, "beta": 100}
    assert outcome.ending_key == "end_high"
    assert snapshot is not None
    assert snapshot.reached_ending is not None
    assert len(snapshot.reached_ending.title) == 60
    assert len(snapshot.reached_ending.summary) == 300


def _mutate_max_plus_one(data: dict, field_path: str, limit: int) -> None:
    oversized = "超" * (limit + 1)
    if field_path in {"title", "logline", "genre", "theme"}:
        data[field_path] = oversized
    elif field_path.startswith("character."):
        data["characters"][0][field_path.split(".", 1)[1]] = oversized
    elif field_path.startswith("metric."):
        data["metrics"][0][field_path.split(".", 1)[1]] = oversized
    elif field_path == "episode.resolution":
        data["episodes"][-1]["resolution"] = oversized
    elif field_path.startswith("episode."):
        data["episodes"][0][field_path.split(".", 1)[1]] = oversized
    elif field_path.startswith("choice."):
        data["episodes"][0]["choices"][0][field_path.split(".", 1)[1]] = oversized
    elif field_path.startswith("ending."):
        data["endings"][0][field_path.split(".", 1)[1]] = oversized
    else:
        raise AssertionError(f"unknown field path: {field_path}")


@pytest.mark.parametrize(
    ("field_path", "max_limit"),
    [
        ("title", 60),
        ("logline", 200),
        ("genre", 40),
        ("theme", 100),
        ("character.name", 30),
        ("character.role", 80),
        ("character.goal", 200),
        ("character.secret", 200),
        ("metric.name", 30),
        ("metric.description", 150),
        ("metric.low_label", 30),
        ("metric.high_label", 30),
        ("episode.objective", 200),
        ("episode.conflict", 200),
        ("episode.cliffhanger", 200),
        ("episode.resolution", 300),
        ("choice.text", 120),
        ("choice.intent", 120),
        ("choice.consequence_hint", 200),
        ("ending.title", 60),
        ("ending.summary", 300),
    ],
)
def test_schema_rejects_every_text_field_one_char_over_max_length(
    field_path: str, max_limit: int
) -> None:
    data = deepcopy(max_boundary_text_blueprint())
    _mutate_max_plus_one(data, field_path, max_limit)
    with pytest.raises(ValidationError):
        StoryBlueprint.model_validate(data)


@pytest.mark.parametrize(
    "field_path",
    [
        "title",
        "logline",
        "genre",
        "theme",
        "character.name",
        "character.role",
        "character.goal",
        "character.secret",
        "metric.name",
        "metric.description",
        "metric.low_label",
        "metric.high_label",
        "episode.objective",
        "episode.conflict",
        "choice.text",
        "choice.intent",
        "choice.consequence_hint",
        "ending.title",
        "ending.summary",
    ],
)
def test_schema_rejects_empty_string_on_required_text_fields(field_path: str) -> None:
    data = deepcopy(min_boundary_text_blueprint())
    if field_path in {"title", "logline", "genre", "theme"}:
        data[field_path] = ""
    elif field_path.startswith("character."):
        data["characters"][0][field_path.split(".", 1)[1]] = ""
    elif field_path.startswith("metric."):
        data["metrics"][0][field_path.split(".", 1)[1]] = ""
    elif field_path.startswith("episode."):
        data["episodes"][0][field_path.split(".", 1)[1]] = ""
    elif field_path.startswith("choice."):
        data["episodes"][0]["choices"][0][field_path.split(".", 1)[1]] = ""
    elif field_path.startswith("ending."):
        data["endings"][0][field_path.split(".", 1)[1]] = ""

    with pytest.raises(ValidationError):
        StoryBlueprint.model_validate(data)
