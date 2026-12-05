#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""cx_coursedata.py —— 超星学习通【课程资料库】(mooc-ans/coursedata) 读端 + 上传。

覆盖本套件 references/course-workspace.md 的全部链路：
    资料库遍历/检索 · 上传文件入库 · 新建文件夹 · 与任务引擎侧交叉回读

一切端点均由 mooc1 教师端 coursedata 页 + 其 JS（courseData.js / way-upload.js /
ServerHost.js）逆向确认（2026-10）。

设计纪律
    · 写操作默认 dry-run；必须显式加 --allow-write 才真写。
    · 只接受从真实来源取来的 id，脚本不生成占位 id。
    · 上传后**默认走任务引擎 video|document|audio/getCourseMaterials 回读**——资料库 HTML
      列表页做回读不可靠（见 reference「坑一」），可用 --verify-via html 强制用旧法。

用法（cookie 取 --cookie 或环境变量 CX_COOKIE，默认 ./cx_cookie.txt）
    # 读
    python cx_coursedata.py --cookie cx.txt -c 266274358 ls                 # 列根目录
    python cx_coursedata.py --cookie cx.txt -c 266274358 ls --dataid 1344295490
    python cx_coursedata.py --cookie cx.txt -c 266274358 walk               # 递归遍历
    python cx_coursedata.py --cookie cx.txt -c 266274358 find --name 大数据
    python cx_coursedata.py --cookie cx.txt -c 266274358 verify --name X.mp4

    # 写（先 dry-run，确认后加 --allow-write）
    python cx_coursedata.py --cookie cx.txt -c 266274358 upload --file X.mp4 [--root 0]
    python cx_coursedata.py --cookie cx.txt -c 266274358 mkdir  --name "第5章 物流智能技术与装备"
    python cx_coursedata.py --cookie cx.txt -c 266274358 delete --dataid 1375213387

课程参数除 -c/--courseid 外还有 --clazzid；cpi/enc/openc 可由脚本自动从教师课程页抓取，
不必手工传（推荐留空，避免用到过期 token）。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
import time

try:
    import requests
except ImportError:  # pragma: no cover
    sys.exit("需要 requests：pip install requests")

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36 Edg/154.0.0.0")
MOOC1 = "https://mooc1.chaoxing.com"
MOOC2 = "https://mooc2-ans.chaoxing.com"
CD = f"{MOOC1}/mooc-ans/coursedata"
TASK = "https://task.chaoxing.com"

ROW_RE = re.compile(r'<tr\b[^>]*dataName="(?P<name>[^"]*)"[^>]*>', re.S)
ATTR_RE = re.compile(r'(\w+)="([^"]*)"')

# 后缀 → 任务引擎的资料端（决定回读走哪个端点，也决定任务点 type）
VIDEO_EXT = {"mp4", "avi", "mov", "wmv", "mkv", "flv", "rmvb", "3gp", "mpg", "vob", "f4v"}
AUDIO_EXT = {"mp3", "wav", "m4a", "aac"}


def kind_of(name: str) -> str:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    return "document"


def read_cookie(args) -> str:
    path = args.cookie or os.environ.get("CX_COOKIE") or "cx_cookie.txt"
    if not os.path.exists(path):
        sys.exit(f"cookie 文件不存在：{path}\n（用 --cookie 指定，或设环境变量 CX_COOKIE）")
    return open(path, encoding="utf-8").read().strip()


def make_session(cookie: str, referer: str = "") -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "Cookie": cookie, "User-Agent": UA,
        "Referer": referer or f"{MOOC1}/mooc-ans/mycourse/teachercourse",
        "X-Requested-With": "XMLHttpRequest",
    })
    return s


class CourseData:
    """课程资料库客户端。课程参数缺失的 token 会自动从教师课程页补齐。"""

    def __init__(self, s: requests.Session, courseid: str, classid: str,
                 cpi: str = "", enc: str = "", openc: str = "", course_name: str = ""):
        self.s, self.courseid, self.classid = s, courseid, classid
        self.cpi, self.enc, self.openc = cpi, enc, openc
        self.course_name = course_name
        self.task_ref = f"{TASK}/task/index?type=course&courseId={courseid}"

    # ── token 自举 ────────────────────────────────────────────────
    def _from_teachercourse(self, html: str) -> None:
        """从教师课程页的「资料」菜单链接抓 enc/cpi/openc（不手工传 token 的原因）。"""
        m = re.search(r'href="([^"]*coursedata\?[^"]*)"[^>]*title="资料"', html) \
            or re.search(r'href="(/?mooc-ans/coursedata\?[^"]*)"', html)
        if not m:
            return
        q = dict(re.findall(r"([^?&=]+)=([^&]*)", m.group(1).replace("&amp;", "&")))
        self.enc = self.enc or q.get("enc", "")
        self.cpi = self.cpi or q.get("cpi", "")
        self.openc = self.openc or q.get("openc", "")
        self.classid = q.get("classId") or self.classid

    def bootstrap(self) -> None:
        if self.enc and self.cpi:
            return
        r = self.s.get(f"{MOOC1}/mooc-ans/mycourse/teachercourse",
                       params={"moocId": self.courseid, "clazzid": self.classid, "ut": "t"},
                       timeout=40)
        r.encoding = "utf-8"
        self._from_teachercourse(r.text)
        # 二道保险：首页「常用应用」配置（权威来源）
        if not self.cpi:
            self._from_apps()
        # 三道保险：资料库页面 hidden input
        # ⚠ coursedata HTML 页面返回 820B「温馨提示」，
        #   这里取不到就静默跳过——不要把它当致命错误，JSON 读端仍然可用。
        h = self.page(0)
        for key in ("cpi", "enc", "openc", "courseName"):
            m = re.search(r'id="%s"\s+value="([^"]*)"' % key, h)
            if m:
                setattr(self, {"courseName": "course_name"}.get(key, key), m.group(1))

    def _from_apps(self) -> None:
        """从 course-ans/ai/aiWorkBenchAgent 取 cpi（最可靠）。"""
        try:
            r = self.s.post(
                f"{MOOC2}/course-ans/ai/aiWorkBenchAgent",
                data={"courseId": self.courseid, "clazzId": self.classid,
                      "cpi": self.cpi, "queryType": 1, "dataMode": 1,
                      "needFavorite": "true", "ut": "t", "classifyId": "",
                      "kw": "", "version": "v4"},
                timeout=40)
            j = r.json()
            apps = ((j.get("data") or {}).get("aiWorkBenchAppList")) or []
            for a in apps:
                u = a.get("visitUrl") or ""
                m = re.search(r"[?&]cpi=(\d+)", u)
                if m and not self.cpi:
                    self.cpi = m.group(1)
                m2 = re.search(r"[?&]enc=([0-9a-f]{32})", u)
                if m2 and not self.enc:
                    self.enc = m2.group(1)
        except Exception:
            pass

    # ── 读 ───────────────────────────────────────────────────────
    @property
    def base_params(self) -> dict:
        return {"courseId": self.courseid, "classId": self.classid, "type": 1, "ut": "t",
                "cpi": self.cpi, "enc": self.enc, "openc": self.openc}

    def page(self, data_id=0, pages=1, search="") -> str:
        p = {**self.base_params, "dataId": data_id, "pages": pages}
        if search:
            p["dataName"] = search
        r = self.s.get(CD, params=p, timeout=40)
        r.encoding = "utf-8"
        if len(r.text) < 5000 and "nullMain" in r.text:
            raise RuntimeError(f"coursedata 返回空壳（dataId={data_id}）——token 可能失效，重跑 bootstrap")
        return r.text

    @staticmethod
    def parse_rows(html: str) -> list:
        """解析列表行：dataName / type / id(=dataId) / objectId / dataSize。"""
        out = []
        for m in ROW_RE.finditer(html):
            a = dict(ATTR_RE.findall(m.group(0)))
            out.append({"name": a.get("dataName", ""), "type": a.get("type", ""),
                        "dataId": a.get("id", ""), "objectId": a.get("objectId", ""),
                        "dataSize": a.get("dataSize", "")})
        return out

    def list_dir(self, data_id=0) -> list:
        return self.parse_rows(self.page(data_id))

    def walk(self, data_id=0, depth=0, _acc=None) -> list:
        acc = [] if _acc is None else _acc
        for r in self.list_dir(data_id):
            r["depth"] = depth
            acc.append(r)
            if r["type"] == "afolder" and depth < 4:
                self.walk(r["dataId"], depth + 1, acc)
        return acc

    def verify_via_task_engine(self, name: str, root_id=0, tries=4, wait=2) -> list:
        """★ 首选回读通道：任务引擎按 dataName 模糊检索，不受资料库列表分页限制。

        返回 [{dataName, objectId, dataTypeStr, dataId}]，命中即证条目已真落库。

        ⚠️ 端点是 **GET**（`/{kind}/getCourseMaterials?courseId&searchKey&rootId`）；
        别学同族写端 `{kind}/getData` 的样子发 POST——POST 到这里只会返回空 data。

        ⚠️ `kind` 必须准确：不带扩展名的关键词（如「大数据4V1C」）会被
        kind_of() 判成 document，从而查到错误的端点，命中 0 条 —— 这是**假阴性**。
        故 name 无扩展名时，三个端点全部试一遍。
        """
        kinds = [kind_of(name)]
        if "." not in name:
            kinds = ["video", "document", "audio"]
        for _ in range(tries):
            for kind in kinds:
                r = self.s.get(f"{TASK}/{kind}/getCourseMaterials",
                               params={"courseId": self.courseid, "searchKey": name,
                                       "rootId": root_id},
                               timeout=40, headers={"Referer": self.task_ref})
                try:
                    items = r.json().get("data") or []
                except Exception:
                    items = []
                if isinstance(items, dict):
                    items = items.get("data") or []
                hits = [it for it in items if (it.get("dataName") or "") == name]
                if not hits:
                    # 放宽：用户常只给不带扩展名的关键词，而接口返回完整 dataName
                    hits = [it for it in items
                            if name and name in (it.get("dataName") or "")]
                if hits:
                    return hits
            time.sleep(wait)
        return []

    # ── 写 ───────────────────────────────────────────────────────
    def mkdir(self, name: str, root_id=0, parent="[]"):
        p = {"dataName": name, "courseId": self.courseid, "classId": self.classid,
             "courseName": self.course_name, "rootId": root_id, "dataType": "afolder",
             "source": "1", "isOpen": "0", "parent": parent, "ut": "t", "cpi": self.cpi}
        r = self.s.get(f"{MOOC1}/coursedata/addNewFolder", params=p, timeout=40)
        r.encoding = "utf-8"
        return r

    def upload_to_pan(self, path: str, kind: str = "video") -> dict:
        """★ 云盘上传（唯一实测可用的通道）。

        注意：资料库页自己配置的 /upload-ans/upload/uploadNew 通道恒返回
        {"state":"no permission"}，别在那上面浪费时间——见 reference「坑二」。
        """
        r = self.s.get(f"{TASK}/taskPoints/uploadYunPanFileGetUrl",
                       params={"uploadType": kind}, timeout=60,
                       headers={"Referer": self.task_ref})
        j = r.json()
        if not j.get("result"):
            raise RuntimeError(f"取云盘上传地址失败：{j}")
        url = j["data"]
        size = os.path.getsize(path)
        name = os.path.basename(path)
        with open(path, "rb") as f:
            rr = self.s.post(url, files={"file": (name, f, "application/octet-stream")},
                             data={"type": "file", "size": str(size), "name": name},
                             headers={"Referer": self.task_ref}, timeout=3600)
        try:
            out = rr.json()
        except Exception:
            raise RuntimeError(f"云盘上传返回非 JSON：HTTP {rr.status_code} {rr.text[:300]}")
        if not out.get("result"):
            raise RuntimeError(f"云盘上传失败：{out}")
        return out

    def add_data(self, name: str, size: int, suffix: str, object_id: str, root_id=0) -> dict:
        """登记进课程资料库。返回 {"key": [<新 dataId>]}。"""
        item = {"courseId": self.courseid, "rootId": str(root_id), "dataName": name,
                "source": "1", "dataSize": str(size), "dataType": suffix,
                "objectId": object_id, "courseName": self.course_name,
                "isOpen": "0", "dataRealType": suffix}
        r = self.s.post(f"{MOOC1}/coursedata/adddata",
                        data={"courseId": self.courseid, "cpi": self.cpi,
                              "jsonData": json.dumps([item], ensure_ascii=False)}, timeout=180)
        try:
            return r.json()
        except Exception:
            return {"http": r.status_code, "text": r.text[:300]}

    def delete(self, data_id) -> dict:
        r = self.s.post(f"{MOOC1}/coursedata/delete",
                        data={"dataId": data_id, "courseId": self.courseid, "cpi": self.cpi},
                        timeout=60)
        try:
            return r.json()
        except Exception:
            return {"http": r.status_code, "text": r.text[:300]}


# ══════════════════════════════════════════════════════════════
# 命令行
# ══════════════════════════════════════════════════════════════
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="超星课程资料库读端 + 上传（写端默认 dry-run）")
    ap.add_argument("cmd", choices=["ls", "walk", "find", "verify", "upload", "mkdir",
                                    "delete", "probe"])
    ap.add_argument("--cookie", help="cookie 文件路径（或环境变量 CX_COOKIE）")
    ap.add_argument("-c", "--courseid", default=os.environ.get("CX_COURSEID", ""),
                    help="courseId（moocCourseId）")
    ap.add_argument("--clazzid", default=os.environ.get("CX_CLAZZID", ""))
    ap.add_argument("--cpi", default=os.environ.get("CX_CPI", ""), help="留空则自动抓取（推荐）")
    ap.add_argument("--enc", default="")
    ap.add_argument("--openc", default="")
    ap.add_argument("--dataid", default="0", help="ls/walk 的起始文件夹 dataId")
    ap.add_argument("--name", default="", help="find/verify/mkdir 的名称")
    ap.add_argument("--file", default="", help="upload 的本地文件路径")
    ap.add_argument("--root", default="0", help="写入目标文件夹 dataId（0=根目录）")
    ap.add_argument("--verify-via", default="task", choices=["task", "html"],
                    help="upload 后的回读通道（默认 task，html 为不推荐的旧法）")
    ap.add_argument("--save", help="读操作结果落盘 JSON")
    ap.add_argument("--allow-write", action="store_true", help="真正执行写操作")
    a = ap.parse_args(argv)

    if not a.courseid:
        sys.exit("需 -c/--courseid（或环境变量 CX_COURSEID）")
    if not a.clazzid:
        sys.exit("需 --clazzid（或环境变量 CX_CLAZZID）")

    s = make_session(read_cookie(a))
    cd = CourseData(s, a.courseid, a.clazzid, a.cpi, a.enc, a.openc)
    cd.bootstrap()

    def dump(rows, tag):
        if a.save:
            json.dump(rows, open(a.save, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(f"已存 {a.save}")

    # ── 读 ────────────────────────────────────────────────────
    if a.cmd == "probe":
        print(f"courseId={cd.courseid} clazzId={cd.classid} cpi={cd.cpi!r} "
              f"courseName={cd.course_name!r}")
        print(f"enc={cd.enc!r}\nopenc={cd.openc!r}")
        return 0

    if a.cmd == "ls":
        rows = cd.list_dir(a.dataid)
        for r in rows:
            tag = "DIR " if r["type"] == "afolder" else "FILE"
            print(f"[{tag} {r['dataId']:>12}] {r['name']}  ({r['type']})")
        print(f"共 {len(rows)} 条")
        dump(rows, "ls")
        return 0

    if a.cmd == "walk":
        rows = cd.walk(a.dataid)
        for r in rows:
            tag = "DIR " if r["type"] == "afolder" else "FILE"
            print("  " * r["depth"] + f"[{tag} {r['dataId']:>12}] {r['name']}")
        print(f"共 {len(rows)} 条")
        dump(rows, "walk")
        return 0

    if a.cmd == "find":
        if not a.name:
            sys.exit("--name 必填")
        rows = cd.walk(a.dataid)
        hit = [r for r in rows if a.name in r["name"]]
        for r in hit:
            print("  " * r["depth"] + f"[{'DIR ' if r['type']=='afolder' else 'FILE'} "
                                      f"{r['dataId']}] {r['name']}")
        print(f"命中 {len(hit)} 条")
        dump(hit, "find")
        return 0

    if a.cmd == "verify":
        if not a.name:
            sys.exit("--name 必填")
        hits = cd.verify_via_task_engine(a.name, a.root)
        print(json.dumps(hits, ensure_ascii=False, indent=1) if hits else "未命中（可能仍在落库，稍后重试）")
        return 0 if hits else 1

    # ── 写：dry-run 闸门 ───────────────────────────────────────
    if not a.allow_write:
        print("=" * 70)
        print("[DRY-RUN] 未加 --allow-write，不执行任何写操作。")
        print("=" * 70)
        if a.cmd == "upload":
            if not a.file or not os.path.exists(a.file):
                return 2
            print(f"将上传 {os.path.abspath(a.file)}"
                  f"（{os.path.getsize(a.file)/1048576:.2f} MB）→ rootId={a.root}")
            print("链路：uploadYunPanFileGetUrl → pan-yz multipart → /coursedata/adddata")
        elif a.cmd == "mkdir":
            print(f"将在 rootId={a.root} 下新建文件夹「{a.name}」")
        elif a.cmd == "delete":
            print(f"将删除资料库条目 dataId={a.dataid}")
        return 0

    # ── 写：真执行 ────────────────────────────────────────────
    if a.cmd == "mkdir":
        if not a.name:
            sys.exit("--name 必填")
        r = cd.mkdir(a.name, a.root)
        print("HTTP", r.status_code)
        rows = cd.list_dir(a.root)
        nf = [x for x in rows if x["name"] == a.name and x["type"] == "afolder"]
        print("回读：", json.dumps(nf, ensure_ascii=False))
        return 0 if nf else 1

    if a.cmd == "delete":
        print(json.dumps(cd.delete(a.dataid), ensure_ascii=False))
        return 0

    if a.cmd == "upload":
        if not a.file or not os.path.exists(a.file):
            sys.exit(f"--file 不存在：{a.file}")
        path = os.path.abspath(a.file)
        name = os.path.basename(path)
        size = os.path.getsize(path)
        suffix = name.rsplit(".", 1)[-1].lower()
        kind = kind_of(name)

        # 幂等检查：adddata 会造重复条目，先查同名
        pre = cd.verify_via_task_engine(name, a.root, tries=1)
        if pre:
            print(f"⚠ 资料库已存在同名条目：{json.dumps(pre[0], ensure_ascii=False)}")
            print("  继续会造重复条目，已中止（要覆盖请先 delete）。")
            return 3

        print(f"[1/3] 上传云盘 …（{size/1048576:.2f} MB, kind={kind}）")
        t0 = time.time()
        up = cd.upload_to_pan(path, kind)
        obj = up["objectId"]
        d = up.get("data") or {}
        print(f"  ✔ {time.time()-t0:.1f}s  objectId={obj}  size={d.get('size')}")
        if int(d.get("size") or 0) != size:
            print(f"  ❌ 云盘 size 与本地不一致（{d.get('size')} vs {size}），中止。")
            return 4

        print("[2/3] 登记进资料库 …")
        res = cd.add_data(name, size, suffix, obj, a.root)
        print(f"  返回：{json.dumps(res, ensure_ascii=False)}")

        print("[3/3] 回读核验 …")
        if a.verify_via == "task":
            hits = cd.verify_via_task_engine(name, a.root)
            print(f"  {json.dumps(hits, ensure_ascii=False)}")
            ok = bool(hits)
        else:
            rows = cd.parse_rows(cd.page(0, search=name))
            hits = [x for x in rows if x["name"] == name]
            print(f"  {json.dumps(hits, ensure_ascii=False)}")
            ok = bool(hits)
        print("\n✅ 入库完成" if ok else "\n❌ 回读未命中 —— 按失败处理，不宣称成功")
        return 0 if ok else 5

    return 2


if __name__ == "__main__":
    sys.exit(main())
