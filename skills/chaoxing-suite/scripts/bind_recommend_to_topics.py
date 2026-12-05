# -*- coding: utf-8 -*-
"""
通用：把「推荐资源」（平台按知识点名自动检索的期刊/图书）绑定到知识图谱节点。

适用场景：节点很多、手上没有现成课程资料时，用它快速补齐"节点↔资源"绑定。
与 bind_course_data_to_topics.py 的区别：
  - 那条通道绑的是**自己课程资料池**里的文件（dataid）
  - 这条通道绑的是**平台推荐的期刊/图书**（外部资源，靠知识点名检索）

读候选（推荐 type=3；relevantinfo 较弱，作兜底）：
  GET /mooc2-ans/questionBankTopic/knowledgepointresource
      ?courseid&clazzid&cpi&type=3&pagev=1&topicId=<节点id>
写：
  GET /mooc2-ans/questionBankTopic/addjournalbindtopicral      # 期刊
      ?courseid&clazzid&cpi&dataName=<标题>&dataUrl=<条目 data 属性>&topicId
  GET /mooc2-ans/questionBankTopic/addbookbindtopicral         # 图书（可能要权限）
      ?courseId&cpi&clazzid&dxid&ssid&author&name&pages&publishDate&readUrl&coverUrl&topicId
回读：
  GET /mooc2-ans/questionBankTopic/relationresourceslist?courseid&clazzid&cpi&type=3&pagev=2&topicId

用法：
  python bind_recommend_to_topics.py <cookie_file> --courseid X --clazzid Y --cpi Z [--topics t1,t2,...]
      --topics        逗号分隔的节点 id 列表；省略则从 --topics-file 读
      --topics-file   JSON 文件，取其中的节点 id 列表（如 coverage.json 的 with_q 字段）
      --per-node N    每节点绑几条（默认 3）
      --sample        只处理首节点（默认，dry-run 除非 --allow-write）
      --all           处理全部
      --verify        仅回读核对
      --allow-write   真正写；缺省 dry-run 只打印计划
      --delay S       写节流秒（默认 0.3）

⚠️ cpi 必须是真实值；填 0 会「假成功」（status:true 但不落库）。本脚本会拒绝 cpi=0。
⚠️ 落库有延迟（本通道约 1–3s），回读需轮询，不能读一次就判成败。
⚠️ 不要用 addjournalorbookbtn 统计候选数——该 class 也出现在 infodiv 百科条目上。
"""
import argparse, io, json, os, re, sys, time, requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

BASE = "https://mooc2-ans.chaoxing.com/mooc2-ans/questionBankTopic/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

# 只数真正的期刊/图书卡片；不要用 addjournalorbookbtn（含 infodiv 百科，会高估）
CARD_RE = re.compile(r'<li class="xresourceCard"([^>]*)>(.*?)</li>', re.S)
TITLE_RE = re.compile(r'class="xtitle ellips">(.*?)</span>', re.S)
AUTHOR_RE = re.compile(r'class="xauthor[^"]*">(.*?)</span>', re.S)
BOUND_RE = re.compile(r'<div class="ellips">(.*?)</div>', re.S)
TAG_RE = re.compile(r"<[^>]+>")


def parse_cards(html):
    """解析候选期刊/图书卡片。"""
    out = []
    for m in CARD_RE.finditer(html):
        attrs = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
        tm = TITLE_RE.search(m.group(2))
        if not tm:
            continue
        name = TAG_RE.sub("", tm.group(1)).strip()
        if not name:
            continue
        am = AUTHOR_RE.search(m.group(2))
        out.append({
            "name": name,
            "url": attrs.get("data", ""),
            "author": TAG_RE.sub("", am.group(1)).strip() if am else "",
            "pages": attrs.get("pagesize", ""),
            "ssid": attrs.get("ssid", ""),
            "dxid": attrs.get("dxid", ""),
            "publishdate": attrs.get("publishdate", ""),
            "d": attrs.get("d", ""),
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cookie")
    ap.add_argument("--courseid", default=os.environ.get("CX_COURSEID", ""))
    ap.add_argument("--clazzid", default=os.environ.get("CX_CLAZZID", ""))
    ap.add_argument("--cpi", default=os.environ.get("CX_CPI", ""))
    ap.add_argument("--topics", default="")
    ap.add_argument("--topics-file", default=None)
    ap.add_argument("--keys", default="with_q", help="topics-file 中存放节点列表的键")
    ap.add_argument("--per-node", type=int, default=3)
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--allow-write", action="store_true")
    ap.add_argument("--delay", type=float, default=0.3)
    a = ap.parse_args()

    if not (a.courseid and a.clazzid and a.cpi):
        print("需课程参数：--courseid/--clazzid/--cpi 或环境变量")
        return 2
    if str(a.cpi).strip() in ("0", "", "None"):
        print("!! cpi 不能为 0 —— 写入会返回 status:true 但不落库（假成功）。")
        print("   取法：GET knowledgegraphframe 后 ")
        print("   re.search(r'id=\"cpi\"\\s+value=\"([^\"]*)\"', 页面HTML).group(1)")
        return 2

    topics = [t for t in a.topics.split(",") if t.strip()]
    if not topics and a.topics_file:
        d = json.load(open(a.topics_file, encoding="utf-8"))
        v = d.get(a.keys, d) if isinstance(d, dict) else d
        topics = [str(x) for x in (v.keys() if isinstance(v, dict) else v)]
    if not topics:
        print("需 --topics 或 --topics-file")
        return 2

    ck = open(a.cookie, encoding="ascii").read().strip()
    sess = requests.Session()
    sess.headers.update({"User-Agent": UA, "Cookie": ck,
                         "Referer": "https://mooc2-ans.chaoxing.com/",
                         "X-Requested-With": "XMLHttpRequest"})

    def cand(tid):
        """取候选：先 type=3，空则回落 relevantinfo。"""
        for ep, extra in (("knowledgepointresource", {"type": 3, "pagev": 1}),
                          ("relevantinfo", {"pagev": 1})):
            p = {"courseid": a.courseid, "clazzid": a.clazzid, "cpi": a.cpi,
                 "topicId": tid}
            p.update(extra)
            try:
                r = sess.get(BASE + ep, params=p, timeout=30)
                got = parse_cards(r.text)
                if got:
                    return got
            except Exception:
                continue
        return []

    def bound(tid):
        r = sess.get(BASE + "relationresourceslist",
                     params={"courseid": a.courseid, "clazzid": a.clazzid,
                             "cpi": a.cpi, "type": "3", "pagev": 2, "topicId": tid},
                     timeout=30)
        return [TAG_RE.sub("", m.group(1)).strip() for m in BOUND_RE.finditer(r.text)]

    def bound_poll(tid, before, retries=4, wait=0.8):
        """落库有延迟：轮询直到条数增加，避免一次读取误判失败。"""
        now = before
        for _ in range(retries):
            time.sleep(wait)
            now = bound(tid)
            if len(now) > len(before):
                return now
        return now

    def write_journal(tid, it):
        return sess.get(BASE + "addjournalbindtopicral",
                        params={"courseid": a.courseid, "clazzid": a.clazzid,
                                "cpi": a.cpi, "dataName": it["name"],
                                "dataUrl": it["url"], "topicId": tid},
                        timeout=30).text

    if a.verify:
        tot = 0
        for tid in topics:
            b = bound(tid)
            tot += len(b)
            print(f"[{'OK ' if b else 'EMPTY'}] {tid}: {len(b)} 条")
        print(f"TOTAL {tot} 条 / {len(topics)} 节点")
        return 0

    targets = topics[:1] if (a.sample or not a.all) else topics
    if not a.all and not a.sample:
        print("(默认 sample；全量加 --all)")

    stat = {"ok": 0, "noavail": 0, "fail": 0, "already": 0, "denied": 0}
    for i, tid in enumerate(targets, 1):
        exist = bound(tid)
        if len(exist) >= a.per_node:
            stat["already"] += 1
            print(f"[{i}/{len(targets)}] {tid} 已达标 {len(exist)} 条")
            continue
        items = [x for x in cand(tid) if x["name"] not in exist]
        if not items:
            stat["noavail"] += 1
            print(f"[{i}/{len(targets)}] {tid} 无可用候选")
            continue
        need = max(0, a.per_node - len(exist))
        pick = items[:need]
        if not a.allow_write:
            print(f"[dry] {tid} <- {[p['name'][:28] for p in pick]}")
            continue
        added, denied = [], 0
        for it in pick:
            resp = write_journal(tid, it)
            if '"status":true' in resp:
                added.append(it["name"])
            else:
                denied += 1
                if denied == 1:
                    print(f"   拒绝: {resp[:70]}")
            time.sleep(a.delay)
        now = bound_poll(tid, exist)
        if len(now) > len(exist):
            stat["ok"] += 1
        elif added:
            stat["fail"] += 1
            print(f"  !! {tid} 声称成功但未落库")
        else:
            stat["denied"] += 1
        print(f"[{i}/{len(targets)}] {tid} {len(exist)}->{len(now)} 条", flush=True)

    print(f"\n汇总: 成功 {stat['ok']}  已达标 {stat['already']}  "
          f"无候选 {stat['noavail']}  未落库 {stat['fail']}  被拒 {stat['denied']}")
    print("回读复核：python %s %s --courseid %s --clazzid %s --cpi %s --verify %s"
          % (sys.argv[0], a.cookie, a.courseid, a.clazzid, a.cpi,
             f"--topics-file {a.topics_file}" if a.topics_file else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())