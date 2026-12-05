# Chaoxing 任务引擎（task.chaoxing.com）：创建 PBL 项目 + 关卡 + 任务点

> 目标：在**任务引擎**里从零建一个项目式教学项目，搭出「关卡（阶段）」骨架，并逐关卡挂上
> **分组任务 / 章节 / 学习资料 / …** 各类任务点。
> 实测于《物流信息系统》新课实例 courseId=266274358（clazzid=152461032, cpi=54891093,
> uid=69440844, fid=2275, schoolId=2275），2026-10。
>
> **这是本套件里写操作最重、陷阱最多的一条链路。** 动手前先读完整篇。

## Step 0 前置：三个 host，别搞混

任务引擎跨三个域，认错域是最常见的失败原因（"挖不到接口"多半是找错了地方）：

| host | 承担什么 |
|---|---|
| `task.chaoxing.com` | **任务引擎主体**（Vue + Element Plus SPA）。项目/关卡/任务点/章节树/资料库**全在这** |
| `mobilelearn.chaoxing.com` | 分组任务向导页 `renwuPublishSetting_new` + `saveOrBeginTask` |
| `mooc2-ans.chaoxing.com` / `mooc1.chaoxing.com` | 课程外壳页与资料库域（**任务引擎的接口不在这里**） |

会话头：`Cookie + UA + Referer: https://task.chaoxing.com/task/index?type=course&courseId=<id>`。

## 关键 ID 与字段

```
taskId（加密串，页面 URL 用）   BEDCjrlChRDhp@4132bc4f8206fcc67f3e8e2edbda91f5
fkTaskId（内部数字 pk，写库用） 5505756          ← 两者不可混用！
groupId（关卡 id）              3438348
courseId / moocCourseId         266274358
```

**最容易错的一条**：写任务点时 `fkTaskId` 必须是**内部数字 pk**，不是 URL 里的加密 `taskId`。

## 关卡（阶段）CRUD

```
POST /peTaskGroup/saveTaskGroupInfo     # 新建关卡
POST /peTaskGroup/modifyTaskGroupInfo   # 改关卡（改名/描述）
GET  /peTaskGroup/removeGroupItem?delId=<id>   # 删关卡
```
关卡字段：`{name, desc, fkTaskId, sort}`。

## 项目读写

```
POST /task/taskCommit                      # 新建/保存项目
GET  /task/getTaskDataLists                # 项目列表
GET  /task/onMountGetTaskData?taskId=<enc> # 项目详情（含 groups[].detail[]）
GET  /task/taskList?taskId=<enc>&flag=true&courseId=<id>   # 任务设计页
```
> ⚠️ 任务引擎页面 URL **必须带 `enc` 参数**，否则页面报"无效的参数"。

## 任务点：四种类型，四种挂法

挂载**统一走** `POST /taskPoint/saveTaskPoints`，靠 `type` 区分。
**`courseId` 是必填的**——缺了会返回 400「任务点个数为空」（参数校验失败被伪装成"空列表"）。

| 任务点 | `type` | 关键字段 |
|---|---|---|
| 分组任务 | `18` | `externalDataId` = 分组任务 activeId |
| 章节 | `8` | `externalDataId` = chapterId（**填小节 id**） |
| 视频 | `10` | `localDataId` + `externalDataId`(=videoId) + `imageUrl` |
| 文档 | `11` | 同上 |
| 音频 | `22` | 同上 |
| 在线资料 | `9` | `localDataId` + `externalDataId`(32位hex) + `url` |

### 「在线资料」(type=9) 是**自定义类型**，不是内置类型 —— 挂外部链接走这条

任务点菜单里**没有 `taskPointsPop(9)`**；它由 `taskCustomizeTaskPointsPop(item)` 渲染，
`typeList` 来自 `/customType/getAllData`。链路（`assetsHook.js` L3807–4045，`planType=9`）：

```
① POST /customType/getAllData          → [{"id":57835,"name":"在线资料","cover":"..."}]
② POST /customizeTaskPoints/addOrEdit  → {name, customTypeId, url, describe, cover}
③ POST /customizeTaskPoints/getData    → 按 name 取回 id(数字) / uuid(32位hex) / cover
④ POST /taskPoint/saveTaskPoints       → type=9 挂到关卡
     {type:9, name, externalDataId:<uuid>, localDataId:<id>,
      imageUrl:<cover>, url:<链接>, fkGroupId, fkTaskId, courseId, shareType:0}
⑤ POST /customizeTaskPoints/delete?id= → 删除（回滚）
```

> **为什么好用**：`type=9` 的 `externalDataId` 是**每条自建即独立**，
> **不受"用后即占"限制**，可给多个关卡各挂一条。
> 且**只存链接**，无需先把文件传进课程资料库 ⇒ **挂 B站/官方文档等外部资源首选此类型**。
>
> ⚠️ `/customType/getAllData` 的返回是 `{"data":{"data":[...]}}`（**对象套 data**），
> 直接 `j["data"]` 迭代会拿到 str 并报 `'str' object has no attribute 'get'`。

### ⚠ 读回时任务点 `id` 是**字符串**（同类陷阱第二次踩）

`onMountGetTaskData` 返回的 `detail[].id` 是 **`'8566812'`（str）**，
而 `groupTask/getData` 的 `activeId` 是 **数字**。写核对脚本时若拿整数去比，
**会把全部任务点误判为"丢失"**。
→ **所有 id 比对前先 `str()` 归一化**，两侧都要做。详见「读回时的类型陷阱」。

其余 type 见「任务点 type 全表」。

### ⚠️ 全局唯一 / 用后即占（本链路最大的坑）

`externalDataId` **一旦被某个任务点用过，就不能再用**——第二次返回 400。
- 分组任务、章节、学习资料**都**适用这条。
- UI 上表现为「已添加」+ checkbox 置灰，印证了排他性。
- 因此**批量挂载前必须做唯一性自检**：`assert len(ids) == len(set(ids))`。
- **推论**：一个章节**只能挂到一个关卡**。若教学设计要求两关共用一章，得换别的表达方式
  （挂小节、或让其中一关走分组任务）。

### ⚠️ 平台不校验 externalDataId 真实性（危险）

伪造一个 `7000168378300` 之类的数字，`saveTaskPoints` **照样返回成功**，但**学生打不开**。
这是最难自查的失败模式：**成功响应 ≠ 正确结果**。
→ 永远从**真实来源**取 id，绝不占位。
→ 挂完必须**回读**核对。

### 章节任务点：先拿章节树

```
POST /taskChapter/getData
     {"searchKey":"", "currTaskId":"<taskId>", "currentGroupId":"", "moocCourseId":"<id>"}
```
返回两级树：**顶层 = 章，children = 小节，节点 id 即 chapterId**（填**小节** id）。

实测行为：
- `currTaskId` 传 `""` 仍返回完整树（只影响 exist/checked 标记）。
- `searchKey` 非空 → 仍返回全部章，但 children 只留命中项 ⇒ **可按小节名反查 chapterId**。
- **`courseId` 写错不报错**：返回 `200 + {"result":true,"data":{"data":[]}}`。
  ⇒ 空数组要当**参数错**处理，别当成"这门课没章节"。

> **怎么找到这个接口的**：`taskList.html:7455` import 了 `/taskpoints/js/assetsHook.js`，
> 线索在那个文件里（`assetsHook.js:3625 searchChapterTree()`）。
> **教训：排查前端线索先看 import/require，别只搜单个 HTML。**

## 学习资料任务点：三段式链路

「添加 → 视频/文档/音频（学习内容）→ 从课程资料选择」背后的真实链路：

```
① POST /{video|document|audio}/addOrEdit
     {"name":<名>, "objectId":<课程资料objectId>, "suffix":<扩展名>,
      "source":"从课程资料选择"}                  → 建资源条目

② POST /{video|document|audio}/getData
     {"courseId":<id>, "pageNum":1, "pageSize":200}
     → 按 name 取回 localDataId(数字) / externalDataId(=videoId,32位hex) / cover

③ POST /taskPoint/saveTaskPoints
     {"taskPoints":[{"type":10|11|22, "localDataId":..., "externalDataId":"...",
                     "imageUrl":<cover>, "fkGroupId":<关卡id>, "fkTaskId":"<pk>",
                     "shareType":0}]}
```

### 资源来源接口（「从课程资料选择」弹窗背后）

```
GET /{video|document|audio}/getCourseMaterials?courseId=<id>&searchKey=&rootId=<文件夹id>
```
返回 `[{dataName, objectId, dataTypeStr, dataId}]`。
**文件夹**：`dataTypeStr == "afolder"` 且 `objectId == null` → 用它当 `rootId` **递归下钻**。
`document` 端会同时列出文件夹与文档，`video` 端只列视频 —— 按扩展名选对应端。

## 分组任务：先建 active 再挂任务点

分组任务**不在** task.chaoxing.com 建，要走 mobilelearn：

```
① POST https://mobilelearn.chaoxing.com/v2/apis/task/saveOrBeginTask
     Content-Type: application/x-www-form-urlencoded        ← 不是 JSON！
     → 返回 {"result":1,"msg":"操作成功","data":7000173394839}
       data 就是平台分配的真实 activeId

② POST https://task.chaoxing.com/taskPoint/saveTaskPoints
     {"taskPoints":[{..., "externalDataId":<真实 activeId>, "courseId":"<id>",
                     "fkGroupId":<关卡id>, "fkTaskId":"<pk>", "type":18}]}

③ GET https://mobilelearn.chaoxing.com/v2/apis/task/getTaskActiveInfo
     ?activeId=<id>&isEdit=1&classId=0                    ← 权威回读
```

分组任务列表与向导：
```
POST https://task.chaoxing.com/groupTask/getData     {"moocCourseId":"<id>"}
     ⚠️ 传 {"courseId":...} 会 result:false —— 必须用 moocCourseId
GET  https://task.chaoxing.com/taskPoints/groupTaskListUrl?moocCourseId=<id>
     → {"data":{"iframeSrc":"https://mobilelearn.chaoxing.com/page/renwuNew/renwuPublishSetting_new?...&returnType=11"}}
```

### 改分组任务：带 activeId 原地更新

重发 `saveOrBeginTask`，URL 带：
```
?DB_STRATEGY=PRIMARY_KEY&STRATEGY_PARA=activeId
&DB_STRATEGY=COURSEID&STRATEGY_PARA=courseId
```
> ⚠️ **必须把 `content` 原样回填**，否则正文被清空。

**只改权重时**：先读回存量的 `content`，连同权重字段一起提交，只覆盖要改的字段。
改完**比对正文字节长度**确认没丢。

### 组间互评 / 权重字段（有类型怪癖）

```
evaluationWeightCount = {"weightTeacher":"70", "weightWithInGroup":0,
                         "weightBetween":"30", "weightSelf":0}
markType = 4        ← 开「组间互评」时由 0 变 4
```
> ⚠️ `weightTeacher` / `weightBetween` 是**字符串**，`weightWithInGroup` / `weightSelf` 是**数字**。
> **照抄，不要"规范化"。** 权重总和须 = 100。

### 「仅组长提交」`onlyLeaderSubmit`：1 = 仅组长提交，0 = 所有人都可提交

向导页 `renwuPublishSetting_new` 的这个开关**只绑 `onlyLeaderSubmit` 一个字段**
（`wizard.html` L955 `:class="onlyLeaderSubmit==1?'checked':''"`，L9039 `setOnlyLeaderSubmit`
只在 1/0 之间翻）。它**与「文件上传」无关**，也不在任务点里。

实测（2026-11-17，《智链通》6 个关卡的分组任务全部 1→0）的最小改法 =
**带 activeId 重发 `saveOrBeginTask`，其余字段全部从 `getTaskActiveInfo` 原样回填**：

```
GET  mobilelearn.chaoxing.com/v2/apis/task/getTaskActiveInfo?activeId=..&isEdit=1&classId=0
POST mobilelearn.chaoxing.com/v2/apis/task/saveOrBeginTask
     ?DB_STRATEGY=PRIMARY_KEY&STRATEGY_PARA=activeId
     &DB_STRATEGY=COURSEID&STRATEGY_PARA=courseId
     &&DB_STRATEGY=PRIMARY_KEY&STRATEGY_PARA=classroomPlanId     ← URL 里确实有连续的 `&&`
     form-urlencoded：onlyLeaderSubmit=0，beginOrSave=0（只保存、不发放）
```

要点：

- **`getTaskActiveInfo` 返回的 `title` 恒为 `null`，真正的标题在 `name`**；
  `name` 为空时 wizard 会把本地化默认名 "Group Task" 当 title 提交（所以库里会出现
  `name="Group Task"` 的活动，不是故障）。回填时 `title = name`，否则标题被写成默认值。
- `evaluationWeightCount` / `evaluationOtherConfig` / `starEvaluationDetail` 三个要
  `JSON.stringify` 成**字符串**提交；权重里的字符串/数字混用照读回值抄。
- 字段名与语义错位的老坑照抄，别"修正"：`isOpenTimer ← isanony`、
  `isOpenPrompt ← isresult`、`promptTime ← scoreWeight`。
- **回读校验**：`result:1` 且 `data` **等于原 activeId**（不等 → 可能新建了活动）；
  再 `getTaskActiveInfo` 比对，正常只变 `onlyLeaderSubmit` 与 `updatetime`，
  `name` 与 `content` 字节长度必须一致。实测 6/6 差异都只在这两个字段，
  `groupTask/getData` 活动总数不变（10 条）。

### ⚠️ 改模板 ≠ 改学生看到的：发放会克隆出「班级实例」——**必须两层都改**

这是本条链路最容易"改了却没生效"的坑（2026-11-17 实际踩到）。

发放（立即开始）时，平台把课程级模板活动**克隆**成班级级实例：

| | 模板（taskpoint 指向它） | 班级实例（学生真正点开的） |
|---|---|---|
| `activeId` | 70001733948xx | 70001741937xx（另起一段号） |
| `isclone` | 0 | **1** |
| `parentid` | null | **= 模板 activeId** |
| `clazzid` | **0** | **= 班级 id** |
| `status` | 0（未开始） | **1（已开始）** |
| `starttime` | null | 发放时刻 |
| `configJson` | 无 `fromTaskEngine` | 带 `"fromTaskEngine":1` |

因此：
- **改模板只影响以后新发放的实例**；已经发放的实例设置、标题、正文都是**独立副本**，
  学生看到的仍是旧值。现象：改完接口回读全是 0，学生端按钮还写「仅组长提交」。
- `groupTask/getData?moocCourseId=` **只列模板，不列实例**（本次 18 条里一个实例都没有）；
  实例要靠 `getTaskActiveInfo` 按 id 直接读，或用活动列表 `pcActivelist` 找 `isclone=1` 的。
- 实例命名/正文是**发放当时**的快照，之后项目改关卡名/换任务点都不会同步 →
  会出现"实例标题是旧关卡名、正文却来自另一个模板"的错位，别当成数据损坏。
- 更新实例与更新模板的接口**完全一样**，`beginOrSave=0` **不会**把 `status=1` 打回 0，
  `starttime` 也不变（先在实例上做一次"同值空写"验证：只应看到 `updatetime` 变化，
  `status`/`starttime`/`configJson`/`name`/`content` 都不动，再做真改）。
- 排查口径：**学生截图里的标题拿去 cURL 搜**（如 `active_新课.json` 之类抓包快照），
  比在项目里找名字快得多——项目里根本没有这个标题时，就是实例。

## 分组任务没有「文件上传」开关 —— 别去找它

**分组任务（type=18）本身就能收学生文件，没有可开可关的"上传"字段。**
实测（2026-10-06）全量枚举 `renwuPublishSetting_new`（`wizard.html`，737KB）的 `that.<field>`，
30 余项可用开关中含 `onlyLeaderSubmit` / `ifOpenViewOtherWorks` / `ifAllowEvaluateNoCommitTeam` /
`ifHideStuPersonalScore` / `markType` / `evaluationWeightCount` / `evaluationOtherConfig` 等，
**但没有任何 `isOpenUpload` / `allowUpload` / `openAttachment` / `uploadType` 字段。**

平台自身文案（`zh_CN_js`）：

| key | 文案 |
|---|---|
| `taskNote11` | 导出学生提交的附件，附件位置：个人云盘>课程名>班级名>分组任务标题 |
| `fromPC` / `choosefromcloud` | 本地上传 / 从云盘选择 |
| `filesLess` | 仅允许上传10M以下的文件 |

同理，**任务点 type 全表 26 类里没有"文件上传/附件收集"这一类型**；
能收学生文件的只有 `4`/`180`（作业）、`18`（分组任务）、`6`（问卷）。

> ⚠️ **若教师说"关卡里没有上传选项"，不要去伪造一个 upload 字段写库** ——
> 那是本链路最危险的失败模式。**先查这两项**：

| 查什么 | 接口/字段 | 症状 |
|---|---|---|
| 项目是否发布 | `onMountGetTaskData` → `data.publishStatus` | `false` → **学生看不到整个项目**，任何提交入口都不存在 |
| 分组任务是否开始 | `getTaskActiveInfo` → `data.status` / `starttime` | `0` / `null` → 任务未开始，作答区不可用 |

创建时 `beginOrSave=0` 表示**保存不发布**，建出来的任务 `status=0`。教师端**在关卡卡片上永远看不到上传入口**——
入口在**点进分组任务后的作答页**，且要**任务开始后**才出现。

### ⚠ `addOrEdit` 系列**不是 upsert** —— 别拿它"补建"

`POST /document/addOrEdit`（文档库）**同名会新建一条重复记录**，
并分配**不同的 `documentId`**，不会复用已有条目。

> 我曾为"保险"在挂任务点前加一步"幂等补建"，结果自造出一条**游离重复条目**
> （两条同 `name` 同 `objectId`，`documentId` 不同），只能事后清理。

**正确做法**：先 `POST /document/getData` 查条目是否存在，
**存在就直接用它的 `id`/`documentId`，不要再调 `addOrEdit`**。
"补建"这一步本身就是风险源。

清理游离条目时必须三重校验，缺一不可：
① 两条 `objectId` 相同（确认是同一文件的重复）② 拟删项**未被任何 taskpoint 引用**
③ 拟留项**正被 taskpoint 引用**。

### ⚠ `document/delete` 的 `id` 在 **query**，不在 body

```
POST /document/delete?id=<id>          ← 正确
POST /document/delete  {"id": <id>}    ← 400 Required parameter 'id' is not present.
```
批量删除走 `POST /document/batchDelete`（body 传 id 数组）。据 `assetsHook.js` L7681。

### 课程资料库上传（文档类，与视频类不同）

**文档不走云盘**，直接用 `uploadSingleFile`：

```
① POST /taskPoints/uploadSingleFile   multipart file=@xxx.docx
     → {"result":true,"data":{"objectId":"…","type":"docx"}}
② POST /document/addOrEdit            {"name","objectId","suffix","source":"本地上传","courseId"}
③ POST /document/getData              读回
④ POST /document/isExistData          验平台是否真能解析
```

**视频走云盘**：`GET /taskPoints/uploadYunPanFileGetUrl?uploadType=video|audio|document`
→ 拿到 `https://pan-yz.chaoxing.com/upload/v2?puid=…&appid=…`
→ `POST` FormData(`file,type,size,name`) → 取 `objectId`。

> ⚠️ **别和「上传到课程资料库」搞混**（两条通道，容易串）：
> 本节的 `addOrEdit` 是把这个 `objectId` 登记成**任务引擎自己的学习资料条目**；
> 若还要它在**课程资料库**里也有一份（学生从课程「资料」页能看到），必须另走
> `POST mooc1.chaoxing.com/coursedata/adddata` 登记一次——见 `course-workspace.md`。
> 实测完整做法是**先入库、再挂任务点**：入库拿到 `dataId`，挂载用 `objectId`。
>
> 另：资料库页自己配置的上传通道 `/upload-ans/upload/uploadNew` 恒返回 `no permission`，
> **只有本节的 pan-yz 通道实测可用**。

> **视频是否真的可用，最硬的证据是平台生成的封面缩略图**：
> 入库后 `GET task.chaoxing.com/video/getVideoCover/<encryId>` 返回 `200 image/png`，
> 说明平台已成功解析该视频文件（比列表回读更能排除「记录在、文件坏」）。

前端另有 `uploadFileSubmit` 路径：先 `calcFileCRC` → `uploadSingleFileCrc?crc=` **秒传**，
未命中才 `uploadSingleFile`。**文件少时直接走短链**，少一次分片与 CRC，减少出错面。

> **验证文档是否真的可用，必须调 `/document/isExistData` 看 `isExistData:true`**，
> 只看列表回读不够——"记录在但文件坏"也会显示成功。
> 条目里 `exist=False` / `size=None` 是**正常语义**（指本地已存在），不是缺陷。

> **回读资料条目请用 GET**：`GET /{video|document|audio}/getCourseMaterials?courseId&searchKey&rootId`
> 是模糊检索、不受分页限制，是核对"条目真落库了吗"的首选。同族的 `POST /{kind}/getData`
> 是写链路的第②步（按 name 取 `localDataId`/`externalDataId`/`cover`），**两者别混**——
> 把回读写成 POST 到 `getCourseMaterials` 只会拿到空 `data`，看着和"没落库"一样。

### 读回时的类型陷阱（我踩过，**同类错误已发生两次**）

| 来源接口 | 字段 | 实际类型 |
|---|---|---|
| `groupTask/getData` | `activeId` | **数字** `7000173394839` |
| `onMountGetTaskData` | `externalDataId` | **字符串** `'7000173394839'` |
| `onMountGetTaskData` | `detail[].id` | **字符串** `'8566812'` |

直接 `set` 比对会把**全部已挂载项误判成"游离"**（T11），
把**全部任务点误判成"丢失"**（T13）。
→ **任何 id 比对前，两侧统一 `str()` 归一化。**
→ 更要紧的是：**误报"丢失/被改"时，先怀疑自己的比对口径，再怀疑数据真的丢了。**

## 删除任务点 / 关卡

```
GET /taskPoint/deleteTaskPoints?id=<任务点id>    ✅ 已实测
GET /peTaskGroup/removeGroupItem?delId=<id>      ✅ 已实测
```
> ⚠️ **分组任务本身（active）没有找到删除端点**。`delGroupPlan`/`deleteGroupPlan`/`delete`/
> `delActive`/`deleteTask`/`delTask` 全部 HTTP 500。
> 且「添加分组任务」弹窗**只有「添加」「新建」，没有删除入口**。
> → 待在**课程的分组任务管理页**手工删，或换思路（改名标注「可删除」）。
> **别继续猜 URL**——猜删除端点在本项目上已浪费数轮。

## 任务点 type 全表

```
0 课程   1 知识点  3 线上课堂  4 作业   5 测验   6 问卷   7 审批
8 章节   9 在线资料 10 视频   11 文档  12 从笔记添加
13/17 自测   14 主题讨论  15 AI实践  16 子任务  18 分组任务
19 虚拟仿真  20 线下课堂  21 电子书  22 音频  23 签到  24 选课  180 作业
```

## 回读与校验（必做，不可省）

**权威回读用 `GET /task/getTaskDataLists` → 项目详情**，它给出
`groups[].detail[]`（每个任务点的 `type`/`externalDataId`/`imageUrl`/`localDataId`）。

> ⚠️ **不要用打开 iframe 编辑器来验证数据**。`renwuPublishSetting_new?activeId=<id>` 有时
> **标题对但正文空、权重显示 100/0/0/0** —— 那是编辑器**未 hydrate**，不是数据丢了。
> 用 API 回读为准。

校验清单：
- [ ] 任务点数与预期一致
- [ ] 每个任务点 `externalDataId` / `imageUrl` 非空（类型对应字段齐全）
- [ ] 无重复 `externalDataId`（唯一性）
- [ ] 分组任务正文**字节长度**与写入前一致（未被清空）
- [ ] 界面截图复核（卡片封面/缩略图渲染正常）

## 陷阱速查

1. **`fkTaskId` 用内部数字 pk**，不是 URL 的加密 `taskId`。
2. **`courseId` 必填**，缺了报 400「任务点个数为空」。
3. **`externalDataId` 全局唯一、用后即占**，批量前做唯一性自检。
4. **平台不校验 id 真实性** —— 伪造 id 也返回成功但学生打不开。**只从真实来源取。**
5. **`saveTaskPoints` 必须显式声明 `Content-Type: application/json`**。
   若在同一个 `requests.Session` 上先发过表单请求（如 `saveOrBeginTask` 的
   `application/x-www-form-urlencoded`），该 header 会**残留**，导致后续 JSON POST
   返回 **415 `Unsupported Media Type: Content-Type 'application/octet-stream'`**。
   → 每次 JSON 写显式传 header。
6. **`groupTask/getData` 用 `moocCourseId`**，传 `courseId` 会 result:false。
7. **改分组任务必须回填 `content`**，否则正文被清空。
8. **权重字段类型不统一**（字符串/数字混用），照抄别改。
9. **章节只在 task.chaoxing.com 侧**，不在 mooc1/mooc2-ans。
10. **章节树 `courseId` 写错不报错**，返回空数组 —— 别误判成"没章节"。
11. **图谱节点名与教材小节名可能有空格差异**（`系 统 分 析` vs `系统分析`），
    跨体系名称匹配前先做规范化对照表，否则会静默匹配失败。
12. **写操作前先 dry-run**，输出待执行清单给教师确认。

## 排错顺序（症状 → 先查什么）

| 症状 | 先查 |
|---|---|
| 400「任务点个数为空」 | `courseId` 是否带上；`externalDataId` 是否已被占用 |
| 「关卡里没有上传/提交入口」 | **项目 `publishStatus` 是否 false；分组任务 `status` 是否 0（未开始）**。分组任务本无"上传开关"字段，别去找 |
| 415 Unsupported Media Type | Session 上残留的表单 Content-Type |
| 接口返回空数组但不报错 | 参数名/值是否写错（如 `courseId` vs `moocCourseId`） |
| 挖不到接口 | 是否找错了 host；是否只搜了单个 HTML 而漏了它 import 的 js |
| 编辑器打开是空的 | **先 API 回读**，多半是编辑器没 hydrate，不是数据丢 |
| 挂成功但学生打不开 | id 是不是伪造的 |

## 写操作纪律

1. **先 dry-run** 输出待执行清单 → 教师确认 → 再执行。
2. **分步试点**：先挂 1 条，回读确认无误，再批量。
3. **保留回填**：改已有对象时先读回原文，改完比对长度。
4. **不删教师建的东西**：无法判定归属时**先问**，别默认删除。
   （曾误判"旧项目被弄脏"，实为教师自建；核验 `fkGroupId` 归属后才澄清。）
5. **不留占位垃圾**：试建的任务点若挂不上，改名标注或用已实测端点删除。
6. 全程记入 `run-ledger.md`，失败也记。

## 浏览器兜底

纯脚本搞不定时（如拿不到某个 id、需要触发前端逻辑），**在 UI 里真操作一次 + 抓包**，
比读源码快且可靠——本页的学习资料三段式链路就是这样拿到的。

- 用 `browser_session start` 时带 **`noFocus: true`**，否则会抢教师焦点（"浏览器被你控制，我无法点击"）。
- 弹层/teleport 下拉的点击，用**限定作用域的 CSS 选择器**，别用裸 ref
  （如 `.xtaskDesign_select_con .xlist:nth-of-type(2) li:nth-child(4)`）。
- 切换标签页前先 `debugAction: stop` 结束当前抓包。