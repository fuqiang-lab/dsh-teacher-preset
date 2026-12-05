# Chaoxing 课程图谱 — condensed API map

All paths under `https://mooc2-ans.chaoxing.com` unless noted. All require the user's
login cookie (Cookie header) + a `Referer` of the knowledgegraphframe URL; the JSON
read endpoints also need `X-Requested-With: XMLHttpRequest`.

## IDs
- For a given course: `courseid`, `clazzid`, `cpi` (person/course-participant id), plus
  per-session `enc`/`openc` tokens that come from the browser URL — copy them, don't forge.
- **`cpi` must be the real value — `0` causes a silent "fake success".** With `cpi=0` the write
  endpoints still return `{"status":true}` but persist nothing. Get it from the frame page:

  ```python
  h = sess.get(FRAME, params={"courseid": cid, "clazzid": clz, "cpi": 0, "ut": "t"}).text
  cpi = re.search(r'id="cpi"\s+value="([^"]*)"', h).group(1)   # e.g. 54891093
  ```

  Combined with the async write delay (below), a wrong `cpi` yields "100% success, zero results".
  Confirm `cpi` before trusting any read-back verification.

## Entry
- Frame: `/mooc2-ans/questionBankTopic/knowledgegraphframe?courseid&clazzid&cpi&enc&openc&t&ut=t`
- Modern SPA frontend: `/topic-ans/knowgraph/index.html#/map?courseid&cpi&clazzid`
  (also `#/questionMap`, `#/targetMapTeacher`, `#/ideologyPoliticsMap`, `#/targetMapTemp`)
- ⚠️ 其中 `#/questionMap`（问题图谱）与 `#/targetMapTeacher`（能力图谱）**不是**本文这套接口：
  它们走 `stat2-ans.chaoxing.com` 的 `/stat2/question-map/*` 与 `/stat2/course-target/*`，
  见 **`question-ability-graph.md`**。本文只覆盖知识图谱本身。

## READ (verified working)
| Endpoint | Returns |
|---|---|
| `GET /questionBankTopic/topicnewgraphdiagramdata?courseid&clazzid&cpi&ut=t&topicId=0` | **Full graph JSON**: `nodes[]` (`{topicid, level, name, id, lookcourseid,...}` root topicid=0 named after course), `links[]` (`{source,target,relation,type,arrow}` relation="父子关系"), `lineament`, `showSetData`, `nodeStyle`, `status` |
| `GET /questionBankTopic/topicnewgraphdiagram?courseid..` | HTML frame (old D3 view, loads `tchtopicnewgraphdiagram.js`) |
| `GET /questionBankTopic/knowledgegraphmindmap?courseid..` | HTML mindmap frame |
| `GET /questionBankTopic/knowledgegraphoutline?courseid..` | HTML CRUD manager (outline tree) page |
| `GET /questionBankTopic/knowledgepointsdata` | knowledge-point data JSON |

## WRITE (located from `js/knowledgepoints/knowledgegraphoutline.js`; ALL default-disabled, no remote write entry)
| Operation | Method & path | Body/params |
|---|---|---|
| add topic | `POST /addtopic` | `{courseid, cpi, topic, addTopicType, curOperateTopicId}`；**`addTopicType=1` + `curOperateTopicId=<父节点id>` = 在该父下建子节点**；`addTopicType=0` = 建**同级**（父 = 被参照节点的父）。返回 `{status, topicId, parentId}`，`parentId` 要核对；上限 5000 |
| edit name | `GET /editTopic` | `{courseid, cpi, topic, topicId}`；返回 `{topicName, status}`，**同步生效**，可直接回读图谱确认 |
| delete topic | `POST /deleteTopic` | `{cpi, courseid, topicId}`（逗号=批量）；返回 `{"asyn":0,"status":true,"deletCount":N}`，实测同步生效（1–3 s），另可查 `asyncdeletetopicstate` |
| move/sort | `POST /updatetopicsort`, `/batchtopicsort` | — |
| relation | `POST /updatetopicrelation` | — |
| **bind course data→topic** | `GET /data-topic-relation/updatetopicrelation` | `{courseid, cpi, topicId, addRelationDataIds=<逗号dataid>, cancleRelationDataIds}` — **异步**(status:true 仅受理, ~40s+ 回读可见)；回读 `GET /questionBankTopic/relationresourceslist` `{courseid,cpi,clazzid,type=3,pagev=2,topicId}`；资源树 `GET /coursedata`。已实测 88 资源→16 C2 节点。详见 **resource-binding.md** |
| labels | `POST /addtopiclable`, `/updatetopiclabel`, `/deletetopiclabel`, `/updatetopiclablerelation` | — |
| property | `POST /edittopicproperty`, `/savepropertyedit` | — |
| show/hide | `POST /coursetopic/showhidetopic` | — |
| import w/ edu-course | `POST /questionBankTopic/import-topic`, `/approval-import-topic`, `/load-course-list`, `/tcm/findselfcourse` | — |

## 图谱结构维护（2026-10 实测补录）

处理「章节节点与知识分类节点两套并存」「重名节点」「书名/节点名里被插空格」这类结构问题时：

### 1. 先看结构，别看名字就动手
拉 `topicnewgraphdiagramdata`，按 `父子关系` 边建 `par{}` / `kids{}`，算每个节点的
level、直属子节点数、子树规模。**同名不等于重复**：

| 类型 | 判据 | 处理 |
|---|---|---|
| A 跨分支同名 | 同名节点父节点不同（如冷链/医药/危险品各自展开的「技术架构」） | **保留**，合并会毁结构 |
| B 同名兄弟 | 同一父节点下 ≥2 个同名 | 真重复，建议合并 |
| C 同名嵌套 | 同名节点出现在自己 3 代以内祖先里 | 改下级名或合并 |
| D 空格异形 | 名字里「汉字+空格+汉字」（PDF/OCR 切字，如「概 念」「发 展 趋 势」） | 只改显示名 |

> 踩坑：曾按「同一章内同名」判重，把冷链/医药/危险品三个子系统的「技术架构」判成重复
> 并建议合并——差点毁掉结构。**判据必须是父节点相同，不是章相同。**

### 2. 删节点前必须查资源挂载
`deleteTopic` 会连该节点的资料绑定一起删。
删前逐个查：
- 资源：`GET /questionBankTopic/relationresourceslist` `{courseid,cpi,clazzid,type=3,pagev=2,topicId}`
  —— HTML，空则含「暂未关联资源」，有条目则含 `toOpen('名称','类型',<dataid>`
- 试题：`GET /questionBankTopic/reltaionquestionbanklist` `{courseid,cpi,topicId}`
  —— HTML，含「关联试题数： <span>N</span>」

有挂载就先迁移（绑到目标节点并**逐条核对 dataId 到位**），再删；否则如实报告「删了会丢 N 条资源」。

### 3. 批量删 + 回读
```python
r = POST /deleteTopic  data={cpi, courseid, topicId: ",".join(ids)}
# 返回 {"asyn":0,"status":true,"deletCount":1}
```
`deletCount` 是**本次请求删除的条数**，不等于你传的 id 数；必须以回读的节点数为准
（预期 `原节点数 - len(ids)`，关系数同减）。

### 4. 被插空格/错字的名字
`editTopic` 只改显示名，不动结构，是风险最低的一批改动。
清理时**跳过章标签**（`^第\d+章` 的空格是语义分隔，不能删）；
`汉字.汉字` 形式的孤点（如「关.于 物 流」）也属切字残留，可一并去掉。
纯错字（如「项自管理」→「项目管理」）属内容修改，需教师确认后再改。

## Discovery method that produced this
1. User supplies the graph entry URL. Fetch it with the cookie.
2. Note this frame loads `knowledgegraphoutline.js?v=...`. Fetch that JS.
3. Regex it for `url : "/mooc2-ans/[^"]+"` → every endpoint above; and capture
   the surrounding `$.ajax({...data:{...}})` blocks to read exact param names.
4. Verify reads with `topicnewgraphdiagramdata` first (direct JSON) before touching writes.

## Safety rule
Never run a write on the live teaching course first. Clone/empty test course →
verify → then consider the real course with throttling.
