# 学习通题库导入模板格式 (`importQuestionTemplateNew.xls`)

与课程知识图谱导入（`knowledge-graph-import.md`）并列的另一条"安全导入"路径：把课程习题批量导入学习通**题库（question bank）**，供组卷/练习使用。同样走**填官方模板 + 手动导入**，零封号风险。

## 模板文件与读取
- 文件名 `importQuestionTemplateNew.xls`，单 sheet「课程题库」，共 **20 列**：
  `目录 | 题目类型 | 自定义题型 | 大题题干 | 小题题型 | 小题题干 | 正确答案 | 答案解析 | 难易度 | 知识点 | 标签 | 选项数 | 选项A~H`
- 注意：虽然扩展名是 `.xls`，但**真实格式是 OLE2 二进制 .xls**（头部字节 `d0cf 11e0`），必须用 **xlrd** 读取，不能用 openpyxl；写结果时用 openpyxl 生成 `.xlsx`。`unzip` 只能抽出 theme 之类杂项，会误判——不要据此判断格式。

## 题型支持（官方，模板内直接填写）
单选题、多选题、填空题（分录题/资料题）、判断题、简答题（名词解释/论述题）、连线题、排序题、完型填空、阅读理解、共用选项题、选做题。（测评题/选词填空/写作题等为"自定义新建题型"）

## 关键填表规则（每条都会导致导入失败或被改判，务必遵守）
1. **判断题**：选项数填 `2`，选项A=`正确`、选项B=`错误`；正确答案列填 `A` 或 `B`（对应 √/×）。
2. **主观题（简答题/名词解释/论述题）**：正确答案列填 `A`，把答案全文放到**选项A**，选项数填 `1`。
3. **单选题/多选题**：正确答案列填选项字母（单选如 `B`；多选如 `ABCDEF`，无标点连续字母）。选项必须放入 A~H，**选项数须与实际选项个数精确一致**，否则导入失败。
4. **填空题（分录题/资料题）**：A列=第一空、B列=第二空…，选项数=空数；一个空多答案用 `;` 隔开。
5. **连线题**：选项数 = 第一组 + 第二组（如 `4+4`），顺序：左组选项A~，再右组选项连续排。
6. **目录列**：不填→根目录；`/第X章 章节名` 形式→一级目录（可 `a/b` 多级）。
7. **标签多个用 `;` 分隔**；找不到的标签会默认创建为一级标签。
8. 难易度/知识点/标签/答案解析为选填；不填则默认"中等"。

## 从 Markdown 习题转模板（已验证的脚本化流程）
典型源：每章一个《第NN章_xxx_习题.md》，含 `## 一、名词解释 / 二、单项选择题 / 三、多项选择题 / 四、判断题 / 五、简答题 / 六、画图题·计算题 / 七、案例分析题…` 分区，每题：
```
**N. 题干**
A. 选项1　　B. 选项2　　C. 选项3　　D. 选项4
> **答案**：B。解析……
```
映射规则（源题型 → 模板题型）：
| 源题型 | 模板题型 |
|---|---|
| 单项选择题 | 单选题 |
| 多项选择题 | 多选题 |
| 判断题 | 判断题 |
| 简答题/画图题/计算题/案例分析题 | 简答题 |
| 名词解释 | 名词解释 |
| 论述题 | 论述题 |

解析要点：
- 按 `^## ` 分隔到分区；题目标记 `^\*\*N. ` 切题；带 `>` 的行是答案解析；以 `A..H.` 开头的行是选项（可能多个选项挤在同一行，用全角空格 `　　` 分隔，也可能跨行）。
- **答案字母提取要兼容括号/空格**：正确答案常写作 `B。`、`ABCD。`、`AB（或 ABD，视……）` —— 正则需允许紧跟 `。．、）(（？` 或空白，提取开头的连续字母 `^([A-H]{2,}|[A-H])`。命中带歧义说明的题记入问题清单供人工复核。
- **判断题答案**：从答案解析开头判 `√`→A、`×`→B。
- 主观题题干若跨多行（案例分析有 `请结合案例回答：` 及分小题），把 extra 行并入 `大题题干`（用换行连接）。

## 生成后的硬性校验（每次都必须跑）
1. 选择题：正确答案每个字母都在 A~H 选项集合内；无答案或字母越界 → 报问题。
2. 判断题：正确答案只出现 `A`/`B`。
3. 主观题：正确答案全为 `A`。
4. 目录：唯一值应为各 `/第X章 …`，无空值/重复冲突。
5. 抽查每题型首题样例（题干、正确答案、选项、答案解析）肉眼核对。
目标：`问题数 == 0` 才算通过，交付给用户前必须达标。

## 已验证的批量导入 API（2026-08 实弹跑通 630 题）

不必手动导入——前端"模板导入"走的接口已逆向并实测可用（写操作，注意风控与用户 consent）：

- **导入**：`POST https://mooc1.chaoxing.com/import-export-ans/import/importquestions?courseId=..&cpi=..`
  FormData（multipart）：`file`=.xls、`pid`=目录id(根目录=0)、`enc`=<该用户当前页面的 importQuestionEnc，动态取>、`uuid`=<uuid4>、`pMessage=false`、`status=undefined`、`updateSameQue=false`、`plainText=0`
  - `enc` 与 `moocImportExportUrl` 从题库页动态抓：`id="importQuestionEnc"` / `id="moocImportExportUrl"`（值形如 `https://mooc1.chaoxing.com/import-export-ans`）。错误 enc → `{"msg":"enc验证失败","status":false}`。
  - 响应成功：`{"status":true,"totalNum","insertSuccessNum","insertFailedNum","insertFailedContent","qidList":[...]}`。
- **⚡⚡ 硬性坑：后端只认真 `.xls`（OLE2 BIFF）！`.xlsx` 上传会静默返回 `{}`（0 行，无提示）**。openpyxl 生成的是 `.xlsx`，必须用 `xlwt` 重写为 `.xls`（同一 20 列表头+数据，sheet 名"课程题库"，首行表头、无说明行）再传。已实测：xlsx→{}、转 xls→正常导入。批量转换+按章分批上传脚本：`projects/chaoXing-graph/qbank_import_all.py`。
- **查题目列表**：`POST /mooc2-ans/qbank/search`（data 含 courseid/cpi/dirId/sw/pageNum/pageSize/qbanksystem 等）→ 返回 HTML，题目行 `<li id="<qid>" ...>`、标题 `title=".."`、总数 `id="sumNum">共 N 题`。
- **查目录**：`GET /mooc2-ans/qbank/directory-relation?courseid&cpi&courseIds` → JSON `directorysMap`，见 `dirName/questionCount/id`。
- **删除/移回收站**：`POST /mooc2-ans/qbank/deal-recycle` data `{courseid, id=<题id或目录id>, status:2, cpi, type:1=题目/0=目录}`（UI delete 走此接口；test 污染题可用它清）。
- 批量写建议按章分批 + 每批 1–2s 间隔，避免触发风控。

## 运行环境提醒（Windows + Hermes）
- `execute_code` 沙箱用的是独立解释器，**读不到 venv 里的 xlrd/openpyxl**。要解析/写 Excel 必须写脚本后用 `terminal()` 调 venv python：`./.venv/Scripts/python script.py`。
- venv 依赖安装慢（国内网络）：`uv pip install --python .venv/Scripts/python.exe pandas xlrd openpyxl`，用 `background=true` + `notify_on_complete` 跑长安装。
- 交付文件命名建议 `{课程}_导入学习通.xlsx`，与同目录 `课程知识图谱_导入学习通.xlsx` 区分。
