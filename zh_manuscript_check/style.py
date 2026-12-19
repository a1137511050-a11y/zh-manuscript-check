"""去AI味与退化检查（v0.2.0 新增）。

设计思路受 Oh Story（zenstory-ai/oh-story-claudecode，MIT）的
story-deslop 三层去味与确定性检查器启发，本模块为独立 Python 实现，
不包含其代码。定位是文风软门禁：命中只是线索，不是 AIGC 判定；
有明确靶子的对比、角色口语、直写情绪都可能被误报，须回语境判断。
"""

from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # 避免与 checker 循环导入，运行时只用鸭子类型
    from .checker import Chapter, Issue

# 辩证/公文腔短语：单次出现多为正常表达，成串出现才是 AI 腔信号
_DIALECTIC = ["与其说", "不如说", "一方面", "另一方面", "换言之",
              "某种程度上", "不可否认的是", "值得注意的是", "总而言之"]
# 套词：密度过高才报，单个不报
_CLICHE = ["仿佛", "一丝", "深吸一口气", "缓缓", "微微", "不由得",
           "下意识", "空气仿佛凝固", "指节泛白", "眸色一暗", "喉结"]
_METAPHOR = ["仿佛", "如同", "宛如", "好似", "犹如"]
# 章尾预告腔：只在章末窗口出现才算
_TRAILER = ["才刚刚开始", "没人知道", "命运的齿轮", "这一切都结束了",
            "新的人生才刚刚开始", "这一夜注定"]
_NOT_IS_RE = re.compile(r"不是[^。！？\n]{1,30}而是")
_NEGATION_PARADE_RE = re.compile(r"没有[^，。！？\n]{1,12}[，、]没有")
_VOICE_CONTRAST_RE = re.compile(r"声音不[大高][^。！？\n]{0,10}却")
_CALM_SIMILE_RE = re.compile(r"平[静淡]得好[像似]")

# 退化信号：工程词泄漏与占位拒绝语在正文里永不合法
_ENGINEERING_HARD = ["细纲", "情节点", "任务描述", "写作大纲"]
_ENGINEERING_SOFT = ["本章", "下一章", "上一章", "前文提到", "后文再表"]
_PLACEHOLDER = ["作为AI", "作为 AI", "我无法继续", "此处省略", "待补充",
                "TODO", "占位符", "（略）"]
_TERMINAL = set("。！？…”’」』）)】—~·")
_SENTENCE_SPLIT_RE = re.compile(r"[。！？…]+")


def _issue(level: str, kind: str, message: str, file: str | None = None) -> "Issue":
    from .checker import Issue
    return Issue(level, kind, message, file)


def _label(c: "Chapter") -> str:
    return f"第{c.number}章" if c.number is not None else c.path.name


def _density(count: int, cjk: int) -> float:
    return count * 1000 / cjk if cjk else 0.0


def check_ai_style(chapters: list["Chapter"]) -> list[Issue]:
    """AI 腔句式与密度扫描（软门禁，全部为 warning）。"""
    issues: list[Issue] = []
    for c in chapters:
        text = c.path.read_text(encoding="utf-8", errors="replace")
        label = _label(c)

        def add(kind: str, msg: str) -> None:
            issues.append(_issue("warning", kind, f"{label} {msg}", c.path.name))

        n = len(_NOT_IS_RE.findall(text))
        if n >= 2:
            add("ai-style-not-is", f"「不是…而是」出现 {n} 次，无靶子连刷建议改直写")
        n = sum(text.count(p) for p in _DIALECTIC)
        if n >= 3:
            add("ai-style-dialectic", f"辩证/公文腔短语出现 {n} 次，建议删推导腔")
        n = len(_NEGATION_PARADE_RE.findall(text))
        if n >= 1:
            add("ai-style-negation-parade", f"否定排比「没有…没有…」出现 {n} 次")
        n = len(_VOICE_CONTRAST_RE.findall(text))
        if n >= 1:
            add("ai-style-voice-contrast", f"音量反差腔「声音不大…却」出现 {n} 次")
        n = len(_CALM_SIMILE_RE.findall(text))
        if n >= 1:
            add("ai-style-calm-simile", f"「平静得好像」式生造比喻出现 {n} 次")
        tail = text[-350:]
        hits = [p for p in _TRAILER if p in tail]
        if hits:
            add("ai-style-trailer-ending",
                f"章尾预告腔：{'、'.join(hits)}，建议改具体动作或卡点收尾")
        n = sum(text.count(p) for p in _CLICHE)
        if n >= 5 and _density(n, c.cjk) >= 4:
            add("ai-style-cliche-density",
                f"套词聚集 {n} 次（{ _density(n, c.cjk):.1f}/千字），建议逐处回语境删改")
        n = sum(text.count(p) for p in _METAPHOR)
        if n >= 5 and _density(n, c.cjk) >= 4:
            add("ai-style-metaphor-density",
                f"比喻标记 {n} 次（{_density(n, c.cjk):.1f}/千字），只留最贴画面的")
        for mark, kind, name, per in (("！", "ai-style-exclamation", "感叹号", 8),
                                      ("……", "ai-style-ellipsis", "省略号", 6),
                                      ("——", "ai-style-dash", "破折号", 4)):
            n = text.count(mark)
            if n >= 4 and _density(n, c.cjk) >= per:
                add(kind, f"{name} {n} 次（{_density(n, c.cjk):.1f}/千字），密度偏高")
        # 段落节奏：碎短句连刷或大段不分段
        paras = [p for p in c.paragraphs if len(p) > 2]
        if len(paras) >= 10:
            short_ratio = sum(1 for p in paras if len(p) <= 12) / len(paras)
            if short_ratio >= 0.6:
                add("ai-style-fragmented",
                    f"短段占比 {short_ratio:.0%}，疑似碎句连刷，叙述段建议合并呼吸")
        long_paras = [p for p in paras if len(p) >= 300]
        if long_paras:
            add("ai-style-long-paragraph",
                f"有 {len(long_paras)} 段超过 300 字不分段，竖屏阅读建议按镜头断段")
    return issues


def check_degeneration(chapters: list["Chapter"]) -> list[Issue]:
    """模型退化信号：复读、截断、工程词泄漏、占位拒绝语。"""
    issues: list[Issue] = []
    for c in chapters:
        text = c.path.read_text(encoding="utf-8", errors="replace")
        label = _label(c)

        for word in _ENGINEERING_HARD:
            if word in text:
                issues.append(_issue(
                    "error", "engineering-leak",
                    f"{label} 正文泄漏工程词「{word}」，须改成故事内表达",
                    c.path.name))
        for word in _ENGINEERING_SOFT:
            if word in text:
                issues.append(_issue(
                    "warning", "engineering-leak-soft",
                    f"{label} 出现「{word}」，确认不是作者视角泄漏",
                    c.path.name))
        for word in _PLACEHOLDER:
            if word in text:
                issues.append(_issue(
                    "error", "placeholder-leak",
                    f"{label} 出现占位/拒绝语「{word}」，须补写或删除",
                    c.path.name))
        if "**" in text:
            issues.append(_issue(
                "warning", "markdown-residue",
                f"{label} 有 Markdown 粗体标记「**」残留", c.path.name))
        stripped = text.rstrip()
        if c.cjk >= 50 and stripped and stripped[-1] not in _TERMINAL:
            issues.append(_issue(
                "error", "truncated-chapter",
                f"{label} 结尾未以句末标点收尾，疑似半截断章：…{stripped[-20:]}",
                c.path.name))
        # 同章长句复读（段落级重复另有 duplicate-paragraph 检查）
        sentences = [re.sub(r"\s+", "", s) for s in _SENTENCE_SPLIT_RE.split(text)]
        repeated = [s for s, n in Counter(sentences).items()
                    if n >= 2 and len(s) >= 15]
        if repeated:
            issues.append(_issue(
                "warning", "repeated-sentence",
                f"{label} 有 {len(repeated)} 句长句在同章重复出现，疑似复读",
                c.path.name))
    return issues
