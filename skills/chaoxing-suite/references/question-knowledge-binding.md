# 题库题目 ↔ 知识图谱知识节点 绑定（question-knowledge-binding）

把课程**题库题目**绑定到**知识图谱的（子）知识点节点**。已实弹跑通 630 题（2026-08），0 失败。
与 `question-bank-import.md`（导入题库）、`knowledge-graph-api.md`（图谱节点增删改）并列的能力线。

## 核心数据模型（关键认知）
**绑定 = 改题目自身的 `topicId` 字段**（=它绑定的知识图谱节点 id），不是独立的"绑定表"。
- qbank 搜索返回的题目对象里有 `topicId`（如 `226860029`＝第1章节点）与 `topicList`（绑定统计）。
- 读某节点已绑题目：`GET /mooc2-ans/questionBankTopic/reltaionquestionbanklist`（HTML，"关联试题数"+`viewQuestion(qid)`）。

## 端点（已实弹验证）
### 读（安全）
| 用途 | 方法/接口 | 参数 |
|---|---|---|
| 某节点已绑题目列表 | `GET /mooc2-ans/questionBankTopic/reltaionquestionbanklist` | courseid,cpi,clazzid,pagev=2,topicId |
| 某题当前绑定知识点 | `POST /mooc2-ans/qbank/que-topic-list` | body {courseid,cpi,qid} → `{"topicList":[<nodeId>,...]}` |
| 知识点全路径 | `GET /mooc2-ans/coursedata/get-full-topic-path` | courseId,topicId,ut=t → `{"msg":"全路径","status"}` |
| 题库题目（含 topicId/difficulty 等） | `POST /mooc2-ans/qbank/search` | courseid,cpi,dirId,pageNum,pageSize… |

### 写（核心）
```
POST https://mooc2-ans.chaoxing.com/mooc2-ans/qbank/update-topic?courseid=<id>&cpi=<cpi>&topicIds=<t1,t2,...>
```
- **Query**：`courseid`、`cpi`、`topicIds`（逗号连接 = 目标知识点节点 id 集合）
- **POST 表单体（urlencoded）**：`qids`（逗号连接题目 id）、`updateExamWord`（false）、`retainOldTopicRelation`（true/false）
- **递减语义**：`retainOldTopicRelation=true`＝保留旧知识点 **追加**；`false`＝整组**替换**（会先弹确认框）。
- **响应**：`{"status":true,"msg":"操作成功"}`（真 .xls 之外的坑无；这是题库维护侧，稳定）。
- 源码：`/mooc2-ans/js/questionbank/questionList.js` 的 `updateTopicByQid()`；弹窗保存 `knowledgePop.js` `$('.topicSave').click`。

## 用例：把题库按语义绑定到子知识点（细粒度）
背景：14 个"第X章"章级节点已各绑完整题目（`topicId`＝章节点）。要在**保留章级绑定**前提下，把每题再绑到具体的子知识点（full-name 树的 level2-4 节点）。
1. **取映射输入**：`_questions.json`（题库 630 题）+ `_chapter_nodes.json`（每章候选子节点，path→id）。
2. **语义映射**：把每题按考点归属到最具体的子节点。可并行（每章一个子代理）出 `{qid: node_path}`，务必逐题校验：
   - 每条 path 必须存在于 `_chapter_nodes.json`（勿 invent）；
   - 每题归属的树必须与题意章节一致（勿跨章错配）；
   - 优先落 level3/4 具体子节点，宽泛题落最合适 level2。
3. **批量执行**：按目标节点分组（同节点的题一次调用），逐节点调 ，`retainOldTopicRelation=true`（保旧章级绑定）、`updateExamWord=false`，每批 **1–1.5s** 节流防风控。约 236 个节点≈236 次写请求即可覆盖 630 题。
4. **写后回读**（双闸门，必做）：
   - 逐题：`POST /qbank/que-topic-list` → 确认 `topicList` 同时含「子节点 + 原章节点」；
   - 逐节点：`GET reltaionquestionbanklist` → 确认"关联试题数"与映射预期一致。

## 坑
- **改的是题目 topicId 字段**，方向是从题库侧改，不是从图谱编辑器"去选题"（图谱 SPA 无此写端，别白找）。
- `retainOldTopicRelation` 决定追加/替换——**先跟用户确认语义**再批量，否则可能把章级绑定冲掉。
- `update-label` 是标签，与知识点  不同，勿混。
- 写请求全带 `Referer`（qbank 页）+ `X-Requested-With`，否则可能跳登录/403。
- 大批量写按章分批+节流；先小样本（1 题）实弹验证 + 回读，再全量（除非用户明确要求直接全量）。

## 复用脚本
- `scripts/bind_questions_to_topics.py`：通用执行器（读 `_mapping_final.json`+`_chapter_nodes.json`，`--dry-run`/`--only 第X章`/`--limit`，断点日志续跑）。
- 实弹工程示例：`projects/chaoxing-bind/`（`bind_exec.py`、`verify_all.py`、`verify_nodes.py`、`题目绑定映射_终稿.md`）。
