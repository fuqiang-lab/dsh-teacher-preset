#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""超星「讨论」模块（课程首页 常用应用 → 讨论）读端。

背景：失效端点
  GET mooc1.chaoxing.com/mooc-ans/bbscircle/grouptopic
返回 820 字节「温馨提示」占位页（错误码 3004 / no permission）。
讨论现位于独立域 **groupweb.chaoxing.com**：
  页面  GET /course/topic/topicList?courseid&clazzid&cpi&bbsid=<circle bbsid>&showAIEnc&supportAI
  列表  GET /course/topic/{bbsid}/getTopicList?folder_uuid&page&pageSize&kw&courseId&isSetTop&lastAuxValue
  置顶  GET /course/topic/{bbsid}/getTopTopicList?...
  计数  GET /course/topic/getTopicCountByTags?courseId&bbsid&tags
  回复  GET /pc/invitation/getReplyList?bbsid&uuid&courseId&classId&cpi&pageSize&lastValue
  班级  GET /course/topic/getCourseList?isOnlyGetCurrentTeacher&courseId&isLearnSilver
  发帖  POST /pc/topic/{bbsid}/addTopic?uuid=<uuid>   （写端，本脚本不实现）

⚠ 注意：getTopicList 的返回**没有 `datas` 字段时表示 0 话题**。
  返回顶层 status/poff/folder_list/circle/member/userAuth，话题数组键名随版本变动，
  本脚本按 datas / topicList / topic_list 依次探测，取第一个 list。

用法：
  python cx_discuss.py --cookie <f> -c <courseId> --clazzid <classId> [--cpi X] discover
  python cx_discuss.py --cookie <f> -c <courseId> --clazzid <classId> list [--page 1] [--kw X]
  python cx_discuss.py --cookie <f> -c <courseId> --clazzid <classId> replies --uuid <topicUuid>
  python cx_discuss.py --cookie <f> -c <courseId> --clazzid <classId> students [out.json]

`discover` 从课程页「常用应用」配置取 bbsid（推荐先跑一次）。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys

import requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36 Edg/154.0.0.0")
GROUPWEB = "https://groupweb.chaoxing.com"
MOOC1 = "https://mooc1.chaoxing.com"
MOOC2 = "https://mooc2-ans.chaoxing.com"
TOPIC_KEYS = ("datas", "topicList", "topic_list", "list")


def make_session(cookie: str, referer: str = GROUPWEB + "/") -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "Cookie": cookie.strip(),
        "User-Agent": UA,
        "Referer": referer,
        "X-Requested-With": "XMLHttpRequest",
    })
    return s


def read_cookie(args) -> str:
    path = args.cookie or os.environ.get("CX_COOKIE") or "cx_cookie.txt"
    if not os.path.exists(path):
        sys.exit(f"cookie 文件不存在：{path}")
    return open(path, encoding="utf-8").read()


def discover_bbsid(s, course_id: str, clazz_id: str, cpi: str) -> dict:
    """取 bbsid / showAIEnc。

    首选首页「常用应用」配置接口（course-ans/ai/aiWorkBenchAgent），
    它直接下发了讨论模块的完整 visitUrl；课程外壳页不内嵌该链接。
    """
    d = {}
    try:
        aps = s.post(f"{MOOC2}/course-ans/ai/aiWorkBenchAgent",
                     data={"courseId": course_id, "clazzId": clazz_id, "cpi": cpi,
                           "queryType": 1, "dataMode": 1, "needFavorite": "true",
                           "ut": "t", "classifyId": "", "kw": "", "version": "v4"},
                     timeout=40)
        j = aps.json()
        for a in ((j.get("data") or {}).get("aiWorkBenchAppList") or []):
            if a.get("name") == "讨论":
                u = a.get("visitUrl") or ""
                mb = re.search(r"bbsid=([0-9a-f]{32})", u)
                me = re.search(r"showAIEnc=([0-9a-f]{32})", u)
                if mb:
                    d["bbsid"] = mb.group(1)
                if me:
                    d["showAIEnc"] = me.group(1)
                d["visitUrl"] = u
                break
    except Exception:
        pass
    if d.get("bbsid"):
        return d
    # 回退：课程外壳页
    r = s.get(f"{MOOC1}/mycourse/teachercourse",
              params={"moocId": course_id, "clazzid": clazz_id, "ut": "t", "cpi": cpi},
              timeout=40)
    r.encoding = "utf-8"
    m = re.search(r"topicList\?[^\"']*?bbsid=([0-9a-f]{32})", r.text)
    if m:
        d["bbsid"] = m.group(1)
    m2 = re.search(r"showAIEnc=([0-9a-f]{32})", r.text)
    if m2:
        d["showAIEnc"] = m2.group(1)
    return d


def _json(r, what: str):
    try:
        return r.json()
    except Exception:
        print(f"✗ {what} 非 JSON（HTTP {r.status_code}）：{r.text[:200]}")
        return None


def pick_topics(j: dict) -> list:
    for k in TOPIC_KEYS:
        v = j.get(k)
        if isinstance(v, list):
            return v
    return []


def cmd_discover(s, args) -> int:
    d = discover_bbsid(s, args.courseid, args.clazzid, args.cpi)
    print(f"bbsid={d.get('bbsid')}  showAIEnc={d.get('showAIEnc')}")
    if not d.get("bbsid"):
        print("⚠ 未在课程页找到讨论入口（可能该课未开启讨论模块）")
        return 4
    # 校验：取计数
    r = s.get(f"{GROUPWEB}/course/topic/getTopicCountByTags",
              params={"courseId": args.courseid, "bbsid": d["bbsid"],
                      "tags": f"courseId{args.courseid}"}, timeout=30)
    j = _json(r, "getTopicCountByTags") or {}
    print(f"[计数] {j.get('data')}")
    return 0


def cmd_list(s, args) -> int:
    bbsid = args.bbsid
    if not bbsid:
        bbsid = discover_bbsid(s, args.courseid, args.clazzid, args.cpi).get("bbsid", "")
    if not bbsid:
        print("✗ 缺少 bbsid（用 --bbsid 指定，或先跑 discover）")
        return 4
    params = {"folder_uuid": "", "page": args.page, "pageSize": args.page_size,
              "kw": args.kw, "courseId": args.courseid, "isSetTop": "",
              "lastAuxValue": ""}
    r = s.get(f"{GROUPWEB}/course/topic/{bbsid}/getTopicList", params=params, timeout=40)
    j = _json(r, "getTopicList")
    if not j:
        return 5
    if not j.get("status"):
        print(f"✗ status=false（可能 bbsid/courseId 不匹配）")
        return 5
    topics = pick_topics(j)
    cnt = (j.get("circle") or {}).get("topic_Count")
    print(f"bbsid={bbsid}  话题数={len(topics)}  circle.topic_Count={cnt}")
    for t in topics:
        title = t.get("title") or t.get("content", "")[:40]
        print(f"  [{t.get('topicId') or t.get('id')}] {title}")
        print(f"      uuid={t.get('uuid')} 作者={t.get('createrName')} "
              f"回复={t.get('replyCount')} 置顶={t.get('isSetTop')}")
    if not topics:
        print("  （该课程暂无话题）")
    if args.save:
        with open(args.save, "w", encoding="utf-8") as f:
            json.dump(j, f, ensure_ascii=False, indent=1)
        print("saved:", args.save)
    return 0


def cmd_replies(s, args) -> int:
    bbsid = args.bbsid
    if not bbsid:
        bbsid = discover_bbsid(s, args.courseid, args.clazzid, args.cpi).get("bbsid", "")
    if not (bbsid and args.uuid):
        print("✗ 需要 --uuid（话题 uuid）与 bbsid")
        return 4
    params = {"bbsid": bbsid, "uuid": args.uuid, "courseId": args.courseid,
              "classId": args.clazzid, "cpi": args.cpi,
              "pageSize": args.page_size, "lastValue": ""}
    r = s.get(f"{GROUPWEB}/pc/invitation/getReplyList", params=params, timeout=40)
    j = _json(r, "getReplyList")
    if not j:
        return 5
    if not j.get("status"):
        print(f"✗ {j.get('msg')}")
        return 5
    rows = j.get("datas") or []
    print(f"回复数={len(rows)}")
    for x in rows:
        print(f"  {x.get('creater_name')}(puid={x.get('creatPuid')}): "
              f"{(x.get('content') or '')[:80]}")
    if args.save:
        with open(args.save, "w", encoding="utf-8") as f:
            json.dump(j, f, ensure_ascii=False, indent=1)
        print("saved:", args.save)
    return 0


def cmd_students(s, args) -> int:
    """聚合「在讨论区发言过的学生」——名单接口被关时的替代来源。"""
    bbsid = args.bbsid
    if not bbsid:
        bbsid = discover_bbsid(s, args.courseid, args.clazzid, args.cpi).get("bbsid", "")
    if not bbsid:
        print("✗ 缺少 bbsid")
        return 4
    r = s.get(f"{GROUPWEB}/course/topic/{bbsid}/getTopicList",
              params={"folder_uuid": "", "page": 1, "pageSize": 200, "kw": "",
                      "courseId": args.courseid, "isSetTop": "", "lastAuxValue": ""},
              timeout=40)
    j = _json(r, "getTopicList")
    if not j:
        return 5
    topics = pick_topics(j)
    people: dict[str, dict] = {}
    for t in topics:
        uuid = t.get("uuid")
        if not uuid:
            continue
        rr = s.get(f"{GROUPWEB}/pc/invitation/getReplyList",
                   params={"bbsid": bbsid, "uuid": uuid, "courseId": args.courseid,
                           "classId": args.clazzid, "cpi": args.cpi,
                           "pageSize": 200, "lastValue": ""}, timeout=40)
        jj = rr.json() if rr.headers.get("Content-Type", "").startswith("application/json") else {}
        for x in (jj.get("datas") or []):
            puid = str(x.get("creatPuid") or "")
            if not puid:
                continue
            rec = people.setdefault(puid, {
                "puid": puid, "name": x.get("creater_name"), "replyCount": 0,
                "topicCount": 0, "_topics": set()})
            rec["replyCount"] += 1
            rec["_topics"].add(uuid)
    out = []
    for rec in people.values():
        rec["topicCount"] = len(rec.pop("_topics"))
        out.append(rec)
    out.sort(key=lambda x: (-x["replyCount"], x["name"] or ""))
    print(f"发言学生数={len(out)}（覆盖话题 {len(topics)} 个）")
    for p in out:
        print(f"  {p['name']}(puid={p['puid']}) 回复={p['replyCount']} 参与话题={p['topicCount']}")
    if args.save:
        with open(args.save, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print("saved:", args.save)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="超星讨论模块读端（groupweb 域）")
    ap.add_argument("--cookie")
    ap.add_argument("-c", "--courseid")
    ap.add_argument("--clazzid")
    ap.add_argument("--cpi", default=os.environ.get("CX_CPI", ""))
    ap.add_argument("--bbsid", default="")
    ap.add_argument("--uuid", default="")
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--page-size", type=int, default=20)
    ap.add_argument("--kw", default="")
    ap.add_argument("--save", default="")
    ap.add_argument("cmd", choices=["discover", "list", "replies", "students"])
    args = ap.parse_args()

    s = make_session(read_cookie(args))
    args.courseid = args.courseid or os.environ.get("CX_COURSEID", "")
    args.clazzid = args.clazzid or os.environ.get("CX_CLAZZID", "")
    if not args.courseid:
        sys.exit("需要 -c <courseId>")

    return {"discover": cmd_discover, "list": cmd_list,
            "replies": cmd_replies, "students": cmd_students}[args.cmd](s, args)


if __name__ == "__main__":
    raise SystemExit(main())