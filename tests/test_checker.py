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
