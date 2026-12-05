# -*- coding: utf-8 -*-
"""学习通「问题图谱 / 能力图谱」读写脚本（与知识图谱分开的一套接口）。

背景：课程图谱有三类——知识图谱、问题图谱、能力图谱。前者的接口在 mooc2-ans，
后两者在 **stat2-ans**（图片/统计域），页面是 `/topic-ans/knowgraph/` 这个 Vue SPA。
本脚本封装后两类的读、建、改、校验。

用法（在教师项目目录下执行，cookie 由 cx_cookie 自动解析）：

    # 看现状：层级、题数、关系数、能力点、标签
    python cx_graph_map.py state -c 266274358 --clazzid 152461032

    # 导出知识点 id 索引（设计题目/能力点挂接时要用）
    python cx_graph_map.py topics -c 266274358 --clazzid 152461032 --out kp.json

    # 按设计文件建图：默认 dry-run，只打印计划
    python cx_graph_map.py apply --plan plan_graphs.json -c 266274358 --clazzid 152461032
    python cx_graph_map.py apply --plan plan_graphs.json -c ... --clazzid ... --allow-write

    # 与设计文件逐条比对（差异为 0 才算完成）
    python cx_graph_map.py verify --plan plan_graphs.json -c ...

    # 把线上现状整份导出，便于 diff / 留档
    python cx_graph_map.py dump -c ... --clazzid ... --out state.json

设计文件（plan）格式见 references/question-ability-graph.md。要点：
  levels[]          {level:1|2|3, title, description}
  questions[]       {key, level, parent(父题 key), title, description, answer, labels, topics}
  target_labels[]   {key, name}
  targets[]         {key, label(标签 key), name, description, topics}
  labels/topics 均为逗号分隔的 id 字符串。

纪律：
  * 写端默认关闭，必须 --allow-write。
  * 每个写动作后立即回读，结果以回读为准；不采信接口返回的 status。
  * 幂等：同名题目/能力点已存在则复用，不重复建。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import cx_cookie
except Exception:  # 允许单独拷走使用
    cx_cookie = None

# 用 reconfigure 而不是再包一层 TextIOWrapper：cx_cookie 也会包 stdout，
# 两层包装会让前一层被 GC 时关掉底层 buffer（表现为 I/O operation on closed file）。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
MOOC = "https://mooc2-ans.chaoxing.com"
STAT = "https://stat2-ans.chaoxing.com"
REF = f"{MOOC}/topic-ans/knowgraph/index.html"
FRAME = f"{MOOC}/mooc2-ans/questionBankTopic/knowledgegraphframe"


# ---------------------------------------------------------------- 基础
def load_cookie(explicit=None):
    if explicit:
        return open(explicit, encoding="utf-8").read().strip()
    if os.environ.get("CX_COOKIE"):
        return os.environ["CX_COOKIE"].strip()
    if cx_cookie is not None:
        return cx_cookie.load()
    for rel in ("_secrets/cx_cookie.txt", ".cx/cx_cookie.txt", "cx_cookie.txt"):
        if os.path.exists(rel):
            return open(rel, encoding="utf-8").read().strip()
    raise SystemExit("未找到 cookie：先跑 scripts/cx_cookie.py save \"<Cookie>\"，或传 --cookie <文件>")


def session(cookie):
    s = requests.Session()
    s.headers.update({"Cookie": cookie, "User-Agent": UA, "Referer": REF,
                      "X-Requested-With": "XMLHttpRequest"})
    return s


def detect_cpi(s, cid, clz):
    """从知识图谱框架页取真实 cpi（填 0 会假成功）。"""
    try:
        h = s.get(FRAME, params={"courseid": cid, "clazzid": clz, "cpi": 0, "ut": "t"},
                  timeout=40).text
        m = re.search(r'id="cpi"\s+value="([^"]*)"', h)
        return m.group(1) if m else None
    except Exception:
        return None


class CX:
    def __init__(self, cookie, cid, clz, cpi):
        self.s = session(cookie)
        self.cid, self.clz, self.cpi = str(cid), str(clz), str(cpi)

    def p(self, **kw):
        d = {"courseid": self.cid, "clazzid": self.clz, "cpi": self.cpi, "ut": "t"}
        d.update(kw)
        return d

    def get(self, url, **params):
        r = self.s.get(url, params=self.p(**params), timeout=60)
        try:
            return r.json()
        except Exception:
            return {"status": False, "msg": f"非 JSON 响应（{r.status_code} {len(r.text)}B）",
                    "raw": r.text[:200]}

    def post(self, url, **data):
        r = self.s.post(url, data=self.p(**data), timeout=60)
        try:
            return r.json()
        except Exception:
            return {"status": False, "msg": f"非 JSON 响应（{r.status_code} {len(r.text)}B）",
                    "raw": r.text[:200]}

    # ---------------- 问题图谱 ----------------
    def levels(self):
        return (self.get(f"{STAT}/stat2/question-map/questionLevel/list").get("data") or [])

    def questions(self):
        out = []
        for lv in (self.get(f"{STAT}/stat2/question-map/question/list").get("data") or []):
            for it in lv.get("list") or []:
                it["_level"] = lv.get("level")
                out.append(it)
        out.sort(key=lambda x: (x.get("_level") or 0, x.get("indexOrder") or 0))
        return out

    def links(self):
        return (self.get(f"{STAT}/stat2/question-map/question/link/list").get("data") or [])

    def qlabels(self):
        return (self.get(f"{STAT}/stat2/question-map/label/list").get("data") or [])

    def level_update(self, level, title, description):
        return self.post(f"{STAT}/stat2/question-map/questionLevel/update",
                         title=title, description=description, level=level)

    def question_add(self, title, level, description="", answer="", topics="",
                     labels="", last_id=0):
        # questionId 必须传 0；传空串会报「问题id错误」
        return self.post(f"{STAT}/stat2/question-map/question/add",
                         title=title, description=description, answer=answer, level=level,
                         topicIds=topics, labelIds=labels,
                         questionId=0, lastQuestionId=int(last_id or 0))

    def question_del(self, qid):
        return self.get(f"{STAT}/stat2/question-map/question/delete", id=qid)

    def link_add(self, source, target):
        return self.get(f"{STAT}/stat2/question-map/question/link/add",
                        source=source, target=target)

    def link_del(self, source, target):
        return self.get(f"{STAT}/stat2/question-map/question/link/delete",
                        source=source, target=target)

    def question_sort(self, cur, prev=None, nxt=None):
        return self.get(f"{STAT}/stat2/question-map/question/sort",
                        curId=cur, prevId=prev or "", nextId=nxt or "")

    # ---------------- 能力图谱 ----------------
    def course_info(self):
        return self.get(f"{STAT}/stat2/course-target/manager/courseInfo").get("data") or {}

    def targets(self, page_size=500):
        d = self.get(f"{STAT}/stat2/course-target/manager/targetList",
                     pageNo=1, pageSize=page_size, targetName="", labelName="")
        return (d.get("data") or {}).get("data") or []

    def target_info(self, tid):
        return self.get(f"{STAT}/stat2/course-target/manager/targetInfo",
                        clazzid=0, targetId=tid).get("data") or {}

    def tlabels(self):
        return (self.get(f"{STAT}/stat2/course-target/manager/labelList").get("data") or [])

    def label_add(self, name):
        return self.post(f"{STAT}/stat2/course-target/manager/addLabel", name=name)

    def target_add(self, name, description="", labels="", topics="", type_=0):
        return self.post(f"{STAT}/stat2/course-target/manager/addTargetV2",
                         name=name, description=description, labelIds=labels,
                         topicIds=topics, type=type_)

    def target_update(self, tid, name, description="", labels="", topics=""):
        return self.post(f"{STAT}/stat2/course-target/manager/updateTarget",
                         targetId=tid, name=name, description=description,
                         labelIds=labels, topicIds=topics, type=0)

    def target_del(self, tid):
        return self.post(f"{STAT}/stat2/course-target/manager/delete", targetId=tid)

    def relation_v2(self):
        return self.get(f"{STAT}/stat2/course-target/knowledge/relationV2").get("data") or {}

    # ---------------- 知识图谱（只为取知识点 id 索引） ----------------
    def graph(self):
        return self.get(f"{MOOC}/questionBankTopic/topicnewgraphdiagramdata", topicId="0")

    def topics_index(self):
        g = self.graph()
        nodes, links = g.get("nodes") or [], g.get("links") or []
        parent = {str(l["target"]): str(l["source"]) for l in links if l.get("type") == 1}
        byid = {str(n["id"]): n for n in nodes}

        def path(tid):
            names, cur, seen = [], tid, set()
            while cur and cur not in seen:
                seen.add(cur)
                n = byid.get(cur)
                if not n:
                    break
                names.append(n["name"])
                cur = parent.get(cur)
            return "/".join(reversed(names))

        out = []
        for n in nodes:
            if n.get("level") == 0:
                continue
            out.append({"topicid": n["topicid"], "name": n["name"],
                        "level": n.get("level"), "path": path(str(n["id"]))})
        return out


# ---------------------------------------------------------------- 读状态
def snapshot(cx):
    levels = cx.levels()
    qs = cx.questions()
    links = cx.links()
    targets = cx.targets()
    info = {t["targetId"]: cx.target_info(t["targetId"]) for t in targets}
    return {
        "courseid": cx.cid, "clazzid": cx.clz, "cpi": cx.cpi,
        "levels": [{"level": x["questionLevel"], "title": x["title"],
                    "description": x.get("description"), "topicTitle": x.get("topicTitle")}
                   for x in levels],
        "questions": [{"id": q["id"], "level": q["_level"], "title": q["title"],
                       "description": q.get("description"), "answer": q.get("answer"),
                       "labels": [l["id"] for l in (q.get("labelList") or [])],
                       "topics": [t["id"] for t in (q.get("topicList") or [])],
                       "indexOrder": q.get("indexOrder")} for q in qs],
        "links": [{"source": l["questionIdOne"], "target": l["questionIdTwo"]} for l in links],
        "target_labels": [{"id": x["id"], "name": x["name"]} for x in cx.tlabels()],
        "targets": [{"id": t["targetId"], "name": t["name"],
                     "description": (info.get(t["targetId"]) or {}).get("description"),
                     "labels": [l["name"] for l in (t.get("labels") or [])],
                     "topics": [k["id"] for k in ((info.get(t["targetId"]) or {})
                                                  .get("knowledgeList") or [])]}
                    for t in targets],
        "courseInfo": cx.course_info(),
        "relation": cx.relation_v2().get("count"),
    }


def cmd_state(cx, a):
    st = snapshot(cx)
    print(f"课程 {st['courseid']} / 班级 {st['clazzid']} / cpi {st['cpi']}")
    print("\n问题图谱层级：")
    for lv in st["levels"]:
        print(f"  L{lv['level']} 「{lv['title']}」 {lv['description'] or ''}")
    by = {}
    for q in st["questions"]:
        by[q["level"]] = by.get(q["level"], 0) + 1
    print(f"  题数：{by} 合计 {len(st['questions'])}；关系 {len(st['links'])} 条")
    print(f"能力图谱：能力点 {len(st['targets'])} 个，标签 "
          f"{[x['name'] for x in st['target_labels']]}，"
          f"关联知识点 {st['relation']}，openTarget={st['courseInfo'].get('openTarget')}")
    if a.out:
        json.dump(st, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("已导出:", a.out)


def cmd_topics(cx, a):
    idx = cx.topics_index()
    if a.out:
        json.dump(idx, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"知识点 {len(idx)} 个 → {a.out}")
    for n in idx:
        print(f"{n['level']}\t{n['topicid']}\t{n['name']}\t{n['path']}")


def cmd_dump(cx, a):
    st = snapshot(cx)
    json.dump(st, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("已导出:", a.out)


# ---------------------------------------------------------------- 写入
def load_plan(p):
    plan = json.load(open(p, encoding="utf-8"))
    plan.setdefault("levels", [])
    plan.setdefault("questions", [])
    plan.setdefault("target_labels", [])
    plan.setdefault("targets", [])
    return plan


def apply_levels(cx, plan, write):
    if not plan["levels"]:
        return
    print("\n[层级]")
    if not write:
        for lv in plan["levels"]:
            print(f"  L{lv['level']} 「{lv['title']}」 {lv['description']}")
        return
    for lv in plan["levels"]:
        r = cx.level_update(lv["level"], lv["title"], lv["description"])
        print(f"  L{lv['level']} 「{lv['title']}」 -> {r.get('status')} {r.get('msg') or ''}")
        time.sleep(0.8)
    got = {x["questionLevel"]: (x["title"], x.get("description")) for x in cx.levels()}
    bad = [lv for lv in plan["levels"]
           if got.get(lv["level"]) != (lv["title"], lv["description"])]
    print("  回读:", "OK" if not bad else f"不一致 {bad}")


def q_by_title(cx):
    return {q["title"]: q for q in cx.questions()}


def apply_questions(cx, plan, write):
    qs = plan["questions"]
    if not qs:
        return
    print(f"\n[问题] 计划 {len(qs)} 题")
    if not write:
        for q in qs:
            print(f"  {'  ' * (q['level'] - 1)}L{q['level']} {q.get('key', ''):10s} {q['title']}")
        return

    idx = q_by_title(cx)
    created = {}
    for lv in sorted({q["level"] for q in qs}):
        last = 0
        for q in [x for x in qs if x["level"] == lv]:
            hit = idx.get(q["title"])
            if hit:
                created[q.get("key", q["title"])] = hit["id"]
                last = hit["id"]
                print(f"  [skip] L{lv} {q.get('key', '')} 已存在 id={hit['id']}")
                continue
            r = cx.question_add(q["title"], lv, q.get("description", ""), q.get("answer", ""),
                                q.get("topics", ""), q.get("labels", ""), last)
            if not r.get("status"):
                print(f"  [FAIL] {q.get('key', '')} {r.get('msg')}")
                continue
            time.sleep(1.2)
            idx = q_by_title(cx)
            hit = idx.get(q["title"])
            if not hit:
                print(f"  [FAIL] {q.get('key', '')} 回读不到")
                continue
            created[q.get("key", q["title"])] = hit["id"]
            last = hit["id"]
            print(f"  [add ] L{lv} {q.get('key', '')} id={hit['id']}")

    print("\n[关系] 父问题 -> 子问题")
    have = {(int(l["questionIdOne"]), int(l["questionIdTwo"])) for l in cx.links()}
    bad = 0
    for q in qs:
        if q["level"] == 1 or not q.get("parent"):
            continue
        src = created.get(q["parent"])
        dst = created.get(q.get("key"))
        if not src or not dst:
            print(f"  [skip] {q.get('key')} 缺少父/子 id")
            bad += 1
            continue
        if (int(src), int(dst)) in have:
            continue
        r = cx.link_add(src, dst)
        if not r.get("status"):
            bad += 1
            print(f"  [FAIL] {q['parent']}->{q.get('key')} {r.get('msg')}")
        time.sleep(0.25)
    print(f"  关系完成，失败 {bad}")


def apply_targets(cx, plan, write):
    if not plan["targets"]:
        return
    print(f"\n[能力点] 计划 {len(plan['targets'])} 个")
    if not write:
        for t in plan["targets"]:
            print(f"  [{t.get('label', '')}] {t.get('key', ''):4s} {t['name']}")
        return

    lab = {x["name"]: x["id"] for x in cx.tlabels()}
    for x in plan["target_labels"]:
        if x["name"] in lab:
            print(f"  [skip] 标签 {x['name']} id={lab[x['name']]}")
            continue
        r = cx.label_add(x["name"])
        print(f"  [add ] 标签 {x['name']} -> {r.get('status')} {r.get('msg') or ''}")
        time.sleep(0.6)
    lab = {x["name"]: x["id"] for x in cx.tlabels()}
    key2name = {x["key"]: x["name"] for x in plan["target_labels"]}

    cur = {t["name"]: t["targetId"] for t in cx.targets()}
    for t in plan["targets"]:
        if t["name"] in cur:
            print(f"  [skip] {t.get('key', '')} 已存在 id={cur[t['name']]}")
            continue
        lid = lab.get(key2name.get(t.get("label"), ""), "")
        r = cx.target_add(t["name"], t.get("description", ""), str(lid or ""), t.get("topics", ""))
        print(f"  [add ] {t.get('key', '')} -> {r.get('status')} {r.get('targetId') or r.get('msg') or ''}")
        time.sleep(0.6)


# ---------------------------------------------------------------- 校验
def verify(cx, plan):
    st = snapshot(cx)
    bad = []
    qs = {q["title"]: q for q in st["questions"]}
    tids = {t["name"]: t for t in st["targets"]}

    print("\n[层级]")
    got = {x["level"]: x for x in st["levels"]}
    for lv in plan["levels"]:
        g = got.get(lv["level"], {})
        if g.get("title") != lv["title"] or (g.get("description") or "") != lv["description"]:
            bad.append(("level", lv["level"]))
            print(f"  L{lv['level']} 不一致：{g.get('title')}")
        else:
            print(f"  L{lv['level']} {lv['title']} OK")

    print("\n[问题]")
    order = {}
    for q in st["questions"]:
        order.setdefault(q["level"], []).append(q["title"])
    plan_order = {}
    for q in plan["questions"]:
        plan_order.setdefault(q["level"], []).append(q["title"])
    for lv in sorted(plan_order):
        if order.get(lv) != plan_order[lv]:
            bad.append(("order", lv))
            print(f"  L{lv} 顺序不一致")
    for q in plan["questions"]:
        it = qs.get(q["title"])
        if not it:
            bad.append(("missing", q["title"]))
            continue
        if (it.get("description") or "") != q.get("description", ""):
            bad.append(("desc", q["title"]))
        if (it.get("answer") or "") != q.get("answer", ""):
            bad.append(("answer", q["title"]))
        if sorted(it["topics"]) != sorted(int(x) for x in str(q.get("topics", "")).split(",") if x):
            bad.append(("topics", q["title"]))
        if sorted(it["labels"]) != sorted(int(x) for x in str(q.get("labels", "")).split(",") if x):
            bad.append(("labels", q["title"]))
    print(f"  题数 {len(st['questions'])}，逐题比对完成（差异 {len([b for b in bad if b[0] in ('missing', 'desc', 'answer', 'topics', 'labels', 'order')])}）")

    print("\n[关系]")
    want = set()
    key2title = {q.get("key", q["title"]): q["title"] for q in plan["questions"]}
    for q in plan["questions"]:
        if q["level"] == 1 or not q.get("parent"):
            continue
        a = qs.get(key2title.get(q["parent"]))
        b = qs.get(q["title"])
        if a and b:
            want.add((a["id"], b["id"]))
    have = {(l["source"], l["target"]) for l in st["links"]}
    miss, extra = want - have, have - want
    print(f"  线上 {len(have)} 条，应有 {len(want)} 条，缺失 {len(miss)}，多余 {len(extra)}")
    if miss or extra:
        bad.append(("links", len(miss), len(extra)))

    print("\n[能力点]")
    for t in plan["targets"]:
        it = tids.get(t["name"])
        if not it:
            bad.append(("target-missing", t["name"]))
            continue
        if (it.get("description") or "") != t.get("description", ""):
            bad.append(("target-desc", t["name"]))
        kn = set(it["topics"])
        wantk = {int(x) for x in str(t.get("topics", "")).split(",") if x}
        if not wantk.issubset(kn):
            bad.append(("target-topics", t["name"], sorted(wantk - kn)))
    print(f"  能力点 {len(st['targets'])} 个，逐个比对完成")

    print("\n===== 差异汇总 =====")
    if bad:
        for b in bad[:40]:
            print(" ", b)
        print(f"  共 {len(bad)} 项差异")
        return 1
    print("  与设计文件完全一致")
    return 0


# ---------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description="学习通问题图谱/能力图谱读写")
    ap.add_argument("cmd", choices=["state", "topics", "dump", "apply", "verify"])
    ap.add_argument("-c", "--courseid", required=True)
    ap.add_argument("--clazzid", required=True)
    ap.add_argument("--cpi", default=None, help="缺省则自动从框架页读取（推荐给真值）")
    ap.add_argument("--cookie", default=None, help="cookie 文件；缺省走 cx_cookie 解析")
    ap.add_argument("--plan", default=None, help="apply/verify 用的设计文件 JSON")
    ap.add_argument("--out", default=None, help="state/topics/dump 的导出路径")
    ap.add_argument("--allow-write", action="store_true", help="真正写入（默认 dry-run）")
    a = ap.parse_args(argv)

    ck = load_cookie(a.cookie)
    cpi = a.cpi
    if not cpi:
        tmp = session(ck)
        cpi = detect_cpi(tmp, a.courseid, a.clazzid)
        if not cpi:
            raise SystemExit("取不到 cpi：请传 --cpi <真实值>（填 0 会假成功）")
        print(f"（自动识别 cpi={cpi}）")
    cx = CX(ck, a.courseid, a.clazzid, cpi)

    if a.cmd == "state":
        cmd_state(cx, a)
    elif a.cmd == "topics":
        cmd_topics(cx, a)
    elif a.cmd == "dump":
        if not a.out:
            raise SystemExit("dump 需要 --out <文件>")
        cmd_dump(cx, a)
    else:
        if not a.plan:
            raise SystemExit(f"{a.cmd} 需要 --plan <设计文件>")
        plan = load_plan(a.plan)
        if a.cmd == "verify":
            return verify(cx, plan)
        write = a.allow_write
        print(f"计划：层级 {len(plan['levels'])} / 问题 {len(plan['questions'])} / "
              f"能力标签 {len(plan['target_labels'])} / 能力点 {len(plan['targets'])}")
        print("模式：", "写入" if write else "dry-run（加 --allow-write 才写）")
        apply_levels(cx, plan, write)
        apply_questions(cx, plan, write)
        apply_targets(cx, plan, write)
        if write:
            print("\n回读校验…")
            time.sleep(3)
            return verify(cx, plan)
    return 0


if __name__ == "__main__":
    sys.exit(main())
