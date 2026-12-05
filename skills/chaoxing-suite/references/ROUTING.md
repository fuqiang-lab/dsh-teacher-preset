# 超星套件路由选择器（完整 27 条）

主 `SKILL.md` 只保留 14 条一级路由；这里是**按具体需求查的明细表**。
新任务的第一步是查这张表，不是重逆向。

| # | 需求 | 工作流 | 入口 reference | 读/写 |
|---|---|---|---|---|
| 00 | **平台总入口**：不知道功能在哪 / 端点报错 | new-platform-modules | `new-platform-modules.md` | 读 |
| 01 | 课程列表 / 章节 / 知识点读取 | course-data | `course-data.md` | 读 |
| 02 | 逆向你不知道的新端点 | probing 通用方法 | `probing.md` | — |
| 03 | 课程知识图谱 读 / 写 | knowledge-graph | `knowledge-graph-api.md` | **读+写** |
| 03b | **图谱结构维护**：孤立章节点 / 重名节点 / 名字带空格 / 删前查挂载 | knowledge-graph §图谱结构维护 | `knowledge-graph-api.md` | **读+写** |
| 03c | **cookie 存取与自检**（存进项目、查到期） | — | `scripts/cx_cookie.py` | 读 |
| 03d | **问题图谱**：三层问题（课程核心/章节驱动/知识应用）、题目增删、父子关系、排序、标签 | question-ability-graph | `question-ability-graph.md` | **读+写** |
| 03e | **能力图谱**：能力点、能力标签、挂知识点、按班开放 | question-ability-graph | `question-ability-graph.md` | **读+写** |
| 04 | 从课件/教材生成图谱并导入(Excel) | graph-import | `knowledge-graph-import.md` | 写 |
| 05 | 题库导入（20 列 xls） | qbank-import | `question-bank-import.md` | 写 |
| 06 | 批改普通作业 / 分组任务 + 提取提交文本 | grading / work-module | `grading.md`、`work-module.md` | **读+写** |
| 07 | PBL 项目引擎：多阶段分组 + 学生作品图片提取 | pbl | `pbl-project.md` | 读 |
| 08 | 主题讨论 / 讨论区话题 / 学生评论评分 | discussion-comments | `discussion-comments.md` | **读+写** |
| 09 | 学生完整名单 / 成员信息（含结课后接口关闭的坑） | student-roster | `student-roster.md` | 读 |
| 10 | 题库题目 ↔ 知识图谱知识节点 绑定（改题目的 topicId） | question-knowledge-binding | `question-knowledge-binding.md` | 写 |
| 11 | 课程资料(视频/案例/PDF/练习数据) ↔ 图谱 C2 节点 绑定（写+回读双闸门） | resource-binding | `resource-binding.md` | 写 |
| 12 | **任务引擎**：建 PBL 项目 / 关卡(阶段) / 分组任务 / 章节 / 学习资料任务点 | task-engine-project | `task-engine-project.md` | **读+写** |
| 13 | 图谱节点 ↔ 期刊/图书推荐资源 绑定（按知识点名自动检索，适合快速补齐） | resource-binding（同文件「期刊/图书推荐通道」节） | `resource-binding.md` | 写 |
| 14 | **课程资料库**：遍历 / 检索、**把本地文件上传入库**、建文件夹、删除 | course-workspace | `course-workspace.md` | **读+写** |
| 15 | 「把视频/课件传到某一章」这类需求 | course-workspace（入库）+ task-engine-project（挂任务点）**两步** | 见两篇 | 写 |
| 16 | **课件模块**：把 PPT/PDF/DOC 传进课程首页「常用应用 → 课件」 | courseware | `courseware-module.md` | **读+写** |
| 17 | **作业清单 / 分组任务组级明细 / 待批统计** | work-module | `work-module.md` | 读 |
| 18 | **教案** 列表与模板（「常用应用 → 教案」） | new-platform-modules §3 | `new-platform-modules.md` | 读 |
| 19 | **题库** 检索 / 题型 / 标签 | new-platform-modules §6 | `new-platform-modules.md` | 读 |
| 20 | **考试** 列表 / 文件夹 | new-platform-modules §5 | `new-platform-modules.md` | 读 |
| 21 | **通知** 列表 | new-platform-modules §4 | `new-platform-modules.md` | 读 |
| 22 | **AI 应用入口**（AI出题/AI教案/AI组卷/AI学情/资料助手…共 19 个） | cx_apps 取 visitUrl | `new-platform-modules.md` §2 | 读 |

## 组合路由（一条需求跨两个工作流，别漏后半步）

| 需求 | 步骤 | 漏掉的后果 |
|---|---|---|
| 传到某一章（#15） | ① `course-workspace` 入库拿 dataId → ② `task-engine-project` 挂任务点 | 文件在库里，**学生看不到** |
| 资料/期刊绑定图谱（#11 #13） | 同一篇 `resource-binding.md` 的两个通道 | 用错通道会少绑一半资源 |
| 批改分组任务（#06） | ① `work-module.md` 拿组级明细 → ② `grading.md` 取附件与评分 | 拿不到提交正文 |
| 问题图谱要「问题—试题」闭环（#03d + #10） | ① `question-ability-graph.md` 建三层问题 → ② `question-knowledge-binding.md` 把题库题挂到对应知识点 | 只有问题没有可练的题 |
| 能力图谱要对齐课程目标（#03e） | ① `learning-objectives` 定目标与观测点 → ② `question-ability-graph.md` 按目标建标签与能力点 → ③ `targetClazzOpen` 放开班级 | 能力点与达成度对不上，学生看不到 |
| 三类图谱都在同一门课（#03 + #03d + #03e） | ① `knowledge-graph-api.md` 先把知识点树定稿 → ② 再建问题图谱 → ③ 最后建能力图谱（都挂在知识点 id 上） | 知识点一改，问题/能力的挂接全失效 |
| 教案/题库/考试/通知（#18–21） | 全部同一篇 `new-platform-modules.md` | — |

> 课程名与 ID 见 `course-registry.md`；多数读端已实测，可直接复用，不必每次重新探索。
> ⚠️ 端点返回 820 字节「温馨提示」即已失效，先看 #00 的失效清单。
