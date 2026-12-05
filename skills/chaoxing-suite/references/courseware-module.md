# 课件模块（courseware）：把 PPT / PDF / DOC 传进「课件」

> 目标：把本地课件（`.ppt/.pptx/.pdf/.doc/.docx`）传进**课程首页「常用应用 → 课件」**，
> 并回读确认真的能用。实测于《AI赋能教学设计专题研修》courseId=268505276（2026-10-29）。

## 先分清：这个「课件」不是「资料」库

| | 「课件」模块 | 「资料」库 |
|---|---|---|
| 入口 | 课程首页应用卡片「课件」（`app_179488`） | 课程外壳页菜单「资料」 |
| 域名 | `mobilelearn.chaoxing.com/page/ppt/coursewareList` | `mooc1.chaoxing.com/mooc-ans/coursedata` |
| 形态 | 课件列表（可在线预览、课堂投屏、课堂活动调取） | 按类型归类的平铺文件池 |
| 主键 | `aid`（= activeId） | `dataId` |

**同一份文件进哪边由需求决定，两边互不自动同步。** 教师说「传到课件」就走本文件；
说「传到资料」走 `course-workspace.md`。别把两者当同一个东西（我第一轮就误判过）。

## 入口是怎么找到的（可复用）

课程页的导航由服务端下发，**不含**「课件」——它是首页的**应用卡片**：

```
① GET  /mooc2-ans/coursemanagev3/base-info?courseId&clazzId&cpi   → 顶部导航（首页/教学活动/资源中心/…）
② POST /course-ans/ai/aiWorkBenchAgent  (courseId,clazzId,cpi,queryType=1,dataMode=1,
        needFavorite=true,ut=t,classifyId="",kw="",version=v4)
        → data.aiWorkBenchAppList[]，每项含 name / bizId / visitUrl / urlOpenMode
        「课件」= bizId `app_179488`，visitUrl = …/page/ppt/coursewareList?courseid=…&clazzid=…&cpi=…&enc=…&ut=t&fid=…
```

页面参数 `courseId/cpi/fid(2275)/puid(69440844)` 都在页面内联 JS 里；`parentFolderId=0` 表示根目录。

## 上传链路（三步 + 回读）

```
① GET  mobilelearn.chaoxing.com/v2/apis/yunpan/getUploadFileSignature
        ?DB_STRATEGY=RANDOM&fldid=0&dirs=["课程","<课程名>","课件"]
        → data{puid,signature,appid,clientIp,nonce,timestamp}
② POST https://pan-yz.chaoxing.com/upload/v2/uploadfile
        ?puid&timestamp&nonce&signature&appid&clientip&fldid=0&hqsd=0&destPathArr=<dirs>
        multipart: file=<文件>                       → {result:true,data:{suffix,objectId,size}}
③ POST mobilelearn.chaoxing.com/widget/teachingPlan/createPPT
        courseId, parentFolderId=0, pptData={"suffix","objectId","name","size"}
        → {result:1, msg:"PPT创建成功", data:{activeId, screenurl, url}}
④ GET  mobilelearn.chaoxing.com/v2/apis/activePlan/getCourseWareList
        DB_STRATEGY=COURSEID&STRATEGY_PARA=courseId&courseId&classId&page&pageSize
        &parentFolderId&keyWord&search&createUid&orderByCreateTime
        → data.list[]，按 title 命中即证落库
⑤ 可用性铁证：GET /v2/apis/ppt/getPptInfoWithDownloadUrl?DB_STRATEGY=PRIMARY_KEY
        &STRATEGY_PARA=activeId&activeId=<aid> → data.downloadUrl
        对该 URL 发 Range: bytes=0-65535 → 206 + Content-Range 总大小与本地一致 + 首字节 PK
```

## 脚本

```bash
# 读
python cx_courseware.py --cookie cx.txt -c 268505276 --clazzid 158154744 --cpi 54891093 ls
python cx_courseware.py ... verify --name X.pptx

# 写（默认 dry-run，确认后加 --allow-write）
python cx_courseware.py ... upload --file X.pptx [--parent 0] --allow-write
```

课程参数也可用环境变量 `CX_COURSEID/CX_CLAZZID/CX_CPI`；`--fid` 默认 2275；`--enc` 可留空（列表/上传都不校验它）。
`upload` 内置同名查重（`createPPT` 不是 upsert，重传会多一条）。

## 坑

### 坑一：列表字段名与直觉不同，按 `name`/`id` 取会全是 None
条目的标题是 **`title`（平台把扩展名去掉存）**，主键是 **`aid`**（= createPPT 返回的 activeId），
文件 objectId 是 **`pptObjectId`**，大小是字符串 `size`。按 `name`/`id` 取会得到一串 `None`，
**看起来像上传失败，其实早已落库**——本次第一份文件的首次回读就是这样被误判成 ❌ 的。
→ 回读比对用 `title == os.path.splitext(文件名)[0]`。

> ⚠️ **2026-10-29 更正**：上面这条"等号比对"是**错的**，会造成 100% 假阴性。
> 平台存的 `title` 常**带课程名前缀**：上传本地文件「AI提示词设计方法与优化策略.pptx」，
> 服务端的 title 是「**AI赋能教学设计专题研修-AI提示词设计方法与优化策略**」。
> 用等号比永远不相等 → verify 恒报"未命中"，而条目一直都在（`ls` 能看到）。
> 现已改为**包含匹配** `stem in title`，并已实测：全名/短关键词都命中，不存在的名字仍报未命中。

### 坑二：`totalCount` 与 `list` 长度不一致
列表返回 2 条时 `totalCount` 仍报 1。**以 `data.list` 为准**，别用 totalCount 判条数。

### 坑三：页面 SSR 里搜不到标题，不代表没传上
`coursewareList` 页的列表是 AJAX 拉取的，HTML 里没有文件标题。想核验就走 `getCourseWareList` API，
别去数页面 HTML 里的字符串。

### 坑四：只接受 .ppt/.pptx/.pdf/.doc/.docx，单文件 ≤ 1 GB
前端 `accept` 与 `file-config.js`（MAX_SIZE_MB=1024）双重限制；超限/类型不符前端就拦了。

### 坑五：云盘目录写死为「课程/<课程名>/课件」
`dirs` 三段是前端拼的（`课程` / `courseName` / `课件` 的 i18n 文案）。`courseName` 为空时要先
`GET /v2/apis/course/getCourseDetail?courseId=` 取回来，否则文件会落到奇怪的路径下。

## 相关
- `course-workspace.md`：「资料」库（coursedata）——**另一个库**，别混。
- `task-engine-project.md`：把文件挂成章节/关卡的学习资料任务点。
