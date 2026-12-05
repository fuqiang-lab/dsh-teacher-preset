---
name: lesson-plan-generator
agent_created: true
description: This skill generates a structured lesson plan (教案) from teaching materials such as textbooks, courseware (PPT), or documents. Use it when the user provides teaching materials and asks to produce a 教案 / lesson plan / teaching plan, or requests drafting one for a given course chapter. The output follows a fixed six-section structure — 教学目标, 教学重点, 教学难点, 教学内容, 教学反思, 板书设计 — and is faithful to an original Coze workflow that wrote the same content to a Feishu document. Triggers include "根据这份课件生成教案", "写一份《XX》第X章的教案", "帮我出个教案", or any lesson-plan drafting task.
---

# Lesson Plan Generator（教案生成）

## Overview

将用户提供的教材、课件或参考资料，转换为一份结构完整、可直接使用的教案（Markdown）。
产物与原 Coze 工作流（workflowId `7481659140004315146`）一致：同样的六段式结构、同样的角色设定与行文要求，仅交付方式由"写入飞书云文档"改为"生成本地 Markdown 文件"。

## When to use

- 用户给出教材 / 课件（文字、或 .md/.txt/.pdf/.pptx/.docx 文件）并要求生成教案。
- 用户要求为某课程的某一章/节起草教案。
- 当用户提到"教案""教学设计""课时计划"且具备可参考的资料时。

## Inputs

| 名称 | 是否必填 | 说明 | 默认值 |
|------|----------|------|--------|
| `materials` | 必填 | 教材/课件内容：可直接粘贴的文字，或文件路径列表（见下） | — |
| `course_name` | 可选 | 课程名，如资料未明示则从资料推断 | 资料推断 |
| `chapter_title` | 可选 | 章节标题，如资料未明示则询问或推断 | 询问/推断 |
| `class_hour` | 可选 | 学时数 | `2` |

### 资料摄入（materials 为文件时）
- `.md` / `.txt`：直接用 Read 工具读取全文。
- `.pdf` / `.pptx` / `.docx` / `.doc`：先用 `markitdown-skill` 转为 Markdown/文本，或调用对应工具抽取正文；无可用工具时明确告知用户并请其粘贴文字。
- 多篇资料：拼接为一段 `references` 文本，作为各阶段的"参考资料"输入。

## 变量映射（贯穿各阶段）

| 变量 | 来源 |
|------|------|
| `{{course_name}}` | 输入 course_name |
| `{{chapter_title}}` | 输入 chapter_title |
| `{{class_hour}}` | 输入 class_hour |
| `{{references}}` | 资料摄入得到的拼接文本 |
| `{{knowledge}}` `{{ability}}` `{{key_point}}` `{{difficulty}}` | 阶段 2 生成的四个结构化字段 |
| `{{content}}` | 阶段 3 生成的三列表格 |
| `{{blackboard}}` | 阶段 4 生成的板书 |
| `{{reflection}}` | 阶段 5 生成的教学反思 |

## Workflow（顺序执行，镜像原 DAG）

开始前：读取 `references/prompts.md`，后续各阶段严格采用其中的角色设定与 user prompt 模板。

### 阶段 1 · 资料摄入
提取并拼接 `materials` 为 `references` 文本；确认 `course_name`、`chapter_title`、`class_hour` 已齐（缺失且无法推断则向用户索取 `chapter_title`）。

### 阶段 2 · 教学目标（枢纽，必须最先产出并固定）
采用 prompts.md「阶段 2」的 system/user prompt，生成并**显式固定**四项：
`knowledge`(知识目标)、`ability`(能力目标)、`key_point`(教学重点)、`difficulty`(教学难点)。
这四项将被阶段 3、4 直接复用，以保证"内容/板书"与"目标/重点/难点"严格对齐（对应原工作流中「教学目标」节点向下游分叉的关键设计）。

### 阶段 3 · 教学内容
采用 prompts.md「阶段 3」模板，将阶段 2 的四项字段填入 user prompt，产出三列表格（教学方法 / 教学过程 / 备注）。
要求：以 45 分钟/课时、两课时一次授课来规划节奏；重点呼应 `key_point`/`difficulty`。本阶段内容最重，需仔细构思教学过程与时间分配。

### 阶段 4 · 板书设计
采用 prompts.md「阶段 4」模板，复用 `key_point`/`difficulty`，产出板书 `blackboard`。与阶段 3 可视为并行分支（互不依赖），但本 skill 中以顺序生成即可。

### 阶段 5 · 教学反思
采用 prompts.md「阶段 5」模板，以阶段 3 的 `content` 为输入，产出一段不超过 500 字的教学反思 `reflection`。

### 阶段 6 · 聚合（严格套用原工作流「文本处理」节点模板）
将以上字段按以下模板拼接（顺序与标题不可改动，以保证产物一致）：

```
## 一、教学目标：
1.知识目标：{{knowledge}}
2.能力目标：{{ability}}

## 二、教学重点：
{{key_point}}
## 三、教学难点：
{{difficulty}}
## 四、教学内容
{{content}}
## 五、教学反思
{{reflection}}
## 六、板书设计
{{blackboard}}
```

### 阶段 7 · 输出
将聚合后的完整 Markdown 写入工作区文件 `教案_<chapter_title>.md`，并用 present_files 展示结果。
若当前环境已连接「飞书/Feishu」类连接器，可额外将同样内容创建为云文档以完全对齐原始工作流；否则本地 Markdown 文件即为标准产物。

## Notes / 一致性保证
- 阶段 2 的四项字段是全局一致性枢纽：阶段 3、4 必须引用同一份字段，不得各自重新生成。
- 阶段 3 的"教学内容"必须是表格；阶段 5 反思必须是 ≤500 字单段。
- 六段标题与顺序必须与上模板完全一致，不可增删（原工作流未含学情分析、作业/考核设计）。
