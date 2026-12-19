"""核心检查逻辑：扫描章节文件并生成一致性报告。

零依赖，仅使用 Python 标准库。
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

# 文件名中提取章号的常见写法：
#   第259章 三十七双手.txt / 259_标题.md / chapter-259.txt / ch259.txt
_CHAPTER_PATTERNS = [
    re.compile(r"第\s*(\d+)\s*章"),
    re.compile(r"(?:chapter|chap|ch)[\s_\-]*(\d+)", re.IGNORECASE),
    re.compile(r"^(\d+)[\s_\-.]"),
    re.compile(r"[\s_\-](\d+)[\s_\-.]"),
]

_CJK_RE = re.compile(r"[一-鿿㐀-䶿豈-﫿]")
# 连续重复标点（省略号 …… 和破折号 —— 是正常用法，单独放行）
_DUP_PUNCT_RE = re.compile(r"([，。！？；：、,.!?;:])\1+")
# 半角标点紧贴中文（常见混用）
_HALFWIDTH_RE = re.compile(r"[一-鿿][,.!?;:]|[,.!?;:][一-鿿]")


def extract_chapter_number(filename: str) -> int | None:
    """从文件名提取章号，提取不到返回 None。"""
    stem = Path(filename).stem
    for pat in _CHAPTER_PATTERNS:
        m = pat.search(stem)
        if m:
            return int(m.group(1))
    return None


def count_cjk(text: str) -> int:
    """统计中文字符数（不含标点、空格、英文）。"""
    return len(_CJK_RE.findall(text))


def count_chars(text: str) -> int:
    """统计非空白字符数（接近平台字数口径）。"""
    return len(re.sub(r"\s+", "", text))


def split_paragraphs(text: str) -> list[str]:
    """按空行切分段落；无空行时退化为按行切分。"""
    blocks = re.split(r"\n\s*\n", text.strip())
    if len(blocks) == 1:
        blocks = [ln for ln in text.splitlines() if ln.strip()]
    return [b.strip() for b in blocks if b.strip()]


@dataclass
class Chapter:
    path: Path
    number: int | None
    title: str
    cjk: int
    chars: int
    paragraphs: list[str] = field(default_factory=list)


@dataclass
class Issue:
    level: str  # "error" | "warning"
    kind: str
    message: str
    file: str | None = None

    def to_dict(self) -> dict:
        return {"level": self.level, "kind": self.kind,
                "message": self.message, "file": self.file}


def load_chapters(root: Path, exts: tuple[str, ...] = (".txt", ".md")) -> list[Chapter]:
    files = sorted(
        p for p in root.rglob("*")
        if p.is_file() and p.suffix.lower() in exts
    )
    chapters: list[Chapter] = []
    for p in files:
        text = p.read_text(encoding="utf-8", errors="replace")
        paras = split_paragraphs(text)
        title = paras[0][:60] if paras else ""
        chapters.append(Chapter(
            path=p,
            number=extract_chapter_number(p.name),
            title=title,
            cjk=count_cjk(text),
            chars=count_chars(text),
            paragraphs=paras,
        ))
    return chapters


def check_numbering(chapters: list[Chapter]) -> list[Issue]:
    issues: list[Issue] = []
    numbered = [c for c in chapters if c.number is not None]
    for c in chapters:
        if c.number is None:
            issues.append(Issue("warning", "no-chapter-number",
                                "文件名中未找到章号", c.path.name))
    seen: dict[int, list[Chapter]] = {}
    for c in numbered:
        seen.setdefault(c.number, []).append(c)  # type: ignore[arg-type]
    for num, group in sorted(seen.items()):
        if len(group) > 1:
            names = "、".join(g.path.name for g in group)
            issues.append(Issue("error", "duplicate-chapter",
                                f"第{num}章重复出现 {len(group)} 次：{names}"))
    if seen:
        lo, hi = min(seen), max(seen)
        missing = [n for n in range(lo, hi + 1) if n not in seen]
        if missing:
            shown = "、".join(str(n) for n in missing[:30])
            extra = f" 等共 {len(missing)} 章" if len(missing) > 30 else ""
            issues.append(Issue("error", "missing-chapter",
                                f"章号不连续，缺章：{shown}{extra}"))
    return issues


def check_lengths(chapters: list[Chapter], min_cjk: int, max_cjk: int) -> list[Issue]:
    issues: list[Issue] = []
    for c in chapters:
        label = f"第{c.number}章" if c.number is not None else c.path.name
        if c.cjk == 0:
            issues.append(Issue("error", "empty-chapter",
                                f"{label} 没有中文内容", c.path.name))
        elif c.cjk < min_cjk:
            issues.append(Issue("warning", "short-chapter",
                                f"{label} 偏短：{c.cjk} 个中文字符（阈值 {min_cjk}）",
                                c.path.name))
        elif c.cjk > max_cjk:
            issues.append(Issue("warning", "long-chapter",
                                f"{label} 偏长：{c.cjk} 个中文字符（阈值 {max_cjk}）",
                                c.path.name))
    return issues


def check_duplicate_paragraphs(chapters: list[Chapter], min_len: int = 20) -> list[Issue]:
    """完全相同的段落（长度达标）跨章或同章重复出现。"""
    seen: dict[str, list[str]] = {}
    for c in chapters:
        label = f"第{c.number}章" if c.number is not None else c.path.name
        for para in c.paragraphs:
            norm = re.sub(r"\s+", "", para)
            if len(norm) < min_len:
                continue
            digest = hashlib.sha1(norm.encode("utf-8")).hexdigest()
            seen.setdefault(digest, []).append(label)
    issues: list[Issue] = []
    for labels in seen.values():
        if len(labels) > 1:
            issues.append(Issue(
                "warning", "duplicate-paragraph",
                f"相同段落重复出现 {len(labels)} 次，位于：{'、'.join(labels)}"))
    return issues


def check_text_hygiene(chapters: list[Chapter]) -> list[Issue]:
    issues: list[Issue] = []
    for c in chapters:
        text = c.path.read_text(encoding="utf-8", errors="replace")
        label = f"第{c.number}章" if c.number is not None else c.path.name

        dup = _DUP_PUNCT_RE.findall(text)
        if dup:
            issues.append(Issue("warning", "duplicate-punctuation",
                                f"{label} 有 {len(dup)} 处连续重复标点（如「{dup[0]}{dup[0]}」）",
                                c.path.name))
        half = _HALFWIDTH_RE.findall(text)
        if half:
            issues.append(Issue("warning", "halfwidth-punctuation",
                                f"{label} 有 {len(half)} 处半角标点紧贴中文，建议改全角",
                                c.path.name))
        # 段首空格不一致：有的段以空格/全角空格开头，有的没有
        indented = sum(1 for ln in text.splitlines()
                       if ln[:1] in (" ", "\t", "　") and ln.strip())
        plain = sum(1 for ln in text.splitlines()
                    if ln.strip() and ln[:1] not in (" ", "\t", "　"))
        if indented and plain:
            issues.append(Issue("warning", "indent-inconsistent",
                                f"{label} 段首缩进不一致：{indented} 行有缩进、{plain} 行没有",
                                c.path.name))
        # 空行过多：连续 3 个以上空行
        if re.search(r"\n[ \t　]*\n[ \t　]*\n[ \t　]*\n", text):
            issues.append(Issue("warning", "excess-blank-lines",
                                f"{label} 有连续 3 行以上空行", c.path.name))
    return issues


@dataclass
class Report:
    root: str
    chapters: list[Chapter]
    issues: list[Issue]

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.level == "warning"]

    def to_dict(self) -> dict:
        return {
            "root": self.root,
            "chapter_count": len(self.chapters),
            "total_cjk": sum(c.cjk for c in self.chapters),
            "total_chars": sum(c.chars for c in self.chapters),
            "chapters": [
                {"file": c.path.name, "number": c.number, "title": c.title,
                 "cjk": c.cjk, "chars": c.chars,
                 "paragraphs": len(c.paragraphs)}
                for c in self.chapters
            ],
            "issues": [i.to_dict() for i in self.issues],
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
        }

    def to_text(self) -> str:
        lines: list[str] = []
        total_cjk = sum(c.cjk for c in self.chapters)
        lines.append(f"稿件目录：{self.root}")
        lines.append(f"章节文件：{len(self.chapters)} 个，中文字符合计 {total_cjk:,}")
        if self.chapters:
            cjks = [c.cjk for c in self.chapters]
            lines.append(f"单章中文字符：最少 {min(cjks):,} / 最多 {max(cjks):,} / "
                         f"平均 {sum(cjks) // len(cjks):,}")
        lines.append("")
        if not self.issues:
            lines.append("✓ 未发现问题。")
        else:
            for i in self.issues:
                mark = "✗" if i.level == "error" else "⚠"
                lines.append(f"{mark} [{i.kind}] {i.message}")
            lines.append("")
            lines.append(f"合计：{len(self.errors)} 个错误，{len(self.warnings)} 个警告。")
        return "\n".join(lines)


def run_checks(root: Path, min_cjk: int = 1000, max_cjk: int = 8000,
               style: bool = True, tracking: Path | None = None,
               outlines: list[Path] | None = None) -> Report:
    chapters = load_chapters(root)
    issues: list[Issue] = []
    issues += check_numbering(chapters)
    issues += check_lengths(chapters, min_cjk, max_cjk)
    issues += check_duplicate_paragraphs(chapters)
    issues += check_text_hygiene(chapters)
    if style:
        from .style import check_ai_style, check_degeneration
        issues += check_degeneration(chapters)
        issues += check_ai_style(chapters)
    if tracking is not None:
        from .tracking import check_tracking
        issues += check_tracking(tracking)
    for outline in outlines or []:
        from .tracking import check_outline
        issues += check_outline(outline)
    # 错误排前面，同级按类型排序，输出稳定
    issues.sort(key=lambda i: (0 if i.level == "error" else 1, i.kind, i.message))
    return Report(root=str(root), chapters=chapters, issues=issues)
