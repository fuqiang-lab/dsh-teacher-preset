# -*- coding: utf-8 -*-
"""
通用：把题库题目按映射绑定到知识图谱（子）知识点节点。

数据模型：绑定 = 改题目自身的 topicId 字段。
写端点：POST /mooc2-ans/qbank/update-topic
  query : courseid, cpi, topicIds(逗号)
  body  : qids(逗号), updateExamWord, retainOldTopicRelation

读取需两个文件（可由脚本生成或手工提供）：
  _mapping_final.json   {questionId: node_path}  —— 题目→目标节点路径
  _chapter_nodes.json   {章key: [{id,name,path,level}]} —— path→节点id 的字典

用法：
  python bind_questions_to_topics.py <cookie_file> [workdir]
     --dry-run   只打印计划不写
     --only 第X章
     --limit N   最多处理 N 个节点组
     --root 映射/节点json所在目录（默认=mapping_json 下的两个文件所在目录）

retain=true 追加新知识点；updateExamWord=false。写后自动回读校验逐节点计数。
"""
import argparse, io, json, os, re, sys, time, requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")


def load(base):
    mp = json.load(open(os.path.join(base, "_mapping_final.json"), encoding="utf-8"))
    cn = json.load(open(os.path.join(base, "_chapter_nodes.json"), encoding="utf-8"))
    path_to_id = {}
    for _ch, nodes in cn.items():
        for n in nodes:
            path_to_id[n["path"]] = n["id"]
    # group question ids by target path
    from collections import defaultdict
    grp = defaultdict(list)
    for qid, path in mp.items():
        grp[path].append(qid)
    groups = []
    for path, qids in grp.items():
        tid = path_to_id.get(path)
        if tid is None:
            print("!! 无节点 id 的 path:", path)
            continue
        groups.append({"path": path, "topicId": str(tid), "qids": qids})
    return groups


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cookie")
    ap.add_argument("--root", default=".")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--retain", type=lambda s: True if s in ("true", "1") else False, default=True)
    ap.add_argument("--delay", type=float, default=1.2)
    a = ap.parse_args()

    ck = open(a.cookie, encoding="ascii").read().strip()
    CID = os.environ.get("CX_COURSEID", "")
    cpi = os.environ.get("CX_CPI", "")
    if not (CID and cpi):
        print("请设置环境变量 CX_COURSEID / CX_CPI（本课程示例 266274358 / 54891093）")
        return 2

    H = {"Cookie": ck,
         "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
         "Referer": f"https://mooc2-ans.chaoxing.com/mooc2-ans/qbank/questionlist?courseid={CID}",
         "X-Requested-With": "XMLHttpRequest"}
    UP = "https://mooc2-ans.chaoxing.com/mooc2-ans/qbank/update-topic"
    REL = "https://mooc2-ans.chaoxing.com/mooc2-ans/questionBankTopic/reltaionquestionbanklist"

    groups = load(a.root)
    if a.only:
        groups = [g for g in groups if g["path"].startswith(a.only)]
    if a.limit:
        groups = groups[:a.limit]

    if a.dry_run:
        print("DRY RUN: %d 个目标节点，%d 题" % (len(groups), sum(len(g["qids"]) for g in groups)))
        for g in groups[:8]:
            print("  node=%s path=%s qids=%d" % (g["topicId"], g["path"], len(g["qids"])))
        return 0

    # resume
    donef = os.path.join(a.root, "_bind_done.txt"); logf = os.path.join(a.root, "_bind_log.jsonl")
    done = set()
    if os.path.exists(donef):
        done = set(x.strip() for x in open(donef, encoding="utf-8"))
    log = open(logf, "a", encoding="utf-8")
    ok = fail = 0
    print("executing %d node-batches (retain=%s)" % (len(groups), a.retain))
    for i, g in enumerate(groups, 1):
        if g["topicId"] in done:
            ok += 1; continue
        url = f"{UP}?courseid={CID}&cpi={cpi}&topicIds={g['topicId']}"
        data = {"qids": ",".join(g["qids"]), "updateExamWord": "false",
                "retainOldTopicRelation": str(a.retain).lower()}
        try:
            j = requests.post(url, headers=H, data=data, timeout=30).json()
            st = bool(j.get("status"))
        except Exception as e:
            j, st = {"msg": str(e)}, False
        log.write(json.dumps({"topicId": g["topicId"], "path": g["path"], "nq": len(g["qids"]),
                              "status": st, "msg": j.get("msg")}, ensure_ascii=False) + "\n"); log.flush()
        if st:
            ok += 1
            with open(donef, "a", encoding="utf-8") as f:
                f.write(g["topicId"] + "\n")
        else:
            fail += 1
            print(f"[{i}/{len(groups)}] FAIL node={g['topicId']} {g['path']} ->", j.get("msg"))
        time.sleep(a.delay)
        if i % 40 == 0:
            print(f"  ...{i}/{len(groups)} ok={ok} fail={fail}")
    log.close()

    # readback: count per node
    bad = 0
    print("readback per-node count...")
    for g in groups:
        url = f"{REL}?courseid={CID}&cpi={cpi}&clazzid={os.environ.get('CX_CLAZZID','')}&pagev=2&topicId={g['topicId']}"
        try:
            txt = requests.get(url, headers=H, timeout=25).text
            m = re.search(r'关联试题数：<span class="xredNum">(\d+)</span>', txt)
            actual = int(m.group(1)) if m else -1
            if actual != len(g["qids"]):
                bad += 1
                print("  !! count mismatch", g["path"], "expect", len(g["qids"]), "actual", actual)
        except Exception as e:
            bad += 1
        time.sleep(0.4)
    print(f"DONE ok={ok} fail={fail} readback_bad={bad}")
    return 0 if fail == 0 and bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
