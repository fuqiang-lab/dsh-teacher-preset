#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""超星「作业」模块（课程首页 常用应用 → 作业）读端。

背景：失效端点
  GET mooc1.chaoxing.com/mooc-ans/work/getAllWork
返回 820 字节「温馨提示」占位页（错误码 3004 / no permission）。
现用入口为：
  GET mooc2-ans.chaoxing.com/mooc2-ans/work/list?courseid&clazzid&cpi&enc&ut

作业列表是**服务端渲染的 HTML**，本脚本解析 <li id="work<id>"> 块：
  - 作业 id（work, 例 134024709）
  - 名称（h2.list_li_tit 的 onclick 里带 activeId）
  - 类型：onclick 含 toViewGroupActive → 分组任务(activeType=35)；否则为普通作业
  - 时间、已交/未交/待批数量

用法：
  python cx_work.py --cookie <f> -c <courseId> --clazzid <classId> list [--enc <enc>]
  python cx_work.py --cookie <f> -c <courseId> --clazzid <classId> detail --work <workId>
  python cx_work.py --cookie <f> -c <courseId> --clazzid <classId> groups --active <activeId>
  python cx_work.py --cookie <f> probe

enc 留空时会从教师课程页「常用应用」配置接口自动抓取。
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
MOOC1 = "https://mooc1.chaoxing.com"
MOBILE = "https://mobilelearn.chaoxing.com"


def make_session(cookie: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "Cookie": cookie.strip(),
        "User-Agent": UA,
        "X-Requested-With": "XMLHttpRequest",
    })
    return s


def read_cookie(args) -> str:
    path = args.cookie or os.environ.get("CX_COOKIE") or "cx_cookie.txt"
    if not os.path.exists(path):
        sys.exit(f"cookie 文件不存在：{path}\n（用 --cookie 指定，或设环境变量 CX_COOKIE）")
    return open(path, encoding="utf-8").read()


def discover_enc(s, course_id: str, clazz_id: str, cpi: str) -> str:
    """从教师课程页的「常用应用」配置里取作业模块的 enc。"""
    r = s.get(f"{MOOC1}/mycourse/teachercourse",
              params={"moocId": course_id, "clazzid": clazz_id, "ut": "t", "cpi": cpi},
              timeout=40, headers={"Referer": "https://i.chaoxing.com/"})
    r.encoding = "utf-8"
    m = re.search(r"work/list\?[^\"']*?enc=([0-9a-f]{32})", r.text)
    if m:
        return m.group(1)
    # 回退：任何 32 位 hex enc
    cand = re.findall(r"enc=([0-9a-f]{32})", r.text)
    return cand[0] if cand else ""


def fetch_work_list(s, course_id: str, clazz_id: str, cpi: str, enc: str) -> str:
    params = {"courseid": course_id, "clazzid": clazz_id, "cpi": cpi, "ut": "t"}
    if enc:
        params["enc"] = enc
    r = s.get(f"{MOOC2}/mooc2-ans/work/list", params=params, timeout=40,
              headers={"Referer": f"{MOOC2}/mooc2-ans/work/list"})
    r.encoding = "utf-8"
    return r.text


def parse_work_list(html: str) -> list[dict]:
    """解析作业列表 HTML → 作业记录。"""
    out = []
    # 每份作业一个 <li id="work<id>">
    for m in re.finditer(r'<li\s+id="work(\d+)"(.*?)</li>', html, re.S):
        wid, block = m.group(1), m.group(2)

        ttl = re.search(r'class="list_li_tit[^"]*"[^>]*onclick="([^"]*)"[^>]*>(.*?)</h2>',
                        block, re.S)
        onclick = ttl.group(1) if ttl else ""
        name = re.sub(r"<[^>]+>", "", ttl.group(2)).strip() if ttl else ""

        is_group = "toViewGroupActive" in onclick or "toEditGroupActive" in onclick
        active_id = ""
        am = re.search(r"to(?:View|Edit)GroupActive\('(\d+)',\s*'(\d+)'\)", onclick)
        if am:
            active_id = am.group(2)

        cls = re.search(r'<div class="list_class[^"]*"[^>]*title="([^"]*)"', block)
        tm = re.search(r"作答时间：([^<]*)", block)
        # 计数块形如：<em class="fs28" ...>48</em>待批 <span>48 已交</span> <span>3 未交</span>
        # 标签间可能有任意空白/换行，故按“数字+标签”逐个取，不依赖相邻结构。
        pending = re.search(r'<em[^>]*class="[^"]*fs28[^"]*"[^>]*>\s*(\d+)\s*</em>\s*待批', block)
        submitted = re.search(r"(\d+)\s*已交", block)
        unsubmitted = re.search(r"(\d+)\s*未交", block)
        cnt = (pending, submitted, unsubmitted)
        del_m = re.search(r"updateWorkActive\('(\d+)',\s*'(\d+)',\s*'(\d+)'", block)
        out.append({
            "workId": wid,
            "name": name,
            "type": "分组任务" if is_group else "普通作业",
            "activeId": active_id,
            "className": cls.group(1) if cls else "",
            "timeRange": tm.group(1).strip() if tm else "",
            "pending": int(cnt[0].group(1)) if cnt[0] else None,
            "submitted": int(cnt[1].group(1)) if cnt[1] else None,
            "unsubmitted": int(cnt[2].group(1)) if cnt[2] else None,
            "groupId": del_m.group(3) if del_m else "",
        })
    return out


def cmd_probe(s, args) -> int:
    r = s.get("https://zz.chaoxing.com/", timeout=30, headers={"Referer": "https://i.chaoxing.com/"})
    ok = bool(re.search(r"var isLogin = true;", r.text))
    print(f"[登录态] isLogin={ok} (HTTP {r.status_code})")
    if not ok:
        return 3
    enc = args.enc or discover_enc(s, args.courseid, args.clazzid, args.cpi)
    html = fetch_work_list(s, args.courseid, args.clazzid, args.cpi, enc)
    print(f"[作业页] {len(html)} B, enc={enc or '(未取到)'}")
    if "温馨提示" in html:
        print("⚠ 仍是「温馨提示」占位页，检查 cpi/enc/班级")
        return 4
    rs = re.search(r"recordSize\s*=\s*(\d+)", html)
    print(f"[recordSize] {rs.group(1) if rs else '?'}")
    return 0


def cmd_list(s, args) -> int:
    enc = args.enc or discover_enc(s, args.courseid, args.clazzid, args.cpi)
    html = fetch_work_list(s, args.courseid, args.clazzid, args.cpi, enc)
    if "温馨提示" in html:
        print("✗ 作业列表返回「温馨提示」占位页（鉴权/参数问题）。"
              "确认 cpi 与 clazzid 属于同一课程、cookie 为教师身份。")
        return 4
    works = parse_work_list(html)
    if not works:
        print("共 0 条作业")
        return 0
    for w in works:
        extra = ""
        if w["type"] == "分组任务":
            extra = f" activeId={w['activeId']}"
        print(f"[{w['workId']}] {w['name']}  ({w['type']}{extra})")
        print(f"    班级={w['className']}  {w['timeRange']}")
        if w["submitted"] is not None:
            print(f"    已交={w['submitted']} 未交={w['unsubmitted']} 待批={w['pending']}")
    print(f"共 {len(works)} 条")
    if args.save:
        with open(args.save, "w", encoding="utf-8") as f:
            json.dump(works, f, ensure_ascii=False, indent=1)
        print("saved:", args.save)
    return 0


def cmd_groups(s, args) -> int:
    """分组任务（activeType=35）的组列表与提交状态。"""
    if not args.active:
        sys.exit("需要 --active <activeId>（从 list 的分组任务行取）")
    r = s.get(f"{MOBILE}/v2/apis/task/getAllTaskGroup",
              params={"activeId": args.active, "isTeacherViewOpen": 1,
                      "pagePuid": args.puid or "", "cpi": args.cpi},
              timeout=40, headers={"Referer": "https://mobilelearn.chaoxing.com/"})
    try:
        j = r.json()
    except Exception:
        print(f"✗ 非 JSON（HTTP {r.status_code}）：{r.text[:200]}")
        return 5
    if j.get("result") != 1:
        print(f"✗ 接口失败：{j.get('msg')}")
        return 5
    d = j.get("data") or {}
    act = d.get("pptActive") or {}
    groups = d.get("taskGroupList") or []
    print(f"活动：{act.get('name')}  activeType={act.get('activeType')}  "
          f"状态={act.get('status')}  组数={len(groups)}")
    for g in groups:
        print(f"  [{g.get('id')}] {g.get('groupname')}  人数={g.get('stunum')} "
              f"已交={g.get('stusubnum')} 提交状态={g.get('submitStatus')} "
              f"教师评分={g.get('teacherMarkScore')}")
    if args.save:
        with open(args.save, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        print("saved:", args.save)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="超星作业模块读端（work/list）")
    ap.add_argument("--cookie", help="cookie 文件（或环境变量 CX_COOKIE）")
    ap.add_argument("-c", "--courseid", required=False)
    ap.add_argument("--clazzid", required=False)
    ap.add_argument("--cpi", default=os.environ.get("CX_CPI", ""))
    ap.add_argument("--enc", default="")
    ap.add_argument("--active", default="", help="分组任务 activeId")
    ap.add_argument("--puid", default="", help="教师 uid（分组任务 pagePuid）")
    ap.add_argument("--save", default="")
    ap.add_argument("cmd", choices=["probe", "list", "groups"])
    args = ap.parse_args()

    cookie = read_cookie(args)
    s = make_session(cookie)
    args.courseid = args.courseid or os.environ.get("CX_COURSEID", "")
    args.clazzid = args.clazzid or os.environ.get("CX_CLAZZID", "")
    if not args.courseid:
        sys.exit("需要 -c <courseId>")

    if args.cmd == "probe":
        return cmd_probe(s, args)
    if args.cmd == "list":
        return cmd_list(s, args)
    if args.cmd == "groups":
        return cmd_groups(s, args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())