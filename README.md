# Color-Symbol Course Notes

“颜色 + 符号”风格的课程复习笔记 Skill，包含笔记校验器与 PDF 渲染器。

## 核心规则

- 重要公式必须分步推导：起点与假设 → `(1)(2)(3)` 依据与变形 → 结论；短链可用 `→`、`⇒`、`↓` 串联，不得用“显然”跳步。
- 内容不能漏：先逐页读完课件并按内容分类，建覆盖表，再按模块分批生成笔记，最后整合并逐页复核；课件已有的证明与推导必须逐步写入，不得用“见课件”代替。
- 文件夹含作业题时：逐题按知识点归入对应 `###` 小节，把对应知识点标为 `**考试重点**` 并细化定义、前提、公式与易错辨析；每题保留完整题干，按“识别考点 → 匹配公式 → 分步推导或代入 → 检查边界与单位 → 答案 → 易错点”写清解题思路，不把作业堆到文末或只抄答案。
- 特殊情况必须写透：触发条件 → 失效机制 → 重算公式或临界值 → 图示与判据，例如 CAL 中借款利率高于出借利率的折点。
- 函数、切点、折点、最值、交点、阈值、分段必须配坐标图；课件已有合适图表优先，缺失时按公式、数据或定性关系自绘；表格与 Mermaid 不能替代坐标图。
- 并列字段与分点必须疏朗对齐：同一对象 3 个以上字段或长字段分行，需要列对齐时用无编号的两列字段表 `| 字段 | 内容 |`；`①②③` 仅 2 项且很短时可内联，3 项以上每条单独成段；普通段控制在 2–3 句、约 100 字以内，防文字墙。
- 公式符号：均值统一写 `\overline{...}`，不用 `\bar{x}`；除法、比率、权重写成 `\frac{分子}{分母}`，复杂分式独立成块并允许更大行距；PDF 中均值上划线为贯穿符号的实线。

## 仓库内容

- `color-symbol-course-notes/`：可安装的 Skill
  - `SKILL.md`：风格总则、执行流程、硬约束与完成检查
  - `references/`：内容分类与分批流程、风格契约、内容规则、图表规则、范例与 PDF 渲染说明
  - `scripts/validate_note.py`：笔记格式校验器（含“切点/折点等必须配图”、均值记号与作业题归位检查）
  - `scripts/render_pdf.py`：Markdown → 带配色 PDF 渲染器
  - `scripts/vendor/mermaid.min.js`：离线 Mermaid 渲染脚本

## 使用

安装或复制 `color-symbol-course-notes/` 到你的 Skill 目录后，可运行：

```powershell
python color-symbol-course-notes/scripts/validate_note.py <笔记.md>
python color-symbol-course-notes/scripts/render_pdf.py <笔记.md>
```

PDF 渲染依赖：

- Python 3.10+
- Pandoc
- Chrome / Edge / Chromium
- 内置 `mermaid.min.js` 可离线渲染 Mermaid 图

详细规则见 [`color-symbol-course-notes/references/pdf-rendering.md`](color-symbol-course-notes/references/pdf-rendering.md)。

## 说明

仓库仅包含 Skill 本体与使用说明；课程笔记示例与课件插图不随仓库公开，建议在本地使用自有课件生成并保存。