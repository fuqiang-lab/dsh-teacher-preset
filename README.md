# 教师模式（DSH Agent 预设）

面向教学场景的 DeepSeek Harness Agent 预设：**教案撰写**、**课件制作**、**作业批改**，
以及支撑这三件事的图表绘制与超星学习通平台操作。

- 包名：`dsh-teacher-preset`（npm，MIT）
- 预设 id：`teacher`　显示名：**教师模式**　名册顺序：5
- 骨架：`@deepseek-ai/dsh-web-app` 自带的 `presets/minimal.patch.yml`（极简模式）
- 随包技能：5 个，已**拷贝**进本目录 `skills/`，不引用任何外部路径

## 目录

```
cordis.patch.yml     预设声明（一条 insert：preset-teacher）
package.json         本 bundle 的清单，dsh.bundle.patch 指向上面的补丁
skills/              随包技能（每个 <name>/SKILL.md）
  chaoxing-suite/
  ppt-master/
  drawio/
  excalidraw/
  lesson-plan-generator/
LICENSE              本包许可（MIT）
NOTICE.md            随包第三方技能的来源与许可声明
```

## 组成

| 行 | 插件 | 作用 |
|---|---|---|
| persona | `dsh-persona` | 教学助手人设（完整系统提示，含技能路由与工作纪律） |
| tool-fs | `dsh-tool-fs` | read / read_image / write / edit（关掉 apply_patch） |
| tool-fs-search | `dsh-tool-fs-search` | glob / grep，定位作业与素材 |
| compaction | `dsh-compaction-basic` + `dsh-command-compact` | 长备课会话的上下文压缩 |
| persistent-shell | `dsh-terminal` + 持久 bash/pwsh | 跑 Python 生成 pptx/docx/xlsx |
| skills | `dsh-skill-filesystem` | 扫描本包 `skills/`（`customSkillDirs`） |
| tool-skill | `dsh-tool-skill` | `skill` 工具与技能目录 |
| tool-office | `dsh-tool-office` | 渲染/转换 Office 文件做排版核验 |
| present | `dsh-tool-present` | 成品交付卡片 |
| tool-ask-user | `dsh-tool-ask-user` | 问学段、教材版本、班级规模 |
| tool-todo | `dsh-tool-todo` | 多步骤备课进度 |
| tool-web | `dsh-tool-web` | 查课标、教材目录、公开课例 |

### 与极简模式的差异

极简模式只开 `read_image` + 持久 shell + 压缩，那是给纯代码探索用的。教学任务的产物
必须是文件，所以这里补上了 `read/write/edit`、文件检索、Office 核验、交付卡片、
提问与联网查证；`subagent`、`workflow`、`plan-mode`、`goal`、`schedule`、
`plugin-manager` 一律不加——备课不需要并行编排，教学会话也不该改本机插件。

### 随包技能

| 技能 | 干什么 | 何时加载 |
|---|---|---|
| `lesson-plan-generator` | 由教材/课件生成六段式教案 | 写教案、出教案 |
| `ppt-master` | 生成/套模板/美化可编辑 PPTX | 做课件 |
| `drawio` | ERD、UML、时序、流程图（矢量可编辑） | 要结构严谨的工程图 |
| `excalidraw` | 手绘风流程图、概念解释图 | 要手绘感示意图 |
| `chaoxing-suite` | 超星学习通：课程/作业/题库/图谱/讨论/资料 | 平台读写 |

技能路径在 `cordis.patch.yml` 里按本包 `package.json` 解析：

```yaml
customSkillDirs:
  - !!js process.getBuiltinModule('node:path').join(
      process.getBuiltinModule('node:path').dirname(
        process.getBuiltinModule('node:module').createRequire(baseUrl)
          .resolve('dsh-teacher-preset/package.json')), 'skills')
```

`baseUrl` 是 profile 根（`$DSH_HOME/profiles/<name>/cordis.yml`），所以路径按本机实际的
安装位置算出来，换机器、换安装方式都成立——拷进来的是文件，引用的只有包名。**profile 里
的依赖键必须是 `dsh-teacher-preset`**，否则这条解析会失败，技能目录就挂不上。

## 安装

### 方式一：从 npm 安装（推荐）

```powershell
npm install dsh-teacher-preset --prefix <profile 目录>
```

或在 profile 的 `package.json` 里把本包加为依赖，并在 `dsh.profile.bundles` 中启用：

```json
{
  "dsh": {
    "profile": {
      "bundles": ["dsh-teacher-preset"]
    }
  },
  "dependencies": {
    "dsh-teacher-preset": "^1.0.0"
  }
}
```

也可以在 DSH 的 **插件（Plugins）** 里选 **添加插件（Add plugin）**，直接输入包名
`dsh-teacher-preset`。装完重启 DSH，新建会话时即可在预设选择器里选「教师模式」。

### 方式二：本地目录

在 Plugins 里选 **添加插件（Add plugin）**，选择本目录。插件管理器会写入
`"dsh-teacher-preset": "link:<本目录绝对路径>"`，因此**本目录不能随意移动或删除**。
要换位置：先在 Plugins 里移除该 bundle，再对新路径重新安装。

### 从 `@local/` 旧名迁移

1.0.0 起包名从 `@local/dsh-teacher-preset` 改为 npm 发布名 `dsh-teacher-preset`。旧 profile
里以 `link:` 形式记录的 `@local/dsh-teacher-preset` 需要先移除，再按上面任一方式重新安装。

## 许可

本包按 MIT 发布（见 [`LICENSE`](./LICENSE)）。`skills/` 下的第三方技能保留各自原有许可，
来源与署名见 [`NOTICE.md`](./NOTICE.md)。

## 验证记录

- 补丁用加载器同款 `js-yaml` + `!!js` 标签解析通过，12 个插件行、5 个 `!!js` 表达式语法无误
- `plugin_manager install_bundle`：`application: applied`，无 warnings
- `list_plugins`：`include:preset-teacher` → `enabled: true`、`fiberPhase: active`
- 技能目录解析：`D:\Coding\dsh-teacher-preset\skills`，5 个 `SKILL.md` 全部就位
- 每行插件包名均可从安装目录解析；带的 config 逐个通过该插件自己的 Config schema 校验
- 未覆盖的部分：技能目录与工具在**真实会话**里的呈现（需要新建一个「教师模式」会话确认）
