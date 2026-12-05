---
name: drawio
description: Generate professional draw.io diagrams (ERD/database tables, class
  diagrams, sequence diagrams, flowcharts, architecture diagrams) and export
  them as PNG. Use when the user requests any kind of diagram, database model,
  class structure, flow, or system visualization.
whenToUse: 需要**矢量可编辑**、结构严谨的工程类图表时使用——ERD/数据库表、UML 类图、
  时序图、流程图、系统架构图。要手绘感/概念草图的视觉解释用 `excalidraw`；
  要设计感强的 HTML 原型/幻灯片用 `huashu-design`；教学内容的风格化配图用 `paper-slide-deck`。
---

<!-- 原 frontmatter 的 metadata 字段（本预设只允许 name/description/whenToUse）：
metadata:
  openclaw:
    requires:
      bins:
        - drawio
-->
<!-- 上游要求本机可执行 `drawio` 命令；缺失时导出会失败，此时退化为只产出 .drawio 源文件。 -->

# Draw.io Diagram Generation Skill

## When to use

- User requests a database diagram, ERD, or entity-relationship diagram
- User requests a class diagram or UML class structure
- User requests a sequence diagram or interaction diagram
- User requests a flowchart or process flow
- User requests an architecture diagram or system overview
- User mentions "draw.io", "diagram", "table", "entity", "class", "sequence", "flow"

**不触发**：要手绘感/草图风的图 → `excalidraw`；要风格化教学配图 → `paper-slide-deck`；
要 HTML 高保真原型 → `huashu-design`。

---

## ⚠️ MANDATORY RULES — READ BEFORE GENERATING ANYTHING

1. **ALWAYS detect the diagram type first** before writing any XML
2. **NEVER mix styles** between diagram types — each type has its own strict XML structure
3. **ALWAYS assign unique sequential IDs** to every `mxCell` starting from 0
4. **NEVER use `\n` inside a `value` attribute** — use separate rows/cells instead
5. **ALWAYS calculate table/class heights correctly** using the formulas provided
6. **ALWAYS validate the XML structure** before saving
7. **ALWAYS export to PNG and include the PNG in the response before asking about other formats** — this step is non-negotiable
8. **NEVER use generic rounded rectangles** for database tables or class entities
9. **ALWAYS apply consistent spacing between diagram elements**
   - Horizontal spacing between elements: **minimum 120px**
   - Vertical spacing between rows or steps: **minimum 100px**
   - Tables/classes must not overlap
   - Relationship lines must not cross through table headers
10. **ALWAYS pass the headless flags when invoking the CLI** — see STEP 0.5. Without them the export aborts with a GPU-process crash on this machine.

---

## STEP 0 — Diagram Type Detection

Before generating any XML, identify the diagram type from the user's request:

| User says... | Diagram type |
|---|---|
| "database", "ERD", "tables", "entities", "foreign key" | → **TYPE 1: ERD** |
| "class", "UML", "inheritance", "attributes", "methods" | → **TYPE 2: Class Diagram** |
| "sequence", "interaction", "lifeline", "actor calls" | → **TYPE 3: Sequence Diagram** |
| "flowchart", "flow", "process", "decision", "steps" | → **TYPE 4: Flowchart** |
| "architecture", "system", "services", "components" | → **TYPE 5: Architecture** |

---

## STEP 0.5 — Resolve the drawio executable (DO THIS FIRST)

The export step shells out to a local draw.io desktop binary. Resolve it once,
at the start, and reuse the resolved path for every export in the session.

### Platform detection and binary path

| Platform | Command prefix |
|---|---|
| Windows | `"$LOCALAPPDATA/Programs/draw.io/draw.io.exe"` (fallback: `drawio.cmd` or `draw.io` on `PATH`) |
| macOS | `/Applications/draw.io.app/Contents/MacOS/draw.io` |
| Linux | `drawio` (headless: `xvfb-run -a drawio`) |

### Headless flags — MANDATORY on Windows

Draw.io is an Electron app. On machines without a usable GPU (headless sessions,
servers, VMs) the CLI **fails immediately** with:

```
FATAL:content\browser\gpu_data_manager_impl_private.cc:418] GPU process isn't usable. Goodbye.
```

Always pass these flags **before** the `-x` export switch on Windows:

```
--no-sandbox --disable-gpu --disable-gpu-compositing
```

A full Windows invocation therefore looks like:

```bash
"$LOCALAPPDATA/Programs/draw.io/draw.io.exe" \
  --no-sandbox --disable-gpu --disable-gpu-compositing \
  -x -f png --scale 2 -o ./diagrams/<name>.png ./diagrams/<name>.drawio
```

On macOS/Linux these flags are harmless but unnecessary; `xvfb-run -a` covers
the headless case instead.

### If the binary is missing

Stop and tell the user to install draw.io Desktop (https://github.com/jgraph/drawio-desktop/releases)
before continuing. Do not attempt to install it yourself.

---

## Diagram Type References
Use the detailed rules/templates in these files based on the detected type.

- ERD / Database: `ERD.md`
- UML Class: `CLASS.md`
- Sequence: `SEQUENCE.md`
- Flowchart: `FLOWCHART.md`
- Architecture: `LAYOUT.md`


---

## Generation Workflow — ALWAYS follow this exact order

### Step 1 — Identify diagram type
Determine TYPE 1–5 from the user's message before writing any XML.

### Step 2 — Plan all elements
List every entity/class/participant and all relationships before coding.

### Step 3 — Create output folder
```bash
mkdir -p ./diagrams
```

### Step 4 — Write and save the XML
Save to `./diagrams/<diagram-name>.drawio`

**Mandatory pre-save checklist:**
- [ ] All `mxCell` elements have unique sequential numeric IDs
- [ ] ERD tables use `shape=table` with `shape=tableRow` rows (never generic shapes)
- [ ] Class diagrams use `swimlane` with attribute block, divider line, and method block
- [ ] Sequence diagrams have lifelines, activation boxes, and correct arrow styles
- [ ] ERD relationship arrows connect to **row cell IDs**, not table container IDs
- [ ] Heights calculated correctly: `30 + (columns x 30)` for ERD tables
- [ ] No literal `\n` in value attributes (use `&#xa;` for multiline text cells only)
- [ ] XML is well-formed and all tags are closed

### Step 5 — Export to PNG

```bash
# Windows (headless flags required)
"$LOCALAPPDATA/Programs/draw.io/draw.io.exe" \
  --no-sandbox --disable-gpu --disable-gpu-compositing \
  -x -f png --scale 2 -o ./diagrams/<name>.png ./diagrams/<name>.drawio

# macOS
/Applications/draw.io.app/Contents/MacOS/draw.io -x -f png --scale 2 -o ./diagrams/<name>.png ./diagrams/<name>.drawio

# Linux / headless
xvfb-run -a drawio -x -f png --scale 2 -o ./diagrams/<name>.png ./diagrams/<name>.drawio
```

Export can take 10–40 seconds on a cold start. Wait for the process to exit
before checking the output; do not assume failure from silence.

### Step 6 — Verify output
```bash
ls -lh ./diagrams/<name>.png
```
Confirm the file exists **and is larger than ~1 KB**. A 0-byte or missing PNG
means the export crashed — re-run with the flags from STEP 0.5.

### Step 7 — Show PNG first (MANDATORY)

Always respond with the PNG image first (embed/attach it in the response).

### Step 8 — Ask the user for delivery format (MANDATORY)

After showing the PNG, ALWAYS ask the user which additional format they want:

---
The diagram is ready! Which format would you like?

1 - PNG image (ready to view)
2 - .drawio file (editable in draw.io)
3 - SVG (scalable vector)
4 - PDF
5 - All of the above

Reply with the number(s) of your choice.
---

Then based on the response:
- **1** → send the PNG file
- **2** → send the .drawio file
- **3** → export SVG and send it
- **4** → export PDF and send it
- **5** → send all formats
- **Multiple numbers** (e.g. "1 2") → send all requested formats

---

## Other export formats

All commands below assume Windows; substitute the platform path from STEP 0.5.

```bash
# SVG (scalable vector)
"$LOCALAPPDATA/Programs/draw.io/draw.io.exe" \
  --no-sandbox --disable-gpu --disable-gpu-compositing \
  -x -f svg -o ./diagrams/<name>.svg ./diagrams/<name>.drawio

# PDF
"$LOCALAPPDATA/Programs/draw.io/draw.io.exe" \
  --no-sandbox --disable-gpu --disable-gpu-compositing \
  -x -f pdf -o ./diagrams/<name>.pdf ./diagrams/<name>.drawio

# High-res PNG (scale 3)
"$LOCALAPPDATA/Programs/draw.io/draw.io.exe" \
  --no-sandbox --disable-gpu --disable-gpu-compositing \
  -x -f png --scale 3 -o ./diagrams/<name>_hd.png ./diagrams/<name>.drawio

# Transparent background
"$LOCALAPPDATA/Programs/draw.io/draw.io.exe" \
  --no-sandbox --disable-gpu --disable-gpu-compositing \
  -x -f png -t --scale 2 -o ./diagrams/<name>_transparent.png ./diagrams/<name>.drawio
```

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `GPU process isn't usable. Goodbye.` + exit code 3 | Electron cannot start a GPU process | Add `--no-sandbox --disable-gpu --disable-gpu-compositing` before `-x` |
| Exit code 0 but no output file | Output directory does not exist | `mkdir -p` the output folder first |
| `command not found: drawio` | Binary not on `PATH` | Use the absolute path from STEP 0.5 |
| Export hangs > 2 minutes | A stale draw.io process holds the lock | Kill leftover `draw.io.exe` processes, then retry |

Verified-good reference invocation (this machine, Windows):

```bash
"C:/Users/fuqia/AppData/Local/Programs/draw.io/draw.io.exe" \
  --no-sandbox --disable-gpu --disable-gpu-compositing \
  -x -f png --scale 2 -o out.png in.drawio
```

---

## 工作流

见上文「Generation Workflow — ALWAYS follow this exact order」与「STEP 0 — Diagram Type Detection」：
先判定图类型 → 解析 drawio 可执行文件路径 → 按该类型的严格 XML 结构生成 →
导出 PNG。各步骤的强约束见「⚠️ MANDATORY RULES」一节。

## 质量检查

- [ ] 图类型已明确判定，且未混用不同类型的 XML 结构？
- [ ] 每个 `mxCell` 的 ID 唯一且连续？
- [ ] 已定位到真实可用的 drawio 可执行文件路径（含 Windows 参数）？
- [ ] 导出目录已存在，且导出结果非空？
- [ ] 已实际打开产物确认图形正确，而非只看命令退出码？

## 依赖

- 上游：教师提供的结构说明或既有文档
- 下游：`teaching-materials`（讲义插图）、`teaching-slides`（课件配图）
- 外部依赖：draw.io Desktop（`drawio` 命令或绝对路径）

## 边界

- **不画手绘感/概念草图**——那是 `excalidraw`。
- **不做设计感强的视觉产出**（HTML 原型、动画、幻灯片）——那是 `huashu-design`。
- **不生成教学内容的风格化配图**——那是 `paper-slide-deck`。
- **不保证 `drawio` 命令存在**：本机未安装时只产出 `.drawio` 源文件，并**明确告知**无法导出图片。
