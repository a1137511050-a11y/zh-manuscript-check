# zh-manuscript-check

中文长篇稿件一致性检查 CLI。写长篇小说最怕的不是写得慢，是几百章之后
**缺章、重章、字数忽长忽短、段落复制粘贴重复**——这些问题靠人眼翻不过来，
这个工具一键扫完整个稿件目录。

> **English summary:** A zero-dependency Python CLI that checks a Chinese
> long-form manuscript directory for missing/duplicate chapter numbers,
> per-chapter Chinese character counts (too short / too long), duplicated
> paragraphs across chapters, punctuation/indentation issues, AI-flavored
> sentence patterns and model-degeneration signals (engineering-term leakage,
> truncated chapters, repeated sentences). Optionally validates a tracking
> ledger JSON (foreshadowing due dates, author-truth vs reader-known
> timelines) and chapter outline contracts. Outputs a human-readable report
> or JSON, with CI-friendly exit codes.

## 功能

- **章号检查**：从文件名提取章号（支持 `第259章 标题.txt`、`259_标题.md`、
  `chapter-12.txt`、`ch003.txt` 等写法），报告缺章、重章、章号不连续，
  以及文件名里找不到章号的文件。
- **字数检查**：统计每章中文字符数，标记过短/过长章节（阈值可调），
  空章直接报错；报告含总字数与单章最少/最多/平均。
- **重复段落**：完全相同的段落（≥20 字）在跨章或同章重复出现时给出位置。
- **排版卫生**：连续重复标点（`。。`，省略号 `……` 和破折号 `——` 放行）、
  半角标点紧贴中文、段首缩进不一致、连续空行过多。
- **去AI味扫描**（v0.2.0）：「不是…而是」连刷、辩证/公文腔、否定排比、
  音量反差腔、「平静得好像」生造比喻、章尾预告腔、套词/比喻密度、
  感叹号/省略号/破折号密度、碎短句与超长段。软门禁：命中只是线索，
  不是 AIGC 判定，须回语境判断；`--no-style` 可跳过。
- **退化检查**（v0.2.0）：工程词泄漏（细纲/情节点漏进正文）、占位/拒绝语、
  半截断章、同章长句复读、Markdown 粗体残留。硬伤直接报错。
- **追踪台账校验**（v0.2.0，`--tracking 台账.json`）：章号入账是否跟上、
  伏笔是否到期未回收/重复 id、作者真相与读者已知的揭示状态是否自洽、
  角色已知信息是否引用了不存在的真相、下一章承诺是否记账。
- **细纲契约**（v0.2.0，`--outline 细纲.md`，可重复）：核心事件、字数目标、
  属于哪段剧情、目标情绪、主角目标、章首钩子、爽点等最低字段与小节齐全。
- **输出**：人类可读报告，或 `--json` 供脚本/CI 处理。
- **退出码**：`0` 无错误；`1` 有错误（缺章/重章/空章），`--strict` 时警告也算失败；
  `2` 用法错误（目录不存在、无章节文件）。

零依赖，仅用 Python 标准库，Python ≥ 3.10。

## 安装

```bash
git clone <仓库地址>
cd zh-manuscript-check
pip install .
```

不安装也能直接跑：

```bash
python3 -m zh_manuscript_check 你的稿件目录
```

## 用法

```bash
# 检查整个稿件目录（递归扫描子目录下的 .txt/.md）
zh-manuscript-check ~/my-novel

# 自定义单章字数阈值（中文字符数）
zh-manuscript-check ~/my-novel --min-cjk 2000 --max-cjk 5000

# JSON 输出 / 严格模式（警告也失败，适合放进 CI 或提交前钩子）
zh-manuscript-check ~/my-novel --json
zh-manuscript-check ~/my-novel --strict

# 连追踪台账与细纲一起校验（示例文件在 examples/ 下）
zh-manuscript-check ~/my-novel --tracking ~/my-novel/追踪/_tracking-state.json \
  --outline ~/my-novel/大纲/细纲_第001章.md

# 只查章号/字数/重复/排版，跳过去AI味与退化检查
zh-manuscript-check ~/my-novel --no-style
```

示例输出（仓库自带 `examples/sample-novel/`，故意缺第 3 章）：

```
$ zh-manuscript-check examples/sample-novel --min-cjk 50
稿件目录：examples/sample-novel
章节文件：3 个，中文字符合计 175
单章中文字符：最少 11 / 最多 102 / 平均 58

✗ [missing-chapter] 章号不连续，缺章：3
⚠ [duplicate-paragraph] 相同段落重复出现 2 次，位于：第1章、第4章
⚠ [duplicate-punctuation] 第4章 有 1 处连续重复标点（如「。。」）
⚠ [halfwidth-punctuation] 第4章 有 1 处半角标点紧贴中文，建议改全角
⚠ [repeated-sentence] 第1章 有 1 句长句在同章重复出现，疑似复读
⚠ [short-chapter] 第2章 偏短：11 个中文字符（阈值 50）

合计：1 个错误，5 个警告。
```

## 开发

```bash
python3 -m unittest discover -s tests -v
```

## 致谢

v0.2.0 的去AI味三层思路、追踪单源与双时间线、细纲契约，
受 [Oh Story](https://github.com/zenstory-ai/oh-story-claudecode)（MIT）
启发；本项目为独立 Python 实现，不包含其代码。

## 路线图

- [ ] 近似重复段落检测（编辑距离/分词指纹，不只完全相同）
- [ ] 人名/地名一致性：同一角色异写（如「南宫月」写成「南宫玥」）提示
- [ ] 数字账检查：章节内金额/数量前后矛盾的启发式提示
- [ ] 配置文件（`zh-manuscript-check.toml`）保存阈值与忽略规则
- [ ] 繁简混排检测

## 许可证

MIT，见 [LICENSE](LICENSE)。
