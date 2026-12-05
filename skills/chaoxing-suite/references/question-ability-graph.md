# 问题图谱与能力图谱（stat2 域）

课程图谱有三类，**接口不在同一个域**：

| 图谱 | 页面 | 接口域 | 看哪篇 |
|---|---|---|---|
| 知识图谱 | `/mooc2-ans/questionBankTopic/knowledgegraphframe` | `mooc2-ans.chaoxing.com` | `knowledge-graph-api.md`、`knowledge-graph-import.md` |
| **问题图谱** | `/topic-ans/knowgraph/index.html#/questionMap` | **`stat2-ans.chaoxing.com`** | 本篇 |
| **能力图谱** | `#/targetMapTeacher`（教师）/ `#/targetMapStudent`（学生） | **`stat2-ans.chaoxing.com`** | 本篇 |

三类共用一个 `courseid / clazzid / cpi`，但问题与能力图谱挂在**知识点 id（topicid）**上，
所以先有知识图谱、再建这两类。

## 0. 前置检查（三件事，缺一就白写）

```python
# ① 开关：两个图谱是否对学生开放
GET https://mooc2-ans.chaoxing.com/mooc2-ans/coursetopic/gettopicsetting
     ?courseid&cpi&clazzid&ut=t&topicModelId=0
# 读 data.switchStatusData.problemMapStatus / targetMapStatus（true=已开通）
#   allowSetProblemMap / allowSettargetMap   教师能否改
# 读 data.topicModelData：modeType 3=问题图谱、4=能力图谱，hide=0 表示显示
```

② **`cpi` 必须是真值**（`0` 会假成功）。从框架页 `id="cpi" value="([^"]*)"` 取，
或交给 `cx_graph_map.py` 自动识别。

③ 知识图谱里得先有知识点（这就是挂接对象）。用
`GET /questionBankTopic/topicnewgraphdiagramdata?topicId=0` 取全量，
按 `links[type=1]`（父子关系）建 id 索引：`cx_graph_map.py topics --out kp.json`。

> 请求头：`Cookie` + `User-Agent` + `Referer: https://mooc2-ans.chaoxing.com/topic-ans/knowgraph/index.html`
> + `X-Requested-With: XMLHttpRequest`。Referer 用 SPA 地址；用知识图谱的 Referer 也能过，但统计域偶发 405。

## 1. 问题图谱

### 1.1 数据模型

三层固定（`modelType=1` 层级模式）：

| 字段 | 说明 |
|---|---|
| `questionLevel` | 1/2/3，层的含义由教师自定义（标题+描述） |
| `indexOrder` | 同层内排序，`question/sort` 控制 |
| `title` / `description` / `answer` | 题干 / 情境描述 / 教师参考答案 |
| `labelList` | 标签（默认四个：考点/课程思政/重点/难点） |
| `topicList` | 关联知识点（挂 `topicid`） |
| `sonCount` | 该题的下级问题数（由关系边算） |

三层建议口径（本课程已验证）：
`课程核心问题`（3—5 个，统摄主线）→ `章节驱动问题`（一章一问）→ `知识应用问题`（每章 2—3 个，可考核）。

### 1.2 端点

| 操作 | 方法 & 路径（前缀 `https://stat2-ans.chaoxing.com`） | 参数 |
|---|---|---|
| 读层级 | `GET /stat2/question-map/questionLevel/list` | `courseid,clazzid,cpi,ut` |
| 改层级名/描述 | `POST /stat2/question-map/questionLevel/update` | `title, description, level` |
| 改「关联知识点」小标题 | `POST /stat2/question-map/questionLevel/update-topicTitle` | `topicTitle, id` |
| 显示/隐藏层级 | `POST /stat2/question-map/questionLevel/show` | `levels`（逗号） |
| 删层级 | `POST /stat2/question-map/questionLevel/delete` | `id` |
| 读全部题目 | `GET /stat2/question-map/question/list` | — |
| **加题** | `POST /stat2/question-map/question/add` | `title, description, answer, level, labelIds, topicIds, questionId=0, lastQuestionId` |
| 删题 | `GET /stat2/question-map/question/delete` | `id` |
| 批量删 | `POST /stat2/question-map/question/batch-delete` | `ids`（逗号） |
| 同层排序 | `GET /stat2/question-map/question/sort` | `curId, prevId, nextId` |
| 加关系 | `GET /stat2/question-map/question/link/add` | `source, target`（**source=父，target=子**） |
| 删关系 | `GET /stat2/question-map/question/link/delete` | `source, target` |
| 读关系 | `GET /stat2/question-map/question/link/list` | — |
| 可选知识点 | `GET /stat2/question-map/topic/list` | — |
| 标签表 | `GET /stat2/question-map/label/list` | — |
| 模型/层级配置 | `GET /stat2/question-map/setting/{modelType,levelModelSetting,planeModelSetting}` | 后者为 POST |

### 1.3 加题要点

```python
data = {
  "courseid": CID, "clazzid": CLZ, "cpi": CPI, "ut": "t",
  "title": "第10章 物流信息系统平台如何连接多方主体并形成商业模式？",
  "description": "本章要解决……",
  "answer": "①……②……",           # 教师参考，学生端默认不展开
  "level": 2,
  "labelIds": "23066534",          # 重点
  "topicIds": "241119841,241119873",
  "questionId": 0,                 # 新增必须 0
  "lastQuestionId": 11364864,      # 同层上一题的 id；0=排到该层最前
}
POST /stat2/question-map/question/add
```

返回 `{"result":1,"status":true}` **不带 id** —— 必须回读 `question/list` 按 `title` 找 id。

## 2. 能力图谱

### 2.1 数据模型

能力点是**平铺列表**（没有层级），靠**标签**分组；每个能力点挂一批知识点。

| 字段 | 说明 |
|---|---|
| `targetId` | 能力点 id |
| `name` / `description` | 能力点名称（写成「能……」）/ 内涵与达成标志 |
| `labels[]` | 标签，通常按课程目标分（目标1/2/3、思政） |
| `knowledgeList` | 挂接的知识点 |
| `type` | `0`=课程自建；`1`=从教务/专业能力引用（`majorTargetIds`） |
| `relation` | 与教务课程的关联标记 |

### 2.2 端点

| 操作 | 方法 & 路径（前缀 `https://stat2-ans.chaoxing.com`） | 参数 |
|---|---|---|
| 课程能力设置 | `GET /stat2/course-target/manager/courseInfo` | 返回 `openTarget`、`topicDefaultStyle` |
| 能力点列表 | `GET /stat2/course-target/manager/targetList` | `pageNo, pageSize, targetName, labelName` |
| 能力点详情 | `GET /stat2/course-target/manager/targetInfo` | `clazzid=0, targetId` |
| **新建** | `POST /stat2/course-target/manager/addTargetV2` | `name, description, labelIds, topicIds, type=0` |
| 修改 | `POST /stat2/course-target/manager/updateTarget` | 同上 + `targetId` |
| 删除 | `POST /stat2/course-target/manager/delete` | `targetId` |
| 排序 | `POST /stat2/course-target/manager/sortTarget` | `targetInfo=[{id,sort}]` |
| 标签表 | `GET /stat2/course-target/manager/labelList` | — |
| 加/改/删标签 | `POST .../addLabel` `.../updateLabel` `.../deleteLabel` | `name` / `labelId,name` / `labelId` |
| 关联教务能力 | `GET /stat2/course-target/manager/relation` | `targetId, majorTargetId, type` |
| 知识点树 | `GET /stat2/course-target/knowledge/knowledge` | — |
| 能力—知识点统计 | `GET /stat2/course-target/knowledge/relationV2` | 返回 `targetList[{id,name,value}]`、`count` |
| 关系图数据 | `GET /stat2/course-target/knowledge/knowledgeRelation` | `targetId` |
| 按班开放 | `GET /stat2/course-target/knowledge/targetClazzOpen` | `targetId` |
| 设置开放班级 | `POST /stat2/course-target/knowledge/updateClazzOpenStatus` | `targetId, clazzIds` |

### 2.3 加能力点要点

```python
data = {
  "courseid": CID, "clazzid": CLZ, "cpi": CPI, "ut": "t",
  "name": "能完成 WMS 的模块层次与数据对象设计",
  "description": "能把入库、上架、拣选、出库流程转成模块层次树……。对应课程目标3，支撑毕业要求观测点5.3。",
  "labelIds": "949661",
  "topicIds": "241119977,241119979,241119980,241119981",
  "type": 0,
}
POST /stat2/course-target/manager/addTargetV2   # 返回 {"status":true,"targetId":2202255}
```

`addTargetV2` **会返回 targetId**，不用回读找 id（这点与加题不同）。

## 3. 坑（实测）

| # | 现象 | 原因与对策 |
|---|---|---|
| 1 | 加题返回 `{"msg":"问题id错误","status":false}` | `questionId` 传了空串。**必须传 `0`**（整数） |
| 2 | 新题总排在层末 | 加题时用 `lastQuestionId` 指定前一题；已排错用 `question/sort` |
| 3 | 改层级名后「关联知识点」标题也变了 | `questionLevel/update` 会自动把 `topicTitle` 改成「<新名>关联知识点」，属预期 |
| 4 | 删题后关系还在？ | 平台会连带清关系；若只删关系用 `link/delete`（source,target 顺序不能反） |
| 5 | `updateTarget` 后知识点变少 | **它是整体覆盖**：`topicIds` 里没的会被摘掉。改挂接要按叶子知识点全量传 |
| 6 | `targetInfo` 有时返回父级链、有时只返回叶子 | `add` 后早期会带上父链（含「物流信息系统原理」这类祖先）；`update` 一次后只剩叶子。**按叶子设计**，别把祖先 id 写进计划 |
| 7 | `courseInfo.openTarget=false`，但页面照常显示 | `openTarget` 是教务/开通标记，不控制展示；只控制「内容管理」页的添加按钮。改不动，如实说明 |
| 8 | 学生看不到能力图谱 | 查 `targetClazzOpen` → 该班 `open:true`；再用 `updateClazzOpenStatus` 放开对应班级 |
| 9 | 问题图谱列宽/层数不对 | `setting/modelType` 返回 `result:1`=三层模式；`levelModelSetting`（POST）控制每层宽度、颜色、显示 |
| 10 | 页面 405 | 统计域（stat2）对部分写端点只收 POST；GET 会 405，看端点表的方法列 |

## 4. 设计口径（内容怎么写，比接口重要）

- **问题图谱**：先定主线，再拆章，再落到可考核的问题。每层写清「这一层回答什么问题」，
  不要把「第一层级/第二层级」这种占位名留给学生。
  每题带 ①情境描述（怎么问）②参考答案要点（教师参考）③标签（重点/难点/考点）④3—6 个知识点。
  上机/实验单独设题，挂在对应章下。
- **能力图谱**：能力点写成**可观察的行为**（「能……」），描述里补达成标志，末尾注明
  「对应课程目标 N，支撑毕业要求观测点 X.Y」，直接用于达成度取证。
  一个能力点挂 4—11 个核心知识点，不追求全覆盖，否则能力图谱退化成知识图谱副本。

## 5. 回读校验清单

| 查什么 | 怎么查 | 通过标准 |
|---|---|---|
| 层级 | `questionLevel/list` | 名称、描述与设计一致 |
| 题数与分层 | `question/list` 按 level 计数 | 与计划一致 |
| 逐题字段 | `question/list` 的 title/description/answer/labelList/topicList | 全等（知识点按 id 集合比） |
| 顺序 | `indexOrder` 排序后的标题序列 | 与计划顺序一致 |
| 关系 | `question/link/list` 的 `(source,target)` 集合 | 缺失 0、多余 0 |
| 能力点 | `targetList` + `targetInfo` | 名称/描述/标签/知识点一致 |
| 学生可见 | `targetClazzOpen` | 目标班级 `open:true` |

写后用 `cx_graph_map.py verify --plan plan.json`，**差异为 0 才算完成**；页面截图再确认一次层数与连线条数。

## 6. 脚本

```bash
python scripts/cx_graph_map.py state  -c <cid> --clazzid <clz>          # 现状体检
python scripts/cx_graph_map.py topics -c <cid> --clazzid <clz> --out kp.json
python scripts/cx_graph_map.py apply  --plan plan.json -c ... --clazzid ...            # dry-run
python scripts/cx_graph_map.py apply  --plan plan.json -c ... --clazzid ... --allow-write
python scripts/cx_graph_map.py verify --plan plan.json -c ... --clazzid ...
python scripts/cx_graph_map.py dump   -c ... --clazzid ... --out state.json
```

`--cpi` 缺省自动从框架页识别；`apply` 幂等（同名题目/能力点已存在则跳过）。

设计文件格式：

```json
{
  "levels":  [{"level":1,"title":"课程核心问题","description":"……"}],
  "questions":[{"key":"Q1","level":1,"parent":null,"title":"……","description":"……",
                "answer":"①……","labels":"23066534","topics":"241119523,241119529"}],
  "target_labels":[{"key":"CO1","name":"目标1·知识理解"}],
  "targets": [{"key":"A1","label":"CO1","name":"能……","description":"……",
               "topics":"241119523,241119529"}]
}
```

## 7. 组合路由

| 需求 | 步骤 |
|---|---|
| 问题图谱要「问题—试题」闭环 | ① 本脚本建题 → ② `question-knowledge-binding.md` 把题库题挂到第 3 层问题对应的知识点 |
| 能力图谱要对齐课程目标 | ① `learning-objectives` 定目标与观测点 → ② 本脚本按目标建标签与能力点 |
| 图谱建完要让学生看到 | ① `targetClazzOpen` 放开班级 → ② 首页/章节里挂入口（`task-engine-project.md`） |

## 8. 本课程实测记录（2026-11-06）

《物流信息系统》`courseid=266274358` / `clazzid=152461032` / `cpi=54891093`：

- 问题图谱：3 层（课程核心问题 4 / 章节驱动问题 14 / 知识应用问题 32），50 题、46 条父子关系；
  题目标签分布 重点 18 / 考点 16 / 难点 14 / 思政 2。
- 能力图谱：18 个能力点、4 个标签（目标1·知识理解 6 / 目标2·技术应用 5 / 目标3·系统设计 5 / 思政 2），
  91 条知识点挂接（去重 84 个知识点）；`openTarget=false` 但页面正常、班级已开放。
- 设计源文件：课程项目内 `.cx_tmp/plan_graphs.json`；`verify` 差异 0。
