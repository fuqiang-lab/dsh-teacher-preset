# Chaoxing 作业/分组任务 读写 API 全图 (validated)

Scoped to a validated instance: 《物流信息系统》 courseId=266274358, classId=152461032, cpi=54891093,
activeId=8000165472391, fid=2275, teacher uid=69440844. All endpoints below were exercised successfully.

## Login & session
- Cookie stored in `%TEMP%\cx_cookie.txt`, sent as `Cookie` header + UA + `Referer`.
- Verify: `GET https://zz.chaoxing.com/` → HTML contains `isLogin = true`.
- Generic headers that work on the mobilelearn widget APIs:
  `Cookie`, `User-Agent`, `Referer: https://mobilelearn.chaoxing.com/page/renwuNew/taskDetailTeaForCom_new`,
  `X-Requested-With: XMLHttpRequest`.

## Task-detail SPA (entry)
`GET https://mobilelearn.chaoxing.com/page/renwuNew/taskDetailTeaForCom_new?courseId=<courseId>&classId=<clazzid>&cpi=<cpi>&activeId=8000165472391&isTeacherViewOpen=1`
- Title from `<title>`: e.g. `分组任务`; task name in the Vue data (e.g. `20180105第3课时任务`).
- This is a Vue SPA: the HTML has template vars (`{{taskGroup.groupname}}`) and inline `<script>`
  containing the real API calls. **Extract interface paths from the inline scripts** (do not guess).
- `_CP_widget_` is defined as `""` in serviceDomainScript → widget API calls are same-origin
  `https://mobilelearn.chaoxing.com/...`.

## Read endpoints
### Group list (who submitted + task statement)
```
GET https://mobilelearn.chaoxing.com/v2/apis/task/getAllTaskGroup
     ?activeId=8000165472391&isTeacherViewOpen=1&pagePuid=69440844
```
Returns `{result:1, data:{pptActive:{...content=<任务要求HTML>...}, taskGroupList:[...], oneGroupMarkDetail:...}}`.
`taskGroup` fields that matter: `id, groupname, submitTime(ms), submitStatus, ifMark, teacherMarkScore,
betweenGroupMarkScore, withInGroupMarkScore, studentSelfMarkScore, taskContent(HTML), screenContent,
taskTitle, groupMemberUserName, isExitClassGroup, isGoodWorks`.
- `submitStatus=1` with a `submitTime` = submitted. Empty `taskContent` & `submitTime null` = NOT submitted.
- Task scoring type from `pptActive.configJson` (`ifUseStarEvaluation`, `weightTeacher`, `markType`, `otherId`).
- `pptActive.otherId` IS the courseId to use when writing scores.

### Single-group detail (for pre-grading inspection)
```
GET https://mobilelearn.chaoxing.com/v2/apis/task/getOneGroupMarkDetail
     ?activeId=8000165472391&groupId=<group.id>&isTeacherViewOpen=1&pagePuid=69440844
```
Returns `{data:{teacherMark:{score,pingyu,partScoreItems}, betweenMark, withInMark, selfMark, currentGroup}}`.

## Attachment extraction (the real challenge)
Student answers are uploaded as **docx/doc files embedded in `taskContent` HTML**, not inline text.
Pattern per file in `taskContent`:
```html
<div class="editor-iframe" element-id=".."><iframe frameborder="0" scrolling="no" cid=".."
  src="insertCloud.html" name="JTdCJTIyYXR0YWNobWVudFR5cGUlMjIlM0ExOC..." ></div>
```
- The `name` attr is URL-safe base64 of a JSON. Decode: `base64.b64decode(name)` then `urllib.parse.unquote`
  → JSON `{"att_clouddisk": {downPath, objectId, infoJsonStr:{objectId,name}, preview, suffix,...}}`.
  (Some encodings need unquote before or after b64; try both.)
- `suffix` tells the format; `infoJsonStr.name` gives the real filename.

### Download the original file — use the SIGNED url scraped from the preview page
The bare `att_clouddisk.downPath` / plain `https://d0.cldisk.com/download/<objectId>` returns **403 even
with cookie + Referer** — it is NOT directly downloadable. The reliable path:
1. GET the `att_clouddisk.preview` (showpreview_<resid>.html) page.
2. Regex a **signed** download URL from its HTML:
   `https://d0\.cldisk\.com/download/<objectId>\?at_=..&ak_=..&ad_=..&fn_=..` (params at_/ak_/ad_/fn_ carry the auth).
3. GET that signed URL with `Referer: https://pan-yz.chaoxing.com/` → real bytes.
Returns raw bytes: `.docx` = `PK\x03\x04`; legacy `.doc` = `D0CF\x11\xE0`.
- Groups whose att carries **no `preview`** (only `downPath`+`thumbnail`) can't reach this signed route → their
  body is not auto-extractable (see "Attachments with NO preview" below).
- Script: `scripts/fetch_submissions.py` automates group list → preview-page signed-DL → python-docx text.

### Extract text
- `.docx`: `python-docx` → `doc.paragraphs` (+ `doc.tables` for tabular answers).
- legacy `.doc`: `antiword` (present at `/mingw64/bin/antiword` in git-bash) or OCR the page images.

### Preview/OCR fallback (when you can't grab raw bytes or want page images)
- `preview` in `att_clouddisk` = a showpreview page listing per-page thumbnails
  `https://s3.cldisk.com/sv-w9/doc/<hash>/thumb/1.png .. N.png` (N = page count).
- `GET https://pan-yz.chaoxing.com/thumbnail/origin/<objectId>?type=document&appid=...` returns **only page 1**
  (1240×1754 A4). For full multi-page OCR use the per-page thumb PNGs from the preview page.
- Vision model of the current session may be text-only (e.g. deepseek-v4-flash). OCR via the `glm-vision`
  skill (智谱 GLM-4.6V-Flash free) works well on these A4 page images.

### Attachments with NO preview
Some atts (different upload path) have `previewUrl=""` and only `downPath` + `thumbnail`.
- `thumbnail/origin` gives page 1 only; full body is NOT auto-extractable.
- Handle honestly: give such groups a conservative score or flag for manual review — do NOT score them the
  same as fully-read groups.

## Write endpoint (teacher grades a group)
```
POST https://mobilelearn.chaoxing.com/widget/renwu/teacherSubmitForStarEvaluation?DB_STRATEGY=PRIMARY_KEY&STRATEGY_PARA=activeId
Content-Type: application/x-www-form-urlencoded
activeId=8000165472391
objectId=<group.id>        # the taskGroup["id"]
objectType=1
pingyu=<评语 text>
score=<e.g. 96>
classId=<clazzid>
courseId=<pptActive.otherId>   # 266274358
puid=69440844
isgivemark=<active.markType>   # 0 or 1 (star vs score)
partScoreItems=<JSON.stringify of dimension scores, often "">
```
Success: `{status:1, ...}`. Failure: `{status:0, errMsg/errorMsg}`.
- This is a **live teaching course write** — ALWAYS present the full score list to the user and get explicit
  confirmation before calling. Abuses flag/freeze the teaching account (captcha, 封号).
- `courseId` for the write is `pptActive.otherId`, which can differ from the URL courseId.

## Workflow recipe (validated end-to-end)
1. Save cookie → verify login → GET the taskDetailTeaForCom_new page.
2. GET `getAllTaskGroup` → enumerate groups, note submitted vs not, extract task statement from `pptActive.content`.
3. For each submitted group: parse `taskContent` iframes → extract `att_clouddisk` → download cldisk docx/doc →
   extract text (python-docx / antiword). Note groups with no preview (partial read).
4. Score each group against a dimension rubric the user picks (e.g. 案例准确性/结构完整/分析深度/规范性).
5. Show the complete score table to the user; get explicit confirm; then POST `teacherSubmitForStarEvaluation`
   per group. Re-fetch `getAllTaskGroup` afterward to confirm `ifMark` flips / scores land.
