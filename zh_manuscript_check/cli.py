"""命令行入口：zh-manuscript-check"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .checker import run_checks


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="zh-manuscript-check",
        description="中文长篇稿件一致性检查：查缺章/重章、章节字数、"
                    "重复段落和常见排版问题。扫描目录下 .txt/.md 章节文件。",
    )
    p.add_argument("path", nargs="?", default=".",
                   help="稿件目录（默认当前目录），会递归扫描子目录")
    p.add_argument("--min-cjk", type=int, default=1000,
                   help="单章中文字符下限，低于则标记偏短（默认 1000）")
    p.add_argument("--max-cjk", type=int, default=8000,
                   help="单章中文字符上限，高于则标记偏长（默认 8000）")
    p.add_argument("--json", action="store_true",
                   help="以 JSON 输出报告（方便脚本/CI 处理）")
    p.add_argument("--strict", action="store_true",
                   help="警告也视为失败（退出码 1）")
    p.add_argument("--version", action="version",
                   version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.path)
    if not root.is_dir():
        print(f"错误：目录不存在：{root}", file=sys.stderr)
        return 2

    report = run_checks(root, min_cjk=args.min_cjk, max_cjk=args.max_cjk)
    if not report.chapters:
        print(f"错误：在 {root} 下没有找到 .txt/.md 章节文件", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(report.to_text())

    if report.errors:
        return 1
    if args.strict and report.warnings:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
