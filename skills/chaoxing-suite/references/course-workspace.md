# 课程资料库（coursedata）：遍历 / 上传入库 / 建文件夹

> 目标：把**本地文件**（视频/文档/音频/PDF）传进超星课程的**课程资料库**，并回读确认真的落库；
> 顺带覆盖资料库的遍历、检索、建文件夹、删除。
> 实测于《物流信息系统》courseId=266274358（clazzid=152461032, cpi=54891093）2026-10，
> 34 MB 视频上传 10.4 s 完成，全链路含真实探测验证。
> `scripts/cx_coursedata.py` 已实跑通过：`probe`/`ls`/`walk`/`find`/`verify`/`upload(dry-run)`
> 全部验证，并含反例（不存在的名字如实报未命中）。

## 先记住这条：资料库**没有章节层级**

新手最容易走错的一步（我走过）：以为「把视频传进第 5 章的资源库」= 在资料库里找到「第 5 章」文件夹。
**超星课程资料库是按资源类型归类的平铺池**——实测该课根目录只有三个文件夹
（视频 / 案例 / 数据分析练习数据），62 个视频与文档里 44 个条目直接平铺在根目录，没有章节目录。

「章节资源库」在超星的真实实现是**任务点挂到章节/关卡**（见 `task-engine-project.md`）。
所以「传到某章」的完整做法是两步：
1. 本文件：文件入资料库（拿 `objectId` / `dataId`）；
2. `task-engine-project.md`：`type=10/11/22` 挂成学习资料任务点。

> 不要为了「按章」在库内新建章节文件夹：它不会让学生按章看到任何东西，还会与该课既有组织方式打架。
> 除非教师明确要求按章归集文件本身，否则**平铺根目录 + 挂任务点**才是对的。

## 端点表

| 动作 | 端点 | 关键参数 |
|---|---|---|
| 列目录 / 检索 | `GET mooc1.chaoxing.com/mooc-ans/coursedata` | `courseId, classId, type=1, ut=t, cpi, enc, openc, dataId=<文件夹id>, pages`；检索另加 `dataName=<词>&rootId=0` |
| 建文件夹 | `GET /coursedata/addNewFolder` | `dataName, courseId, classId, courseName, rootId, dataType=afolder, source=1, isOpen=0, parent=[], ut, cpi` |
| **取云盘上传地址** | `GET task.chaoxing.com/taskPoints/uploadYunPanFileGetUrl?uploadType=video\|audio\|document` | 返回 `data` = 带签名的 pan-yz URL |
| **云盘上传** | `POST <上一步返回的 URL>` | multipart：`file=<文件>`（字段名**必须** `file`）+ `type=file, size, name` → 返回 `objectId` |
| **登记入库** | `POST /coursedata/adddata` | form：`courseId, cpi, jsonData=[{courseId,rootId,dataName,source:"1",dataSize,dataType:<后缀>,objectId,courseName,isOpen:"0",dataRealType:<后缀>}]` → 返回 `{"key":[<新 dataId>]}` |
| 删除 | `POST /coursedata/delete` | `dataId, courseId, cpi` → `{"dataId":"...","status":true}` |
| 批量删除 | `POST /coursedata/batchDelete` | body 传 id 数组 |
| **回读（首选）** | `POST task.chaoxing.com/{video\|document\|audio}/getCourseMaterials` | `courseId, searchKey=<名>, rootId` → `[{dataName, objectId, dataTypeStr, dataId}]` |

行解析（列表页）：每行形如
`<tr vcount dataName="视频" type="afolder" id="1344295490" isdown isOpen loadurl objectId url source order>`
→ 取 `dataName` / `type`（`afolder`=文件夹）/ `id`(=dataId) / `objectId`。

**token 自举**：`cpi`/`enc`/`openc` 别硬编码（会过期）。从教师课程页抓——
`GET /mooc-ans/mycourse/teachercourse?moocId=<courseId>&clazzid=<classId>&ut=t`，
正则 `href="([^"]*coursedata\?[^"]*)"` 取「资料」菜单链接，从 query 里读 `enc/cpi/openc`。

> ⚠️ `/mooc-ans/coursedata` 这个 **HTML 页面**返回 820 字节「温馨提示」
> （`[3004]`），不能靠它取 hidden input 兜底。但 **JSON 读端（`coursedata?dataId=…`）与
> `adddata`/`addNewFolder`/`delete` 全部照旧可用**——别因为页面打不开就判定整个资料库不可用。
> `cx_coursedata.py` 已加第三道兜底：`course-ans/ai/aiWorkBenchAgent` 取 `cpi/enc`。

## 脚本

```bash
# 读
python cx_coursedata.py --cookie cx.txt -c 266274358 ls                  # 列根目录
python cx_coursedata.py --cookie cx.txt -c 266274358 ls --dataid 1344295490
python cx_coursedata.py --cookie cx.txt -c 266274358 walk                # 递归
python cx_coursedata.py --cookie cx.txt -c 266274358 find --name 大数据
python cx_coursedata.py --cookie cx.txt -c 266274358 verify --name X.mp4

# 写（默认 dry-run，确认后加 --allow-write）
python cx_coursedata.py --cookie cx.txt -c 266274358 upload --file X.mp4
python cx_coursedata.py --cookie cx.txt -c 266274358 mkdir  --name "第5章 物流智能技术与装备"
python cx_coursedata.py --cookie cx.txt -c 266274358 delete --dataid 1375213387
```

上传端内置**幂等检查**：动手前先按 `dataName` 查同名，命中即中止
（`adddata` 与 `addOrEdit` 一样**不是 upsert**，重复调用会造游离重复条目）。

## 完整上传链路（三步）

```
① GET  task.chaoxing.com/taskPoints/uploadYunPanFileGetUrl?uploadType=video
        → {"result":true,"data":"https://pan-yz.chaoxing.com/upload/v2?puid=..&signature=.."}
② POST 该 URL   files={"file": (name, fh)}   data={"type":"file","size":<字节>,"name":<名>}
        → {"result":true,"objectId":"8a9092b8..","data":{"size":35690431,"suffix":"mp4",...}}
③ POST mooc1.chaoxing.com/coursedata/adddata
        form: courseId, cpi, jsonData=[{courseId, rootId, dataName, source:"1",
              dataSize, dataType:"mp4", objectId, courseName, isOpen:"0", dataRealType:"mp4"}]
        → {"key":[1375216118]}          ← 新 dataId
④ 回读 POST task/{kind}/getCourseMaterials {courseId, searchKey, rootId}
        → 命中即证落库；再对 objectId 是否与第②步一致
```

**可用性铁证（比任何回读都硬）**：入库后平台会为该视频生成封面缩略图。
`GET task.chaoxing.com/video/getVideoCover/<encryId>` 返回 `200 image/png`（实测 104,833 B）
即说明平台已成功解析视频文件，不是「记录在、文件坏」。

## 坑

### 坑一：资料库 HTML 列表页**不能**用来做回读核验
两个独立失效点，叠加起来会让人误判"上传失败"：

1. **检索结果被截断**：数据量上来后，`/mooc-ans/coursedata?dataName=X` 恒返回固定 34 行，
   新入库的条目**根本不在其中**；`pages=2`、`pageSize=200`、`/coursedata/search` 都试过，一样。
2. **检索词里的 `+` 会被解成空格**：文件名 `大数据4V1C与云计算-v2.mp4` 传进 query 后
   `+` → 空格，精确匹配永不命中。

→ **回读一律走 `POST task/{kind}/getCourseMaterials {courseId, searchKey=名, rootId}`**，
它是模糊匹配、不受列表分页限制，实测新条目立刻可见。
（旧探测法曾据此误判"上传失败"，而条目其实早已落库、`adddata` 也正常返回了 key。）

### 坑二：`/upload-ans/upload/uploadNew` 通道**恒返回 no permission**
资料库页面自己配置的上传器就是这条：
`url: ServerHost.uploadDomain + encodeURIComponent('/upload/uploadNew?courseId='+courseId+'&cpi=..&t=..&enc2=..&userId=..')`，
其中 `ServerHost.uploadDomain = "https://mooc1.chaoxing.com/upload-ans"`。

实测把它拼全（补上 `courseId/cpi/t/enc2/userId`、完整 Referer、multipart 字段名 `file`）后，
**仍返回 `{"state":"no permission","status":false}`**。缺 `t` 时报 `{"state":"error Params"}`，
说明参数校验过了、卡在鉴权。

→ **别在这条路上耗**，改用任务引擎的 pan-yz 通道（`uploadYunPanFileGetUrl`），一次就通。
（若将来要再试 webuploader 通道，值得怀疑的方向是 upload-ans 域自身需要的 cookie /
`t`+`enc2` 时效，而不是参数。）

### 坑三：`adddata` / `addOrEdit` **不是 upsert**
同名会**新建一条**并分配新的 `dataId`，只会留下一堆游离重复条目。
→ 动手前先按 `dataName` 查重；要覆盖先 `delete`。

### 坑四：探测请用小文件，但残留要如实交代
用 49 B 的探测文件跑通链路再传真文件，是正确做法；但**云盘会留下探测残留**。
云盘的删除端点**未逆向出来**——按套件纪律**不猜端点**，如实报告"个人云盘里有探测残留，
不在课程资料库、学生不可见，请手工清理"，不要为了"干净"去猜 URL。
（资料库侧的探测条目倒是有端点：`/coursedata/delete`，记得删掉并回读确认。）

### 坑五：写端落库有延迟，回读要重试
`adddata` 返回的 `key` 是**受理凭据**，不是落库完成。回读按 2 s 间隔重试 4 次较稳。

### 坑六：`getCourseMaterials` 是 **GET**，不是 POST
`/{video|document|audio}/` 这一族的**写端** `getData` 是 POST + JSON body，很容易顺手把
回读端也写成 POST——**POST 到 `getCourseMaterials` 只会返回空 `data`**，看起来和"没落库"
一模一样，会让你误判上传失败（固化脚本时就踩了这个移植错误）。

```
GET  /{kind}/getCourseMaterials?courseId=&searchKey=&rootId=      ✅ 回读用这个
POST /{kind}/getCourseMaterials  {courseId,searchKey,rootId}      ❌ 返回空 data
POST /{kind}/getData             {courseId,pageNum,pageSize}      ← 这是写链路的第②步，另一回事
```

### 坑七：`verify` 用不带扩展名的关键词会**假阴性**（已修）
`verify_via_task_engine` 内部先用 `kind_of(name)` 决定查 `video/document/audio` 哪个端点，
而 `kind_of` 靠**扩展名**判断——只给「大数据4V1C」这种不带后缀的关键词时，
它会被判成 `document`，于是去查 document 端点，**命中 0 条**（那条其实是 mp4）。
2026-10-29 复测时因此误报"未命中"，而条目明明在库里。

现已改为：name 无扩展名时**三个端点全试一遍**，并且比对从"等号"放宽为"包含"
（用户常只给部分名字）。实测「大数据4V1C」→ 命中 `.mp4`，不存在的名字仍正确报未命中。

### 坑八：大文件必须给足「发送超时」——`(60, 7200)` 会在 60 s 处断（2026-11-16 实测）
`requests` 的 `timeout=(connect, read)` 里，**connect 值会被 urllib3 用作请求体发送阶段的
socket 超时**。pan-yz 单次 multipart（不分片）实测：

| 文件 | timeout | 结果 |
|---|---|---|
| 173 MB | `(60, 7200)` | ✔ 44.5 s |
| 520 MB | `(60, 7200)` | ❌ 61 s `TimeoutError: The write operation timed out` |
| 520 MB | `(3600, 7200)` | ✔ 119.7 s |
| 930 MB | `(3600, 7200)` | ✔ 394.7 s |

→ 大文件一律 `timeout=(3600, 7200)`（实测 930 MB 也能一次 POST 成功，**不需要分片**）。
单连接约 3.9–4.4 MB/s；两路并行各降到 ~2–2.4 MB/s（总带宽约 5 MB/s 封顶，**并行无收益**）。
失败时重新取一次签名 URL 再传即可（内置 3 次重试够用）。

### 坑九：同文件夹同名 `adddata` 会被改名加 `(1)`；登记顺序必须「先删旧再登记」
- `adddata` 遇到同文件夹同名条目，平台会自动把新条目改成 `名称(1).mp4`（实测第13章踩过）。
- 正确顺序：**先 `delete` 旧 dataId → 再 `adddata` 登记新文件**。
- `adddata` 返回的 `key[0]` 就是新 dataId，但 `getCourseMaterials` 检索**有延迟**
  （实测 15 s 仍未可见；旧条目尚在时更慢）。**不要因检索不到就重新 `adddata`** —— 会造重复。
  以文件夹列表 `coursedata?dataId=<folder>` **按 dataId 命中**为准（小目录即时可见）。
- 若已误登记出 `(1)` 条目：按返回的 key 删掉重来，别手工猜 id。

### 视频真可用性铁证：`/ananas/status/<objectId>`
```bash
GET https://mooc1.chaoxing.com/ananas/status/<objectId>     # 带 cookie
→ {"length": 545667706, "duration": 721,
   "screenshot": "https://p2.cldisk.com/sv-w9/video/.../snapshot.jpg",
   "filename": "第1章 ...（授课录像）.mp4", "download": "...", ...}
```
`length` = 本地字节数、`duration` = ffprobe 时长（±2 s）、`screenshot` 返回 200 且约 40 KB
（平台从视频抽帧生成）→ 三者对齐即证明平台已真实解析、可播放（比列表回读硬）。
> 资料库的 mp4 条目本身不返回 `encryId`/`cover`；`task.chaoxing.com/video/getData` 只列
> **任务引擎侧**视频，不含资料库条目——别去那里找封面。

## 相关
- `task-engine-project.md`：把资料挂成任务点（`type=10/11/22` 三段式链路）。
- `resource-binding.md`：资料库条目 ↔ 知识图谱 C2 节点绑定（另一条通道）。
- `course-data.md`：课程章节知识树（与资料库无关，别混）。
