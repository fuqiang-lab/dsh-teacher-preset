# Chaoxing 课程数据读取（course-data）

目标：用教师 cookie 读取课程的**基本信息 / 章节知识树 / 知识点**，无需任何写操作。
全部读端均已实测（《物流信息系统》 courseId=266274358）。

## 课程列表（教师账号有哪些课）
```
GET https://mooc2-ans.chaoxing.com/mooc2-ans/visit/courselistdata
```
注意路径是**双份 mooc2-ans**。返回课程列表 HTML；每个课程块有 hidden input：
`clazzId`, `curPersonId`(->cpi), `courseId`, `role`(1=教师)；`id="c_<courseId>"`；
课程名在 `<span ... title="课程名">`。解析出 courseId/clazzId/cpi 供后续端用。

## 课程首页 / 章节知识树
```
GET https://mooc1.chaoxing.com/course/{courseId}.html
```
HTML 含章节树，每节点：
`<a class="g5" href="/mooc-ans/nodedetailcontroller/visitnodedetail?courseId=..&knowledgeId=..">名</a>`
- 树层级在 `class="g<N>"`（本课叶子= g5）。
- 重建层级正则：`class="g(\d+)"[^>]*knowledgeId=(\d+)"[^>]*>(名字)`。
- 教师端课程外壳页：`https://mooc2-ans.chaoxing.com/visit/interaction`（菜单/JS 探测入口）。

## 知识点数据
知识图谱/知识点 JSON：`GET /mooc2-ans/questionBankTopic/knowledgepointsdata`
（需 cookie + X-Requested-With）。详见 knowledge-graph-api.md。

## 快速脚本
`scripts/probe_chaoxing.py <cookie_file> list` 拉课程列表；
`tree <courseId>` 拉知识树。

## 坑
- course list 的路径双 mooc2-ans 容易敲错。
- `visitnodedetail` 直接 GET 有时返回的是子知识目录外壳（很短的 76B 重定向类响应），
  任务是挂在具体章节而非目录页——要列分组任务/作业用 `pcActivelist`（见 pbl-project.md）。
