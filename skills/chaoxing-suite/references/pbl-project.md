# Chaoxing 项目引擎（PBL）：多阶段分组任务 + 学生作品图片提取

> 目标：定位课程里基于"项目引擎/项目式教学(PBL)"的**多阶段分组任务链**，读取各组提交，
> 抽取其中的系统截图/界面图作为教学汇报素材（选**评分高**的组、抽**代表图**）。
> 实测于 《物流信息系统》 courseId=266274358, classId=152461032, cpi=54891093, uid=69440844。

## Step 0 前置
cookie 在场（如 `projects/chaoXing-graph/cx_cookie.txt`）；requests.Session 带头：
`Cookie + UA + Referer + X-Requested-With: XMLHttpRequest`。

## Step 1 枚举课程全部分组任务（含 PBL 多阶段链）
```
GET https://mobilelearn.chaoxing.com/v2/apis/active/pcActivelist?courseId&classId&cpi
```
`data.activeList[]` 可能 100+ 条（签到/选人/抢答/PPT授课/分组任务…）。每条字段：
`activeId, activeType, typeTitle, title, content(任务要求HTML), startTime, activeSort`。
- **`activeType`==35 才是分组任务**（title 常都是"分组任务"，不能按 title 筛；也别把考试分卷的
  groupLimitTips 误当分组任务）。
- 一个 PBL 项目通常是**一组连续分组任务链**：项目总任务 + 各阶段，靠 `typeTitle` 阶段名前缀
  "第X阶段" 还原：`第一阶段：需求分析（第1-2周）→ 第二阶段：架构设计 → 第三阶段：原型与开发
  （含系统UI原型）→ 第四阶段：项目评审与展示（成果=展示PPT，截图最丰富）`。按 activeSort 排序。

## Step 2 各阶段提交情况 + 教师评分
```
GET https://mobilelearn.chaoxing.com/v2/apis/task/getAllTaskGroup
     ?activeId=<aid>&isTeacherViewOpen=1&pagePuid=<uid>
```
`taskGroupList[]` 字段：`groupname, id, submitStatus(1=已提交), teacherMarkScore, ifMark,
taskContent(HTML内含附件), taskTitle, groupMemberUserName`。
- 按 `teacherMarkScore` 降序取**高分作业**（先滤 None：有些阶段未评）。
- 展示页只标组名+成绩，**省略学生个人姓名**（`groupMemberUserName` 不展示）。

## Step 3 下载附件（PPTX/DOCX/ZIP/HTML/TXT）
附件在 `taskContent` 的 `<iframe name="<base64 JSON>">`；base64(→unquote) → `att_clouddisk`
`{downPath, objectId, infoJsonStr:{name}, preview, suffix}`。
- **带 `preview`**：GET preview 页 → 正则 **签名URL** `https://d0\.cldisk\.com/download/<oid>?at_=..&ak_=..&ad_=..&fn_=..` → 带 `Referer: https://pan-yz.chaoxing.com/` GET 下载。校验头：office/zip = `PK\x03\x04`。
- **`preview` 为空（`previewUrl=""`）：取不到签名URL，附件下载不了** → 该组图片不可自动获得，诚实标注"跳过"，勿伪造。先筛"有 material 的高分组"再展示。
- 有的组传 `.zip`（工程源码，非图）/ `.html`（原型页，可当原型页面存）。

## Step 4 抽取内嵌图片（与纯文本提取不同）
Office 附件是 zip：
- `.pptx` → `ppt/media/*.{png,jpg,gif,bmp,svg}`
- `.docx` → `word/media/*`；`.doc` 二进制 → antiword/OCR。
筛选：
- 跳过 `emf/wmf`（不能直接插 PPT）；
- 过滤 < ~3KB 的文件（多为图标/logo/emoji）；
- 按**像素面积降序** = 最可能是系统主界面/架构图；保留 `dict[(group,file)->(面积,路径)]`。

## Step 5 用 MinerU 识别图片内容（无法直接看图时）
候选大图（每组 top 3）交给 `mineru-online-ocr` 技能 `parse-file`。读各结果 `full.md`：
- **full.md 只含 `![](images/...)` 无 OCR 文字** → 纯图形内容 = **系统界面截图**（最想要）。
- **full.md 含文字标题/要点**（如"系统架构…前端展示层…业务逻辑层""修复的 Bug 列表"）→ 是图表/
  架构图/需求图/开发过程页。
据此把图归到"界面截图 / 架构图 / 需求分析 / 开发测试"等用途。
⚠️ 在线 MinerU 批量接口对图片可能不逐条回显 `file_name`——用各输出目录 `full.md` 内容反推语义，
或一次只解析一张；不要依赖文件名级映射。

## Step 6 组装汇报展示页
- 挑 2-3 组高分作业，每组取 1-2 张代表图；
- 成果页 2行×3列，每张图下方图注"组名 · 内容 · 成绩"，不出现学生个人姓名；
- 图注控制 ≤ ~17 个中文（否则在图 ~3.6in 卡内换行挤到底部超页）；
- 底部加一行来源声明（居中、单行）：「图片来源：超星学习通项目引擎 ·《课程》PBL 分组任务（第X阶段评审）」。
- 产出后用 `ppt-mineru-layout-qa` 技能做版面无重叠/越界校验。

## 陷阱
1. **native python 路径** 传 `C:/...`，勿用 `/c/...`/`/tmp`（MSYS 与原生不一致）。
2. **中文文件名**：别用 shell glob 把中文名传给原生 python（编码可能乱）；在 python 内 `glob`/
   直接列目录构造参数。
3. **pcActivelist 超多活动**：签到/选人/抢答全在，务必 `activeType==35` 过滤。
4. **高分组附件未必可下载**（preview=False）→ 先筛有 material 的高分组再展示，别硬凑。
5. `teacherMarkScore` 可能为 None（未评）——排序前先滤。
6. 高分但无 preview 的组（如 98 分第 3 组、95 分第 6 组）→ 诚实说明取不到图，必要时换办法（如预览页缩略图）。
