"""追踪台账与细纲契约检查（v0.2.0 新增）。

思路受 Oh Story（zenstory-ai/oh-story-claudecode，MIT）的追踪单源、
双时间线（作者真相/读者已知）与细纲契约启发，本模块为独立实现。
台账格式兼容本项目模板字段，也容忍常见的同义字段名。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .checker import Issue


def _issue(level: str, kind: str, message: str, file: str | None = None) -> "Issue":
    from .checker import Issue
    return Issue(level, kind, message, file)


def _get(d: dict, *names, default=None):
    for n in names:
        if n in d and d[n] is not None:
            return d[n]
    return default


def check_tracking(path: Path) -> list["Issue"]:
    """校验追踪台账 JSON：章号、伏笔到期、双时间线一致性。"""
    issues: list[Issue] = []
    name = path.name
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return [_issue("error", "tracking-unreadable",
                       f"追踪台账读不了：{e}", name)]
    if not isinstance(state, dict):
        return [_issue("error", "tracking-unreadable",
                       "追踪台账顶层必须是 JSON 对象", name)]

    current = _get(state, "current_chapter", "last_chapter", default=0)
    committed = _get(state, "committed_chapter", "last_chapter", default=0)
    revision = state.get("state_revision")
    if revision is not None and (not isinstance(revision, int) or revision < 1):
        issues.append(_issue("error", "tracking-revision",
                             "state_revision 必须是正整数", name))
    for label, value in (("current_chapter", current),
                         ("committed_chapter", committed)):
        if not isinstance(value, int) or value < 0:
            issues.append(_issue("error", "tracking-chapter",
                                 f"{label} 必须是非负整数，当前为 {value!r}", name))
    if isinstance(current, int) and isinstance(committed, int) \
            and committed > current:
        issues.append(_issue(
            "error", "tracking-chapter",
            f"已入账章号 {committed} 大于当前章号 {current}，台账自相矛盾", name))
    if isinstance(current, int) and committed < current:
        issues.append(_issue(
            "warning", "tracking-uncommitted",
            f"当前写到第{current}章但只入账到第{committed}章，"
            "未入账章节的变化可能漏记", name))
    if not str(state.get("next_chapter_promise") or "").strip() \
            and not state.get("next_chapter_commitments"):
        issues.append(_issue(
            "warning", "tracking-no-promise",
            "下一章承诺为空，读者下章等什么没有记账", name))

    # 伏笔：重复 id、埋收倒挂、到期未回收
    foreshadow = _get(state, "active_foreshadowing", "foreshadow", default=[])
    if isinstance(foreshadow, list):
        seen_ids: set[str] = set()
        for f in foreshadow:
            if not isinstance(f, dict):
                continue
            fid = str(f.get("id") or "?")
            if fid in seen_ids:
                issues.append(_issue("error", "foreshadow-duplicate-id",
                                     f"伏笔 id 重复：{fid}", name))
            seen_ids.add(fid)
            planted = _get(f, "planted_chapter", "planted")
            due = _get(f, "due_chapter", "planned_resolution_chapter", "due")
            status = str(f.get("status") or "活跃")
            if isinstance(planted, int) and isinstance(due, int) and due < planted:
                issues.append(_issue(
                    "error", "foreshadow-schedule",
                    f"伏笔 {fid} 预计回收章 {due} 早于埋设章 {planted}", name))
            if isinstance(due, int) and isinstance(current, int) \
                    and due <= current and status in ("活跃", "已埋", "active"):
                issues.append(_issue(
                    "warning", "foreshadow-overdue",
                    f"伏笔 {fid} 预计第{due}章回收，现已写到第{current}章仍活跃",
                    name))

    # 双时间线：作者真相的揭示状态与揭示章必须自洽
    truth = _get(state, "author_truth", "timeline_events", default=[])
    truth_ids: set[str] = set()
    if isinstance(truth, list):
        for e in truth:
            if not isinstance(e, dict):
                continue
            eid = str(e.get("id") or "?")
            truth_ids.add(eid)
            reveal_chapter = e.get("reveal_chapter")
            status = str(_get(e, "reveal_status", "status", default=""))
            if status in ("未揭示", "候选") and reveal_chapter is not None:
                issues.append(_issue(
                    "warning", "timeline-reveal",
                    f"真相 {eid} 状态为「{status}」却填了揭示章 {reveal_chapter}",
                    name))
            if status == "已揭示" and reveal_chapter is None:
                issues.append(_issue(
                    "warning", "timeline-reveal",
                    f"真相 {eid} 已揭示却没记揭示章", name))
            if isinstance(reveal_chapter, int) and isinstance(current, int) \
                    and reveal_chapter <= current and status in ("未揭示", "候选"):
                issues.append(_issue(
                    "warning", "timeline-reveal",
                    f"真相 {eid} 揭示章 {reveal_chapter} 已到，状态仍为「{status}」",
                    name))

    # 角色已知信息引用了不存在的真相 id，疑似记账错误
    characters = _get(state, "character_state", "character_snapshots", default=[])
    if isinstance(characters, dict):
        characters = [{"name": k, **(v or {})} for k, v in characters.items()]
    if isinstance(characters, list) and truth_ids:
        for c in characters:
            if not isinstance(c, dict):
                continue
            for known in c.get("knows") or c.get("knowledge") or []:
                token = str(known).strip()
                if token[:1] in ("E", "F") and token[1:].isdigit() \
                        and token not in truth_ids:
                    issues.append(_issue(
                        "warning", "character-knowledge",
                        f"角色「{c.get('name', '?')}」已知信息引用了不存在的 {token}",
                        name))
    return issues


_OUTLINE_FIELDS = ["核心事件", "字数目标", "属于哪段剧情", "目标情绪",
                   "主角目标", "章首钩子", "爽点"]
_OUTLINE_SECTIONS = ["这章怎么走", "情节安排", "人物关系", "情节细化"]


def check_outline(path: Path) -> list["Issue"]:
    """细纲契约：最低字段与小节齐全才算可执行的细纲。"""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return [_issue("error", "outline-unreadable",
                       f"细纲读不了：{e}", path.name)]
    if not text.strip():
        return [_issue("error", "outline-empty", "细纲为空", path.name)]
    issues: list[Issue] = []
    missing_fields = [f for f in _OUTLINE_FIELDS if f not in text]
    if "单元ID" in text and "属于哪段剧情" in missing_fields:
        missing_fields.remove("属于哪段剧情")
    if missing_fields:
        issues.append(_issue(
            "warning", "outline-missing-fields",
            f"细纲缺字段：{'、'.join(missing_fields)}", path.name))
    missing_sections = [s for s in _OUTLINE_SECTIONS if s not in text]
    if missing_sections:
        issues.append(_issue(
            "warning", "outline-missing-sections",
            f"细纲缺小节：{'、'.join(missing_sections)}", path.name))
    return issues
