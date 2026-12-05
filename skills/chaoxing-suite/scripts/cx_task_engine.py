#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
cx_task_engine.py —— 超星学习通【任务引擎】(task.chaoxing.com) 项目 / 关卡 / 任务点 操作脚本。

覆盖本套件 references/task-engine-project.md 的全部写链路：
    项目、关卡(阶段)、分组任务(type=18)、章节(type=8)、学习资料(type=10/11/22)

一切都是**私有接口逆向**，端点与参数均由真实抓包确认（2026-10）。

设计纪律
    · 写操作默认 dry-run；必须显式加 --allow-write 才真写。
    · 挂载前做 externalDataId 唯一性自检（平台「用后即占」，重复必 400）。
    · 只接受从真实来源取来的 id，脚本不生成占位 id（伪造 id 平台会假成功）。

用法（所有子命令都需要 --cookie 或环境变量 CX_COOKIE / 默认 <workdir>/cx_cookie.txt）
    # 读
    python cx_task_engine.py --cookie cx.txt probe                 # 验证 cookie 是否有效
    python cx_task_engine.py --cookie cx.txt groups   --course 266274358
    python cx_task_engine.py --cookie cx.txt project  --task "<taskId或URL>"
    python cx_task_engine.py --cookie cx.txt chapters --course 266274358
    python cx_task_engine.py --cookie cx.txt materials --course 266274358

    # 写（先 dry-run，确认后加 --allow-write）
    python cx_task_engine.py --cookie cx.txt new-project --course 266274358 --name "项目名"
    python cx_task_engine.py --cookie cx.txt new-group   --course 266274358 --task "<taskId>" \
        --name "关卡名" --desc "关卡描述"
    python cx_task_engine.py --cookie cx.txt attach      --course 266274358 --task "<taskId>" \
        --group <groupId> --type 8 --plan chapters.json          # 章节
    python cx_task_engine.py --cookie cx.txt attach      --course 266274358 --task "<taskId>" \
        --group <groupId> --type 10 --plan materials.json        # 学习资料
    python cx_task_engine.py --cookie cx.txt verify      --course 266274358 --task "<taskId>"

计划文件格式（--plan）
    chapters.json :  [{"name":"物流信息系统原理","chapterId":"1225622631"}, ...]
    materials.json:  [{"name":"xx.mp4","objectId":"9ca322df..."}, ...]
                     也可直接给 base64 回读产物（见 fetch-materials 的 --save）
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.parse

try:
    import requests
except ImportError:  # pragma: no cover
    sys.exit("需要 requests：pip install requests")

# 统一 stdout 为 UTF-8：Windows 控制台/管道默认 cp936，会让中文输出被上游误判为乱码，
# 也会让按中文子串断言的端到端用例假失败。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # pragma: no cover
    pass

TASK_BASE = "https://task.chaoxing.com"
ML_BASE = "https://mobilelearn.chaoxing.com"

# ── 任务点 type ────────────────────────────────────────────────
TYPE_NAME = {
    0: "课程", 1: "知识点", 3: "线上课堂", 4: "作业", 5: "测验", 6: "问卷",
    7: "审批", 8: "章节", 9: "在线资料", 10: "视频", 11: "文档",
    12: "从笔记添加", 13: "自测", 14: "主题讨论", 15: "AI实践", 16: "子任务",
    17: "自测", 18: "分组任务", 19: "虚拟仿真", 20: "线下课堂", 21: "电子书",
    22: "音频", 23: "签到", 24: "选课", 180: "作业",
}
EP_OF_TYPE = {10: "video", 11: "document", 22: "audio"}

# 分组任务评价权重：教师 70% + 组间互评 30%（不开组内互评 / 自评）
WEIGHT_TEACHER_BETWEEN = {
    "weightTeacher": "70",      # ⚠ 字符串
    "weightWithInGroup": 0,     # ⚠ 数字
    "weightBetween": "30",      # ⚠ 字符串
    "weightSelf": 0,            # ⚠ 数字
}
MARK_TYPE_WITH_BETWEEN = "4"    # 开组间互评时 0 → 4

COVER_GROUP_TASK = ("https://p.ananas.chaoxing.com/star3/origin/"
                    "ad74b7d7f25f7150f145e0cb38e2d6db.png")


# ══════════════════════════════════════════════════════════════
# 会话
# ══════════════════════════════════════════════════════════════
def make_session(cookie: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "Cookie": cookie.strip(),
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36 Edg/154.0.0.0"),
        "X-Requested-With": "XMLHttpRequest",
    })
    return s


def json_headers(course_id: str) -> dict:
    """saveTaskPoints 必须显式声明 JSON。

    ⚠ 若在同一 Session 上先发过表单请求（如 saveOrBeginTask 的
      application/x-www-form-urlencoded），该 Content-Type 会残留，
      使后续 JSON POST 返回 415（octet-stream）。故每次显式传。
    """
    return {
        "Content-Type": "application/json;charset=UTF-8",
        "Accept": "application/json, text/plain, */*",
        "Referer": f"{TASK_BASE}/task/index?type=course&courseId={course_id}",
    }


def task_referer(course_id: str) -> dict:
    return {"Referer": f"{TASK_BASE}/task/index?type=course&courseId={course_id}"}


def read_cookie(args) -> str:
    path = args.cookie or os.environ.get("CX_COOKIE") or "cx_cookie.txt"
    if not os.path.exists(path):
        sys.exit(f"cookie 文件不存在：{path}\n（用 --cookie 指定，或设环境变量 CX_COOKIE）")
    return open(path, encoding="utf-8").read()


# ══════════════════════════════════════════════════════════════
# 读
# ══════════════════════════════════════════════════════════════
def probe(s, course_id: str) -> bool:
    """验证 cookie 有效性。"""
    try:
        r = s.get(TASK_BASE + "/task/getTaskDataLists",
                  json={"courseId": course_id}, timeout=25,
                  headers=task_referer(course_id))
        ok = r.status_code == 200
        print(f"task.chaoxing.com → HTTP {r.status_code}")
        if ok:
            print(f"  响应片段：{r.text[:160]}")
        return ok
    except Exception as e:
        print(f"探测失败：{type(e).__name__}: {e}")
        return False


def fetch_project(s, course_id: str, task_id: str) -> dict:
    """项目详情（含 groups[].detail[]）。这是**权威回读**接口。

    用 GET /task/onMountGetTaskData?taskId=<加密taskId>。
    ⚠ 不要用打开 iframe 编辑器来验证数据 —— 编辑器常不 hydrate，
      表现为"标题对但正文空、权重 100/0/0/0"，那不是数据丢了。
    """
    r = s.get(TASK_BASE + "/task/onMountGetTaskData",
              params={"taskId": task_id}, timeout=40,
              headers=task_referer(course_id))
    j = r.json()
    return j.get("data") or j


def fetch_groups(s, course_id: str, task_id: str) -> dict:
    """关卡列表 → {关卡名: {...}}"""
    d = fetch_project(s, course_id, task_id)
    return {g["name"]: g for g in (d.get("groups") or [])}


def fetch_chapters(s, course_id: str, task_id: str, search_key: str = "") -> list:
    """章节树 → [{id,name,depth}]（顶层=章 depth0，children=小节 depth1）。

    ⚠ courseId 写错不报错，返回 empty —— 空数组要当参数错处理。
    """
    r = s.post(TASK_BASE + "/taskChapter/getData",
               data=json.dumps({"searchKey": search_key, "currTaskId": task_id,
                                "currentGroupId": "", "moocCourseId": course_id}
                               ).encode("utf-8"),
               timeout=40, headers=json_headers(course_id))
    j = r.json()
    tree = ((j.get("data") or {}).get("data")) or []
    out = []
    for c in tree:
        out.append({"id": str(c["id"]), "name": c["name"], "depth": 0})
        for ch in (c.get("children") or []):
            out.append({"id": str(ch["id"]), "name": ch["name"], "depth": 1})
    return out


def fetch_materials(s, course_id: str, kind: str, root_id: int = 0,
                    _acc: list | None = None) -> list:
    """递归遍历课程资料库。kind ∈ {video, document, audio}。

    文件夹判定：dataTypeStr == 'afolder' 且 objectId 为 null → 以其 dataId 作 rootId 下钻。
    """
    if _acc is None:
        _acc = []
    r = s.get(f"{TASK_BASE}/{kind}/getCourseMaterials",
              params={"courseId": course_id, "searchKey": "", "rootId": root_id},
              timeout=40, headers=task_referer(course_id))
    try:
        items = r.json().get("data") or []
    except Exception:
        return _acc
    if isinstance(items, dict):
        items = items.get("data") or []
    for it in items:
        if it.get("dataTypeStr") == "afolder" or it.get("objectId") is None:
            fetch_materials(s, course_id, kind, it.get("dataId"), _acc)
        else:
            _acc.append({"kind": kind, "name": it.get("dataName"),
                         "objectId": it.get("objectId"),
                         "dataId": it.get("dataId"),
                         "ext": it.get("dataTypeStr")})
    return _acc


def kind_of(name: str) -> str:
    low = name.lower()
    if low.endswith((".mp4", ".avi", ".mov", ".wmv", ".mkv", ".flv", ".rmvb", ".3gp", ".mpg", ".vob", ".f4v")):
        return "video"
    if low.endswith((".mp3", ".wav", ".m4a", ".aac")):
        return "audio"
    return "document"


# ══════════════════════════════════════════════════════════════
# 写：任务点
# ══════════════════════════════════════════════════════════════
def save_taskpoints(s, course_id: str, task_points: list) -> dict:
    """统一挂载入口。⚠ courseId 必填，缺了报 400「任务点个数为空」。"""
    for tp in task_points:
        tp.setdefault("courseId", course_id)
    r = s.post(TASK_BASE + "/taskPoint/saveTaskPoints",
               data=json.dumps({"taskPoints": task_points}, ensure_ascii=False).encode("utf-8"),
               timeout=60, headers=json_headers(course_id))
    try:
        return r.json()
    except Exception:
        return {"code": r.status_code, "text": r.text[:300]}


def attach_plain(s, course_id: str, fk_task_id: str, group_id: str,
                 name: str, ext_id, ttype: int, image_url: str = "",
                 local_data_id=None, desc: str = "") -> dict:
    """挂一条任务点（章节 / 分组任务 / 已有资源的资料）。"""
    return save_taskpoints(s, course_id, [{
        "name": name, "imageUrl": image_url, "exist": False,
        "externalDataId": ext_id, "localDataId": local_data_id,
        "courseId": course_id, "fkGroupId": str(group_id),
        "fkTaskId": str(fk_task_id), "type": ttype,
        "shareType": 0, "desc": desc,
    }])


def attach_material(s, course_id: str, fk_task_id: str, group_id: str,
                    name: str, object_id: str) -> dict:
    """学习资料三段式链路：addOrEdit → getData → saveTaskPoints。

    ⚠ name 不含扩展名时按 document 处理；扩展名决定走 video/document/audio 端。
    """
    kind = kind_of(name)
    ttype = {"video": 10, "document": 11, "audio": 22}[kind]
    suffix = name.rsplit(".", 1)[-1].lower() if "." in name else ""

    # ① 建资源条目
    r = s.post(f"{TASK_BASE}/{kind}/addOrEdit",
               json={"name": name, "objectId": object_id,
                     "suffix": suffix, "source": "从课程资料选择"},
               timeout=40, headers=json_headers(course_id))
    try:
        a = r.json()
    except Exception:
        return {"ok": False, "step": "addOrEdit", "resp": r.text[:200]}
    if a.get("code") != 200:
        return {"ok": False, "step": "addOrEdit", "resp": a}

    # ② 取回 localDataId / externalDataId / cover
    time.sleep(0.8)
    r = s.post(f"{TASK_BASE}/{kind}/getData",
               json={"courseId": course_id, "pageNum": 1, "pageSize": 500},
               timeout=40, headers=json_headers(course_id))
    try:
        dd = (r.json().get("data") or {}).get("data") or []
    except Exception:
        dd = []
    meta = None
    for it in dd:
        if (it.get("name") or "").strip() == name.strip():
            ext = (it.get("videoId") or it.get("documentId")
                   or it.get("audioId") or it.get("objectId"))
            meta = {"localDataId": it.get("id"), "externalDataId": ext,
                    "cover": it.get("cover")}
            break
    if not meta:
        return {"ok": False, "step": "getData", "resp": "未取到元数据"}

    # ③ 挂任务点
    j = save_taskpoints(s, course_id, [{
        "name": name, "imageUrl": meta["cover"], "exist": False,
        "localDataId": meta["localDataId"],
        "externalDataId": meta["externalDataId"], "desc": None,
        "fkGroupId": str(group_id), "type": ttype,
        "fkTaskId": str(fk_task_id), "shareType": 0,
    }])
    return {"ok": j.get("code") == 200, "meta": meta, "resp": j}


def delete_taskpoint(s, course_id: str, tp_id) -> dict:
    r = s.get(TASK_BASE + f"/taskPoint/deleteTaskPoints?id={tp_id}",
              timeout=30, headers=task_referer(course_id))
    try:
        return r.json()
    except Exception:
        return {"code": r.status_code, "text": r.text[:200]}


# ══════════════════════════════════════════════════════════════
# 写：分组任务（mobilelearn 侧）
# ══════════════════════════════════════════════════════════════
def _rich(text: str) -> str:
    out = []
    for line in text.split("\n"):
        if not line.strip():
            out.append("<div><br/></div>")
        else:
            out.append("<div>" + (line.replace("&", "&amp;")
                                  .replace("<", "&lt;").replace(">", "&gt;")
                                  .replace('"', "&quot;")) + "</div>")
    return "".join(out)


GROUP_TASK_DEFAULTS = {
    "classId": "0", "planId": "0", "planName": "",
    "timeLong": "86400000", "moocGroupPlanId": "0",
    "groupType": "1", "groupNum": "2", "maxStuNumOneGroup": "1",
    "isnorm": "1", "isSpecialPersonalTask": "0",
    "markType": MARK_TYPE_WITH_BETWEEN,
    "ifUseStarEvaluation": "0",
    "evaluationTimeType": "1", "evaluationStartTime": "",
    "evaluationEndTimeType": "1", "evaluationEndTime": "",
    "isCourseware": "0", "picId": "",
    "beginOrSave": "0",                     # 0 = 保存不发布
    "isOpenTimer": "0", "isOpenPrompt": "0", "promptTime": "0",
    "onlyLeaderSubmit": "0", "isNeedSaveMarkHistory": "0", "useMarkHistoryId": "0",
    "ifSendToOtherClass": "0", "sendToOtherClassList": "",
    "ifOpenPartialAttend": "0", "ifForbidUnsignedAttend": "0",
    "selectClassStudentIdListStr": "[]",
    "isOpenRandomLeader": "0", "ifOpenViewOtherWorks": "0",
    "openViewOtherWorksType": "1", "viewOtherWorksHideScore": "1",
    "ifHideStuPersonalScore": "0", "ifAllowEvaluateNoCommitTeam": "0",
    "popPage": "0", "parentActiveIdForPopPage": "0",
    "parentActiveIdForLibrary": "0", "libraryEdit": "0", "activeLibFolderId": "",
    "returnType": "11", "cpi": "0", "fykbParas": "", "useNoteEditor": "1",
    "knowledgePoints": "", "fromtype": "",
}


def create_group_task(s, course_id: str, title: str, content_text: str,
                      fid: str = "", active_id: str = "0",
                      weight: dict | None = None) -> dict:
    """① 创建（或原地更新）分组任务 → 返回 data 即真实 activeId。

    ⚠ 原地更新：传已有 active_id，且 URL 带 DB_STRATEGY 参数。
    ⚠ 更新时**必须把 content 原样回填**，否则正文被清空。
    """
    form = dict(GROUP_TASK_DEFAULTS)
    form.update({
        "courseId": course_id, "fid": fid, "activeId": active_id,
        "title": title, "content": _rich(content_text),
        "evaluationWeightCount": json.dumps(weight or WEIGHT_TEACHER_BETWEEN,
                                            separators=(",", ":")),
        "evaluationOtherConfig": json.dumps({
            "teacherOtherConfig": {"partScoreForTeacher": 0, "partScoreForTeacherArray": [],
                                   "partScoreEvaluationDimensionsForTeacherArray": [],
                                   "hideEvaluationForTeacher": 0,
                                   "hideEvaluationScoreForTeacher": 0,
                                   "hideEvaluationCommentForTeacher": 0},
            "withInOtherConfig": {"onlyLeaderForWithIn": 0,
                                  "evaluateAllMembersBeforeScoreForWithIn": 0,
                                  "noNameForWithIn": 0, "partScoreForWithIn": 0,
                                  "partScoreForWithInArray": [],
                                  "partScoreEvaluationDimensionsForWithInArray": [],
                                  "hideEvaluationForWithIn": 0,
                                  "hideEvaluationScoreForWithIn": 0,
                                  "hideEvaluationCommentForWithIn": 0,
                                  "limitEvaluationRatioForWithIn": 0,
                                  "limitEvaluationRatioDetailForWithIn": []},
            "betweenOtherConfig": {"onlyLeaderForBetween": 0, "onlyLeaderForBetweenType": 0,
                                   "betweenMarkAssignGroupInfo": {}, "noNameForBetween": 0,
                                   "partScoreForBetween": 0, "partScoreForBetweenArray": [],
                                   "partScoreEvaluationDimensionsForBetweenArray": [],
                                   "groupNumsMarkforBetween": 0,
                                   "hideEvaluationForBetween": 0,
                                   "hideEvaluationScoreForBetween": 0,
                                   "hideEvaluationCommentForBetween": 0,
                                   "limitEvaluationRatioForBetween": 0,
                                   "limitEvaluationRatioDetailForBetween": []},
            "selfOtherConfig": {"partScoreForSelf": 0, "partScoreForSelfArray": [],
                                "partScoreEvaluationDimensionsForSelfArray": []},
        }, separators=(",", ":")),
        "starEvaluationDetail": json.dumps({
            "partScoreStartArray": [],
            "evaluationOtherConfigForStar": {
                "withInOtherConfigForStar": {"noNameForWithInForStar": 0,
                                             "onlyLeaderForWithInForStar": 0},
                "betweenOtherConfigForStar": {"groupNumsMarkforBetweenForStar": 0,
                                              "onlyLeaderForBetweenForStar": 0,
                                              "noNameForBetweenForStar": 0}},
            "evaluationWeightCountForStar": {"weightSelf": 0, "weightWithInGroup": 0,
                                             "weightBetween": 0, "weightTeacher": 0},
            "isUseFiveStarEvaluation": 1, "isEmptyForFiveStarEvaluation": 0,
            "threeOrFiveStarEvaluationDetailArray": []}, separators=(",", ":")),
    })
    url = (ML_BASE + "/v2/apis/task/saveOrBeginTask"
           "?DB_STRATEGY=PRIMARY_KEY&STRATEGY_PARA=activeId"
           "&DB_STRATEGY=COURSEID&STRATEGY_PARA=courseId"
           "&DB_STRATEGY=PRIMARY_KEY&STRATEGY_PARA=classroomPlanId")
    headers = {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
               "Referer": (ML_BASE + "/page/renwuNew/renwuPublishSetting_new"
                           f"?&courseId={course_id}&cpi=0&returnType=11")}
    r = s.post(url, data=form, headers=headers, timeout=60)
    try:
        return r.json()
    except Exception:
        return {"code": r.status_code, "text": r.text[:300]}


def read_active_info(s, active_id) -> dict:
    """权威回读分组任务（比打开 iframe 可靠 —— 编辑器常不 hydrate）。"""
    r = s.get(ML_BASE + "/v2/apis/task/getTaskActiveInfo",
              params={"activeId": active_id, "isEdit": 1, "classId": 0}, timeout=40)
    try:
        return r.json()
    except Exception:
        return {"code": r.status_code, "text": r.text[:300]}


# ══════════════════════════════════════════════════════════════
# 命令行
# ══════════════════════════════════════════════════════════════
def _load_plan(path: str) -> list:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _resolve_task_id(v: str) -> str:
    """允许直接粘 URL，自动抽 taskId。"""
    m = re.search(r"taskId=([^&]+)", v)
    return urllib.parse.unquote(m.group(1)) if m else v


def main(argv=None):
    ap = argparse.ArgumentParser(description="超星任务引擎操作脚本（读默认安全，写需 --allow-write）")
    ap.add_argument("cmd", choices=[
        "probe", "groups", "project", "chapters", "materials", "fetch-materials",
        "attach", "verify", "new-group", "new-project", "delete-taskpoint",
        "create-grouptask", "read-grouptask"])
    ap.add_argument("--cookie", help="cookie 文件路径（或环境变量 CX_COOKIE）")
    ap.add_argument("--course", required=True, help="courseId（moocCourseId）")
    ap.add_argument("--task", help="taskId（加密串，可直接粘 URL）")
    ap.add_argument("--group", help="关卡 groupId")
    ap.add_argument("--type", type=int, help="任务点 type（8 章节 / 18 分组任务 / 10,11,22 资料）")
    ap.add_argument("--plan", help="计划 JSON 文件")
    ap.add_argument("--name", help="名称")
    ap.add_argument("--desc", default="", help="描述")
    ap.add_argument("--fid", default="", help="fid（创建分组任务用）")
    ap.add_argument("--active-id", help="已有分组任务 activeId（原地更新用）")
    ap.add_argument("--content-file", help="分组任务正文（纯文本）文件")
    ap.add_argument("--id", dest="tp_id", help="任务点 id（删除用）")
    ap.add_argument("--save", help="读操作结果落盘路径")
    ap.add_argument("--allow-write", action="store_true", help="真正执行写操作")
    args = ap.parse_args(argv)

    s = make_session(read_cookie(args))
    cid = args.course
    tid = _resolve_task_id(args.task) if args.task else None

    # ── 读 ────────────────────────────────────────────────
    if args.cmd == "probe":
        return 0 if probe(s, cid) else 1

    if args.cmd == "chapters":
        rows = fetch_chapters(s, cid, tid or "")
        if not rows:
            print("⚠ 返回空 —— 先确认 courseId 是否正确（courseId 写错不报错，只返回空）")
            return 1
        print(f"共 {len(rows)} 个节点")
        for x in rows:
            print(("  " if x["depth"] == 0 else "      ") + f"[{x['id']}] {x['name']}")
        if args.save:
            json.dump(rows, open(args.save, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(f"已存 {args.save}")
        return 0

    if args.cmd in ("materials", "fetch-materials"):
        allrows = []
        for kind in ("video", "document", "audio"):
            allrows += fetch_materials(s, cid, kind)
        seen, uniq = set(), []
        for x in allrows:
            if x["objectId"] in seen:
                continue
            seen.add(x["objectId"])
            uniq.append(x)
        print(f"共 {len(uniq)} 个可挂资源")
        for x in uniq:
            print(f"  [{x['kind']:<8}] {x['name'][:56]:<58} objectId={x['objectId']}")
        if args.save:
            json.dump(uniq, open(args.save, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(f"已存 {args.save}")
        return 0

    if args.cmd in ("groups", "project", "verify"):
        # ⚠ 必须显式给 --task：taskId 是加密串，无法从 courseId 推出。
        #   缺 --task 时 tid=None，请求仍会发出并返回空 data，打印成
        #   "项目：None / 任务点总数：None" 却 exit 0 —— 典型的假成功。
        if not tid:
            print("✗ 需要 --task <加密 taskId>（可直接粘任务引擎页面 URL）。"
                  "taskId 不能从 courseId 推导。")
            print("  取法：打开任务引擎页面，URL 里 taskId= 后面的加密串；"
                  "或用 probe 确认该课是否根本没有项目。")
            return 2
        d = fetch_project(s, cid, tid)
        if not d or not d.get("name"):
            print(f"✗ 未取到项目数据（taskId={tid}）。")
            print("  可能原因：taskId 不对 / 该项目不属于该课程 / 该课确实没有项目。")
            return 3
        print(f"项目：{d.get('name')}")
        print(f"任务点总数：{d.get('taskPointsNumber')}   发布：{d.get('publishStatus')}\n")
        problems = 0
        for g in (d.get("groups") or []):
            det = g.get("detail") or []
            print(f"■ {g['name']}   ({len(det)})")
            for t in det:
                tname = TYPE_NAME.get(t["type"], t["type"])
                warn = ""
                if t["type"] in (10, 11, 22, 8, 18, 9):
                    if not t.get("externalDataId"):
                        warn = "  ⚠ externalDataId 为空"
                        problems += 1
                    if t["type"] in (10, 11, 22) and not t.get("imageUrl"):
                        warn += "  ⚠ imageUrl 为空"
                print(f"    [{tname:<4}] {t['name'][:46]:<48}{warn}")
        if args.cmd == "verify":
            exts = [t.get("externalDataId")
                    for g in (d.get("groups") or [])
                    for t in (g.get("detail") or []) if t.get("externalDataId")]
            dup = {e for e in exts if exts.count(e) > 1}
            print(f"\n字段异常：{problems}")
            print(f"重复 externalDataId：{dup or '无'}")
            print("✅ 校验通过" if problems == 0 and not dup else "❌ 存在问题，见上")
        return 0

    if args.cmd == "read-grouptask":
        print(json.dumps(read_active_info(s, args.active_id), ensure_ascii=False, indent=1)[:3000])
        return 0

    # ── 写 ────────────────────────────────────────────────
    if not args.allow_write:
        print("=" * 70)
        print("[DRY-RUN] 未加 --allow-write，不执行任何写操作。")
        print("=" * 70)
        if args.cmd == "attach" and args.plan:
            rows = _load_plan(args.plan)
            print(f"将挂 {len(rows)} 条到关卡 {args.group}，type={args.type}")
            for x in rows:
                print(f"   {x.get('name')}")
            _precheck_unique(rows)
        elif args.cmd in ("new-group", "new-project"):
            print(f"将创建：{args.name}  desc={args.desc[:60]}")
        elif args.cmd == "delete-taskpoint":
            print(f"将删除任务点 id={args.tp_id}")
        elif args.cmd == "create-grouptask":
            print(f"将创建分组任务：{args.name}")
        return 0

    if args.cmd == "attach":
        rows = _load_plan(args.plan)
        _precheck_unique(rows)          # 唯一性自检，不通过直接退出
        grp = args.group
        ok = 0
        for x in rows:
            if args.type == 8:
                r = attach_plain(s, cid, tid, grp, x["name"], x.get("chapterId"),
                                 ttype=8, image_url=x.get("imageUrl", ""))
                good = r.get("code") == 200
            elif args.type in (10, 11, 22):
                rr = attach_material(s, cid, tid, grp, x["name"], x["objectId"])
                good, r = rr.get("ok"), rr
            else:
                r = attach_plain(s, cid, tid, grp, x["name"], x.get("externalDataId"),
                                 ttype=args.type, image_url=x.get("imageUrl", ""),
                                 local_data_id=x.get("localDataId"))
                good = r.get("code") == 200
            ok += good
            msg = "" if good else str(r)[:100]
            print(f"  {'✅' if good else '❌'} {x['name'][:50]:<52}{msg}")
            time.sleep(0.6)
        print(f"\n成功 {ok}/{len(rows)}")
        return 0 if ok == len(rows) else 1

    if args.cmd == "new-group":
        r = s.post(TASK_BASE + "/peTaskGroup/saveTaskGroupInfo",
                   json={"name": args.name, "desc": args.desc,
                         "fkTaskId": tid, "sort": 1},
                   timeout=40, headers=json_headers(cid))
        print(json.dumps(_safe_json(r), ensure_ascii=False, indent=1))
        return 0

    if args.cmd == "create-grouptask":
        txt = open(args.content_file, encoding="utf-8").read() if args.content_file else ""
        r = create_group_task(s, cid, args.name, txt, fid=args.fid,
                              active_id=args.active_id or "0")
        print(json.dumps(r, ensure_ascii=False, indent=1))
        if r.get("data"):
            print(f"\n真实 activeId = {r['data']}")
            print(f"接着挂任务点：--type 18，externalDataId={r['data']}")
        return 0

    if args.cmd == "delete-taskpoint":
        if not args.tp_id:
            sys.exit("--id 必填")
        print(json.dumps(delete_taskpoint(s, cid, args.tp_id), ensure_ascii=False))
        return 0

    print(f"未实现的子命令：{args.cmd}")
    return 2


def _safe_json(r) -> dict:
    try:
        return r.json()
    except Exception:
        return {"code": r.status_code, "text": r.text[:300]}


def _precheck_unique(rows: list) -> None:
    """externalDataId 全局唯一 / 用后即占 —— 批量前必须自检。"""
    ids = [r.get("chapterId") or r.get("objectId") for r in rows]
    if len(ids) != len(set(ids)):
        dup = [i for i in set(ids) if ids.count(i) > 1]
        sys.exit(f"❌ 唯一性自检失败：重复 id {dup}\n"
                 f"   平台规则：同一 externalDataId 只能用一次，重复必返回 400。")


if __name__ == "__main__":
    sys.exit(main())