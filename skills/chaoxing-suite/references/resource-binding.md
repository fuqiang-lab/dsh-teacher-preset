# Chaoxing 课程资料 → 知识图谱节点绑定（resource-binding）

> 实测验证：2026-08，《物流信息系统》新课 courseid=266274358，**88 资源 → 16 个 C2 节点，写后回读 88/88 全部确认**。
> 注意：本工作流绑定的是「课程资料池」（视频/案例/PDF/练习数据），**与**题库题目↔节点绑定（question-knowledge-binding）**是两套不同通道**——那道改题目的 topicId，这道把课程资料挂到 C2 知识单元节点。

## 目标与前置
- 目标：把 `coursedata` 资源树中的教学资源（视频 / 案例 / 标准文档 / 数据分析数据）按语义映射到图谱**子知识点(C2)节点**，让节点页不只关联习题。
- 前置：已拿到图谱结构（nodes 的 `topicid`，见 knowledge-graph-api.md 读端）、资源树 JSON（`course_data_tree.json`，files 含 `{id,path}`）。用本课方法构建 资源 dataid → topicId 的 `mapping.json`。

## 端点表（mooc2-ans.chaoxing.com 下；需 cookie + Referer + X-Requested-With）
| 动作 | 端点 | 关键参数 | 说明 |
|---|---|---|---|
| 写（绑定/解绑） | `GET /data-topic-relation/updatetopicrelation` | `courseid, cpi, topicId=<图谱节点id>, addRelationDataIds=<逗号连接 dataid>, cancleRelationDataIds=<空>` | **异步**：响应 `{"status": true}` 仅表示已受理，约 40s+ 才回读可见。前端入口在 `js/knowledgepoints/coursetopicstatistic.js` 的 `.topicSureAddDataBtn` click |
| 回读某节点已绑定课程资料 | `GET /questionBankTopic/relationresourceslist` | `courseid, cpi, clazzid, type=3, pagev=2, topicId` | HTML；已绑定条目用 `toOpen('资源名','类型',<dataid>,...)` 携带 dataid（正则 `toOpen\([^,]*,[^,]*,\s*(\d+)`）；未绑定返回「暂未关联资源」 |
| 读资源树 | `GET /coursedata` | `courseid, clazzid, ut=t, enc=<dataEnc>, t=<loadCoruseDataTime>, cpi, viewType=1, dataId, pages, pageSize` | HTML；文件夹 `<tr class="coursedatafiletr" fileid>`，文件 `<tr class="coursedatatr"> ... dataid`（本课 88 个文件） |

## 工作流
1. 抓资源树 → 解析出全部文件的 `dataid` 与路径名（`scripts/probe_chaoxing.py tree` 可参考 / `coursedata` 端点）。
2. 按语义构建 资源→C2节点 映射：每个资源映射到**最具体**的知识单元节点（例：条码/GS1→「物流标准化」；AGV/分拣/堆垛机/仓储→「智能拣选作业系统」；北斗→「卫星定位技术」；数据分析练习→「大数据管理与分析」）。产出 `mapping.json`（dataid→topicId）+ `mapping_review.md` 供人审。
3. **写前 review**：把映射清单（节点路径 ← 资源名列表）展示给用户确认。写是新功能→先在测试课程验证。
4. 写入（`--sample` → 回读确认 → `--all`），节流（实测 1.2s/节点）。
5. **回读核对（双闸门）**：写是异步，`status:true` 不算数；逐节点 `relationresourceslist` 重试回读，直到每节点出现预期 dataid（首读可能仍「暂未关联」，需等 8s 级重试），产出核对报告（expect vs found / missing）。

## 脚本

### `bind_course_data_to_topics.py`（课程资料 ↔ 图谱节点）

```bash
python scripts/bind_course_data_to_topics.py <cookie_file> <mapping.json> \
  [--paths f] [--tree f] [--courseid X --clazzid Y --cpi Z] \
  [--sample | --all | --verify] [--delay 1.2] [--allow-write]
```

| 参数 | 作用 |
|---|---|
| `mapping.json` | 位置参数，dataid → topicId 映射 |
| `--paths` / `--tree` | 可选输入：资料路径表 / 节点树快照，用来把映射解析成可读名称 |
| `--courseid/--clazzid/--cpi` | 课程参数，**也可用环境变量** `CX_COURSEID` / `CX_CLAZZID` / `CX_CPI` |
| `--sample` / `--all` | 小样本先跑 / 全量 |
| `--verify` | 只回读核验，不写 |
| `--delay` | 节流间隔（默认 1.2 s） |
| `--allow-write` | 真正执行写；**缺省 dry-run** |

写后自动回读核验。**三个课程参数必须真实**，`cpi=0` 会被脚本直接拒绝。

### `bind_recommend_to_topics.py`（图谱节点 ↔ 期刊/图书推荐）

```bash
python scripts/bind_recommend_to_topics.py <cookie_file> \
  [--courseid X --clazzid Y --cpi Z] \
  [--topics t1,t2 | --topics-file f.json --keys with_q] \
  [--per-node 3] [--sample | --all | --verify] [--delay 0.3] [--allow-write]
```

- `--topics-file` 可直接吃扫描产出的节点清单 JSON；`--keys` 指定取哪个键（默认 `with_q`）。
- `--per-node` 每节点最多绑几条（默认 3）。
- 环境变量同上（`CX_COURSEID/CX_CLAZZID/CX_CPI`）；写端默认 dry-run。

## 坑
- **写是异步**：`status:true` ≠ 完成；必须以回读可见为准，首次回读误判为未绑定时要等/重试。
- **type 语义**：`relationresourceslist` 的 `type=3` 才是课程资料；type 不同（如题目/视频库）返回不同集合。
- 写操作有风控：节流 + 小样本先行；cookie 敏感（本地临时文件，用完清理，勿入库/日志/对话）。
- 回读条目 id 有 `toOpen(...)` 与 `dataid="..."` 两种形态，解析两者并集更稳。

### 坑一：`cpi` 必须是真实值，填 0 会「假成功」
`cpi`（课程平台实例 ID）**不是 0**，也不是可选参数。必须从页面里读：

```python
# GET knowledgegraphframe 后，从 HTML 的 hidden input 取
h = sess.get(FRAME, params={"courseid": cid, "clazzid": clz, "cpi": 0, "ut": "t"}).text
cpi = re.search(r'id="cpi"\s+value="([^"]*)"', h).group(1)     # 例：54891093
```

**最危险的失效模式**：`cpi=0` 时写入端点**照样返回 `{"status":true}`，但一条都不落库**。
异步写入 + 错误的 `cpi` 叠加，会得到"全部成功、结果为零"的假象——
脚本报告 100% 成功，回读却是空的。**先确认 `cpi` 真实值，再谈回读校验。**
（两个绑定脚本均已加守卫，遇 `cpi=0` 直接拒绝。）

### 坑二：落库延迟，回读要轮询而不是读一次
写入后立刻回读 `relationresourceslist` 仍为空，需等待 1–3 秒（`cpi` 正确时）。
**一次读取判断成败会误报大面积失败**——实测首跑误报 173/250 失败，
延迟重读后确认 **250/250 全部成功**。回读务必轮询：

```python
now = exist
for _ in range(4):
    time.sleep(0.8)
    now = bound_names(tid)
    if len(now) > len(exist):
        break
```

> ⏱ **不同通道等待量级不同，别套用**：
> `updatetopicrelation`（课程资料通道）约 **40s+**，**批量大时可超过 10 分钟**；
> `addjournalbindtopicral`（期刊通道）约 **1–3s**。分别实测。
>
> ⚠️ **2026-10 实测教训（重要）**：一次向 12 个节点写入 24 条课程资料，
> 12 次调用全部 `{"status":true}`，**45 秒后回读全部为 0**，据此判"接口只受理不落库"——
> **判错了**。再过若干分钟后回读，24/24 全部到位。
> 结论：
> 1. **45 s 回读为 0 不能判定失败**，至少等到 10 分钟；
> 2. 判定失败的唯一可靠方式是 `bind_course_data_to_topics.py --verify`
>    （内置 4 次 × 8 s 重试），或自己写 1 min / 5 min / 10 min 三轮回读；
> 3. 已经写了却回读为 0 时，**不要重复写**（有重复绑定风险），先等、再查。

### 坑三：统计"可绑定条目数"不要用 `addjournalorbookbtn`
该 class **也出现在 `infodiv` 百科条目上**，而百科条目不是期刊/图书、绑不了。
用它计数会显著高估可得性——实测据此误报 90% 可得，改用卡片计数后才是真实值。

```python
# 对：只数真正的期刊/图书卡片
len(re.findall(r'<li class="xresourceCard"', html))
# 错：把百科条目也算进来
len(re.findall(r'addjournalorbookbtn', html))
```

## 期刊/图书推荐通道（`knowledgepointresource`）
除"课程资料池"通道外，平台还能按知识点名自动检索期刊/图书并一键绑定——
适合「节点很多、手上没资源」时快速补齐。

| 动作 | 端点 | 关键参数 |
|---|---|---|
| 读候选（**推荐 type=3**） | `GET /questionBankTopic/knowledgepointresource` | `courseid, clazzid, cpi, type=3, pagev=1, topicId` |
| 读候选（较弱，作兜底） | `GET /questionBankTopic/relevantinfo` | 同上（`type` 省略） |
| 写：绑定期刊 | `GET /questionBankTopic/addjournalbindtopicral` | `courseid, clazzid, cpi, dataName=<标题>, dataUrl=<条目的 data 属性>, topicId` |
| 写：绑定图书 | `GET /questionBankTopic/addbookbindtopicral` | `courseId, cpi, clazzid, dxid, ssid, author, name, pages, publishDate, readUrl, coverUrl, topicId` |
| 回读 | `GET /questionBankTopic/relationresourceslist` | `type=3` |

实测（250 个有习题节点）：
- `knowledgepointresource type=3` 覆盖 **243/250 (97.2%)**、候选 **9464 条**，明显强于 `relevantinfo`
  （后者对很多节点返回「暂无数据」）。
- 期刊端点可用；**图书端点返回 `{"msg":"无权限"}`**（取决于账号权限），故实际只走了期刊。
- 候选条目结构：`<li class="xresourceCard" data="...阅读链接..." pagesize ssid publishdate d dxid>`，
  标题在 `<span class="xtitle ellips">`，作者在 `<span class="xauthor">`。

脚本：`scripts/bind_recommend_to_topics.py`（`--sample/--all/--verify`，写端默认 dry-run，
`--topics-file` 可直接吃扫描产出的节点清单 JSON）。

> ⚠️ **质量提醒**：候选是按知识点名**自动检索**的，学科贴合度参差——
> 实测出现过《锅炉司炉工技术问答》《园林规划设计实训》这类与节点明显不相关的结果。
> 批量绑定后应抽查，别把"绑定数"直接当成"资源质量"。

## 相关
- knowledge-graph-api.md（图谱读写总表）、question-knowledge-binding.md（题库题目↔节点，另一通道）、course-data.md（coursedata 资源树）。
