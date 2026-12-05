#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""cx_courseware.py —— 超星「课件」模块（mobilelearn /page/ppt/coursewareList）读端 + 上传。

这是课程页「常用应用 → 课件」对应的模块，**不是**「资料」(coursedata) 库。
两者相互独立：文件进「课件」后出现在课件的 PPT/PDF/DOC 列表里，可在线预览/课堂投屏，
但不会出现在「资料」库。

链路（由 pptlist.js 逆向，2026-10 实测）：
    ① GET  /v2/apis/yunpan/getUploadFileSignature?fldid=0&dirs=["课程","<课程名>","课件"]
            → {puid,signature,appid,clientIp,nonce,timestamp}
    ② POST https://pan-yz.chaoxing.com/upload/v2/uploadfile?puid&timestamp&nonce&signature
            &appid&clientip&fldid=0&hqsd=0&destPathArr=<dirs>
            multipart: file=<文件>              → {result:true,data:{suffix,objectId,size}}
    ③ POST /widget/teachingPlan/createPPT  courseId,parentFolderId,pptData={suffix,objectId,name,size}
            → {result:1}
    ④ GET  /v2/apis/activePlan/getCourseWareList  回读核验（按 keyWord 检索）

用法
    python cx_courseware.py --cookie cx.txt -c 268505276 --clazzid 158154744 ls
    python cx_courseware.py ... upload --file X.pptx            # dry-run
    python cx_courseware.py ... upload --file X.pptx --allow-write

纪律：写端默认 dry-run；上传前按 dataName 查重（createPPT 不是 upsert）。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import time

try:
    import requests
except ImportError:  # pragma: no cover
    sys.exit("需要 requests：pip install requests")

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36 Edg/154.0.0.0")
MB = "https://mobilelearn.chaoxing.com"
CLOUD = "https://pan-yz.chaoxing.com"
ALLOWED = {".ppt", ".pptx", ".pdf", ".doc", ".docx"}


class Courseware:
    def __init__(self, cookie: str, courseid: str, classid: str, cpi: str,
                 fid: str = "", course_name: str = "", enc: str = ""):
        self.courseid, self.classid, self.cpi = courseid, classid, cpi
        self.fid, self.course_name, self.enc = fid, course_name, enc
        self.s = requests.Session()
        self.s.headers.update({"Cookie": cookie, "User-Agent": UA,
                               "X-Requested-With": "XMLHttpRequest"})
        self.page_url = (f"{MB}/page/ppt/coursewareList?courseid={courseid}"
                         f"&clazzid={classid}&cpi={cpi}&enc={enc}&ut=t&fid={fid}")

    # ── 读 ───────────────────────────────────────────────────────
    def ls(self, keyword: str = "", parent: int = 0, page: int = 1, size: int = 50) -> dict:
        p = {"DB_STRATEGY": "COURSEID", "STRATEGY_PARA": "courseId", "classId": self.classid,
             "courseId": self.courseid, "page": page, "pageSize": size,
             "parentFolderId": parent, "keyWord": keyword, "search": 1 if keyword else "",
             "createUid": "", "orderByCreateTime": -1}
        r = self.s.get(f"{MB}/v2/apis/activePlan/getCourseWareList", params=p,
                       timeout=40, headers={"Referer": self.page_url})
        j = r.json()
        return j if isinstance(j, dict) else {"raw": j}

    def items(self, keyword: str = "", parent: int = 0) -> list:
        j = self.ls(keyword, parent)
        return ((j.get("data") or {}).get("list")) or []

    # ── 写 ───────────────────────────────────────────────────────
    def signature(self, dirs: list, fldid: int = 0) -> dict:
        p = {"DB_STRATEGY": "RANDOM", "fldid": fldid,
             "dirs": json.dumps(dirs, ensure_ascii=False)}
        r = self.s.get(f"{MB}/v2/apis/yunpan/getUploadFileSignature", params=p,
                       timeout=40, headers={"Referer": self.page_url})
        j = r.json()
        if j.get("result") != 1 or not j.get("data"):
            raise RuntimeError(f"取上传签名失败：{j}")
        return j["data"]

    def upload_cloud(self, path: str, dirs: list, fldid: int = 0) -> dict:
        sig = self.signature(dirs, fldid)
        name = os.path.basename(path)
        q = {"puid": sig["puid"], "timestamp": sig["timestamp"], "nonce": sig["nonce"],
             "signature": sig["signature"], "appid": sig["appid"],
             "clientip": sig["clientIp"], "fldid": fldid, "hqsd": 0,
             "destPathArr": json.dumps(dirs, ensure_ascii=False)}
        with open(path, "rb") as fh:
            r = self.s.post(f"{CLOUD}/upload/v2/uploadfile", params=q,
                            files={"file": (name, fh, "application/octet-stream")},
                            headers={"Referer": self.page_url}, timeout=3600)
        try:
            j = r.json()
        except Exception:  # noqa: BLE001
            raise RuntimeError(f"云盘上传非 JSON：HTTP {r.status_code} {r.text[:300]}")
        if not j.get("result"):
            raise RuntimeError(f"云盘上传失败：{j}")
        return j["data"]

    def create_ppt(self, info: dict, parent: int = 0) -> dict:
        r = self.s.post(f"{MB}/widget/teachingPlan/createPPT",
                        data={"courseId": self.courseid, "parentFolderId": parent,
                              "pptData": json.dumps(info, ensure_ascii=False)},
                        timeout=180, headers={"Referer": self.page_url})
        try:
            return r.json()
        except Exception:  # noqa: BLE001
            return {"http": r.status_code, "text": r.text[:300]}

    def verify(self, name: str, parent: int = 0, tries: int = 5, wait: int = 3) -> list:
        """按标题回读。注意：平台把文件名去后缀存成 `title`（不是 name），主键字段是 aid。

        ⚠ 平台存的 title 常**带课程名前缀**，例如上传本地文件
          「AI提示词设计方法与优化策略.pptx」后，服务端的 title 是
          「AI赋能教学设计专题研修-AI提示词设计方法与优化策略」。
          所以这里必须用**包含匹配**而不是等号比较——等号比较会 100% 假阴性。
        """
        stem = os.path.splitext(os.path.basename(name))[0]
        if not stem:
            return []
        for _ in range(tries):
            hits = [it for it in self.items(keyword=stem, parent=parent)
                    if stem in (it.get("title") or "")]
            if hits:
                return hits
            time.sleep(wait)
        return []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="超星「课件」模块读端 + 上传（写端默认 dry-run）")
    ap.add_argument("cmd", choices=["ls", "verify", "upload"])
    ap.add_argument("--cookie", help="cookie 文件（或环境变量 CX_COOKIE）")
    ap.add_argument("-c", "--courseid", default=os.environ.get("CX_COURSEID", ""))
    ap.add_argument("--clazzid", default=os.environ.get("CX_CLAZZID", ""))
    ap.add_argument("--cpi", default=os.environ.get("CX_CPI", ""))
    ap.add_argument("--fid", default="2275")
    ap.add_argument("--enc", default="")
    ap.add_argument("--course-name", default="")
    ap.add_argument("--name", default="")
    ap.add_argument("--file", default="")
    ap.add_argument("--parent", type=int, default=0)
    ap.add_argument("--allow-write", action="store_true")
    a = ap.parse_args(argv)

    path = a.cookie or os.environ.get("CX_COOKIE") or "cx_cookie.txt"
    if not os.path.exists(path):
        sys.exit(f"cookie 文件不存在：{path}")
    cookie = open(path, encoding="utf-8").read().strip()
    if not (a.courseid and a.clazzid and a.cpi):
        sys.exit("需 -c/--courseid、--clazzid、--cpi")

    cw = Courseware(cookie, a.courseid, a.clazzid, a.cpi, a.fid, a.course_name, a.enc)

    if a.cmd == "ls":
        rows = cw.items(a.name, a.parent)
        for it in rows:
            print(f"[{it.get('aid')}] {it.get('title')}  ({it.get('suffix')}, "
                  f"{it.get('size')} B, {it.get('createTime')})")
        print(f"共 {len(rows)} 条")
        return 0

    if a.cmd == "verify":
        hits = cw.verify(a.name, a.parent)
        print(json.dumps(hits, ensure_ascii=False, indent=1) if hits else "未命中")
        return 0 if hits else 1

    # upload
    if not a.file or not os.path.exists(a.file):
        sys.exit(f"--file 不存在：{a.file}")
    p = os.path.abspath(a.file)
    name = os.path.basename(p)
    ext = os.path.splitext(name)[1].lower()
    size = os.path.getsize(p)
    if ext not in ALLOWED:
        sys.exit(f"课件模块只接受 {'/'.join(sorted(ALLOWED))}，当前 {ext}")
    if size > 1024 * 1024 * 1024:
        sys.exit("超过 1GB 上限")

    if not a.allow_write:
        print("=" * 66)
        print("[DRY-RUN] 未加 --allow-write，不执行写操作。")
        print(f"将上传：{p}（{size/1048576:.2f} MB，{ext}）→ 课件模块 parentFolderId={a.parent}")
        print("链路：getUploadFileSignature → pan-yz uploadfile → teachingPlan/createPPT → 回读")
        return 0

    pre = cw.verify(name, a.parent, tries=1)
    if pre:
        print(f"⚠ 课件模块已存在同名条目：{pre[0].get('id')} —— 已中止（createPPT 不是 upsert）")
        return 3

    if not a.course_name:
        r = cw.s.get(f"{MB}/v2/apis/course/getCourseDetail",
                     params={"courseId": a.courseid}, timeout=40,
                     headers={"Referer": cw.page_url}).json()
        a.course_name = ((r.get("data") or {}).get("name") or "")
        if a.course_name:
            print(f"课程名：{a.course_name}")

    dirs = ["课程", a.course_name, "课件"]
    print(f"[1/3] 取签名并上传云盘 …（dirs={dirs}）")
    t0 = time.time()
    up = cw.upload_cloud(p, dirs, a.parent)
    print(f"  ✔ {time.time()-t0:.1f}s objectId={up.get('objectId')} "
          f"size={up.get('size')} suffix={up.get('suffix')}")
    if int(up.get("size") or 0) != size:
        print(f"  ❌ size 不一致（{up.get('size')} vs {size}），中止")
        return 4

    info = {"suffix": up.get("suffix") or ext.lstrip("."), "objectId": up["objectId"],
            "name": name, "size": up.get("size") or size}
    print("[2/3] 登记进课件模块 …")
    res = cw.create_ppt(info, a.parent)
    print(f"  返回：{json.dumps(res, ensure_ascii=False)}")

    print("[3/3] 回读核验 …")
    hits = cw.verify(name, a.parent)
    print("  " + (json.dumps(hits, ensure_ascii=False) if hits else "未命中"))
    print("\n✅ 课件入库完成" if hits else "\n❌ 回读未命中 —— 按失败处理，不宣称成功")
    return 0 if hits else 5


if __name__ == "__main__":
    sys.exit(main())
