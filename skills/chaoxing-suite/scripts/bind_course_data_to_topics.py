# -*- coding: utf-8 -*-
"""
通用：把课程资料(coursedata 资源树里的视频/案例/PDF/练习数据)绑定到知识图谱(C2)节点。

写端点（异步,status:true 仅受理,~40s+ 回读可见）：
  GET /mooc2-ans/data-topic-relation/updatetopicrelation
    query: courseid, cpi, topicId=<节点id>, addRelationDataIds=<逗号 dataid>, cancleRelationDataIds=<空>
回读端点（type=3=课程资料）：
  GET /mooc2-ans/questionBankTopic/relationresourceslist?courseid&cpi&clazzid&type=3&pagev=2&topicId

用法：
  python bind_course_data_to_topics.py <cookie_file> <mapping.json> [--paths graph_node_paths.json] [--tree course_data_tree.json]
     --courseid / --clazzid / --cpi   也可用环境变量 CX_COURSEID/CX_CLAZZID/CX_CPI（--xxx 优先）
     --sample   小样本：mapping 首节点的前 2 个资源（默认,只打印计划除非 --allow-write）
     --all      全量按节点分组写入 + 提示回读核对
     --verify   仅回读核对 mapping 内全部绑定（expect vs found/missing）
     --allow-write   真正写；缺省为 dry-run 只打印计划
     --delay 1.2     写节流秒/节点
mapping.json = { <资源dataid(str)>: <目标topicId(str)> }
"""
import argparse, io, json, os, re, sys, time, requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

WRITE = "https://mooc2-ans.chaoxing.com/mooc2-ans/data-topic-relation/updatetopicrelation"
REL = "https://mooc2-ans.chaoxing.com/mooc2-ans/questionBankTopic/relationresourceslist"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cookie", nargs="?", default=None,
                    help="cookie 文件；省略则依次找 _secrets/cx_cookie.txt / .cx/ / cx_cookie.txt")
    ap.add_argument("mapping")
    ap.add_argument("--paths", default=None)
    ap.add_argument("--tree", default=None)
    ap.add_argument("--courseid", default=os.environ.get("CX_COURSEID", ""))
    ap.add_argument("--clazzid", default=os.environ.get("CX_CLAZZID", ""))
    ap.add_argument("--cpi", default=os.environ.get("CX_CPI", ""))
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--allow-write", action="store_true")
    ap.add_argument("--delay", type=float, default=1.2)
    a = ap.parse_args()

    if not (a.courseid and a.clazzid and a.cpi):
        print("需课程参数：--courseid/--clazzid/--cpi 或环境变量 CX_COURSEID/CX_CLAZZID/CX_CPI")
        return 2

    # cpi 必须是真实值：填 0 时写入端点照样返回 {"status":true}，但一条都不落库
    # （「假成功」——脚本报 100% 成功、回读全空）。宁可先失败，不要静默出错。
    if str(a.cpi).strip() in ("0", "", "None"):
        print("!! cpi 不能为 0 —— 写入会返回 status:true 但不落库（假成功）。")
        print("   真实值取法：GET knowledgegraphframe 后 ")
        print("   re.search(r'id=\"cpi\"\\s+value=\"([^\"]*)\"', 页面HTML).group(1)")
        return 2

    ck_path = a.cookie
    if not ck_path:
        for rel in ("_secrets/cx_cookie.txt", ".cx/cx_cookie.txt", "cx_cookie.txt"):
            if os.path.exists(rel):
                ck_path = rel
                break
    if not ck_path:
        sys.exit("未找到 cookie：先跑 `python scripts/cx_cookie.py save \"<Cookie>\"`，"
                 "或显式传 cookie 文件路径")
    ck = open(ck_path, encoding="utf-8-sig").read().strip()
    sess = requests.Session()
    sess.headers.update({"User-Agent": UA, "Cookie": ck,
                         "Referer": "https://mooc2-ans.chaoxing.com/mooc2-ans/visit/interaction",
                         "X-Requested-With": "XMLHttpRequest"})

    names = {}
    if a.tree:
        for f in json.load(open(a.tree, encoding="utf-8"))["files"]:
            names[f["id"]] = f["path"].split("/")[-1]

    def rname(did):
        return names.get(did, did)

    paths = json.load(open(a.paths, encoding="utf-8")) if a.paths else {}

    def ppath(tid):
        return paths.get(tid, {}).get("path_str", tid)

    mapping = json.load(open(a.mapping, encoding="utf-8"))
    node2res = {}
    for resid, nodeid in mapping.items():
        node2res.setdefault(str(nodeid), []).append(str(resid))

    def write_relation(topicId, addIds):
        r = sess.get(WRITE, params={"courseid": a.courseid, "cpi": a.cpi,
                                    "topicId": topicId,
                                    "addRelationDataIds": ",".join(addIds),
                                    "cancleRelationDataIds": ""}, timeout=30)
        try:
            return r.json()
        except Exception:
            return {"raw": r.text[:300], "http": r.status_code}

    def read_node(topicId):
        r = sess.get(REL, params={"courseid": a.courseid, "cpi": a.cpi, "clazzid": a.clazzid,
                                  "type": "3", "pagev": 2, "topicId": topicId}, timeout=30)
        return r.text

    def bound_ids(html):
        ids = set(re.findall(r'toOpen\([^,]*,[^,]*,\s*(\d+)', html))
        ids |= set(re.findall(r'dataid="?(\d+)"?', html))
        return ids

    def verify_one(nodeid, resids, retries=4, wait=8):
        html = ""
        for _ in range(retries):
            html = read_node(nodeid)
            if "暂未关联资源" not in html:
                break
            time.sleep(wait)
        bound = bound_ids(html)
        found = [r for r in resids if r in bound]
        missing = [r for r in resids if r not in bound]
        return found, missing

    if a.verify:
        print("=== VERIFY(read-back, type=3) ===")
        exp = found_all = 0
        for nodeid, resids in node2res.items():
            found, missing = verify_one(nodeid, resids)
            exp += len(resids)
            found_all += len(found)
            tag = "OK " if not missing else "MISSING"
            print(f"[{tag}] {ppath(nodeid)} expect {len(resids)} found {len(found)}", flush=True)
            if missing:
                print("       missing:", [rname(m) for m in missing], flush=True)
        print(f"TOTAL expect {exp} bindings, verified {found_all}")

    elif a.all:
        print(f"=== FULL WRITE, nodes: {len(node2res)} (allow_write={a.allow_write}) ===")
        if not a.allow_write:
            for nodeid, resids in node2res.items():
                shown = [rname(r) for r in resids[:6]]
                print(f"  dry: {ppath(nodeid)} <- {len(resids)} res: "
                      f"{shown}{'...' if len(resids) > 6 else ''}")
            print("(dry-run; 确认后加 --allow-write)")
            return
        for i, (nodeid, resids) in enumerate(node2res.items(), 1):
            ret = write_relation(nodeid, resids)
            print(f"[{i}/{len(node2res)}] {ppath(nodeid)} <- {len(resids)} res | "
                  f"{json.dumps(ret, ensure_ascii=False)[:120]}", flush=True)
            time.sleep(a.delay)
        print("写完成；40s+ 后回读核对：python %s %s %s --verify %s %s" %
              (sys.argv[0], a.cookie, a.mapping,
               f"--paths {a.paths}" if a.paths else "",
               f"--tree {a.tree}" if a.tree else ""))

    else:  # --sample (default)
        nodeid, resids = next(iter(node2res.items()))
        sample = resids[:2]
        print(f"=== SAMPLE: {ppath(nodeid)} <- {[rname(r) for r in sample]} ===")
        if not a.allow_write:
            print("(dry-run; 加 --allow-write 执行)")
            return
        print("resp:", json.dumps(write_relation(nodeid, sample), ensure_ascii=False))
        time.sleep(2)
        found, missing = verify_one(nodeid, sample)
        print("read-back:", "OK" if not missing else f"MISSING {missing}", flush=True)


if __name__ == "__main__":
    main()
