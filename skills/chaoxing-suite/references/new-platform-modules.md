# 超星平台（fanyav3/tch）：应用索引与扩展模块

> **这一个文件是平台总入口**，先读它再决定走哪条路由。
> 脚本：`scripts/cx_apps.py`（应用索引）、`scripts/cx_modules.py`（教案/题库/考试/通知）。
> 实测：2026-10-29，《AI赋能教学设计专题研修》268505276/158154744 与
> 《物流信息系统》266274358/152461032，cpi 均为 54891093。

## 1. 平台形态

| 维度 | 现状 |
|---|---|
| 课程首页 | SPA `mooc2-ans-vue/fanyav3/tch`，左侧 6 个导航（首页/教学活动/资源中心/AI助教/学情统计/课程管理） |
| 功能入口 | **「常用应用」卡片墙**，由统一配置接口下发（见 §2）；**组件数按课程变动**：实测空课 30、有数据的课 31 |
| 章节树 | 课程页**不内嵌 `knowledgeId`**；走「章节」应用（tchcourse） |
| 作业/讨论 | 作业在 `mooc2-ans/work/list`；讨论在 `groupweb.chaoxing.com` |

课程外壳页 `mooc2-ans.chaoxing.com/mooc2-ans/mycourse/teachercourse` 仍可打开，保留「资料/作业/
讨论/考试/管理/编辑」链接，可用于取 `cpi/enc/openc` 与兜底入口——但**不含 knowledgeId**。
所以 `probe_chaoxing.py tree` 对**有章节的课程正常**（读的是另一条路径），对空课返回空是正常的。

## 2. ★ 应用索引：一切的新起点 `POST course-ans/ai/aiWorkBenchAgent`

这是平台**所有模块入口的权威来源**。拿不到入口时先跑它，不要硬猜 URL。

```
POST https://mooc2-ans.chaoxing.com/course-ans/ai/aiWorkBenchAgent
  params(x-www-form-urlencoded):
    courseId=<courseId>  clazzId=<classId>  cpi=<cpi>
    queryType=1  dataMode=1  needFavorite=true  ut=t
    classifyId=  kw=  version=v4
  headers: Referer=<fanyav3/tch 页>  X-Requested-With: XMLHttpRequest
```

返回 `data.aiWorkBenchAppList[]`（实测 30–31 个，**按课程变动**），每项：

| 字段 | 示例 | 说明 |
|---|---|---|
| `bizId` | `app_179488` | 应用 ID（稳定，可用来做路由判定） |
| `name` | `课件` / `作业` / `讨论` | 显示名 |
| `tagType` | `courseModule` / `ai` / 空 | 课程模块 **10** 个；AI 应用 19–20 个；另有 1 个无 tagType（`app_11` 公式识别，`businessKey=sys`） |
| `businessKey` | `module` / `sys` | |
| `visitUrl` | 完整入口 URL | **含 enc / bbsid / cpi 等全部上下文** |
| `interfaceUrl` | 服务端接口路径 | 部分应用（如资料助手）才有 |

旁路字段：`uploadEnc`、`uploadUid`、`uploadTimeStamp`、`aiOpenPlatformUrl`、
`generateInfoURI`（`mooc1/ai-ans/generateInfo`）、`zhiyaAgentPortalUrl`。

### 课程模块（tagType=courseModule，10 个）

| bizId | 名称 | 入口 | 状态 |
|---|---|---|---|
| `app_179488` | 课件 | `mobilelearn/page/ppt/coursewareList` | ✅ 见 `courseware-module.md` |
| `app_179489` | 作业 | `/mooc2-ans/work/list` | ✅ 见 `work-module.md` |
| `app_179490` | 讨论 | `groupweb.chaoxing.com/course/topic/topicList?bbsid=` | ✅ 独立域，见 `discussion-comments.md` |
| `app_179491` | 通知 | `notice.chaoxing.com/pc/course/notice/myNoticeList` | ✅ 见本文件 §4 |
| `app_182569` | 考试 | `/mooc2-ans/exam/test` | ✅ 见本文件 §5 |
| `app_189596` | 教案 | `mobilelearn/page/ppt/teachingPlanList` | ✅ 见本文件 §3 |
| `app_189597` | 章节 | `/mooc2-ans/mycourse/tchcourse` | ✅ 新建/导入入口；⚠ 无 JSON 读端 |
| `app_189598` | 题库 | `/mooc2-ans/qbank/questionlist` | ✅ 见本文件 §6 |
| `app_189599` | 下载中心 | `/mooc2-ans-vue/fanyav3/centerDownload` | SPA，用于取"导出任务"产物 |
| `app_189600` | AI知识库 | `robot-lc.chaoxing.com/v1/front/goCourseKnowledgeBase` | AI 域 |

> `app_256431`「AI课堂库」**本次两课实测均未下发**（2026-10-31 复测，30/31 个组件里都没有），
> 保留在这里仅作历史记录，别指望它一定会出现——入口一律以 `cx_apps.py list` 实际返回为准。

### AI 应用（tagType=ai，19–20 个，教师侧价值高的）

资料助手 `app_36476`、AI出题 `app_2`、AI陪练 `app_13138`、AI实践 `app_15454`、
AI组卷 `app_25772`、AI教案 `app_1`、程序题自测 `app_12`、AI写作批阅 `app_3`、
AI课件 `app_10`、智能编写 `app_126`、作业查重 `app_9`、AI学情分析 `agent_3`、
AI助教 `agent_1`、文献阅读 `app_4`、视频理解 `app_5`、
超星翻译 `app_6`、AI绘画 `app_8`、AIGC检测 `app_149`、AI阅读助手 `app_21767`。

> ⚠️ **`app_11` 公式识别 `tagType` 为空**（`businessKey=sys`），不属于 ai 也不算课程模块，
> 所以「模块 + AI」加总会比总数少 1。按 tagType 分类统计时要把这类归入"其他"。
> AI 应用数量**按课程变动**：课程里配了专属智能体时会多一个 `agent_*`
> （如《物流信息系统》多出 `agent_564036`「物流小智」→ 20 个）。

> 这些多为独立域 SPA，**本套件目前不逆向其内部接口**，只保证能拿到正确入口 URL
> （用 `cx_apps.py find --name <名>` 取）。需要自动化时按 `probing.md` 单独逆。

## 3. 教案（teachingPlan）— mobilelearn

⚠️ **必须带路由参数 `DB_STRATEGY` + `STRATEGY_PARA`，否则 tengine 直接 500。**
这是本节最容易踩的坑：不带就是 `500 Internal Server Error`（tengine），
带上就正常返回 JSON。不是鉴权问题。

```
GET https://mobilelearn.chaoxing.com/v2/apis/activePlan/getTeachingPlanList
  ?DB_STRATEGY=COURSEID&STRATEGY_PARA=courseId
  &courseId=&classId=&cpi=&ut=t&fid=2275
  &page=1&pageSize=20&parentFolderId=0&keyWord=&search=0&createUid=&orderByCreateTime=
→ data.list[] / data.totalCount / data.totalPage
```

每条教案字段：`aid`（**主键，不是 id**）、`title`、`suffix`（docx/pptx）、`size`、
`type`、`updateTime`、`createName`、`logo`、`extraInfo.url`（pan-yz 预览直链）。

其他同族接口：`getPlanWordMouldList`（模板，✅ 返回数据）、`getPlanMouldList`、
`getTeachingPlanFolderList`（⚠ 实测返回"系统繁忙"，不可靠）。

## 4. 通知（notice）— notice.chaoxing.com

```
POST https://notice.chaoxing.com/pc/course/notice/getNoticeList
  data: courseId=&clazzId=&cpi=&page=1&pageSize=20
→ {"status":true}                     ← 0 条时只有这个字段，没有 list/datas
→ {"status":true,"list":[…]}
```

- ⚠ **无通知时响应仅 `{"status":true}`**，不要当成错误。这是常态。
- ⚠ 删除端点拼写是 **`delNoitce`（平台笔误，照抄）**，不是 delNotice。
- 其他：置顶 `POST /pc/course/notice/{noticeId}/topNotice`。
- 页面脚本：`/res/pc/template/course/courseNotice.util.js`（注意是 `template/course`，不是 `notice/`）。

## 5. 考试（exam）— mooc2-ans

```
GET https://mooc2-ans.chaoxing.com/mooc2-ans/exam/test?courseid&clazzid&cpi&enc&ut=t
→ 服务端渲染 HTML（无行时页内含「暂无考试」）
GET https://mooc2-ans.chaoxing.com/mooc2-ans/exam/getfolderlist?…  → JSON（[] = 无文件夹）
```

已知写/管端点（`testPaper.js` 内，**未逐个验证，写前必测**）：
`exam/insertdir`、`exam/deletedir`、`exam/copypaper`、`exam/createAnEmptyPaper`、
`exam/update-exampaper-title`、`exam/deletepaper`、`exam/test/load-examqrcode`、
`exam/test/allidentifycode`、`exam/get-customenc`（实测"用户无权操作"）。

## 6. 题库（qbank）— mooc2-ans

```
GET https://mooc2-ans.chaoxing.com/mooc2-ans/qbank/search
  ?courseid&clazzid&cpi&ut=t&page=1&pageSize=20[&searchContent=关键词]
→ {total, pageInfo{totalPage,…}, questionBankRelationList[]}
```

- 题干在**嵌套的** `questionBank.content`（HTML），类型在 `questionBank.courseQuestionTypeName`，
  题目主键是 `questionBank.id`（32 位 hex），外层 `id` 恒为 0 —— 别取错。
- 目录名在外层 `dirName`。
- 题型结构：`get-qtype`（HTML 片段，含 `<li typeid=…>`）；
  标签：`question-label/list`（JSON，`{status,data[]}`）。
- 实测：266274358 有 **662 题**；268505276 为 0。

## 7. 学情统计 / 下载中心

- `stat2-ans.chaoxing.com/stat2/study-ai/index?courseid&clazzid&cpi&bgColorNone=true`（AI 学情分析）
- `stat2-ans.chaoxing.com/stat2/work-stastics/index?courseid&clazzid&cpi`（作业统计，返回 HTML）
- `mooc2-ans-vue/fanyav3/centerDownload?courseid&clazzid&cpi&ut=t&version=3`（下载中心）

三者都是 SPA/服务端渲染页，**暂未逆出稳定 JSON 读端**。需要数据时：
优先走各业务模块自己的接口（作业用 `work/list`，题库用 `qbank/search`），
或让教师在页面上点导出、再用下载中心取产物。

## 8. 失效端点清单（别再试）

| 端点 | 症状 |
|---|---|
| `mooc1/mooc-ans/work/getAllWork` | 820B 温馨提示 `[3004]` |
| `mooc1/mooc-ans/bbscircle/grouptopic` | 820B 温馨提示 `[3004]` |
| `mooc1/mooc-ans/schoolCourseInfo/getNotifyList` | 820B 温馨提示 |
| `mooc1/mooc-ans/moocAnalysis/statistics-tch` | 820B 温馨提示 |
| `mooc1/mooc-ans/coursedata`（**HTML 页面**） | 820B 温馨提示；⚠ **但 JSON 读端仍好用** |
| `mooc1/mycourse/studentstudy` | 820B 温馨提示 |
| `questionBankTopic/topicgraphdiagramdata` | 404（现用 `topicnewgraphdiagramdata`） |
| `questionBankTopic/getTopicList` | 404 |

> **820 字节「温馨提示」= 端点被关的统一指纹**。判断写法：
> `len(r.text) < 1000 and "温馨提示" in r.text`。遇到就直接换新端点，别调参重试。

## 9. 示例

```bash
CK=cx_cookie.txt
# 应用索引（先跑这个）
python scripts/cx_apps.py --cookie $CK -c 266274358 --clazzid 152461032 --cpi 54891093 list
python scripts/cx_apps.py --cookie $CK -c 266274358 --clazzid 152461032 --cpi 54891093 find --name 讨论

# 扩展模块
python scripts/cx_modules.py --cookie $CK -c 266274358 --clazzid 152461032 --cpi 54891093 probe
python scripts/cx_modules.py --cookie $CK -c 266274358 --clazzid 152461032 --cpi 54891093 plan
python scripts/cx_modules.py --cookie $CK -c 266274358 --clazzid 152461032 --cpi 54891093 qbank --size 5
python scripts/cx_modules.py --cookie $CK -c 266274358 --clazzid 152461032 --cpi 54891093 exam
python scripts/cx_modules.py --cookie $CK -c 266274358 --clazzid 152461032 --cpi 54891093 notice
```

`probe` 实测输出：
```
courseId=266274358 clazzId=152461032 cpi=54891093 enc=b9dae8cf…

模块                        HTTP  结果
教案 getTeachingPlanList    200   totalCount=11
题库 qbank/search           200   total=662
考试 exam/test              200   可用
作业 work/list              200   recordSize=1
```