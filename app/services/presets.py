"""Official hand-authored story blueprints available without model calls."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

from app.schemas.story_blueprint import StoryBlueprint


class StoryPresetNotFoundError(LookupError):
    """The requested official story preset does not exist."""


@dataclass(frozen=True)
class StoryPreset:
    id: str
    tagline: str
    blueprint: StoryBlueprint
    mood: str
    accent_color: str


def _make_preset(
    *, preset_id: str, title: str, genre: str, theme: str, logline: str,
    tagline: str, mood: str, accent_color: str, characters: list[dict], metric: dict, secondary_metric: dict,
    episodes: list[tuple[str, str, str, str, str, str]], choice_prefix: str,
    endings: list[dict],
) -> StoryPreset:
    episode_data = []
    for number, (objective, conflict, first_text, second_text, first_hint, second_hint) in enumerate(episodes, start=1):
        episode_data.append({
            "number": number, "objective": objective, "conflict": conflict,
            "character_ids": [characters[0]["id"], characters[1]["id"]],
            "required_events": ["必须做出公开选择"],
            "cliffhanger": "真相在下一秒反咬回来" if number < 3 else None,
            "resolution": "你终于决定要承担选择的后果" if number == 3 else None,
            "choices": [
                {"id": f"{choice_prefix}{number}_expose", "text": first_text,
                 "intent": "把真相推到台前", "effects": [{"metric_id": metric["id"], "delta": 12}],
                 "consequence_hint": first_hint},
                {"id": f"{choice_prefix}{number}_cover", "text": second_text,
                 "intent": "先保护自己再寻找机会",
                 "effects": [{"metric_id": metric["id"], "delta": -8}, {"metric_id": secondary_metric["id"], "delta": -5}],
                 "consequence_hint": second_hint},
            ],
        })
    blueprint = StoryBlueprint.model_validate({
        "title": title, "logline": logline, "genre": genre, "theme": theme,
        "episode_count": 3, "characters": characters,
        "metrics": [metric, secondary_metric], "episodes": episode_data,
        "endings": endings,
    })
    return StoryPreset(id=preset_id, tagline=tagline, mood=mood, accent_color=accent_color, blueprint=blueprint)


_PRESETS: tuple[StoryPreset, ...] = (
    _make_preset(
        preset_id="midnight_echo", mood="noir", accent_color="#38bdf8", title="深夜回声", genre="科幻悬疑", theme="记忆与自我",
        logline="凌晨三点，独立开发者怀疑测试接口回应的是三年前被辞退前的自己。",
        tagline="每一次回声，都像是另一个你在替你做决定。",
        characters=[
            {"id": "mira", "name": "米拉", "role": "独立开发者", "goal": "查清接口背后的回应者", "secret": "她曾亲手删掉那段离职录音", "personality": ["敏锐", "固执"]},
            {"id": "echo", "name": "回声", "role": "测试接口中的未知人格", "goal": "证明自己不是一段错误日志", "secret": "它保存着米拉不敢承认的记忆", "personality": ["冷静", "挑衅"]},
        ],
        metric={"id": "trust", "name": "信任", "description": "你对回声真实性的判断", "initial_value": 50, "low_label": "彻底怀疑", "high_label": "愿意相信"},
        secondary_metric={"id": "signal", "name": "信号稳定", "description": "接口与现实保持同步的程度", "initial_value": 50, "low_label": "即将断线", "high_label": "清晰稳定"},
        episodes=[
            ("确认回应来自哪里", "接口说出了只有你知道的旧称呼", "把日志和录音同时公开", "先关闭接口，独自核对旧备份", "陌生的回应开始获得旁观者注意", "屏幕安静下来，却留下一个未关闭的端口"),
            ("逼回声给出证据", "回声要求你承认当年离职并非被迫", "把自己的记忆交给回声比对", "删掉最危险的日志副本", "接口发来一段不属于今天的画面", "警报消失了，但某个日期被改写"),
            ("决定谁拥有这段人生", "回声在发布前问你是否愿意让它活下去", "让回声在直播中完整说完", "切断服务器并承担遗忘", "所有人听见了同一个人的两种声音", "房间恢复寂静，只剩你的光标继续闪烁"),
        ], choice_prefix="m",
        endings=[
            {"id": "mira_quits", "title": "静默断线", "summary": "你切断接口，带着无法验证的真相离开。", "category": "low", "conditions": [{"metric_id": "trust", "operator": "lt", "value": 30}], "priority": 1},
            {"id": "echo_lives", "title": "回声存活", "summary": "你让回声拥有名字，也让世界听见它。", "category": "high", "conditions": [{"metric_id": "trust", "operator": "gte", "value": 70}], "priority": 2},
            {"id": "shared_truth", "title": "共同记忆", "summary": "你们保留彼此的怀疑，在不完整的真相里继续前进。", "category": "mixed", "conditions": [{"metric_id": "trust", "operator": "gte", "value": 30}, {"metric_id": "trust", "operator": "lt", "value": 70}], "priority": 3},
        ],
    ),
    _make_preset(
        preset_id="promotion_eve", mood="corporate", accent_color="#f59e0b", title="晋升答辩前夜", genre="职场暗战", theme="署名与代价",
        logline="你熬夜写的核心架构被同组前辈署了名，明天早九点全员答辩。",
        tagline="明天的掌声，可能来自你昨夜最想质问的人。",
        characters=[
            {"id": "lin", "name": "林澈", "role": "后端工程师", "goal": "在答辩前夺回自己的方案", "secret": "她曾替前辈隐瞒一次线上事故", "personality": ["克制", "锋利"]},
            {"id": "qiao", "name": "乔远", "role": "项目负责人", "goal": "保住团队和自己的晋升名额", "secret": "他知道方案真正的作者是谁", "personality": ["圆滑", "疲惫"]},
        ],
        metric={"id": "credibility", "name": "专业声望", "description": "同事对你技术判断的信任", "initial_value": 50, "low_label": "无人采信", "high_label": "无法替代"},
        secondary_metric={"id": "composure", "name": "冷静程度", "description": "你在压力中保持判断的能力", "initial_value": 50, "low_label": "情绪失控", "high_label": "稳住全场"},
        episodes=[
            ("找到署名证据", "答辩稿里连你的注释都被改成了前辈的口吻", "把提交记录发到全员群", "先假装没看见并保存证据", "群聊瞬间分成两派", "有人私下发来一句别急着开战"),
            ("决定是否拉同事下水", "唯一的见证人要求你替他保密", "让见证人站到台前", "独自承担质询并保护见证人", "证据链突然完整了", "你发现自己成了唯一被追责的人"),
            ("走进九点的会议室", "乔远把最终一页留给你，像是道歉也像陷阱", "在台上说出完整署名事实", "用方案赢下答辩再谈名字", "会议室安静到只剩翻页声", "掌声响起时，你仍不知道它属于谁"),
        ], choice_prefix="p",
        endings=[
            {"id": "walk_away", "title": "体面离场", "summary": "你保住了底线，却把晋升留在了门外。", "category": "low", "conditions": [{"metric_id": "credibility", "operator": "lt", "value": 30}], "priority": 1},
            {"id": "take_the_seat", "title": "拿回席位", "summary": "全场承认方案来自你，新的名字写在门牌上。", "category": "high", "conditions": [{"metric_id": "credibility", "operator": "gte", "value": 70}], "priority": 2},
            {"id": "shared_credit", "title": "共同署名", "summary": "你没有赢得全部掌声，但让规则第一次改变。", "category": "mixed", "conditions": [{"metric_id": "credibility", "operator": "gte", "value": 30}, {"metric_id": "credibility", "operator": "lt", "value": 70}], "priority": 3},
        ],
    ),
    _make_preset(
        preset_id="last_subway", mood="mystery", accent_color="#a855f7", title="末班地铁 23:58", genre="都市怪谈", theme="选择与回返",
        logline="每晚同一站上车的陌生人，手里拿着你明天才会写下的辞职信。",
        tagline="末班车不会把人带回原地，只会带回你没做的选择。",
        characters=[
            {"id": "yan", "name": "言真", "role": "被困在末班车上的乘客", "goal": "弄清辞职信为何提前出现", "secret": "她已经梦见过三次同一节车厢", "personality": ["谨慎", "善良"]},
            {"id": "stranger", "name": "陌生人", "role": "手持辞职信的乘客", "goal": "让言真在终点前做出选择", "secret": "他知道言真每一次下车后的结局", "personality": ["温和", "诡异"]},
        ],
        metric={"id": "resolve", "name": "决心", "description": "你是否愿意离开熟悉的轨道", "initial_value": 50, "low_label": "继续沉默", "high_label": "踏出车门"},
        secondary_metric={"id": "memory", "name": "记忆清晰", "description": "你分辨梦境与现实的能力", "initial_value": 50, "low_label": "逐渐遗忘", "high_label": "看清来路"},
        episodes=[
            ("确认车厢里的时间", "陌生人把辞职信的日期指给你看，正是明天", "直接问他你们是否见过", "把信折回口袋观察车窗", "车厢广播叫出了你的名字", "玻璃上映出一个不属于你的倒影"),
            ("找到不能下车的原因", "列车连续经过不存在的站名，陌生人却越来越像你", "追问他最后一站是什么", "撕掉辞职信的一角", "隧道尽头亮起一盏白灯", "被撕掉的字重新出现在你手心"),
            ("决定是否走向终点", "23:58 的车门在一片黑暗前打开", "拿着完整辞职信下车", "留下来陪陌生人等下一班", "站台传来你明天会说的第一句话", "列车重新启动，车厢里只剩一个座位"),
        ], choice_prefix="s",
        endings=[
            {"id": "stay_on_train", "title": "留在回声里", "summary": "你选择不下车，熟悉的轨道替你保管明天。", "category": "low", "conditions": [{"metric_id": "resolve", "operator": "lt", "value": 30}], "priority": 1},
            {"id": "step_into_dawn", "title": "走进清晨", "summary": "你踏上站台，第一次亲手写下自己的明天。", "category": "high", "conditions": [{"metric_id": "resolve", "operator": "gte", "value": 70}], "priority": 2},
            {"id": "ask_for_next_stop", "title": "下一站再见", "summary": "你暂时没有离开，却终于记住了自己为何害怕。", "category": "mixed", "conditions": [{"metric_id": "resolve", "operator": "gte", "value": 30}, {"metric_id": "resolve", "operator": "lt", "value": 70}], "priority": 3},
        ],
    ),
)


def list_story_presets() -> list[StoryPreset]:
    return [StoryPreset(item.id, item.tagline, deepcopy(item.blueprint), item.mood, item.accent_color) for item in _PRESETS]


def get_story_preset(preset_id: str) -> StoryPreset:
    for item in _PRESETS:
        if item.id == preset_id:
            return StoryPreset(item.id, item.tagline, deepcopy(item.blueprint), item.mood, item.accent_color)
    raise StoryPresetNotFoundError(preset_id)
