# Chaoxing 学生名单 / 成员信息获取（roster）

> 目标：拿到班级**完整学生名单**（58 人等），用于交叉"谁从未发言/签到/交作业"、定位落后学生。
> 实测于《物流信息系统》 courseId=266274358, classId=152461032, cpi=54891093（班级 51 人）。

## ⚠️ 核心结论（先读这条）
**课程结课后，教师端"名单/签到/选人/成员统计"类接口会被服务端统一关闭**——
返回 tengine **500**（HTML 错误页）或 **404**，而不是正常 JSON。判断标准：
**同会话的读接口全部正常**（`pcActivelist 200` / `getClassDetail 200` / `getAllTaskGroup 200`），
说明 cookie 与权限没问题，就是**接口层面被关**，不是代码错。不要在这上面死磕重试。

实测全部被拒的端点家族（别再浪费时间重新探测）：
- **mobilelearn `v2/apis/class/*`**：`getStudents` / `getStudentList` / `getMembers` /
  `getMemberList` / `getStudentByGroup` / `getClassPerson`/ `getClassMemberList`/ `studentlist` → 500
- **mobilelearn 签到** `apis/sign/detail | preSign | getSignStatistic | signStudentList` → 500
- **mobilelearn 选人/活动详情** `v2/apis/active/getDetail | preview | detail | activityDetail` → 500
- **mooc1 / mooc2-ans `visit/...`**：`stulist` / `memberlist` / `member` / `roster` /
  `studentlist` / `learningdata` / `getstatisclass` / `stuProgress` / `classdata` → 404
- **PBL 分组** `v2/apis/task/getTaskGroupMemberList | getTaskGroupDetail | getGroupDetail` → 500

## 可用且稳定的读接口（结课后仍 200）
| 用途 | 接口 | 返回 |
|---|---|---|
| 班级人数 | `GET mobilelearn/v2/apis/class/getClassDetail?courseId&classId&cpi` | `data.studentcount`（人口分母）、name |
| 全部活动 | `GET mobilelearn/v2/apis/active/pcActivelist?courseId&classId&cpi` | `activeList[]`，activeType: 2签到/4抢答/5主题讨论/11选人/35分组/46群聊/57 |
| 分组任务结构 | `GET mobilelearn/v2/apis/task/getAllTaskGroup?activeId&isTeacherViewOpen=1&pagePuid=<uid>` | 组名/`stunum`/`submitStatus`/`teacherMarkScore`/`submitUid`。**注意 `groupMemberUserName` 字段为空，不含成员姓名** |

## 拿"发言学生名单"的可行路径（结课后仍有效）
从**讨论回复接口**聚合出发言学生，作为名单的替代来源：
```
GET mobilelearn/v2/apis/discuss/getTopicDiscussInfo?activeId&courseId&classId&cpi
  → data.bbsid, data.uuid, data.groupwebDomain
GET {domain}/pc/invitation/getReplyList?bbsid&uuid&courseId&classId&cpi&pageSize=20&lastValue=...
  → datas[].creater_name(姓名) + creatPuid(学生ID)   # 按 lastValue 翻页，非 pageNo
```
按 `createrPuid` 去重聚合 → 得到"在这 17 个主题讨论里发过言的学生集合"（本例 55 人）。
配合 `getClassDetail::studentcount`（58）可推导：**3 人从未发言（58−55）**。
但具体是谁**无法经接口点名**（缺完整名单交叉）→ 需 Web 端「统计 → 成员」手动核对。

细节与评分规则见 `discussion-comments.md`。聚合输出形如 `student_posts.json`：
`[{name, puid, 发言次数, 参与讨论数, 总中文字数, 含图回复, 帖子:[{d,c,img,t}]}]`。

## 实操建议（诚实交付）
- 结课后做"落后学生"分析：**讨论维度可闭环**（发言集合 + 应对付式参与），
  名单交叉/签到出勤/视频时长三项拿不到就**明说**，引导用户走 Web 端统计模块。
- 需要完整 58 人名单时，最可靠的是让用户在超星 Web 端「统计 → 成员」提供名单，
  而非继续逆接口。
