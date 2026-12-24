#!/usr/bin/env python3
"""Render a color-symbol course note (Markdown) to a styled PDF.

Pipeline:
    Markdown -> Pandoc (HTML5 + MathML) -> HTML template + CSS
             -> Mermaid diagrams rendered in Chromium -> headless print-to-pdf

Usage:
    python render_pdf.py <note.md> [-o note.pdf] [--keep-html]
    python render_pdf.py <note.md> --html-only

Dependencies:
    - pandoc (PATH or standard Windows install path)
    - Chrome / Edge / Chromium
    - scripts/vendor/mermaid.min.js (bundled in this Skill)
"""

from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


SCRIPT_DIR = Path(__file__).resolve().parent
MERMAID_JS = SCRIPT_DIR / "vendor" / "mermaid.min.js"

MERMAID_PRE_RE = re.compile(
    r'<pre[^>]*class="[^"]*mermaid[^"]*"[^>]*><code>(.*?)</code></pre>',
    re.DOTALL | re.IGNORECASE,
)
CAPTION_P_RE = re.compile(
    r"<p><strong>((?:图|表)\s*\d*\s*[｜|].*?)</strong></p>"
)
IMAGE_P_RE = re.compile(
    r'<p><img\s+([^>]*?)\s*/?></p>',
    re.IGNORECASE,
)
COLGROUP_RE = re.compile(r"<colgroup>.*?</colgroup>", re.DOTALL | re.IGNORECASE)
ENUM_P_RE = re.compile(r"<p>([①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳])")
STEP_P_RE = re.compile(r"<p>(\(\d+\)|（\d+）)")
TABLE_RE = re.compile(r"<table\b[^>]*>.*?</table>", re.DOTALL | re.IGNORECASE)
MOVER_RE = re.compile(r"<mover\b([^>]*)>(.*?)</mover>", re.DOTALL)


CSS = r"""
@page {
  size: A4;
  margin: 17mm 16mm 18mm 16mm;
}
* { box-sizing: border-box; }
html { font-size: 10.8pt; }
body {
  margin: 0;
  color: #1c1c1c;
  font-family: "Noto Serif SC", "Source Han Serif SC", "Songti SC", "SimSun", "Microsoft YaHei", serif;
  line-height: 1.72;
  text-align: justify;
  overflow-wrap: break-word;
}
h1, h2, h3, h4, h5, h6 {
  font-family: "Noto Sans SC", "Source Han Sans SC", "Microsoft YaHei", "SimHei", sans-serif;
  line-height: 1.35;
  break-after: avoid;
  page-break-after: avoid;
}
h2 {
  color: #6a3d9a;
  font-size: 19pt;
  font-weight: 700;
  margin: 0 0 0.75em 0;
  padding: 0 0 0.22em 0;
  border-bottom: 1.5pt solid #6a3d9a;
  break-before: page;
  page-break-before: always;
}
h2:first-of-type {
  break-before: auto;
  page-break-before: auto;
  margin-top: 0;
}
h3 {
  color: #b3261e;
  font-size: 13.6pt;
  font-weight: 700;
  margin: 1.25em 0 0.45em 0;
}
p { margin: 0.52em 0; orphans: 2; widows: 2; }
p.enum-item, p.step-item {
  text-align: left;
  margin: 0.34em 0;
}
p.enum-item {
  padding-left: 1.55em;
  text-indent: -1.55em;
}
p.step-item {
  padding-left: 1.95em;
  text-indent: -1.95em;
}
p:has(+ table.field-table) {
  break-after: avoid;
  page-break-after: avoid;
}
strong { color: #a61b1b; font-weight: 700; }
a { color: inherit; text-decoration: none; }
math { font-family: "Cambria Math", "STIX Two Math", "Latin Modern Math", serif; font-size: 1.04em; }
math mfrac { padding: 0.06em 0.12em; }
math mover.overbar {
  border-top: 0.075em solid currentColor;
  padding-top: 0.06em;
}
math mover.overbar > mo { display: none; }
p:has(> math[display="block"]) {
  text-align: center;
  margin: 0.85em 0;
  line-height: 1.95;
  break-inside: avoid;
  page-break-inside: avoid;
}
p:has(> math[display="block"]) > math[display="block"] {
  display: inline-block;
  margin: 0 auto;
  text-align: center;
}
math[display="block"] {
  display: inline-block;
  margin: 0 auto;
  text-align: center;
  font-size: 1.08em;
}
p.caption {
  color: #8b1a1a;
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 10pt;
  text-align: center;
  margin: 0.85em 0 0.35em 0;
  break-after: avoid;
  page-break-after: avoid;
}
p.caption strong { color: inherit; }
p.figure {
  text-align: center;
  margin: 0.2em 0 0.75em 0;
  break-inside: avoid;
  page-break-inside: avoid;
}
p.figure img, img {
  display: block;
  max-width: 100%;
  max-height: 108mm;
  margin: 0 auto;
  border: 0.5pt solid #d8d2e0;
}
table {
  width: 100% !important;
  border-collapse: collapse;
  margin: 0.35em 0 0.85em 0;
  font-size: 9.2pt;
  line-height: 1.5;
  break-inside: avoid;
  page-break-inside: avoid;
}
thead { display: table-header-group; }
th, td {
  border: 0.5pt solid #b9b1c6;
  padding: 4pt 5pt;
  vertical-align: top;
  text-align: left;
}
th {
  background: #f3eef8;
  color: #4d2c75;
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-weight: 700;
}
tr { break-inside: avoid; page-break-inside: avoid; }
table.field-table td:first-child,
table.field-table th:first-child {
  width: 22%;
  font-family: "Noto Sans SC", "Microsoft YaHei", "SimHei", sans-serif;
  font-weight: 600;
  white-space: normal;
  word-break: keep-all;
}
table.field-table td:first-child { background: #faf8fc; color: #2f2440; }
pre, code {
  font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
  font-size: 8.8pt;
}
pre {
  background: #f7f7f7;
  padding: 6pt 8pt;
  border: 0.5pt solid #dddddd;
  white-space: pre-wrap;
}
div.mermaid {
  margin: 0.35em auto 0.9em auto;
  text-align: center;
  break-inside: avoid;
  page-break-inside: avoid;
}
div.mermaid svg { max-width: 100%; height: auto; }
"""

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>{css}</style>
</head>
<body>
{body}
{scripts}
</body>
</html>
"""

MERMAID_SCRIPT = """
<script src="{mermaid_uri}"></script>
<script>
if (window.mermaid) {{
  mermaid.initialize({{
    startOnLoad: false,
    theme: "neutral",
    securityLevel: "loose",
    flowchart: {{ htmlLabels: true, curve: "linear", useMaxWidth: true }},
    themeVariables: {{
      fontFamily: '"Noto Sans SC", "Microsoft YaHei", sans-serif',
      fontSize: "14px",
      primaryColor: "#f3eef8",
      primaryBorderColor: "#6a3d9a",
      primaryTextColor: "#1c1c1c",
      lineColor: "#4d4d4d",
      secondaryColor: "#faf7fd",
      tertiaryColor: "#ffffff"
    }}
  }});
  (async function () {{
    try {{
      await mermaid.run({{ querySelector: ".mermaid" }});
    }} catch (e) {{
      console.error(e);
    }}
    document.documentElement.setAttribute("data-render-ready", "1");
  }})();
}}
</script>
"""


def find_pandoc() -> str | None:
    found = shutil.which("pandoc")
    if found:
        return found
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Pandoc" / "pandoc.exe",
        Path(r"C:\Program Files\Pandoc\pandoc.exe"),
        Path(r"C:\Program Files (x86)\Pandoc\pandoc.exe"),
        Path("/usr/bin/pandoc"),
        Path("/usr/local/bin/pandoc"),
        Path("/opt/homebrew/bin/pandoc"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def find_chromium() -> str | None:
    env = os.environ.get("CHROME_PATH") or os.environ.get("EDGE_PATH")
    if env and Path(env).is_file():
        return env
    found = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser") or shutil.which("msedge")
    if found:
        return found
    candidates = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def run_pandoc(markdown_path: Path, pandoc: str) -> str:
    cmd = [
        pandoc,
        "--from=markdown+tex_math_single_backslash-implicit_figures-fancy_lists",
        "--to=html5",
        "--mathml",
        "--wrap=none",
        str(markdown_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"Pandoc failed: {' '.join(cmd)}\n{proc.stderr.strip()}")
    return proc.stdout


def postprocess_html(fragment: str, mermaid_uri: str | None) -> tuple[str, int]:
    fragment = COLGROUP_RE.sub("", fragment)

    mermaid_count = 0

    def replace_mermaid(match: re.Match[str]) -> str:
        nonlocal mermaid_count
        mermaid_count += 1
        code = html.unescape(match.group(1)).strip()
        return f'<div class="mermaid">\n{code}\n</div>'

    fragment = MERMAID_PRE_RE.sub(replace_mermaid, fragment)
    fragment = CAPTION_P_RE.sub(lambda m: f'<p class="caption"><strong>{m.group(1)}</strong></p>', fragment)
    fragment = IMAGE_P_RE.sub(lambda m: f'<p class="figure"><img {m.group(1)} /></p>', fragment)
    fragment = ENUM_P_RE.sub(r'<p class="enum-item">\1', fragment)
    fragment = STEP_P_RE.sub(r'<p class="step-item">\1', fragment)

    def mark_field_table(match: re.Match[str]) -> str:
        table = match.group(0)
        has_field = re.search(r"<th[^>]*>\s*字段\s*</th>", table)
        has_content = re.search(r"<th[^>]*>\s*内容\s*</th>", table)
        if has_field and has_content:
            return re.sub(r"<table\b", '<table class="field-table"', table, count=1)
        return table

    fragment = TABLE_RE.sub(mark_field_table, fragment)

    def mark_overbar(match: re.Match[str]) -> str:
        attrs, body = match.group(1), match.group(2)
        is_overbar = (
            '<mo accent="true">¯</mo>' in body
            or '<mo accent="true">‾</mo>' in body
        )
        if not is_overbar:
            return match.group(0)
        if 'class="' in attrs:
            attrs = re.sub(
                r'class="([^"]*)"',
                lambda m: f'class="{m.group(1)} overbar"',
                attrs,
                count=1,
            )
        else:
            attrs += ' class="overbar"'
        return f"<mover{attrs}>{body}</mover>"

    # \bar / \overline 在 Chromium MathML 中默认只画出很短的一横；
    # 改用 CSS 上边框绘制贯穿被标符号的上划线。
    fragment = MOVER_RE.sub(mark_overbar, fragment)

    return fragment, mermaid_count


def build_html(markdown_path: Path, pandoc: str, title: str | None = None) -> tuple[str, int]:
    fragment = run_pandoc(markdown_path, pandoc)
    mermaid_uri = MERMAID_JS.resolve().as_uri() if MERMAID_JS.is_file() else None
    fragment, _ = postprocess_html(fragment, mermaid_uri)
    # 重新统计实际 Mermaid 块，用于提示
    mermaid_count = len(re.findall(r'<div class="mermaid">', fragment))
    scripts = MERMAID_SCRIPT.format(mermaid_uri=mermaid_uri) if mermaid_count and mermaid_uri else ""
    page_title = title or markdown_path.stem
    doc = HTML_TEMPLATE.format(title=html.escape(page_title), css=CSS, body=fragment, scripts=scripts)
    return doc, mermaid_count


def print_pdf(html_path: Path, pdf_path: Path, chromium: str) -> None:
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        chromium,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--allow-file-access-from-files",
        "--no-pdf-header-footer",
        "--run-all-compositor-stages-before-draw",
        "--virtual-time-budget=15000",
        f"--print-to-pdf={pdf_path}",
        html_path.resolve().as_uri(),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    if proc.returncode != 0 or not pdf_path.is_file() or pdf_path.stat().st_size == 0:
        raise RuntimeError(
            "Chromium print-to-pdf failed.\n"
            f"command: {' '.join(cmd)}\nstdout: {proc.stdout.strip()}\nstderr: {proc.stderr.strip()}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="把颜色符号课程笔记渲染为 PDF。")
    parser.add_argument("note", help="Markdown 笔记路径")
    parser.add_argument("-o", "--output", help="输出 PDF 路径（默认与笔记同名）")
    parser.add_argument("--keep-html", action="store_true", help="保留中间 HTML 文件")
    parser.add_argument("--html-only", action="store_true", help="只生成 HTML，不打印 PDF")
    parser.add_argument("--title", help="PDF/HTML 标题（默认取笔记文件名）")
    args = parser.parse_args()

    note_path = Path(args.note).resolve()
    if not note_path.is_file():
        print(f"ERROR: note not found: {note_path}", file=sys.stderr)
        return 2

    pandoc = find_pandoc()
    if not pandoc:
        print("ERROR: pandoc not found. Install pandoc or add it to PATH.", file=sys.stderr)
        return 2

    output_pdf = Path(args.output).resolve() if args.output else note_path.with_suffix(".pdf")
    html_path = note_path.with_suffix(".html")

    try:
        doc, mermaid_count = build_html(note_path, pandoc, args.title)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.html_only:
        html_path.write_text(doc, encoding="utf-8")
        print(f"HTML: {html_path}")
        print(f"mermaid_blocks={mermaid_count}")
        return 0

    chromium = find_chromium()
    if not chromium:
        print("ERROR: Chrome/Edge/Chromium not found. Set CHROME_PATH or install a browser.", file=sys.stderr)
        return 2

    if mermaid_count and not MERMAID_JS.is_file():
        print("WARN: bundled mermaid.min.js is missing; Mermaid diagrams will not render.", file=sys.stderr)

    # 中间 HTML 放在笔记同目录，保证相对路径图片可被 Chromium 读取。
    html_path.write_text(doc, encoding="utf-8")
    try:
        print_pdf(html_path, output_pdf, chromium)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        if not args.keep_html:
            try:
                html_path.unlink()
            except OSError:
                pass
        return 1

    if not args.keep_html:
        try:
            html_path.unlink()
        except OSError:
            pass

    size_kb = output_pdf.stat().st_size / 1024
    print(f"PDF: {output_pdf}")
    print(f"size={size_kb:.1f}KB, mermaid_blocks={mermaid_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())