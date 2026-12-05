---
name: chaoxing-suite
description: >-
  超星学习通自动化套件：一个 cookie 按需路由到各工作流（课程/三类图谱/作业/题库/资料/任务引擎/评分），读写双态。
whenToUse: >-
  需要通过脚本操作超星学习通（课程数据、作业、题库、知识图谱/问题图谱/能力图谱、PBL 项目、讨论评分、资料与课件上传）时使用。
  纯线下数据或不需要平台交互的任务**不要**使用本技能。
---

# 超星平台操作（Chaoxing Suite）

## 目的

用脚本操作**超星学习通**平台的教学数据：课程数据读取、作业提交与批改、题库导入与知识点绑定、
知识图谱挂接、**问题图谱与能力图谱建设**、PBL 项目引擎、讨论评分、课程资料库与课件上传。

**伞技能**：一把教师 cookie 统一鉴权 → 按需路由到 `references/` 下的工作流文档。
核心纪律：**平台无公开 API，一切走脚本；读操作可直接执行，写操作一律先审后执行。**

## 边界

- **只做平台侧操作**：平台之外的数据分析走 `assessment-analysis`、`learning-diagnosis`、
  `gradebook-analysis`，不在本技能里做。
- **不代替教师裁决**：成绩、评语、处分、评优等由教师定，本技能只提供数据与待执行清单。
- 不把含姓名学号的原始数据直接写入报告或外发，**先脱敏**（见 `teaching-integrity-privacy`）。

## When to use

任何需要**连接 / 读取 / 更新超星学习通**的场景。新任务从这里开始：查路由表 → 打开对应
reference → 执行。**不要重新逆向已经测过的端点。**

## 工作流（每次操作都走）

| Step | 做什么 |
|---|---|
| 0 | 定位需求：读什么 / 写什么，属于哪个平台应用 → 查路由表 |
| 1 | 启动会话（cookie），见下节 |
| 2 | 判读/写：读直接做；写先产出**待执行清单** |
| 3 | 写操作：向教师展示将写的内容 → 取明确确认 |
| 4 | 跑 `scripts/` 下对应脚本 |
| 5 | 回读校验：条数、样例、失败项与预期比对（不宣称成功而无证据） |
| 6 | 导出数据**先脱敏**再进后续分析 |
| 7 | 留痕：时间/动作/输入/输出/结果记入 `06-留痕/run-ledger.md`，**失败也记** |

## 核心事实：无公开 API

超星**没有公开 REST API、无开发者平台、无文档、无 key**。一切自动化都是拿教师 cookie 逆向
私有 WebApp 接口。**读端可靠**；**写端**（图谱编辑、评分、资料上传入库、任务点挂载）脆弱且有
封号/风控风险——必须先审核后执行，写前先在克隆/空测试课程验证。

跨域（**认错域是最常见的失败原因**）：应用索引/课件/作业/教案/考试/题库
`mooc2-ans.chaoxing.com`｜章节与课程外壳 `mooc2-ans.chaoxing.com/mooc2-ans/mycourse`｜
**问题图谱与能力图谱 `stat2-ans.chaoxing.com`（注意：与知识图谱不同域）**｜
任务引擎 `task.chaoxing.com`｜分组任务向导与课件列表 `mobilelearn.chaoxing.com`｜
云盘 `pan-yz.chaoxing.com`｜讨论区 `groupweb.chaoxing.com`｜通知 `notice.chaoxing.com`｜
课程资料库 `mooc1.chaoxing.com`（JSON 读端与上传域仍在用）。

## 启动会话（所有工作流共用）

1. cookie：浏览器 DevTools → Network → 请求 → Cookie header（**别用 `document.cookie`
   跨子域注入，passport2 ⇄ mooc2-ans ⇄ mooc1 之间会丢**）。
2. **cookie 落盘到当前项目，不要每次重问**（2026-10 起固定做法）：

   ```bash
   python scripts/cx_cookie.py save "<Cookie 整行>"   # 粘贴一次：保存+校验+补 .gitignore
   python scripts/cx_cookie.py check                  # 自检：是否有效、何时到期
   ```

   标准位置 `./_secrets/cx_cookie.txt`；解析顺序
   `CX_COOKIE` → `_secrets/` → `.cx/` → `cx_cookie.txt`。
   脚本里用 `from cx_cookie import load; load()` 取，**不要各自硬编码路径**。
   保存时自动补 `.gitignore` 的 `_secrets/` 并写 `_secrets/README.md` 记有效期。
   **仍不许**写进 memory / log / 对话正文。
3. 每请求带 `Cookie` + `User-Agent` + `Referer`（`https://i.chaoxing.com/` 或
   `https://mooc2-ans.chaoxing.com/visit/interaction`）；JSON 读端另加
   `X-Requested-With: XMLHttpRequest`。**Referer 缺失会导致重定向到登录页。**
4. 验证登录：`GET https://zz.chaoxing.com/` → HTML 含 `var isLogin = true;` 即有效
   （`cx_cookie.py check` 已封装）。

> **cookie 失效时的正确反应**：直接说「登录态已失效，请重新取」，不要拿失效 cookie
> 继续跑——读端返回登录页 HTML，写端可能返回 `status:true` 却一条不落，制造假成功。

## 路由选择器

下表路径均在 `references/` 下。**27 条明细路由 + 组合路由（一条需求跨两个工作流）见
`references/ROUTING.md`** —— 拿不准时查那里。（下表 16 条为一级路由。）

| 需求 | 看这篇 |
|---|---|
| 平台总入口 / 端点报错 / 入口找不到 | `new-platform-modules.md`（先看失效清单 §8） |
| 课程列表 / 章节 / 知识点 | `course-data.md` |
| 逆一个不知道的新端点 | `probing.md` |
| 知识图谱 读 / 写 | `knowledge-graph-api.md` |
| **问题图谱 / 能力图谱 读 / 写**（三层问题、能力点、标签、挂知识点） | `question-ability-graph.md` |
| 课件/教材 → 图谱 导入 Excel | `knowledge-graph-import.md` |
| 题库导入（20 列 xls） | `question-bank-import.md` |
| 作业清单 / 分组任务组级明细 / 待批统计 | `work-module.md` |
| 批改 + 抽取提交正文 | `grading.md` |
| 讨论 / 评论评分 | `discussion-comments.md` |
| 学生名单 / 成员信息 | `student-roster.md` |
| 题库↔图谱、资料↔图谱、节点↔期刊图书 绑定 | `question-knowledge-binding.md`、`resource-binding.md` |
| **任务引擎**：项目 / 关卡 / 任务点 / 分组任务 | `task-engine-project.md` |
| **资料库**：遍历 / 上传入库 / 建夹 / 删 | `course-workspace.md` |
| **课件模块**（首页「常用应用 → 课件」） | `courseware-module.md` |
| PBL 多阶段分组 + 学生作品图片提取 | `pbl-project.md` |

## 读 / 写双态

- **读**（课程清单、图谱、分组提交、评分）→ 直接可做，输出 JSON/Markdown。
- **写**（评分、图谱 add/edit/delete、导入、上传、挂任务点）→ 必须：先向教师展示将写的内容
  → 获明确确认 → 新功能先在**克隆/空测试课程**验证 → 才动真实课程，且节流。
  脚本写端默认禁用，需 `--allow-write`。

## 常用脚本（scripts/）

| 脚本 | 用途 |
|---|---|
| `cx_cookie.py save "<ck>" \| check \| path` | **cookie 存取与自检**（标准位置 `_secrets/cx_cookie.txt`，自动补 .gitignore） |
| `probe_chaoxing.py <ck> list\|tree <cid>\|graph <cid> <clazzid> <cpi>` | 课程列表 / 知识树 / 图谱 JSON |
| `cx_apps.py -c <cid> --clazzid <id> [--cpi X] list\|find --name X\|urls` | **应用索引（组件数按课程变动，实测 30–31）**；取模块入口 URL 的权威来源，别硬猜 |
| `cx_work.py -c <cid> --clazzid <id> probe\|list\|groups --active <id>` | 作业清单 + 组级明细（自动识别 activeId） |
| `fetch_submissions.py <ck> <activeId> <clazzid> <cid> <puid>` | 拉分组任务提交附件文本 |
| `score_discussions.py <ck> <cid> <classId> <cpi> [out.md]` | 读全部主题讨论并按学生打分（读端） |
| `cx_discuss.py -c <cid> --clazzid <id> discover\|list\|replies\|students` | 讨论区读端（`discover` 取本课专属 bbsid，不可跨课复用） |
| `cx_modules.py -c <cid> --clazzid <id> probe\|plan\|qbank\|exam\|notice` | 教案 / 题库 / 考试 / 通知（`probe` 一次性体检四模块条数） |
| `cx_task_engine.py --course <cid> <cmd> [--allow-write]` | 任务引擎。读：`probe/groups/project/verify/chapters/materials/read-grouptask`；写：`new-project/new-group/attach/create-grouptask/delete-taskpoint`（默认 dry-run） |
| `cx_coursedata.py -c <cid> --clazzid <id> probe\|ls\|walk\|find\|verify` | 资料库。写：`upload --file X [--root <dataId>]` / `mkdir` / `delete` |
| `cx_courseware.py -c <cid> --clazzid <id> --cpi <cpi> ls\|verify\|upload` | 课件模块（写：`upload --file X.pptx [--parent 0]`） |
| `bind_course_data_to_topics.py <ck> <mapping.json> [--sample\|--all\|--verify] [--allow-write]` | 课程资料 ↔ 图谱节点绑定 |
| `bind_recommend_to_topics.py <ck> --courseid X --clazzid Y --cpi Z [--topics-file f] [--allow-write]` | 图谱节点 ↔ 平台推荐期刊/图书 |
| `bind_questions_to_topics.py <ck>`（配 `_mapping_final.json`） | 题库题目 ↔ 知识点绑定 |
| `cx_graph_map.py -c <cid> --clazzid <id> state\|topics\|dump\|apply\|verify [--plan plan.json] [--allow-write]` | **问题图谱 / 能力图谱**：体检、知识点索引、按 plan 建题建能力点、逐条校验（幂等，默认 dry-run） |

完整参数、坑与回读方法在对应 reference 里。**两个绑定脚本均拒绝 `cpi=0`**（会假成功）。

## 八条铁律（其余具体坑见各 reference）

1. **cookie 存项目内 `_secrets/cx_cookie.txt`**（`cx_cookie.py` 管），跨子域不能
   `document.cookie` 注入 → `requests` + Cookie header。
2. **`cpi` 必须是真实值，填 0 会「假成功」**：写端照样返回 `{"status":true}`，但一条都不落库。
   从页面 `id="cpi" value="([^"]*)"` 取。
3. **写后必须回读，且要轮询**：立即读常为空，1–3 s 后（资料通道 40 s+）才可见。
   读一次就判成败会**大面积误报失败**（实测误报 173/250，延迟重读后 250/250 全成功）。
   **2026-10 补充：资料↔节点绑定的异步延迟可达 10 分钟以上**，45 s 回读为 0 **不能**判失败。
   批量绑定后至少分三轮回读（1 min / 5 min / 10 min），或直接复用
   `bind_course_data_to_topics.py --verify`（内置 4×8 s 重试）。
4. **成功响应 ≠ 数据落库**：平台不校验 `externalDataId` / 参数真实性，伪造 id 也返回"保存成功"。
   只从真实来源取 id，挂完必须回读。
5. **`820 字节 + title=温馨提示` 是「端点被关」的统一指纹**（`[3004]` no permission）。
   遇到就换新端点，**不要调参重试**。
6. **别猜 URL，也别猜删除端点**：模块入口全由 `cx_apps.py` 下发；删除入口没找到就如实说
   "待定"，改手工删或改名标注。
7. **别默认删教师建的东西**：无法判定归属时先问，核验 `fkGroupId` 归属再动
   （曾误判"旧项目被弄脏"实为教师自建，先取证再认错）。
8. **回读"未命中"先怀疑自己的匹配逻辑**，别急着判上传失败（已踩过两次假阴性：`verify`
   不带扩展名时误判类型、课件 `title` 带课程名前缀导致等号比对失败）。

## 扩展指南：新增超星应用 / 工作流

1. 照 `probing.md` 挖 endpoint、数据结构、步骤与陷阱。
2. 新建 `references/<工作流>.md`：目标 → 前置 → 端点表 → 示例 → 坑。
3. **本文路由表加一行**，并在 `references/ROUTING.md` 加明细行。
4. 新脚本放 `scripts/`，并在「常用脚本」加一行。

**主 SKILL.md 保持精简**，只加路由行——这就是"以后有新超星应用方便往里添加"的机制。

## 用户上下文

- 教师：付强，天津职业技术师范大学 经济与管理学院。
- **《AI赋能教学设计专题研修》**：`courseId=268505276`、`clazzId=158154744`
  （资料 0 条 / 章节 0 章；课件 2 条）。
- **《物流信息系统》**：`courseId=266274358`、`clazzid=152461032`。
  三类图谱已建成（2026-11-06）：知识图谱 483 个知识点；问题图谱 3 层 50 题 / 46 条关系；
  能力图谱 18 个能力点 / 4 个标签 / 91 条知识点挂接。设计源文件在课程项目
  `.cx_tmp/plan_graphs.json`，改动后用 `cx_graph_map.py verify` 复核。
- 两课共用：`cpi=54891093`、`fid=2275`、`uid=69440844`。
- 任务引擎 `taskId`/`groupId`、资料库 `dataId`/文件夹 id、两课 `bbsid`、44 条资料明细、
  2026-10-29 复测矩阵 → 全部见 **`references/course-registry.md`**。
- 偏好：review-before-execution、诚实报告、中文输出（英文术语括号标注）。

## 输出

| 工件 | 内容 | 说明 |
|---|---|---|
| 平台数据导出 | 课程数据、学生名单、作业提交、讨论记录 | 落本地后**先脱敏**再进后续分析 |
| 导入/绑定结果报告 | 题库导入、知识点绑定、资源绑定的执行记录 | 写操作前先给待执行清单待确认 |
| 操作留痕 | 时间、动作、输入、输出、结果 | 记入 `06-留痕/run-ledger.md` |

## 依赖

- **上游**：`course-alignment`（课程与班级信息）、`learning-objectives`（知识点体系）
- **下游**：`learning-diagnosis`、`gradebook-analysis`、`pbl-project-design`、`assessment-blueprint`
- **相关**：`teaching-integrity-privacy`（导出先脱敏）、`programmatic-excel-generation`（导入表格式化）
- **运行环境（踩过）**：
  - 本套脚本依赖 `requests`。**DSH 自带的 docx/pptx 运行时没有 `requests`**，
    用系统 Python（`C:\Program Files\Python314\python.exe`）跑接口脚本；
    涉及 docx 生成的再用自带运行时。两类脚本别混用一个解释器。
  - 浏览器 cookie 库被 Edge 独占锁（`Permission denied`），**不要试图从浏览器配置里读 cookie**，
    要么让教师粘一次（`cx_cookie.py save`），要么走浏览器登录态在页面里直接取页面数据。

## 质量检查

- [ ] 操作前确认了目标应用与读 / 写类型吗？
- [ ] **写操作**是否先给出待执行清单并取得教师确认？
- [ ] 脚本结果核对了吗（条数、样例、失败项）？有没有未核对就宣称成功？
- [ ] 问题图谱 / 能力图谱改动后跑了 `cx_graph_map.py verify --plan ...`，差异是否为 0？
- [ ] 导出的数据是否已脱敏，脱敏映射表只存本地、与交付文件分离？
- [ ] 有没有碰不该碰的写操作（成绩回写、评语发布、标签回写）？
- [ ] 失败项是否如实报告，而不是掩盖或重试到「看起来成功」？
- [ ] 平台接口失效导致的失败，是否记录了具体现象与时间？
- [ ] 本次操作是否记入 `06-留痕/run-ledger.md`（含失败）？
- [ ] 平台不可用时是否有替代方案（手工导出后本地处理）？
- [ ] 涉及学生个人信息的中间文件是否已清理或存入受控目录？
