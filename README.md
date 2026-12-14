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
| tool-document | `dsh-tool-document` | 渲染/转换 Office 文件做排版核验（DSH 0.2.3-alpha.2 起，原名 `dsh-tool-office`） |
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

> **DSH 版本要求**：1.0.1 起使用 `@deepseek-ai/dsh-tool-document`（`tool-document` 行、
> `document_render` 等工具），需要 DSH **0.2.3-alpha.2 或更新版本**。更早的 DSH 只有
> `@deepseek-ai/dsh-tool-office`，请装 1.0.0。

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

## 版本记录

- **1.0.1**：跟随 DSH 0.2.3-alpha.2 的改名，Office 工具行由 `tool-office` /
  `@deepseek-ai/dsh-tool-office` 改为 `tool-document` / `@deepseek-ai/dsh-tool-document`，
  人设里的 `office_render` 改为 `document_render`，并补上「先用 `office` 技能激活
  `document_*` 工具」的路由说明。需要 DSH ≥ 0.2.3-alpha.2。
- **1.0.0**：首个 npm 发布。

## 发布验证

### npm 1.0.1（当前 latest）

`dsh-teacher-preset@1.0.1` 已发布到 https://registry.npmjs.org/ ，按 registry 实测（2026-12-14）：

- `npm view dsh-teacher-preset versions --registry=https://registry.npmjs.org/` → `0.0.0-stage`、
  `1.0.0`、`1.0.1`；`dist-tags.latest` → `1.0.1`
- `dist.fileCount` = 4179，`dist.shasum` = tgz 的 `fda57ebb…`，解包 60.0 MB（约 57.2 MiB）
- 发布的 `gitHead` = `851092a`，与仓库提交一致；shasum 与本地 `npm publish` 打出的 tgz 一致
- 发布是异步的：PUT 返回 202 后约 8 分钟才在 registry 可见（与 1.0.0 的 staged 流程同类，
  本次未留下新的 staged 版本）
- 发布前用加载器同款 `js-yaml` + `!!js` 解析补丁：preset id `teacher`、12 个插件行、
  5 个 `!!js` 表达式；含 group 子行共 19 行，包名逐个从安装目录解析成功
- 镜像延迟：发布当天 `registry.npmmirror.com` 仍为 `1.0.0`，要即时安装需显式指定 npmjs registry

### npm 1.0.0

`dsh-teacher-preset@1.0.0` 已发布到 https://registry.npmjs.org/ ，按 registry 实测：

- `npm view dsh-teacher-preset versions` → `1.0.0`；`dist-tags.latest` → `1.0.0`
- `dist.fileCount` = 4179，与 `npm pack --dry-run` 一致；`dist.shasum` = tgz 的 `3752b9d…`
- 解包 57.2 MB（其中 `skills/ppt-master/references/ai-image-comparison` 的 62 张参考图占 43.8 MB）
- `npm owner ls` → `fqiang`

装上真包后（`npm install dsh-teacher-preset@latest` 到临时目录）逐项核对：

- `createRequire(<profile根>/cordis.yml).resolve('dsh-teacher-preset/package.json')` 解析到安装目录，
  按补丁里的表达式求值出的技能目录就是安装副本本身
- 该目录下 5 个 `SKILL.md` 全在：`chaoxing-suite`、`drawio`、`excalidraw`、`lesson-plan-generator`、`ppt-master`
- `dsh.bundle.patch` 指向的 `cordis.patch.yml` 存在，用加载器同款 `js-yaml` + `!!js` 解析通过：
  preset id `teacher`、12 个插件行、5 个 `!!js` 表达式

未覆盖的部分：技能与工具在**真实会话**里的呈现（需要新建一个「教师模式」会话确认）。

## 已知遗留

- registry 上还留着一个 `0.0.0-stage` 版本，是 npm 对大包（44.5 MB）发布时自动建的
  「staged publishing」占位文档（340 B、2 个文件、`dist-tags.latest` 不指向它）。
  `npm unpublish` 被当前 granular token 的 2FA-bypass 策略拒绝（E403），故保留；不影响安装。
