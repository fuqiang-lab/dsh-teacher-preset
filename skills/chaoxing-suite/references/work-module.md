# Chaoxing 作业模块（work / 作业列表 · 分组任务 · 批阅入口）

> 目标：拿到课程的全部作业清单、提交/待批情况、分组任务的组级明细，并定位批阅入口。
> 脚本：`scripts/cx_work.py`
> 实测：2026-10-29，《物流信息系统》courseId=266274358, clazzid=152461032（1 份分组任务 / 15 组）。

## 0. 失效端点（先读这条）

| 端点 | 现状 |
|---|---|
| `mooc1.chaoxing.com/mooc-ans/work/getAllWork?classId&courseId&isdisplaytable=2&mooc=1` | ❌ **失效**：返回 820 字节「温馨提示」，错误码 **3004**（no permission） |
| `mooc2-ans.chaoxing.com/mooc2-ans/work/list?courseid&clazzid&cpi&enc&ut` | ✅ 现用入口 |

诊断口径：**820 字节 + title=温馨提示 + 文本含 `[3004]`** 就是"端点被关"，不是 cookie 过期
（同会话其他读端都正常时可以这样判定）。别反复重试。

## 1. 列表：`GET mooc2-ans/work/list`

```
GET https://mooc2-ans.chaoxing.com/mooc2-ans/work/list
    ?courseid=<courseId>&clazzid=<classId>&cpi=<cpi>&enc=<enc>&ut=t
```

- 返回的是**服务端渲染 HTML**（约 100 KB），不是 JSON。数据在 `<li id="work<workId>">` 块里。
- `enc` 由「常用应用」配置下发；`cx_work.py` 会自动从教师课程页/应用接口抓取，无需手填。
- **有作业时**：`var recordSize = N;`（N>0）且正文含 `li#work…`。
- **0 条时**：`recordSize = 0`，页内出现 `暂无作业`。
- **鉴权失败时**：整个响应退化成 820 字节「温馨提示」——这是唯一需要判失败的情形。

### 每份作业的字段（从 HTML 解析）

| 字段 | 来源 | 说明 |
|---|---|---|
| `workId` | `<li id="work(\d+)">` | 作业主键（例 `134024709`） |
| `name` | `h2.list_li_tit` 的 `onclick` 与文本 | 作业名 |
| `type` | onclick 含 `toViewGroupActive`/`toEditGroupActive` → **分组任务**，否则普通作业 | |
| `activeId` | `toViewGroupActive('<clazzid>','<activeId>')` | 分组任务才有，批阅必用 |
| `className` | `<div class="list_class" title="…">` | 所属班级，如「物流24级」 |
| `timeRange` | `作答时间：…` | |
| `submitted` / `unsubmitted` / `pending` | `<em class="fs28">N</em>待批`、`N 已交`、`N 未交` | 顺序不固定，按"数字+标签"逐项匹配 |

> ⚠️ **坑一**：三个计数标签之间可能有任意空白/换行，**不要**用一个相邻结构的大正则一次吃完
> （实测会整体失配，返回全是 None，看着像"没有数据"）。逐个 `<em>N</em>待批`、`N 已交`、`N 未交` 匹配。

## 2. 分组任务明细：`mobilelearn/v2/apis/task/getAllTaskGroup`

```
GET https://mobilelearn.chaoxing.com/v2/apis/task/getAllTaskGroup
    ?activeId=<activeId>&isTeacherViewOpen=1&pagePuid=<教师uid>&cpi=<cpi>
```

返回 `data.pptActive`（活动元信息）+ `data.taskGroupList[]`（各组）：

| 字段 | 含义 |
|---|---|
| `id` / `groupname` | 组 ID / 组名 |
| `stunum` / `stusubnum` | 组人数 / 已提交人数 |
| `submitStatus` | 0=未提交，1=已提交 |
| `teacherMarkScore` / `withInGroupMarkScore` / `betweenGroupMarkScore` / `studentSelfMarkScore` | 四类分数（教师评/组内互评/组间互评/自评） |
| `taskTitle` / `taskContent` | 组任务标题与正文 |
| `ifMark` / `ifMarkGroup` | 是否已批 / 是否已开组间互评 |
| `groupMemberUid` | ⚠️ `groupMemberUserName` **常为空**，成员姓名需另取 |

> 注意：`teacherMarkScore=None` 表示"尚未评分"，不是 0 分。写回成绩前必须确认这一点。

## 3. 批阅入口（人工路径）

从作业行里取出的链接指向 mobilelearn 的活动页：

```
查看/批阅  toViewGroupActive → mobilelearn/page/renwuNew/taskDetailTeaForCom_new
                              ?courseId&classId&cpi&activeId&fclassId&fid=2275
修改设置   toEditGroupActive → mobilelearn/page/renwuNew/renwuPublishSetting_new (同参数)
```

**本套件不实现批量写分**（成绩回写属高风险写操作，见 SKILL.md 读写双态）。
做提交物文本提取走 `scripts/fetch_submissions.py`。

## 4. 示例

```bash
# 概览
python scripts/cx_work.py --cookie cx_cookie.txt -c 266274358 --clazzid 152461032 \
    --cpi 54891093 probe

# 作业清单（含已交/未交/待批）
python scripts/cx_work.py --cookie cx_cookie.txt -c 266274358 --clazzid 152461032 \
    --cpi 54891093 list

# 分组任务 15 组明细
python scripts/cx_work.py --cookie cx_cookie.txt -c 266274358 --clazzid 152461032 \
    --cpi 54891093 --active 7000176212902 groups
```

实测输出（节选）：
```
[134024709] 物流指数采集分析  (分组任务 activeId=7000176212902)
    班级=物流24级  10-21 13:29至  10-24 13:29
    已交=48 未交=3 待批=48
共 1 条
```

## 5. 坑汇总

- **别把 `work/list` 当 JSON 解析**：它是 HTML 壳，别指望 `.json()`。
- **`enc` 不是可有可无**：缺 `enc` 时页面可能仍能出框，但数据接口/后续动作会 403/3004；
  统一从应用配置接口取（`cx_apps.py`）。
- **两套参数名不同**：`mooc2-ans` 是 `courseid`（小写 d）+ `clazzid`，
  mobilelearn 是 `courseId` + `classId`。混用会拿不到数据。
- **空课表现为 `recordSize = 0`**，不是报错——如实报"0 条"，不要重试。