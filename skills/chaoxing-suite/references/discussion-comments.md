# Chaoxing 主题讨论 / 学生评论读取与参与评分（discussion-comments）

目标：读取课程里全部**主题讨论（随堂互动，activeType=5）**或**讨论区话题**的学生回复，
按学生聚合（发言次数 + 参与广度 + 内容质量），生成「学生评论参与评分」Markdown。
实测于《物流信息系统》 courseId=266274358, classId=152461032, cpi=54891093（班级 51 人）。

## 0. 必读：两条不同的讨论通道

讨论分成**两条互不相同的通道**，走错就空转：

| 通道 | 是什么 | 入口 | 现状 |
|---|---|---|---|
| **A. 随堂「主题讨论」** | 教学活动里的 activeType=5 互动 | `mobilelearn/v2/apis/active/pcActivelist` → `discuss/getTopicDiscussInfo` | ✅ 可用 |
| **B. 课程「讨论区」** | 首页「常用应用 → 讨论」整块讨论区 | `groupweb.chaoxing.com/course/topic/topicList` | ✅ 独立域 |

- **`mooc1.chaoxing.com/mooc-ans/bbscircle/grouptopic` 已失效**：返回 820 字节
  「温馨提示」占位页，错误码 **3004**（no permission）。不要再试。
- 通道 B 的脚本已封装为 `scripts/cx_discuss.py`（`discover` / `list` / `replies` / `students`）。
- ⚠️ **`bbsid` 是课程专属的**（circle 级），**不能跨课复用**。同一教师不同课程 bbsid 不同：
  《AI赋能教学设计专题研修》= `98acf387…`，《物流信息系统》= `fdd24ff4…`。
  用错 bbsid 的典型表现是 `status=true` 但话题数恒为 0 —— 看着像"没数据"，实为查错课程。
  正确做法：跑 `cx_discuss.py discover`（内部调用 `cx_apps.py` 的应用配置接口取真实 bbsid）。

## B 通道端点（讨论区）

```
# 入口（bbsid 从「常用应用」配置取，见 cx_apps.py）
GET https://groupweb.chaoxing.com/course/topic/topicList?courseid&clazzid&cpi&bbsid=
# 话题列表
GET https://groupweb.chaoxing.com/course/topic/{bbsid}/getTopicList
    ?folder_uuid=&page=1&pageSize=20&kw=&courseId=&isSetTop=&lastAuxValue=
# 置顶话题
GET https://groupweb.chaoxing.com/course/topic/{bbsid}/getTopTopicList?...
# 话题计数（判断有没有数据，最轻量）
GET https://groupweb.chaoxing.com/course/topic/getTopicCountByTags
    ?courseId=&bbsid=&tags=courseId{courseId}
# 班级列表
GET https://groupweb.chaoxing.com/course/topic/getCourseList
    ?isOnlyGetCurrentTeacher=1&courseId=&isLearnSilver=0
# 某话题的回复（读端，通道 A/B 共用）
GET https://groupweb.chaoxing.com/pc/invitation/getReplyList
    ?bbsid=&uuid=&courseId=&classId=&cpi=&pageSize=20[&lastValue=]
```

- **陷阱 C**：`getTopicList` 在**没有话题时只返回** `status/poff/folder_list/circle/member/userAuth`，
  **没有 `datas` 键**。话题数组键名随版本变动，`cx_discuss.py` 按
  `datas → topicList → topic_list → list` 依次探测。别只认 `datas`。
- **陷阱 D**：`getReplyList` 对不存在的 uuid 返回 `{"msg":"话题不存在","status":false}`
  —— 这是**端点存活**的证据（不是 404/500），可用来做连通性自检。

## 1. 列出全部主题讨论（activeType=5）
```
GET https://mobilelearn.chaoxing.com/v2/apis/active/pcActivelist?courseId=&classId=&cpi=
→ data.activeList[] ，筛 activeType==5 （讨论为"主题讨论/随堂互动"；activeType=35 才是分组任务）
```
每个讨论有 activeId、typeTitle（讨论主题）。

## 2. 拿每个讨论的 bbsid + uuid（讨论帖子存于 groupweb BBS）
```
GET https://mobilelearn.chaoxing.com/v2/apis/discuss/getTopicDiscussInfo?activeId=&courseId=&classId=&cpi=
→ data.bbsid, data.uuid, data.groupwebDomain(默认 https://groupweb.chaoxing.com)
```

## 3. 拉该讨论的全部回复（**关键：按 lastValue 翻页，不是 pageSize/pageNo**）
```
GET https://groupweb.chaoxing.com/pc/invitation/getReplyList?bbsid=&uuid=&courseId=&classId=&cpi=&pageSize=20[&lastValue=<上一页最后一条id>]
→ data.datas[] ；poff.pageSize 固定 20！
```
- **陷阱 A**：服务端把 pageSize 硬钳制为 20，且忽略 pageNo。翻页用 `lastValue=<本页最后一条的 id>`
  直到 `poff.lastPage==1` 或返回空。漏了这步会**只取到每讨论前 20 条**（漏数据）。
- **陷阱 B**：接口在 `groupweb.chaoxing.com`（不是 mooc/mobilelearn），Referer 用
  `https://groupweb.chaoxing.com/`，加 `X-Requested-With: XMLHttpRequest`。

### 每条回复可用字段（datas[] 元素）
`creater_name`(姓名)、`createrPuid`/`create_puid`(学生ID)、`content`(正文)、
`create_time`(时间戳)、`praiseCount`(获赞)、`score`、`img_data[]`(图片)、`attachment[]`(附件)、
`parent_id`(是否是回复的回复)、`floor`、`isAnonymous`。
> 随堂练习类讨论里常有"以图片作答、正文为空"的回复（img_data 1 个）——算参与，但文字质量低。

## 4. 聚合 + 评分（脚本 `scripts/score_discussions.py` 已封装）
按 `createrPuid`（无则 name）聚合每人：发言次数、参与讨论数、累计/平均字数、获赞、含图/附件。

评分规则（透明可复核，脚本内可调）：
- **数量分 = 0.6×(次数/最高次数×100) + 0.4×参与广度**（参与讨论数 / 讨论总数×100）
- **单条质量分(0–100)** = 内容基础分(4+中文字 50 / 2–3 字 40 / 近空 20) + 长度奖励(每中文字+0.8 上限30) + 获赞(每个+4 上限10) + 含图/附件(每个+6 上限10)
- **质量分 = 各条质量均值**
- **综合分 = 0.5×数量分 + 0.5×质量分**
- 等级：≥70 优秀 / 60–69 良好 / 50–59 合格 / <50 需加强
> ⚠️ 质量分是代理指标，反映"是否认真写了内容"，不能替代语义深度判断；可对重点学生做 AI 深度评阅。

## 5. 其他
- 班级人数：`GET .../v2/apis/class/getClassDetail?courseId&classId&cpi` → `data.studentcount`（分母）。
- 未发言学生不进入排名，可在文档里注明人数（总数 − 发言人数）。
- 隐私：评分文档只列姓名+统计与得分，不导出逐条隐私内容；如需引用某条，先脱敏。
