#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""超星平台扩展模块读端：教案 / 题库 / 考试 / 通知 / 下载中心 / 学情统计。

这些模块都挂在课程首页「常用应用」里，入口 URL 由
cx_apps.py 的 aiWorkBenchAgent 配置下发。本脚本把它们的数据读端统一起来。

模块要点（实测）：
1) **教案** mobilelearn /v2/apis/activePlan/*
   ⚠ 必须带 `DB_STRATEGY` + `STRATEGY_PARA` 两个路由参数，否则 tengine 直接 500！
       DB_STRATEGY=COURSEID & STRATEGY_PARA=courseId
   列表：getTeachingPlanList（返回 data.list / totalCount）
2) **题库** mooc2-ans /mooc2-ans/qbank/search  → JSON（total / questionBankRelationList）
   题目类型：get-qtype（HTML 片段）；标签：question-label/list（JSON）
3) **考试** mooc2-ans /mooc2-ans/exam/test  → 服务端渲染 HTML（无行时显示「暂无考试」）
   文件夹：exam/getfolderlist → JSON（[] = 无文件夹）
4) **通知** notice.chaoxing.com/pc/course/notice/myNoticeList → SPA 壳，数据走内嵌 JS
5) **学情统计** stat2-ans.chaoxing.com/stat2/study-ai/index → SPA 壳

用法：
  python cx_modules.py --cookie <f> -c <courseId> --clazzid <classId> [--cpi X] plan [--all]
  python cx_modules.py ... qbank [--page 1] [--size 20] [--kw 关键词] [--save f.json]
  python cx_modules.py ... exam [--save f.json]
  python cx_modules.py ... probe          # 概览：各模块是否可用 + 条数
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
MOOC2 = "https://mooc2-ans.chaoxing.com"
MOBILE = "https://mobilelearn.chaoxing.com"
MOOC1 = "https://mooc1.chaoxing.com"


def read_cookie(args) -> str:
    path = args.cookie or os.environ.get("CX_COOKIE") or "cx_cookie.txt"
    if not os.path.exists(path):
        sys.exit(f"cookie 文件不存在：{path}")
    return open(path, encoding="utf-8").read()


def sess(cookie: str, ref: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({"Cookie": cookie.strip(), "User-Agent": UA, "Referer": ref,
                      "X-Requested-With": "XMLHttpRequest"})
    return s


def discover_enc(cookie: str, course_id: str, clazz_id: str, cpi: str) -> str:
    s = sess(cookie, f"{MOOC2}/")
    try:
        r = s.post(f"{MOOC2}/course-ans/ai/aiWorkBenchAgent",
                   data={"courseId": course_id, "clazzId": clazz_id, "cpi": cpi,
                         "queryType": 1, "dataMode": 1, "needFavorite": "true",
                         "ut": "t", "classifyId": "", "kw": "", "version": "v4"},
                   timeout=40)
        for a in ((r.json().get("data") or {}).get("aiWorkBenchAppList") or []):
            u = a.get("visitUrl") or ""
            m = re.search(r"[?&]enc=([0-9a-f]{32})", u)
            if m:
                return m.group(1)
    except Exception:
        pass
    return ""


# ────────────────────────── 教案 ──────────────────────────
def plan_params(args) -> dict:
    """教案接口的路由参数：漏掉 DB_STRATEGY/STRATEGY_PARA 会 500。"""
    return {"DB_STRATEGY": "COURSEID", "STRATEGY_PARA": "courseId",
            "courseId": args.courseid, "classId": args.clazzid,
            "cpi": args.cpi, "ut": "t", "fid": args.fid}


def cmd_plan(args) -> int:
    s = sess(read_cookie(args), f"{MOBILE}/page/ppt/teachingPlanList")
    p = {**plan_params(args), "page": 1, "pageSize": args.size,
         "parentFolderId": 0, "keyWord": args.kw, "search": 1 if args.kw else 0,
         "createUid": "", "orderByCreateTime": ""}
    r = s.get(f"{MOBILE}/v2/apis/activePlan/getTeachingPlanList", params=p, timeout=40)
    try:
        j = r.json()
    except Exception:
        print(f"✗ 非 JSON（HTTP {r.status_code}）：{r.text[:200]}")
        return 5
    if j.get("result") != 1:
        print(f"✗ 接口失败：{j.get('errorMsg') or j.get('msg')}")
        return 5
    d = j.get("data") or {}
    rows = d.get("list") or []
    print(f"教案总数={d.get('totalCount')}  本页={len(rows)}")
    if not rows:
        print("  （该课程暂无教案）")
    for x in rows:
        print(f"  [aid={x.get('aid')}] {x.get('title')}  ({x.get('suffix')}, "
              f"{x.get('size')} B) 更新={x.get('updateTime')} 创建={x.get('createName')}")
    if args.save:
        json.dump(j, open(args.save, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("saved:", args.save)
    return 0


# ────────────────────────── 题库 ──────────────────────────
def cmd_qbank(args) -> int:
    enc = args.enc or discover_enc(read_cookie(args), args.courseid, args.clazzid, args.cpi)
    s = sess(read_cookie(args), f"{MOOC2}/mooc2-ans/qbank/questionlist")
    p = {"courseid": args.courseid, "clazzid": args.clazzid, "cpi": args.cpi,
         "ut": "t", "page": args.page, "pageSize": args.size}
    if enc:
        p["enc"] = enc
    if args.kw:
        p["searchContent"] = args.kw
    r = s.get(f"{MOOC2}/mooc2-ans/qbank/search", params=p, timeout=40)
    try:
        j = r.json()
    except Exception:
        print(f"✗ 非 JSON（HTTP {r.status_code}）：{r.text[:200]}")
        return 5
    total = j.get("total")
    pi = j.get("pageInfo") or {}
    rows = (j.get("questionBankRelationList") or j.get("list")
            or j.get("data") or [])
    print(f"题库题数={total}  总页={(pi or {}).get('totalPage')}  本页={len(rows)}")
    for q in rows[:args.size]:
        # 题干在嵌套的 questionBank.content（HTML），类型在 questionBank.courseQuestionTypeName
        qb = q.get("questionBank") or q
        stem = (qb.get("content") or q.get("content")
                or q.get("questionContent") or q.get("title") or "")
        stem = re.sub(r"<[^>]+>", "", str(stem)).replace("\xa0", " ").strip()[:60]
        qtype = (qb.get("courseQuestionTypeName") or q.get("qtype")
                 or q.get("type") or "")
        qid = qb.get("id") or q.get("id")
        dirname = q.get("dirName") or ""
        print(f"  [{qid}] {qtype} | {stem}   (目录:{dirname})")
    if args.save:
        json.dump(j, open(args.save, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("saved:", args.save)
    return 0


# ────────────────────────── 考试 ──────────────────────────
def cmd_exam(args) -> int:
    enc = args.enc or discover_enc(read_cookie(args), args.courseid, args.clazzid, args.cpi)
    s = sess(read_cookie(args), f"{MOOC2}/mooc2-ans/exam/test")
    p = {"courseid": args.courseid, "clazzid": args.clazzid, "cpi": args.cpi, "ut": "t"}
    if enc:
        p["enc"] = enc
    r = s.get(f"{MOOC2}/mooc2-ans/exam/test", params=p, timeout=40)
    r.encoding = "utf-8"
    html = r.text
    if "温馨提示" in html:
        print("✗ 考试页返回「温馨提示」占位页")
        return 4
    # 文件夹 JSON
    rf = s.get(f"{MOOC2}/mooc2-ans/exam/getfolderlist", params=p, timeout=30)
    try:
        folders = rf.json()
    except Exception:
        folders = []
    print(f"考试文件夹={len(folders) if isinstance(folders, list) else '?'}")
    for f_ in (folders if isinstance(folders, list) else []):
        print(f"  [dir] {f_.get('name') or f_.get('dirname')}")
    # 试卷行：<li id="test<号>"> 或 暂无考试
    papers = re.findall(r'<li[^>]*id="test(\d+)"(.*?)</li>', html, re.S)
    if not papers and "暂无考试" in html:
        print("试卷数=0（页面显示「暂无考试」）")
    else:
        print(f"试卷数={len(papers)}")
        for pid, blk in papers:
            ttl = re.search(r"title=['\"]([^'\"]+)", blk)
            print(f"  [{pid}] {ttl.group(1) if ttl else ''}")
    if args.save:
        open(args.save, "w", encoding="utf-8").write(html)
        print("saved HTML:", args.save)
    return 0


# ────────────────────────── 通知 ──────────────────────────
NOTICE = "https://notice.chaoxing.com"


def cmd_notice(args) -> int:
    """「通知」模块（notice.chaoxing.com 独立域）。

    ⚠ 列表端点 kebab 写成 getNoticeList，**删除端点拼写是 delNoitce（平台笔误，照抄）**。
    ⚠ 无通知时响应只有 {"status":true}，没有 list/datas 字段——这是「0 条」，不是出错。
    """
    s = sess(read_cookie(args), f"{NOTICE}/pc/course/notice/myNoticeList")
    data = {"courseId": args.courseid, "clazzId": args.clazzid,
            "cpi": args.cpi, "page": args.page, "pageSize": args.size}
    r = s.post(f"{NOTICE}/pc/course/notice/getNoticeList", data=data, timeout=40)
    try:
        j = r.json()
    except Exception:
        print(f"✗ 非 JSON（HTTP {r.status_code}）：{r.text[:200]}")
        return 5
    if not j.get("status"):
        print(f"✗ 接口失败：{j.get('msg')}")
        return 5
    rows = (j.get("list") or j.get("datas") or j.get("data")
            or j.get("noticeList") or [])
    if isinstance(rows, dict):
        rows = rows.get("list") or []
    print(f"通知数={len(rows)}（响应仅 status=true 即 0 条）")
    for x in rows:
        print(f"  [{x.get('noticeId') or x.get('id')}] {x.get('title')}  "
              f"发布={x.get('createName') or x.get('createUserName')}")
    if args.save:
        json.dump(j, open(args.save, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("saved:", args.save)
    return 0


# ────────────────────────── 概览 ──────────────────────────
def cmd_probe(args) -> int:
    cookie = read_cookie(args)
    enc = discover_enc(cookie, args.courseid, args.clazzid, args.cpi)
    print(f"courseId={args.courseid} clazzId={args.clazzid} cpi={args.cpi} enc={enc or '(无)'}")
    checks = []

    # 教案
    s = sess(cookie, f"{MOBILE}/page/ppt/teachingPlanList")
    p = {**plan_params(args), "page": 1, "pageSize": 1, "parentFolderId": 0,
         "keyWord": "", "search": 0, "createUid": "", "orderByCreateTime": ""}
    r = s.get(f"{MOBILE}/v2/apis/activePlan/getTeachingPlanList", params=p, timeout=30)
    try:
        j = r.json()
        checks.append(("教案 getTeachingPlanList", r.status_code,
                       f"totalCount={(j.get('data') or {}).get('totalCount')}"))
    except Exception:
        checks.append(("教案 getTeachingPlanList", r.status_code, "非JSON"))

    # 题库
    s2 = sess(cookie, f"{MOOC2}/mooc2-ans/qbank/questionlist")
    p2 = {"courseid": args.courseid, "clazzid": args.clazzid, "cpi": args.cpi,
          "ut": "t", "page": 1, "pageSize": 1}
    if enc:
        p2["enc"] = enc
    r2 = s2.get(f"{MOOC2}/mooc2-ans/qbank/search", params=p2, timeout=30)
    try:
        checks.append(("题库 qbank/search", r2.status_code, f"total={r2.json().get('total')}"))
    except Exception:
        checks.append(("题库 qbank/search", r2.status_code, "非JSON"))

    # 考试
    r3 = s2.get(f"{MOOC2}/mooc2-ans/exam/test", params=p2, timeout=30)
    r3.encoding = "utf-8"
    ok3 = "温馨提示" not in r3.text
    checks.append(("考试 exam/test", r3.status_code,
                   "可用" if ok3 else "温馨提示占位页"))

    # 作业
    s4 = sess(cookie, f"{MOOC2}/mooc2-ans/work/list")
    p4 = {"courseid": args.courseid, "clazzid": args.clazzid, "cpi": args.cpi, "ut": "t"}
    if enc:
        p4["enc"] = enc
    r4 = s4.get(f"{MOOC2}/mooc2-ans/work/list", params=p4, timeout=30)
    r4.encoding = "utf-8"
    rs = re.search(r"recordSize\s*=\s*(\d+)", r4.text)
    checks.append(("作业 work/list", r4.status_code,
                   f"recordSize={rs.group(1) if rs else '?'}"
                   if "温馨提示" not in r4.text else "温馨提示占位页"))

    print(f"\n{'模块':<26}{'HTTP':<6}结果")
    for a, b, c in checks:
        print(f"{a:<26}{b:<6}{c}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="超星扩展模块读端")
    ap.add_argument("--cookie")
    ap.add_argument("-c", "--courseid", default=os.environ.get("CX_COURSEID", ""))
    ap.add_argument("--clazzid", default=os.environ.get("CX_CLAZZID", ""))
    ap.add_argument("--cpi", default=os.environ.get("CX_CPI", ""))
    ap.add_argument("--fid", default=os.environ.get("CX_FID", "2275"))
    ap.add_argument("--enc", default="")
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--size", type=int, default=20)
    ap.add_argument("--kw", default="")
    ap.add_argument("--save", default="")
    ap.add_argument("cmd", choices=["probe", "plan", "qbank", "exam", "notice"])
    args = ap.parse_args()
    if not (args.courseid and args.clazzid):
        sys.exit("需要 -c <courseId> 与 --clazzid <classId>")
    return {"probe": cmd_probe, "plan": cmd_plan, "qbank": cmd_qbank,
            "exam": cmd_exam, "notice": cmd_notice}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())