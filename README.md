<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="教师模式（dsh-teacher-preset）：DeepSeek Harness 的教师 Agent 预设，把教材与评分标准变成可交付的教案、课件、图表与批改表；右侧列出五个随包技能。">
</p>

<p align="center">
  <a href="#安装">安装</a> ·
  <a href="#五件随包技能">随包技能</a> ·
  <a href="#它如何工作">它如何工作</a> ·
  <a href="#兼容与边界">兼容与边界</a>
</p>

`dsh-teacher-preset` 是基于 DeepSeek Harness「极简模式」扩展的教学 Agent 预设。它把教学任务当作**文件交付**：读材料、加载对应技能、产出可编辑成果、检查排版，再交回给教师确认。

## 交付的是文件，不是一段建议

把教材、课件或评分标准交给它，直接说清学段、教材版本、课时和想要的格式。它会先补齐关键信息，再按任务加载技能，把成品写进工作目录。

- **写教案** — 按「教学目标—教学重点—教学难点—教学内容—教学反思—板书设计」六段式产出；默认 Markdown，需要 Word 时转 `.docx`。
- **做课件** — 走可编辑 PPTX 路线，支持生成、套模板与美化。
- **画图表** — 结构严谨的工程图交给 `drawio`，手绘风示意图交给 `excalidraw`，都保留可编辑源文件。
- **作业批改** — 按教师给的评分标准逐项给分、统计错因、整理评语草稿；成绩、评语与处分等最终由教师定。
- **平台操作** — 超星学习通的课程、作业、题库、图谱、资料等由随包脚本读写；任何写操作先列出待执行清单，确认后再执行。

## 五件随包技能

- **`lesson-plan-generator`** — 根据教材、课件或资料写教案，交付六段式 Markdown。
- **`ppt-master`** — 生成、套模板、改造或美化课件，交付可编辑 `.pptx`。
- **`drawio`** — ERD、UML、时序图、流程图、架构图等工程图；交付 `.drawio` 可编辑源文件 + PNG（本机需有 `drawio` 命令）。
- **`excalidraw`** — 手绘风流程图、架构草图、概念解释图；交付 `.excalidraw` 源文件 + PNG，离线渲染。
- **`chaoxing-suite`** — 学习通课程、作业、题库、图谱、资料、讨论与评分；需要教师自己的 cookie，写操作先列待执行清单。

5 个技能都已复制进包的 `skills/` 随包分发，不引用外部绝对路径；提需求时不用点名技能。

## 它如何工作

教师模式沿用 DSH「极简模式」的 `persona + 文件读取 + 上下文压缩 + 持久 shell` 骨架，再补上教学交付真正缺的环节：

- **文件先落盘。** 开放 `read` / `write` / `edit` 与 `glob` / `grep`，用持久 shell 跑 Python 生成或处理 `docx`、`pptx`、`xlsx`。
- **排版先核验。** Office 文件先渲染成页图检查排版，必要时转换格式或重算公式；Markdown 也会读回核对。调用 `document_*` 工具前，会先加载宿主的 `office` 技能。
- **成果能交付。** 用交付卡片列出成品；缺关键信息时一次最多问 3 个真正影响产物的问题；多步骤备课用待办跟踪；课标、教材目录与公开课例用联网查证。
- **判断留给教师。** 成绩、评语、处分等由教师定；平台写操作先给清单再执行；学生数据脱敏后才进入报告、示例或外发内容。
- **工具保持克制。** 不加载 `subagent`、`workflow`、`plan-mode`、`goal`、`schedule`、`plugin-manager`：备课不需要并行编排，教学会话也不该改本机插件。

<details>
<summary><strong>完整组成：12 个顶层条目（含分组展开共 19 项）</strong></summary>

| 条目 | 插件 / 分组 | 作用 |
|---|---|---|
| persona | `dsh-persona` | 教学助手人设、技能路由与工作纪律 |
| tool-fs | `dsh-tool-fs` | `read` / `read_image` / `write` / `edit`，关闭 `apply_patch` |
| tool-fs-search | `dsh-tool-fs-search` | `glob` / `grep`，定位作业与素材 |
| compaction | `dsh-compaction-basic` + `dsh-command-compact` | 长备课会话的上下文压缩 |
| persistent-shell | `dsh-terminal` + 持久 bash / pwsh | 跑 Python 生成 `pptx` / `docx` / `xlsx` |
| skills | `dsh-skill-filesystem` | 扫描随包 `skills/` |
| tool-skill | `dsh-tool-skill` | `skill` 工具与技能目录 |
| tool-document | `dsh-tool-document` | 渲染 / 转换 Office 文件、重算公式（1.0.1 起；原名 `tool-office`） |
| present | `dsh-tool-present` | 成品交付卡片 |
| tool-ask-user | `dsh-tool-ask-user` | 询问学段、教材版本、班级规模等 |
| tool-todo | `dsh-tool-todo` | 跟踪多步骤备课进度，允许并行 `in_progress` |
| tool-web | `dsh-tool-web` | 查证课标、教材目录、公开课例 |

</details>

<details>
<summary>随包技能如何定位（维护者）</summary>

`cordis.patch.yml` 的 `skills` 行通过 `customSkillDirs` 指向本包 `skills/`，路径在运行时解析：

```yaml
customSkillDirs:
  - !!js process.getBuiltinModule('node:path').join(
      process.getBuiltinModule('node:path').dirname(
        process.getBuiltinModule('node:module').createRequire(baseUrl)
          .resolve('dsh-teacher-preset/package.json')), 'skills')
```

`baseUrl` 是 profile 根目录，因此换机器或安装方式后仍成立。**profile 的依赖键必须是 `dsh-teacher-preset`**，否则解析失败，技能目录挂不上。

</details>

## 安装

### 推荐：在 DSH 里添加

1. 打开 **插件（Plugins）→ 添加插件（Add plugin）**，输入包名 `dsh-teacher-preset`。
2. 安装完成后重启 DSH。
3. 新建会话，在预设选择器里选择 **教师模式**。

> **版本要求：** 1.0.1 起使用 `@deepseek-ai/dsh-tool-document`（`tool-document` 行与 `document_render` 等工具），需要 **DSH ≥ 0.2.3-alpha.2**。更早的 DSH 请安装 `dsh-teacher-preset@1.0.0`。

<details>
<summary>其他安装方式：profile 配置 / 本地目录 / 从旧名迁移</summary>

**写入 profile 配置：** 下面只展示相关字段，合并到你现有的 profile `package.json` 中，然后在 profile 目录执行 `npm install`：

```json
{
  "dsh": {
    "profile": {
      "bundles": ["dsh-teacher-preset"]
    }
  },
  "dependencies": {
    "dsh-teacher-preset": "^1.0.1"
  }
}
```

**从本地目录安装：** 在 Plugins 里选择本目录。插件管理器会写入 `"dsh-teacher-preset": "link:<本目录绝对路径>"`，因此本目录不能随意移动或删除；要换位置，先移除 bundle，再从新路径重新安装。

**从旧名迁移：** 1.0.0 起包名从 `@local/dsh-teacher-preset` 改为 `dsh-teacher-preset`。旧 profile 中以 `link:` 形式记录的旧名需要先移除，再按任一方式重新安装。

</details>

## 第一次使用

新建「教师模式」会话后，直接说任务。把三件事讲清楚就够了：**材料在哪里、面向谁、想要什么文件**。

> 示例：根据我放进工作目录的课件，为高职一年级学生写一份 1 课时的六段式教案，并做一份可编辑 PPTX；再给「消费者决策过程」配一张手绘风示意图。

它会先读材料，只有确实影响产物时才追问；随后加载对应技能，把成品写到工作目录并交付。涉及成绩、评语或平台发布时，会先把待确认项交给你。

## 兼容与边界

- **版本：** 当前版本 `1.0.1`，要求 DSH ≥ 0.2.3-alpha.2；更早的 DSH 使用 `1.0.0`。
- **环境依赖：** `drawio` 导出 PNG 需要本机可执行 `drawio`，缺失时只产出 `.drawio` 源文件；`chaoxing-suite` 使用你自己的 cookie，包内不含任何账号凭据。
- **数据责任：** 学生数据应先脱敏；平台写操作由教师核对清单并明确确认。工具输出也不能代替教师的专业判断。
- **验证范围：** 已核验 npm `latest` 指向 `1.0.1`、发布包内含 5 个 `SKILL.md`、补丁可被加载器同款 `js-yaml` + `!!js` 解析、引用的包名均可解析。尚未覆盖真实会话的端到端效果；首次使用请先拿一份自己的材料试跑并检查成品。
- **包体积：** 解包约 60 MB，主要来自 `ppt-master` 随附的参考图。

## 版本记录

- **1.0.1** — 跟随 DSH 0.2.3-alpha.2 的改名，Office 相关行从 `tool-office` / `@deepseek-ai/dsh-tool-office` 改为 `tool-document` / `@deepseek-ai/dsh-tool-document`，人设里的 `office_render` 改为 `document_render`，并补充 `office` 技能路由。要求 DSH ≥ 0.2.3-alpha.2。
- **1.0.0** — 首个 npm 发布；包名从 `@local/dsh-teacher-preset` 改为 `dsh-teacher-preset`。

## 许可与署名

本包按 MIT 发布，见 [`LICENSE`](./LICENSE)。`skills/` 下的第三方技能保留各自原有许可：`ppt-master` 来自 Hugo He，`drawio` 与 `excalidraw` 为社区分发技能；完整来源与署名见 [`NOTICE.md`](./NOTICE.md)。

<details>
<summary><strong>维护者发布备注</strong></summary>

- `dsh-teacher-preset@1.0.1` 已发布到 npm，`dist-tags.latest` 指向 `1.0.1`；发布包的 `gitHead` 为 `851092a`，`dist.fileCount` 为 4179，`dist.shasum` 为 `fda57ebb…`，解包约 60.0 MB。registry 元数据于 2026-12-17 复核。
- 发布前用加载器同款 `js-yaml` + `!!js` 解析补丁：preset id `teacher`、12 个插件行、5 个 `!!js` 表达式；含分组子行共 19 行，包名逐个从安装目录解析成功。
- registry 上仍留有 npm 自动创建的 `0.0.0-stage` 占位版本（340 B、2 个文件）。`dist-tags.latest` 不指向它，不影响安装；当时的 `npm unpublish` 被 granular token 的 2FA-bypass 策略拒绝（E403），故保留。

</details>

<p align="center">
  <sub><a href="https://www.npmjs.com/package/dsh-teacher-preset">npm</a> · <a href="https://github.com/fuqiang-lab/dsh-teacher-preset/issues">问题反馈</a> · <a href="./LICENSE">MIT</a></sub>
</p>
