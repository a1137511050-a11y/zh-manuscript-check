import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from zh_manuscript_check.checker import (  # noqa: E402
    count_cjk,
    extract_chapter_number,
    run_checks,
)
from zh_manuscript_check.cli import main  # noqa: E402

LONG_PARA = "李默站在牌市西头，看着人来人往，心里把账又算了一遍，缺口还是补不上。"


def write(root: Path, name: str, text: str) -> None:
    (root / name).write_text(text, encoding="utf-8")


class TestExtractNumber(unittest.TestCase):
    def test_patterns(self):
        cases = {
            "第259章 三十七双手.txt": 259,
            "262_第259章 三十七双手.txt": 259,
            "259_名单还差一个.md": 259,
            "chapter-12.txt": 12,
            "ch003.txt": 3,
            "前言与楔子.txt": None,
        }
        for name, expected in cases.items():
            self.assertEqual(extract_chapter_number(name), expected, name)


class TestCount(unittest.TestCase):
    def test_cjk_only(self):
        self.assertEqual(count_cjk("你好，world！123"), 2)


class TestRunChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def kinds(self, report):
        return {i.kind for i in report.issues}

    def test_clean_manuscript(self):
        for n in (1, 2, 3):
            body = "\n\n".join([f"第{n}章 标题"] + [LONG_PARA * 30] * 3)
            write(self.root, f"第{n}章 标题.txt", body)
        report = run_checks(self.root, min_cjk=100, max_cjk=100000)
        self.assertNotIn("missing-chapter", self.kinds(report))
        self.assertNotIn("duplicate-chapter", self.kinds(report))
        self.assertEqual(len(report.chapters), 3)

    def test_missing_and_duplicate(self):
        write(self.root, "第1章 甲.txt", LONG_PARA * 30)
        write(self.root, "第3章 丙.txt", LONG_PARA * 30)
        write(self.root, "003_丙副本.txt", LONG_PARA * 30)
        report = run_checks(self.root, min_cjk=10, max_cjk=100000)
        self.assertIn("missing-chapter", self.kinds(report))
        self.assertIn("duplicate-chapter", self.kinds(report))
        self.assertTrue(report.errors)

    def test_short_long_empty(self):
        write(self.root, "第1章 短.txt", "太短了。")
        write(self.root, "第2章 长.txt", LONG_PARA * 200)
        write(self.root, "第3章 空.txt", "12345")
        report = run_checks(self.root, min_cjk=1000, max_cjk=3000)
        kinds = self.kinds(report)
        self.assertIn("short-chapter", kinds)
        self.assertIn("long-chapter", kinds)
        self.assertIn("empty-chapter", kinds)

    def test_duplicate_paragraph(self):
        write(self.root, "第1章 甲.txt", LONG_PARA + "\n\n" + "第一章独有内容，写满二十个字以上没有问题。")
        write(self.root, "第2章 乙.txt", LONG_PARA + "\n\n" + "第二章独有内容，同样写满二十个字以上。")
        report = run_checks(self.root, min_cjk=10, max_cjk=100000)
        self.assertIn("duplicate-paragraph", self.kinds(report))

    def test_hygiene(self):
        write(self.root, "第1章 甲.txt",
              "他愣住了。。然后说,你好。\n　这一行有全角缩进，写得足够长一些。\n\n\n\n空行也太多了。")
        report = run_checks(self.root, min_cjk=10, max_cjk=100000)
        kinds = self.kinds(report)
        self.assertIn("duplicate-punctuation", kinds)
        self.assertIn("halfwidth-punctuation", kinds)
        self.assertIn("indent-inconsistent", kinds)
        self.assertIn("excess-blank-lines", kinds)

    def test_ellipsis_not_flagged(self):
        write(self.root, "第1章 甲.txt", "他沉默了很久……最后点了点头——就这样吧。")
        report = run_checks(self.root, min_cjk=10, max_cjk=100000)
        self.assertNotIn("duplicate-punctuation", self.kinds(report))


class TestCli(unittest.TestCase):
    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(main([str(root)]), 2)  # 无章节文件
            write(root, "第1章 甲.txt", LONG_PARA * 30)
            write(root, "第3章 丙.txt", LONG_PARA * 30)
            self.assertEqual(main([str(root), "--min-cjk", "10"]), 1)  # 缺章=错误
            write(root, "第2章 乙.txt", "短。")
            self.assertEqual(main([str(root), "--min-cjk", "10"]), 0)
            self.assertEqual(main([str(root), "--min-cjk", "1000", "--strict"]), 1)
            self.assertEqual(main([str(root), "--json", "--min-cjk", "10"]), 0)
        self.assertEqual(main(["/nonexistent-dir-xyz"]), 2)


if __name__ == "__main__":
    unittest.main()


class TestStyleAndDegeneration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def kinds(self, report):
        return {i.kind for i in report.issues}

    def test_ai_style_patterns(self):
        body = ("这不是退让，而是一种注定。不是巧合，而是一种冥冥之中的安排。"
                "他平静得好像在讨论明早吃什么，声音不大，却让满屋子人闭嘴。"
                "没有犹豫，没有生涩，他转身就走。命运的齿轮，才刚刚开始转动。")
        write(self.root, "第1章 甲.txt", body * 3)
        report = run_checks(self.root, min_cjk=10, max_cjk=100000)
        kinds = self.kinds(report)
        self.assertIn("ai-style-not-is", kinds)
        self.assertIn("ai-style-calm-simile", kinds)
        self.assertIn("ai-style-voice-contrast", kinds)
        self.assertIn("ai-style-trailer-ending", kinds)

    def test_degeneration_signals(self):
        write(self.root, "第1章 甲.txt",
              "这一章细纲里写着他要赢。" + LONG_PARA * 5 + "他还没动手就")
        write(self.root, "第2章 乙.txt", "作为AI，我无法继续写下去了。" + LONG_PARA * 5)
        report = run_checks(self.root, min_cjk=10, max_cjk=100000)
        kinds = self.kinds(report)
        self.assertIn("engineering-leak", kinds)
        self.assertIn("truncated-chapter", kinds)
        self.assertIn("placeholder-leak", kinds)
        self.assertTrue(report.errors)

    def test_no_style_flag_skips(self):
        write(self.root, "第1章 甲.txt", "细纲泄漏。" + LONG_PARA * 5)
        report = run_checks(self.root, min_cjk=10, max_cjk=100000, style=False)
        self.assertNotIn("engineering-leak", self.kinds(report))


class TestTrackingAndOutline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        write(self.root, "第1章 甲.txt", LONG_PARA * 30)

    def tearDown(self):
        self.tmp.cleanup()

    def kinds(self, report):
        return {i.kind for i in report.issues}

    def test_tracking_overdue_and_timeline(self):
        import json
        state = {
            "state_revision": 3, "current_chapter": 10, "committed_chapter": 9,
            "next_chapter_promise": "",
            "active_foreshadowing": [
                {"id": "F01", "what": "密信", "planted_chapter": 2,
                 "due_chapter": 8, "status": "活跃"},
                {"id": "F01", "what": "重复id", "planted_chapter": 3,
                 "due_chapter": 20, "status": "活跃"},
            ],
            "author_truth": [
                {"id": "E01", "truth": "师父没死", "reveal_chapter": 5,
                 "status": "未揭示"},
            ],
            "character_state": [
                {"name": "李默", "knows": ["E99"]},
            ],
        }
        tracking = self.root / "tracking.json"
        tracking.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        report = run_checks(self.root, min_cjk=10, max_cjk=100000,
                            tracking=tracking)
        kinds = self.kinds(report)
        self.assertIn("tracking-uncommitted", kinds)
        self.assertIn("tracking-no-promise", kinds)
        self.assertIn("foreshadow-overdue", kinds)
        self.assertIn("foreshadow-duplicate-id", kinds)
        self.assertIn("timeline-reveal", kinds)
        self.assertIn("character-knowledge", kinds)

    def test_tracking_clean(self):
        import json
        state = {
            "state_revision": 1, "current_chapter": 1, "committed_chapter": 1,
            "next_chapter_promise": "第2章当众清算",
            "active_foreshadowing": [
                {"id": "F01", "what": "密信", "planted_chapter": 1,
                 "due_chapter": 8, "status": "活跃"}],
            "author_truth": [
                {"id": "E01", "truth": "师父没死", "reveal_chapter": None,
                 "status": "未揭示"}],
            "character_state": [{"name": "李默", "knows": []}],
        }
        tracking = self.root / "tracking.json"
        tracking.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        report = run_checks(self.root, min_cjk=10, max_cjk=100000,
                            tracking=tracking)
        self.assertFalse([i for i in report.issues
                          if i.kind.startswith(("tracking", "foreshadow",
                                                "timeline", "character"))])

    def test_outline_contract(self):
        outline = self.root / "细纲_第001章.md"
        write(self.root, outline.name, "核心事件：退婚宴砸玉牌。")
        report = run_checks(self.root, min_cjk=10, max_cjk=100000,
                            outlines=[outline])
        kinds = self.kinds(report)
        self.assertIn("outline-missing-fields", kinds)
        self.assertIn("outline-missing-sections", kinds)
