#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""超星「课程首页（fanyav3/tch）常用应用」发现器。

背景：课程首页是 SPA（fanyav3/tch），左侧导航只有
首页/教学活动/资源中心/AI助教/学情统计/课程管理；具体功能入口改为
「常用应用」卡片墙（课件、讨论、通知、作业、考试、教案、章节、题库、
下载中心、AI知识库…），全部由同一个配置接口下发：

  POST https://mooc2-ans.chaoxing.com/course-ans/ai/aiWorkBenchAgent
       params: courseId, clazzId, cpi, queryType=1, dataMode=1,
               needFavorite=true, ut=t, classifyId="", kw="", version=v4

返回 data.aiWorkBenchAppList[]，每项含：
  bizId(如 app_179488) / name(课件) / tagType(courseModule|ai) /
  businessKey(module|sys) / visitUrl(该应用真实入口，含 enc/bbsid 等) / iconUrl
另有 data.uploadEnc / uploadUid / aiOpenPlatformUrl 等旁路字段。

**这是所有模块路由的权威索引起点**：要拿某模块的 enc / bbsid /
coursewareList / teachingPlanList 等入口，先跑本脚本，不要硬猜 URL。

用法：
  python cx_apps.py --cookie <f> -c <courseId> --clazzid <classId> [--cpi X] list
  python cx_apps.py --cookie <f> -c <courseId> --clazzid <classId> find --name 讨论
  python cx_apps.py --cookie <f> -c <courseId> --clazzid <classId> urls [--save f.json]
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys

import requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36 Edg/154.0.0.0")
MOOC2 = "https://mooc2-ans.chaoxing.com"
API = f"{MOOC2}/course-ans/ai/aiWorkBenchAgent"


def read_cookie(args) -> str:
    path = args.cookie or os.environ.get("CX_COOKIE") or "cx_cookie.txt"
    if not os.path.exists(path):
        sys.exit(f"cookie 文件不存在：{path}")
    return open(path, encoding="utf-8").read()


def make_session(cookie: str, course_id: str, clazz_id: str, cpi: str) -> requests.Session:
    ref = (f"{MOOC2}/mooc2-ans-vue/fanyav3/tch?courseId={course_id}"
           f"&clazzId={clazz_id}&cpi={cpi}&ut=t")
    s = requests.Session()
    s.headers.update({
        "Cookie": cookie.strip(),
        "User-Agent": UA,
        "Referer": ref,
        "X-Requested-With": "XMLHttpRequest",
    })
    return s


def fetch_apps(s, course_id: str, clazz_id: str, cpi: str) -> dict:
    params = {"courseId": course_id, "clazzId": clazz_id, "cpi": cpi,
              "queryType": 1, "dataMode": 1, "needFavorite": "true",
              "ut": "t", "classifyId": "", "kw": "", "version": "v4"}
    r = s.post(API, data=params, timeout=40)
    if not r.text.strip().startswith("{"):
        r = s.get(API, params=params, timeout=40)
    try:
        return r.json()
    except Exception:
        sys.exit(f"✗ 非 JSON（HTTP {r.status_code}）：{r.text[:300]}")


def get_list(j: dict) -> list:
    return ((j.get("data") or {}).get("aiWorkBenchAppList")) or []


def cmd_list(s, args, j: dict) -> int:
    apps = get_list(j)
    mod = [a for a in apps if a.get("tagType") == "courseModule"]
    ai = [a for a in apps if a.get("tagType") == "ai"]
    other = [a for a in apps if a.get("tagType") not in ("courseModule", "ai")]
    # ⚠ 组件数是**按课程实测会变**的，不是固定 31：空课 30（10 模块 + 19 AI + 1 无 tagType），
    #   有数据的课 31（多一个课程专属 agent_*，如《物流信息系统》的「物流小智」）。
    #   所以这里实际分类计数，别写死常量。
    tail = f" / 其他 {len(other)}" if other else ""
    print(f"应用共 {len(apps)} 个（课程模块 {len(mod)} / AI {len(ai)}{tail}）")
    for a in apps:
        tag = a.get("tagType") or "-"
        name = a.get("name") or ""
        url = (a.get("visitUrl") or "").replace("\n", " ")
        print(f"  {a.get('bizId',''):<11} {tag:<13} {name:<8} {url[:110]}")
    return 0


def cmd_find(s, args, j: dict) -> int:
    kw = args.name or ""
    hits = [a for a in get_list(j) if kw and (kw in (a.get("name") or "")
                                             or kw in (a.get("bizId") or ""))]
    if not hits:
        print(f"未找到名称含「{kw}」的应用")
        return 4
    for a in hits:
        print(f"{a.get('name')} ({a.get('bizId')}) tagType={a.get('tagType')}")
        print(f"  {a.get('visitUrl')}")
        if a.get("interfaceUrl"):
            print(f"  interfaceUrl: {a['interfaceUrl']}")
        if a.get("agentDesc"):
            print(f"  desc: {a['agentDesc']}")
    return 0


def cmd_urls(s, args, j: dict) -> int:
    out = {a.get("name") or a.get("bizId"): a.get("visitUrl")
           for a in get_list(j)}
    out["__meta__"] = {k: (j.get("data") or {}).get(k) for k in
                       ("uploadEnc", "uploadUid", "uploadTimeStamp",
                        "aiOpenPlatformUrl", "generateInfoURI")}
    for k, v in out.items():
        print(f"{k:<12} {v}")
    if args.save:
        with open(args.save, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print("saved:", args.save)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="超星首页「常用应用」发现器")
    ap.add_argument("--cookie")
    ap.add_argument("-c", "--courseid", default=os.environ.get("CX_COURSEID", ""))
    ap.add_argument("--clazzid", default=os.environ.get("CX_CLAZZID", ""))
    ap.add_argument("--cpi", default=os.environ.get("CX_CPI", ""))
    ap.add_argument("--name", default="")
    ap.add_argument("--save", default="")
    ap.add_argument("cmd", choices=["list", "find", "urls"])
    args = ap.parse_args()
    if not (args.courseid and args.clazzid):
        sys.exit("需要 -c <courseId> 与 --clazzid <classId>")

    s = make_session(read_cookie(args), args.courseid, args.clazzid, args.cpi)
    j = fetch_apps(s, args.courseid, args.clazzid, args.cpi)
    if not j.get("status") and not get_list(j):
        print(f"⚠ 接口 status={j.get('status')} msg={j.get('msg')}")
    return {"list": cmd_list, "find": cmd_find, "urls": cmd_urls}[args.cmd](s, args, j)


if __name__ == "__main__":
    raise SystemExit(main())