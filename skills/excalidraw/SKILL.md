---
name: excalidraw
description: Create Excalidraw diagrams for workflows, architectures, protocols, and concept explanations, then render them to PNG with the real Excalidraw engine (offline). Use when the user wants a flowchart, architecture sketch, visual explanation, or any diagram delivered as an editable .excalidraw file plus a PNG preview.
whenToUse: 需要**手绘感、可编辑**的示意图时使用——流程图、架构草图、协议图、概念解释图，
  产出 .excalidraw 源文件 + PNG 预览。要结构严谨的工程图（ERD/UML/时序）用 `drawio`；
  要风格化教学配图（位图、不可编辑）用 `paper-slide-deck`；要 HTML 高保真原型用 `huashu-design`。
---

# Excalidraw Diagram

用 Excalidraw 生成能够"解释问题"的图，而不是把文字机械摆成卡片。

这个 Skill 用**真实的 Excalidraw 引擎**渲染（本地 bundle，不联网），产出与 excalidraw.com 一致的效果；同时提供 `from` / `to` 简写，让箭头自动吸附到图形边缘，不用手算坐标。

## When to use

### 触发条件

- 流程图、架构图、协议图、系统关系图
- 把复杂概念可视化
- 需要 `.excalidraw` 源文件，后续还要继续编辑
- 需要先导出 PNG 预览，再迭代布局与视觉层次

### 不触发

| 需求 | 应该用 |
|---|---|
| ERD / UML 类图 / 时序图等结构化工程图 | `drawio` |
| 风格化教学配图（水彩/速写/黑板等，位图） | `paper-slide-deck` |
| HTML 高保真原型、动画、幻灯片 | `huashu-design` |
| 正式授课课件（公式与数据要精确可编辑） | `teaching-slides` |

## 适用场景

- 流程图、架构图、协议图、系统关系图
- 把复杂概念可视化
- 需要 `.excalidraw` 源文件，后续还要继续编辑
- 需要先导出 PNG 预览，再迭代布局与视觉层次

## 输出要求

默认产出两份文件：

1. `*.excalidraw`：可继续编辑的源文件
2. `*.png`：渲染预览图

**不要只交付 JSON。** 生成后必须渲染一次，并根据预览修正明显问题。

## 快速开始

### 首次安装依赖

```bash
uv sync --project {baseDir}/scripts
uv run --project {baseDir}/scripts playwright install chromium
```

### 渲染

```bash
uv run --project {baseDir}/scripts python {baseDir}/scripts/render.py /absolute/path/diagram.excalidraw
```

输出默认写到与输入同名的 `.png`。常用参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `-o, --output` | 同名 `.png` | 输出路径 |
| `-s, --scale` | `2` | 缩放倍数，`3` 适合要放大的场合 |
| `-p, --padding` | `40` | 图形四周留白（px） |
| `-w, --width` | `6000` | 视口最大宽度上限 |
| `--json-out` | — | 额外导出展开简写后的 JSON，调试用 |
| `--no-expand` | 关 | 跳过简写展开，按原生 JSON 直接渲染 |
| `-q, --quiet` | 关 | 静默模式 |

## 箭头简写（本 Skill 的核心便利）

原生 Excalidraw 箭头需要手写 `x` / `y` + 相对 `points`，而且必须和 `startBinding` / `endBinding` 的几何一致——一旦对不上，箭头就会画歪。这个 Skill 允许你用简写，渲染前会自动展开成原生几何。

### `from` / `to`

只写两个图形 id，箭头自动落在这两个图形的边缘上，并留 8px 间隙：

```json
{"id":"a1","type":"arrow","from":"box_a","to":"box_b","strokeColor":"#1e1e1e","strokeWidth":2}
```

不需要 `x` / `y` / `points` / `width` / `height`，全部自动算。矩形、椭圆、菱形都支持边缘求交。

### `absolutePoints`（折线箭头）

超过两个点（带转折）时，默认 `points` 是相对箭头原点的偏移。若想直接写绝对画布坐标，加 `absolutePoints: true`：

```json
{
  "id":"a2","type":"arrow","from":"box_c","to":"box_a",
  "absolutePoints":true,
  "points":[[700,300],[760,300],[760,40],[300,40]],
  "strokeColor":"#1971c2","strokeWidth":2
}
```

首尾两点会被自动吸附到源/目标图形边缘（朝相邻折点方向求交），中间折点原样保留。

### 展开规则

- 同时给了 `from` 和 `to`：两端都吸附到边缘
- 只给一端、但自己写了 `points`：已解析的一端吸附，另一端沿用 `points` 里的点
- 只给一端、又没写 `points`：**该箭头会被丢弃并打印 `WARNING`**（不猜测坐标，避免画出乱线）
- 展开了不存在的 id：打印 `WARNING`；两端都解析不到时该箭头退回原生几何（即按自己的 `points` 画）
- 展开后会自动同步 `width` / `height`、`startBinding` / `endBinding`（`gap: 8`），并把箭头登记进目标图形的 `boundElements`，所以生成的文件用 Excalidraw 打开仍然有效

## 核心方法

### 1. 先判断深度

先决定这张图属于哪一类：

- **概念图**：强调关系、层次、因果，不必塞太多技术细节
- **技术图**：要展示真实事件名、接口名、请求结构、代码片段、输入输出样例

如果是技术图，先查真实资料，再开画。不要用"Service A → Service B"这种空标签糊弄过去。

### 2. 结构先行，不要先写样式

先确定这张图真正想表达什么：

- 是顺序？用时间线或分阶段布局
- 是聚合？用汇聚结构
- 是分发？用扇出结构
- 是对比？用左右并列
- 是层级？用树形或分区

**形状必须服务含义。** 不要默认所有节点都是同尺寸卡片。

### 3. 默认少容器、多层级文字

不是每段文字都需要矩形包住。默认优先：

- 标题、注释、说明：直接用文字
- 只有需要承载语义或承接箭头时，才加形状
- 同一张图里，尽量让容器节点少于总文本节点的三分之一

### 4. 技术图必须给"证据"

技术图至少加入一种真实证据：

- 真实事件名
- JSON payload 样例
- API / method 名称
- 关键代码片段
- 真实输入输出格式

这样图本身就能用于教学，而不是只做装饰。

## 两套视觉风格

按用途二选一，不要混用：

| | 干净语义风 | 经典手绘风 |
|---|---|---|
| 配色 | `references/color-palette.md` 的语义色板 | Excalidraw 原生色（见 `references/element-schema.md`） |
| `roughness` | `0` | `1`（或 `2` 更草） |
| fillStyle | solid | hachure / cross-hatch（填充分格样式，非技能名） |
| `fontFamily` | `3`（等宽，适合技术图） | `1`（Virgil 手写体） |
| 适合 | 架构图、技术图、要显得专业的场合 | 概念讲解、轻松场景、教学 |

## 推荐工作流

### Step 1：定义视觉论点

先用一句话写清楚这张图想证明什么。示例：

- "事件流是从 AI agent 单向推送到前端，而不是轮询"
- "系统的复杂度主要集中在中间编排层"
- "用户看到的是单入口，但底层是多阶段处理"

### Step 2：列出区块

先把图拆成 3-6 个区块，再决定每块内部怎么画。大图一定要分区写，别一次性生成全部元素。

常见分区方式：

- 按阶段：输入 / 处理 / 输出
- 按角色：用户 / 客户端 / 服务端 / 外部系统
- 按层级：界面层 / 编排层 / 数据层

### Step 3：选择视觉模式

| 概念 | 建议模式 |
|---|---|
| 顺序流程 | 时间线 / 横向流程 |
| 一对多分发 | 扇出 |
| 多对一聚合 | 汇聚 |
| 层级结构 | 树形 / 分区 |
| 对比分析 | 左右并列 |
| 循环反馈 | 回环箭头 |

### Step 4：生成 `.excalidraw`

写文件时遵守三条：

1. 使用可读的字符串 ID（例如 `agent_box`、`ui_arrow`、`json_payload`）
2. 大图按区块逐段补元素
3. 坐标和尺寸以可读性优先，不用追求"程序算出来"；箭头交给 `from` / `to` 处理

### Step 5：本地渲染并回看

```bash
uv run --project {baseDir}/scripts python {baseDir}/scripts/render.py /absolute/path/diagram.excalidraw
```

然后读取 PNG，检查：

- 文字有没有被裁切
- 箭头是否落在正确对象上
- 重要节点是否足够醒目
- 区块之间是否太挤或太散
- 是否出现大片无意义空白

### Step 6：修正后再交付

如果预览里出现以下任何问题，先修再交：

- 文本溢出或重叠
- 箭头穿过不该穿过的内容
- 节点尺寸失衡
- 色彩层次混乱
- 技术图没有真实证据片段

## 参考文件索引

| 文件 | 什么时候读 |
|---|---|
| `references/element-schema.md` | 所有任务。文件结构、属性速查、简写语法、原生配色、布局数值 |
| `references/color-palette.md` | 走"干净语义风"时。语义色板 + 证据块配色 |
| `references/element-templates.md` | 需要现成元素模板时（文本、矩形、椭圆、菱形、箭头、证据块） |
| `references/rendering-workflow.md` | 渲染与迭代排查 |

## 常见误区

### 误区 1：所有节点都画成一样的卡片

这样会让图只剩"排版"，没有论证。

### 误区 2：技术图只写概念，不给实物

如果没有真实事件、接口、数据格式，教学价值会很弱。

### 误区 3：只看 JSON 不看渲染结果

坐标在 JSON 里看着没问题，不代表视觉上真的成立。

### 误区 4：把颜色当装饰

颜色应该承担语义分层，而不是随机好看。

### 误区 5：手写箭头坐标

手算 `points` 很容易和 `startBinding` 打架，箭头就会偏。**用 `from` / `to`。**

## 最终检查清单

交付前确认：

- [ ] 已生成 `.excalidraw`
- [ ] 已渲染 PNG 预览
- [ ] 没有明显裁切、重叠、错连
- [ ] 结构和论点一致
- [ ] 技术图包含真实证据片段
- [ ] 使用了统一配色与文字层级
- [ ] 同一张图没有混用两套风格

## 故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| `playwright is not installed` | 依赖未装 | `uv sync --project {baseDir}/scripts` |
| `Executable doesn't exist ... chromium` | 浏览器未装 | `uv run --project {baseDir}/scripts playwright install chromium` |
| `offline Excalidraw bundle missing` | bundle 文件缺失 | 确认 `scripts/` 下有 `excalidraw_umd.js`、`react_umd.js`、`react_dom_umd.js` |
| 箭头指向位置偏移 | 手写 points 与 binding 冲突 | 改用 `from` / `to`，或用 `--json-out` 看展开结果 |
| 图形边缘被裁掉 | 留白太小 | 加大 `-p`（例如 `-p 80`） |
| 输出为 0 字节 | 渲染中断 | 看 stderr 报错；确认 `type` 为 `excalidraw` 且 `elements` 非空 |

## 交付格式建议

给用户交付时，尽量同时说明：

- 这张图的核心论点
- 你采用的结构（例如分区、时间线、扇出）
- 如为技术图，指出证据片段在哪一块
- 提供 `.excalidraw` 与 `.png` 路径

---

## 工作流

见上文「推荐工作流」与「快速开始」：安装依赖 → 用 `from`/`to` 简写编写元素 →
渲染 PNG → 看预览修正布局 → 交付 `.excalidraw` + `.png` 两份文件。
**不要只交付 JSON**，生成后必须渲染一次并据预览修正。

## 质量检查

- [ ] 同时交付了 `.excalidraw` 源文件与 `.png` 预览（未只给 JSON）？
- [ ] 已实际查看渲染结果，并修正了明显的重叠、裁切、箭头偏移？
- [ ] 箭头使用了 `from`/`to` 简写而非手算坐标？
- [ ] 图表达的是「解释问题」的结构，而不是把文字机械摆成卡片？
- [ ] 已说明图的核心论点与采用的结构？

## 依赖

- 上游：教师提供的概念、流程或系统说明
- 下游：`teaching-materials`（讲义插图）、`teaching-slides`（课件配图）
- 外部依赖：Node（首次需安装依赖，见「首次安装依赖」）
- 参考文件：见文末「参考文件索引」

## 边界

- **不做结构化工程图**（ERD/UML 类图/时序图）——那是 `drawio`。
- **不做风格化位图配图**——那是 `paper-slide-deck`。
- **不做 HTML 高保真原型、动画或幻灯片**——那是 `huashu-design`。
- **不产出正式授课课件**——公式与数据需精确可编辑时用 `teaching-slides`。
- **不联网**：本技能用本地 bundle 离线渲染，不依赖 excalidraw.com 在线服务。
