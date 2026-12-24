#!/usr/bin/env python3
"""Validate a course note against the color-symbol style contract.

Usage:
    python validate_note.py <note.md> [--strict]
    python validate_note.py --self-test
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Issue:
    level: str
    line: int
    code: str
    message: str


BANNED_PHRASES = (
    "本笔记介绍",
    "本笔记将",
    "本文将",
    "本文介绍",
    "本文认为",
    "综上所述",
    "总而言之",
    "总的来说",
    "综上",
    "希望对你有所帮助",
    "希望这份笔记",
    "下面我们",
    "接下来我们",
    "首先，我们",
    "值得注意的是",
    "通过以上分析",
    "由此可见",
    "本节将介绍",
    "本章将介绍",
)

BANNED_WORDS_WARN = ("我们",)

EMOJI_RE = re.compile(
    "["
    "\U0001F1E6-\U0001F1FF"
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "\uFE0F"
    "]"
)

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
CAPTION_RE = re.compile(r"^\s*\*\*(图|表)\s*(\d+)\s*[｜|]\s*(.+?)\*\*\s*$")
IMAGE_LINE_RE = re.compile(
    r"^\s*!\[([^\]]*)\]\(\s*(<[^>]+>|[^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\s*\)\s*$"
)
URL_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://|^data:", re.IGNORECASE)
NUMBERED_MODULE_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*[.、)）]?|[一二三四五六七八九十]+[、.．)）]|第[一二三四五六七八九十\d]+[章节部分])"
)
DECORATIVE_HTML_RE = re.compile(
    r"<\s*/?\s*(?:div|span|table|style|section|font|b|strong)\b|style\s*=",
    re.IGNORECASE,
)
LATEX_TOKENS = ("\\frac", "\\sum", "\\int", "\\begin{", "\\left", "\\right")
SHORT_MEAN_BAR_RE = re.compile(r"\\bar(?=\s*(?:\{|[A-Za-z]))")
HOMEWORK_RE = re.compile(r"作业题|习题|^\s*##\s*作业")
HOMEWORK_HEADING_RE = re.compile(r"作业|习题")

# 出现这些表述时，对应二级主题必须配坐标图（Markdown 图片），不能只凭文字、
# 表格或 Mermaid 流程图。仅匹配高信号词，避免把普通公式或数值计算误判为必须配图。
CHART_TRIGGER_RE = re.compile(
    r"切点|相切|切线|折点|拐点|交点|分段(?:函数|曲线|区间|定价|计息|线性)?|"
    r"临界(?:点|值|利率|价格)|阈值|最优点|角点解|无差异曲线|有效前沿|"
    r"资本配置线|资本市场线|证券市场线|(?<![A-Za-z])(?:CAL|CML|SML)(?![A-Za-z])|"
    r"函数(?:关系|图像|曲线|式)|"
    r"(?:价格|成本|收益|损益|提前偿付|净现值|NPV|债券|期权)[^，。；\n]{0,4}曲线|"
    r"损益图|相切条件"
)


LONG_PARAGRAPH_CHARS = 180
INLINE_ENUM_CHARS = 120
INLINE_FIELD_CHARS = 80
ENUM_MARKERS = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
FIELD_LABEL_RE = re.compile(r"(?:^|[；;])\s*[^；;：:。\n]{1,10}：")


def strip_inline_code(line: str) -> str:
    return INLINE_CODE_RE.sub("", line)


def count_latex_delimiters(text: str) -> dict[str, int]:
    return {
        "open_inline": len(re.findall(r"(?<!\\)\\\(", text)),
        "close_inline": len(re.findall(r"(?<!\\)\\\)", text)),
        "open_display": len(re.findall(r"(?<!\\)\\\[", text)),
        "close_display": len(re.findall(r"(?<!\\)\\\]", text)),
    }


def validate_captions_and_images(
    lines: list[str],
    body_lines: list[tuple[int, str]],
    base_dir: Path | None,
) -> tuple[list[Issue], dict[str, int]]:
    """校验图表题名顺序、题名后的目标，以及 Markdown 图片链接。"""
    issues: list[Issue] = []
    stats = {"figures": 0, "tables": 0, "images": 0}

    nonempty = [(n, l.strip()) for n, l in enumerate(lines, 1) if l.strip()]
    next_nonempty: dict[int, tuple[int, str]] = {}
    for idx in range(len(nonempty) - 1):
        next_nonempty[nonempty[idx][0]] = nonempty[idx + 1]

    last_figure = 0
    last_table = 0
    for lineno, raw_line in body_lines:
        stripped = raw_line.strip()
        if not stripped.startswith("**"):
            continue
        match = CAPTION_RE.match(stripped)
        if not match:
            continue
        kind, number_text, caption = match.group(1), match.group(2), match.group(3)
        number = int(number_text)

        if "示意图" in caption:
            issues.append(
                Issue(
                    "FAIL",
                    lineno,
                    "caption-empty-title",
                    "图题不得用“示意图”这类空标题；写成“对象：判断句”。",
                )
            )
        if "：" not in caption and ":" not in caption:
            issues.append(
                Issue(
                    "FAIL",
                    lineno,
                    "caption-format",
                    "图题必须是“对象：判断句”。",
                )
            )

        nxt = next_nonempty.get(lineno)
        if kind == "图":
            last_figure += 1
            stats["figures"] = last_figure
            if number != last_figure:
                issues.append(
                    Issue(
                        "FAIL",
                        lineno,
                        "figure-numbering",
                        f"图号不连续：预期“图 {last_figure}”，实际“图 {number}”。",
                    )
                )
            if not nxt or not (nxt[1].startswith("![") or nxt[1].startswith("```mermaid")):
                issues.append(
                    Issue(
                        "FAIL",
                        lineno,
                        "figure-caption-target",
                        "图题后必须紧跟 Markdown 图片或 Mermaid 代码块。",
                    )
                )
        else:
            last_table += 1
            stats["tables"] = last_table
            if number != last_table:
                issues.append(
                    Issue(
                        "FAIL",
                        lineno,
                        "table-numbering",
                        f"表号不连续：预期“表 {last_table}”，实际“表 {number}”。",
                    )
                )
            if not nxt or not nxt[1].startswith("|"):
                issues.append(
                    Issue(
                        "WARN",
                        lineno,
                        "table-caption-target",
                        "表题后没有紧跟 Markdown 表格。",
                    )
                )

    for idx, (lineno, stripped) in enumerate(nonempty):
        match = IMAGE_LINE_RE.match(stripped)
        if not match:
            continue
        stats["images"] += 1
        alt, raw_path = match.group(1).strip(), match.group(2).strip()
        if raw_path.startswith("<") and raw_path.endswith(">"):
            raw_path = raw_path[1:-1].strip()

        previous = nonempty[idx - 1] if idx > 0 else None
        caption_match = CAPTION_RE.match(previous[1]) if previous else None
        if not caption_match or caption_match.group(1) != "图":
            issues.append(
                Issue(
                    "FAIL",
                    lineno,
                    "image-caption",
                    "图片前必须有一行“**图 N｜对象：判断句**”题注。",
                )
            )
        else:
            caption_text = caption_match.group(3).strip()
            expected_alt = f"图 {caption_match.group(2)}｜{caption_text}"
            if alt and alt != expected_alt:
                issues.append(
                    Issue(
                        "WARN",
                        lineno,
                        "image-alt",
                        "图片 alt 文本与上方题注不一致；建议使用同一句结论。",
                    )
                )

        if URL_SCHEME_RE.match(raw_path):
            issues.append(
                Issue(
                    "FAIL",
                    lineno,
                    "image-external",
                    "图片必须使用笔记目录下的相对路径，不得引用网络 URL 或 data URI。",
                )
            )
            continue
        if Path(raw_path).is_absolute() or re.match(r"^[A-Za-z]:[\\/]", raw_path):
            issues.append(
                Issue(
                    "FAIL",
                    lineno,
                    "image-absolute",
                    "图片必须使用相对笔记目录的路径，避免换机后失效。",
                )
            )
            continue
        if base_dir is not None:
            image_path = (base_dir / raw_path).resolve()
            if not image_path.is_file():
                issues.append(
                    Issue(
                        "FAIL",
                        lineno,
                        "image-missing",
                        f"图片文件不存在：{raw_path}",
                    )
                )

    return issues, stats


def validate_required_charts(body_lines: list[tuple[int, str]]) -> list[Issue]:
    """二级主题涉及函数、切点、折点等关系时，必须在本小节内插入坐标图。"""
    issues: list[Issue] = []
    sections: list[dict] = []
    current: dict | None = None

    for lineno, raw_line in body_lines:
        stripped = raw_line.strip()
        heading = HEADING_RE.match(stripped)
        if heading:
            level = len(heading.group(1))
            if level == 3:
                if current is not None:
                    sections.append(current)
                current = {
                    "line": lineno,
                    "title": heading.group(2).strip(),
                    "texts": [],
                    "has_image": False,
                }
            elif level <= 2:
                if current is not None:
                    sections.append(current)
                    current = None
            continue
        if current is not None:
            current["texts"].append(stripped)
            if IMAGE_LINE_RE.match(stripped):
                current["has_image"] = True

    if current is not None:
        sections.append(current)

    for section in sections:
        hits: set[str] = set()
        for text in [section["title"], *section["texts"]]:
            hits.update(match.group(0) for match in CHART_TRIGGER_RE.finditer(text))
        if hits and not section["has_image"]:
            sample = "、".join(sorted(hits)[:5])
            issues.append(
                Issue(
                    "FAIL",
                    section["line"],
                    "required-chart-missing",
                    f"二级主题涉及“{sample}”，必须在同一小节内配坐标图（Markdown 图片）；"
                    "优先课件原图，无则自绘，不能只凭文字、表格或 Mermaid 描述。",
                )
            )
    return issues


def validate_layout(body_lines: list[tuple[int, str]]) -> list[Issue]:
    """软检查版面可读性：文字墙、同段内联多项要点、同段塞多个字段。"""
    issues: list[Issue] = []
    blocks: list[tuple[int, list[str]]] = []
    start = 0
    current: list[str] = []
    for lineno, raw_line in body_lines:
        stripped = raw_line.strip()
        if not stripped:
            if current:
                blocks.append((start, current))
                current = []
            continue
        if not current:
            start = lineno
        current.append(stripped)
    if current:
        blocks.append((start, current))

    for line_no, lines in blocks:
        text = "\n".join(lines)
        first = lines[0]
        if first.startswith(("#", "|", "![", "\\[", "\\]", "$$", "---")):
            continue
        if CAPTION_RE.match(first) or IMAGE_LINE_RE.match(first):
            continue
        # 去掉行内公式后再计字数，避免长 LaTeX 误判为文字墙。
        prose = re.sub(r"\\\(.*?\\\)", "", text, flags=re.DOTALL)
        length = len(re.sub(r"\s+", "", prose))
        markers = [ch for ch in prose if ch in ENUM_MARKERS]
        field_labels = FIELD_LABEL_RE.findall(prose)

        if length > LONG_PARAGRAPH_CHARS:
            issues.append(
                Issue(
                    "WARN",
                    line_no,
                    "long-paragraph",
                    f"普通段落约 {length} 字，超过 {LONG_PARAGRAPH_CHARS} 字；"
                    "按功能拆成 2–4 段，段间空一行，避免文字墙。",
                )
            )
        if len(markers) >= 3 and length > INLINE_ENUM_CHARS:
            issues.append(
                Issue(
                    "WARN",
                    line_no,
                    "inline-enum-list",
                    f"同一段内联 {len(markers)} 项并列要点且约 {length} 字；"
                    "3 项以上改为每条单独成段、空行分隔。",
                )
            )
        if len(field_labels) >= 3 and length > INLINE_FIELD_CHARS:
            issues.append(
                Issue(
                    "WARN",
                    line_no,
                    "inline-field-list",
                    f"同一段挤入 {len(field_labels)} 个并列字段；"
                    "改用两列字段表 `字段 | 内容`，或每字段单独成段。",
                )
            )
    return issues


def validate_homework(body_lines: list[tuple[int, str]]) -> list[Issue]:
    """软检查作业题是否归位、标考试重点并给出解题思路。"""
    homework_lines = [lineno for lineno, line in body_lines if HOMEWORK_RE.search(line)]
    if not homework_lines:
        return []
    issues: list[Issue] = []
    full_text = "\n".join(line for _, line in body_lines)
    first_line = homework_lines[0]
    if "考试重点" not in full_text:
        issues.append(
            Issue(
                "WARN",
                first_line,
                "homework-no-exam-mark",
                "出现作业题但未标“**考试重点**”；对应知识点应按考试重点细化并标记。",
            )
        )
    if "解题思路" not in full_text:
        issues.append(
            Issue(
                "WARN",
                first_line,
                "homework-no-solution",
                "出现作业题但没有“**解题思路**”分步分析；不能只写题干或答案。",
            )
        )
    for lineno, raw_line in body_lines:
        heading = HEADING_RE.match(raw_line.strip())
        if heading and len(heading.group(1)) == 2 and HOMEWORK_HEADING_RE.search(heading.group(2)):
            issues.append(
                Issue(
                    "WARN",
                    lineno,
                    "homework-module",
                    "作业题应按知识点归入对应 ## 模块下的 ### 小节，不另设“作业/习题”一级模块。",
                )
            )
    return issues


def validate_text(text: str, base_dir: Path | None = None) -> tuple[list[Issue], dict[str, int]]:
    # 统一换行
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    issues: list[Issue] = []

    # 先剥离代码围栏内容，避免把 Mermaid 或示例中的符号误判为正文。
    body_lines: list[tuple[int, str]] = []
    in_fence = False
    fence_start = 0
    fence_lang = ""
    fence_content: list[str] = []
    for lineno, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            if not in_fence:
                in_fence = True
                fence_start = lineno
                fence_lang = stripped[3:].strip().lower()
                fence_content = []
            else:
                joined = "\n".join(fence_content)
                lang_is_formula = fence_lang in {"math", "latex", "tex", "katex"}
                content_is_formula = any(token in joined for token in LATEX_TOKENS)
                if lang_is_formula or content_is_formula:
                    issues.append(
                        Issue(
                            "FAIL",
                            fence_start,
                            "formula-code-fence",
                            "公式不得写在代码块中；改用 \\( ... \\) 或 \\[ ... \\]。",
                        )
                    )
                in_fence = False
                fence_lang = ""
                fence_content = []
            continue
        if in_fence:
            fence_content.append(line)
            continue
        body_lines.append((lineno, line))

    if in_fence:
        issues.append(Issue("FAIL", fence_start, "unclosed-code-fence", "代码块未闭合。"))

    # 首个非空行
    first_nonempty = next(((n, l) for n, l in body_lines if l.strip()), None)
    if first_nonempty is None:
        issues.append(Issue("FAIL", 1, "empty-note", "文件为空。"))
        return issues, {"modules": 0, "themes": 0}
    first_lineno, first_line = first_nonempty
    if not first_line.startswith("## "):
        issues.append(
            Issue(
                "FAIL",
                first_lineno,
                "first-line",
                "首个非空行必须是二级标题 '## 名词短语'；不得有文档标题、封面、目录或开场白。",
            )
        )

    caption_issues, caption_stats = validate_captions_and_images(lines, body_lines, base_dir)
    issues.extend(caption_issues)
    issues.extend(validate_required_charts(body_lines))
    issues.extend(validate_layout(body_lines))
    issues.extend(validate_homework(body_lines))

    stats = {"modules": 0, "themes": 0, **caption_stats}
    current_module_has_theme = True
    last_heading_level = 0
    latex_buffer: list[str] = []
    bold_spans: list[tuple[int, str]] = []
    total_non_ws_chars = 0

    for lineno, raw_line in body_lines:
        line = raw_line.rstrip("\n")
        stripped = line.strip()
        if not stripped:
            continue
        total_non_ws_chars += len(re.sub(r"\s+", "", line))
        scan_line = strip_inline_code(line)

        # 标题检查
        heading_match = HEADING_RE.match(scan_line)
        if heading_match:
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            if level == 1:
                issues.append(
                    Issue(
                        "FAIL",
                        lineno,
                        "document-title",
                        "不得使用一级标题 '#'；一级模块从 '##' 开始。",
                    )
                )
            elif level >= 4:
                issues.append(
                    Issue(
                        "FAIL",
                        lineno,
                        "heading-depth",
                        "只允许 '##' 与 '###' 两级标题，不得使用 '####' 及更深层级。",
                    )
                )
            elif level == 2:
                stats["modules"] += 1
                if not current_module_has_theme and stats["modules"] > 1:
                    issues.append(
                        Issue("WARN", lineno, "empty-module", "上一个一级模块没有二级主题。")
                    )
                current_module_has_theme = False
                if NUMBERED_MODULE_RE.match(title):
                    issues.append(
                        Issue(
                            "FAIL",
                            lineno,
                            "numbered-module",
                            "一级模块标题不得编号；改用名词短语。",
                        )
                    )
                if title in {"总结", "小结", "结语"} or title.startswith(("总结：", "小结：")):
                    issues.append(
                        Issue(
                            "FAIL",
                            lineno,
                            "summary-heading",
                            "不得添加总结、小结或结语标题；写完最后一个判据即停止。",
                        )
                    )
                if title == "目录":
                    issues.append(Issue("FAIL", lineno, "toc", "不得写目录。"))
                if not title:
                    issues.append(Issue("FAIL", lineno, "empty-heading", "标题为空。"))
            elif level == 3:
                stats["themes"] += 1
                current_module_has_theme = True
                if title in {"总结", "小结", "结语"} or title.startswith(("总结：", "小结：")):
                    issues.append(
                        Issue(
                            "FAIL",
                            lineno,
                            "summary-heading",
                            "不得添加总结、小结或结语标题。",
                        )
                    )
                if not title:
                    issues.append(Issue("FAIL", lineno, "empty-heading", "标题为空。"))
            if last_heading_level == level == 2:
                issues.append(
                    Issue("WARN", lineno, "consecutive-module", "连续出现两个一级模块标题，检查是否有空模块。")
                )
            last_heading_level = level
            continue

        # 套话与未完成占位
        for phrase in BANNED_PHRASES:
            if phrase in scan_line:
                issues.append(
                    Issue(
                        "FAIL",
                        lineno,
                        "banned-phrase",
                        f"出现禁用套话“{phrase}”。",
                    )
                )
                break
        for word in BANNED_WORDS_WARN:
            if word in scan_line:
                issues.append(
                    Issue(
                        "WARN",
                        lineno,
                        "first-person-plural",
                        f"少用“{word}”；改成直接判断句。",
                    )
                )
                break
        for token in ("TODO", "TBD", "待补充", "占位符"):
            if token in scan_line:
                issues.append(
                    Issue(
                        "FAIL",
                        lineno,
                        "placeholder",
                        f"出现未完成占位“{token}”；补全内容或标‘待核对’。",
                    )
                )
                break
        if SHORT_MEAN_BAR_RE.search(scan_line):
            issues.append(
                Issue(
                    "WARN",
                    lineno,
                    "short-bar-mean",
                    "均值上划线写成 \\overline{...}；\\bar 在 PDF 中只显示为很短的一横。",
                )
            )

        # emoji、装饰性 HTML
        if EMOJI_RE.search(line):
            issues.append(
                Issue(
                    "FAIL",
                    lineno,
                    "emoji",
                    "禁止 emoji 或装饰性符号。",
                )
            )
        if DECORATIVE_HTML_RE.search(scan_line):
            issues.append(
                Issue(
                    "FAIL",
                    lineno,
                    "decorative-html",
                    "禁止用 HTML 做卡片、染色或装饰排版。",
                )
            )

        # 行首星号提醒符
        if re.match(r"^\s*\*\s+", scan_line):
            issues.append(
                Issue(
                    "WARN",
                    lineno,
                    "literal-star",
                    "行首 '*' 会被 Markdown 解析成列表；提醒符写成 '\\* '。",
                )
            )

        # 收集加粗片段并检查长度
        for span in re.findall(r"\*\*(.+?)\*\*", scan_line):
            bold_spans.append((lineno, span))
            if len(span) > 90:
                issues.append(
                    Issue(
                        "WARN",
                        lineno,
                        "long-bold",
                        "加粗片段过长；只加粗短批注或关键结论，不整段加粗。",
                    )
                )

        latex_buffer.append(scan_line)

    # LaTeX 定界符配对
    latex_text = "\n".join(latex_buffer)
    counts = count_latex_delimiters(latex_text)
    for name in ("inline", "display"):
        open_count = counts[f"open_{name}"]
        close_count = counts[f"close_{name}"]
        if open_count != close_count:
            issues.append(
                Issue(
                    "FAIL",
                    0,
                    "latex-delimiters",
                    f"{name} 公式定界符不配对：open={open_count}, close={close_count}。",
                )
            )

    # 整体加粗占比
    bold_chars = sum(len(re.sub(r"\s+", "", span)) for _, span in bold_spans)
    if total_non_ws_chars and bold_chars / total_non_ws_chars > 0.25:
        issues.append(
            Issue(
                "WARN",
                0,
                "bold-ratio",
                f"加粗字符占比 {bold_chars / total_non_ws_chars:.0%}，偏高；只标短批注与关键结论。",
            )
        )

    if stats["modules"] == 0:
        issues.append(Issue("FAIL", 0, "no-module", "至少需要一个 '##' 一级模块。"))
    if stats["themes"] == 0:
        issues.append(Issue("WARN", 0, "no-theme", "没有 '###' 二级主题。"))

    return issues, stats


def run_self_test() -> int:
    good = r"""## 自由现金流

### 自由现金流是什么

△ 自由现金流（FCF）：企业在不影响正常、可持续经营的前提下，所产生、可自由支配的现金流。

\* 资本支出只取与经营活动相关的投资活动现金流出。

\[
FCF = OCF - CapEx - \Delta NWC
\]

\[
\overline{x}=\frac{1}{n}\sum_{i=1}^{n}x_i
\]

⇒ 经营现金流扣除资本开支与营运资本占用后的可支配现金。

**图 1｜现值：贴现率越高，未来现金流现值越低**

![图 1｜现值：贴现率越高，未来现金流现值越低](assets/demo.png)

**表 1｜三条路，一座山：严格假设下 APV = WACC = FTE**

| 方法 | 折现对象 |
|---|---|
| APV | UFCF |
"""

    bad = """# 公司金融笔记

本笔记介绍了公司金融的核心概念。

* 这是一条提醒。

```latex
WACC = R_0(1-T_C B/V)
```

**图 1 示意图**

综上所述，笔记结束。
"""

    good_chart = r"""## 资本配置

### 借贷利率不等时 CAL 在 P 点折断

由 \(r_B>r_L\) 得借入段斜率小于出借段，折点在 \(P\)。

**图 1｜CAL 借贷利率不等：固定 P 下折点在 P，借入段斜率更小**

![图 1｜CAL 借贷利率不等：固定 P 下折点在 P，借入段斜率更小](assets/demo.png)
"""

    bad_chart = r"""## 资本配置

### 最优组合在切点处取得

CAL 与有效前沿在切点处相切，但只用文字描述，没有配图。

**表 1｜比较：切点与折点不同**

| 概念 | 含义 |
|---|---|
| 切点 | 相切点 |
"""

    bad_layout = r"""## 债券要素

### 字段与风险全塞一段

某债券面值 1,000 元、票面利率 6%、期限 10 年、每年付息 1 次、到期一次还本，它面临四类风险：①利率风险指市场利率上升导致债券价格下降；②再投资风险指票息只能按更低利率再投资导致实际收益下降；③信用风险指发行人违约或评级下调导致回收现金流减少；④流动性风险指交易不活跃导致变现折价；其中利率风险与价格负相关，期限越长久期越大，价格对利率越敏感，因此投资者需要用久期和凸性共同度量价格敏感性，并结合信用利差、流动性溢价与税收因素来判断相对价值，最后再决定是否配置该债券以及配置多少。
"""

    good_issues, _ = validate_text(good)
    bad_issues, _ = validate_text(bad)
    good_chart_issues, _ = validate_text(good_chart)
    bad_chart_issues, _ = validate_text(bad_chart)
    bad_layout_issues, _ = validate_text(bad_layout)
    bad_math = r"""## 均值

### 均值符号

样本均值写成 \(\bar{x}\)，应改为上划线。
"""
    bad_math_issues, _ = validate_text(bad_math)
    good_homework = r"""## 资本成本

### WACC 计算与作业题

**考试重点**

△ WACC 按市场价值加权：债务成本乘 \(1-T_C\)。

△ 作业题 1（对应知识点：WACC 计算）：

题干：债务市值 400 万元、股权市值 600 万元，税前债务成本 6%，股权成本 12%，税率 25%，求 WACC。

**解题思路**：

(1) 识别考点与所求：求加权平均资本成本。

(2) 匹配前提、公式与方法：WACC 按市值权重加权，债务成本需税后化。

(3) 分步代入：\(WACC=\frac{400}{1000}\times6\%\times(1-25\%)+\frac{600}{1000}\times12\%=9\%\)。

(4) 检查口径、单位与符号：权重合计为 1，债务成本已税后化。

⇒ 答案：WACC = 9%。
"""
    bad_homework = r"""## 资本成本

### WACC 计算

WACC 按市值权重加权。

## 作业

1. WACC 等于 9%。
"""
    good_homework_issues, _ = validate_text(good_homework)
    bad_homework_issues, _ = validate_text(bad_homework)
    good_fails = [i for i in good_issues if i.level == "FAIL"]
    good_chart_fails = [i for i in good_chart_issues if i.level == "FAIL"]
    bad_fails = [i for i in bad_issues if i.level == "FAIL"]
    bad_chart_fails = [i for i in bad_chart_issues if i.level == "FAIL"]
    bad_chart_hit = any(i.code == "required-chart-missing" for i in bad_chart_fails)
    bad_layout_codes = {i.code for i in bad_layout_issues if i.level == "WARN"}
    bad_layout_hit = {"long-paragraph", "inline-enum-list"} <= bad_layout_codes
    bad_math_codes = {i.code for i in bad_math_issues if i.level == "WARN"}
    bad_math_hit = "short-bar-mean" in bad_math_codes
    bad_homework_codes = {i.code for i in bad_homework_issues if i.level == "WARN"}
    bad_homework_hit = {
        "homework-module",
        "homework-no-exam-mark",
        "homework-no-solution",
    } <= bad_homework_codes
    good_homework_problems = [
        i for i in good_homework_issues if i.level in {"FAIL", "WARN"}
    ]
    good_layout = [i for i in good_issues + good_chart_issues if i.level == "WARN"]
    ok = (
        not good_fails
        and not good_chart_fails
        and not good_layout
        and bool(bad_fails)
        and bad_chart_hit
        and bad_layout_hit
        and bad_math_hit
        and bad_homework_hit
        and not good_homework_problems
    )
    print(
        "self-test:",
        "PASS" if ok else "FAIL",
        f"(good_fails={len(good_fails)}, good_chart_fails={len(good_chart_fails)}, "
        f"good_layout_warns={len(good_layout)}, good_homework_problems={len(good_homework_problems)}, "
        f"bad_fails={len(bad_fails)}, "
        f"bad_chart_fails={len(bad_chart_fails)}, bad_layout_warns={sorted(bad_layout_codes)}, "
        f"bad_math_warns={sorted(bad_math_codes)}, bad_homework_warns={sorted(bad_homework_codes)})",
    )
    if not ok:
        for issue in (
            good_issues
            + good_chart_issues
            + bad_issues
            + bad_chart_issues
            + bad_layout_issues
            + bad_math_issues
            + good_homework_issues
            + bad_homework_issues
        ):
            print(f"  {issue.level} line {issue.line}: {issue.code}: {issue.message}")
        return 1
    return 0


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="校验颜色符号课程笔记的格式与硬约束。")
    parser.add_argument("note", nargs="?", help="待校验的 Markdown 笔记路径")
    parser.add_argument("--strict", action="store_true", help="把 WARN 也视为失败")
    parser.add_argument("--self-test", action="store_true", help="运行内置正反例自检")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.note:
        parser.print_usage()
        return 2

    path = Path(args.note)
    if not path.is_file():
        print(f"ERROR: file not found: {path}")
        return 2
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        print(f"ERROR: not UTF-8: {path}")
        return 2

    issues, stats = validate_text(text, base_dir=path.parent)
    fails = [i for i in issues if i.level == "FAIL"]
    warns = [i for i in issues if i.level == "WARN"]

    for issue in sorted(issues, key=lambda x: (x.line, x.level, x.code)):
        where = f"line {issue.line}" if issue.line > 0 else "global"
        print(f"{issue.level} [{issue.code}] {where}: {issue.message}")

    print(
        f"Summary: modules={stats['modules']}, themes={stats['themes']}, "
        f"figures={stats.get('figures', 0)}, tables={stats.get('tables', 0)}, "
        f"images={stats.get('images', 0)}, FAIL={len(fails)}, WARN={len(warns)}"
    )

    if fails:
        return 1
    if args.strict and warns:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())