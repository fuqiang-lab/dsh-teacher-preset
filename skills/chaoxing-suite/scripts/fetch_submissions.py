#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fetch_submissions.py — pull every submitted group's doc/docx body from a
Chaoxing group-task (分组任务) grading page and save a text/manifest per group.

Why this exists: reproducing the session's grading workflow every time re-derives
the fiddly parts (att_clouddisk base64 parse, signed cldisk download URL, Referer
requirement). Run this once per task to get all submissions as local text, then
read/dedup/score in the agent loop.

Usage:
    python fetch_submissions.py <cookie_file> <activeId> <clazzid> <courseId> <puid> [outdir]

Example (validated on 《物流信息系统》):
    python fetch_submissions.py %TEMP%/cx_cookie.txt 8000165472391 152461032 266274358 69440844

Outputs (under outdir, default ./cx_submissions):
  manifest.json       -> [{group, id, submitTime, suffix, name, text_path, preview, note}]
  <group>.txt         -> extracted plain text (docx via python-docx; inline HTML cleaned)
  Nested <group>/*.txt -> pages or attachments when OCR was used

Deps: requests, python-docx (for .docx). Falls back gracefully to nothing when
the body isn't auto-extractable (no preview) — those groups are tagged in the note.
"""
import sys, os, re, json, base64, urllib.parse, datetime

# 统一 stdout 为 UTF-8：Windows 控制台/管道默认 cp936，中文输出会被上游误判为乱码。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

def ts(ms):
    if not ms: return None
    return datetime.datetime.fromtimestamp(ms/1000).strftime("%Y-%m-%d %H:%M")

def clean_html(h):
    t = re.sub(r"<[^>]+>", "\n", h or "")
    for a,b in [("&nbsp;"," "),("&amp;","&"),("&lt;","<"),("&gt;",">"),("&quot;",'"')]:
        t = t.replace(a,b)
    return "\n".join(l.strip() for l in t.split("\n") if l.strip())

def find_att(raw):
    if not raw: return None
    for n in re.findall(r'name="([A-Za-z0-9+/=%]{20,})"', raw):
        try: dec = base64.b64decode(n).decode("utf-8")
        except Exception: continue
        for s in (dec, urllib.parse.unquote(dec)):
            try: info = json.loads(s)
            except Exception: continue
            if isinstance(info, dict) and "att_clouddisk" in info:
                return info.get("att_clouddisk")
    return None

def make_headers(cookie_f, referer):
    ck = open(cookie_f, encoding="utf-8").read().strip()
    return {"Cookie": ck, "User-Agent": "Mozilla/5.0 Chrome/120.0",
            "Referer": referer, "X-Requested-With": "XMLHttpRequest"}

def signed_dl(preview_url, H):
    """Extract the SIGNED cldisk download URL from a preview page. The bare
    downPath (d0.cldisk.com/download/<oid>) 403s even with cookie+Referer;
    only this signed URL (at_/ak_/ad_/fn params) returns the real docx."""
    if not preview_url: return None
    import requests
    r = requests.get(preview_url, headers=H, timeout=40)
    m = re.search(r'(https://d0\.cldisk\.com/download/[0-9a-f]+[^"\'\s<>]*)', r.text)
    return m.group(1) if m else None

def main():
    if len(sys.argv) < 6:
        print(__doc__); sys.exit(1)
    cookie_f, activeId, clazzId, courseId, puid = sys.argv[1:6]
    outdir = sys.argv[6] if len(sys.argv) > 6 else "cx_submissions"
    os.makedirs(outdir, exist_ok=True)
    REF = "https://mobilelearn.chaoxing.com/page/renwuNew/taskDetailTeaForCom_new"
    H = make_headers(cookie_f, REF)

    import requests
    # 1) group list
    url = "https://mobilelearn.chaoxing.com/v2/apis/task/getAllTaskGroup"
    d = requests.get(url, headers=H,
        params={"activeId": activeId, "isTeacherViewOpen": "1", "pagePuid": puid}, timeout=30).json()
    gl = d["data"]["taskGroupList"]
    print(f"groups: {len(gl)}")

    manifest = []
    for g in gl:
        entry = {"group": g["groupname"], "id": g["id"], "submitTime": ts(g.get("submitTime")),
                 "ifMark": g.get("ifMark"), "note": ""}
        if not g.get("submitTime"):
            entry["note"] = "NOT_SUBMITTED"; manifest.append(entry); continue
        raw = g.get("taskContent") or ""
        inline = clean_html(raw)
        # try python-docx if an attachment exists
        att = find_att(raw)
        text = inline if len(inline) > 50 else ""
        if att:
            oid = att.get("objectId") or (att.get("infoJsonStr") or {}).get("objectId")
            entry["suffix"] = att.get("suffix")
            entry["name"] = att.get("name") or (att.get("infoJsonStr") or {}).get("name")
            entry["preview"] = bool(att.get("preview") or att.get("previewUrl"))
            dl = signed_dl(att.get("preview") or att.get("previewUrl"), H)
            if dl:
                try:
                    r = requests.get(dl, headers=H, timeout=60, allow_redirects=True)
                    if r.status_code == 200 and len(r.content) > 1000 and r.content[:2] == b'PK':
                        fn = os.path.join(outdir, f"{g['groupname']}.docx")
                        open(fn, "wb").write(r.content)
                        try:
                            from docx import Document
                            doc = Document(fn)  # type: ignore
                            parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
                            for t in doc.tables:
                                for row in t.rows:
                                    cells = [c.text.strip() for c in row.cells]
                                    parts.append(" | ".join([c for c in cells if c]))
                            text = "\n".join(parts)
                        except Exception as e:
                            entry["note"] = f"DOCX_PARSE_ERR:{e}"
                    else:
                        entry["note"] = f"DL_FAIL:{r.status_code}"
                except Exception as e:
                    entry["note"] = f"DL_ERR:{e}"
            elif not text:
                entry["note"] = "NO_PREVIEW — body not auto-extractable (uses glm-vision OCR or manual review)"
        if text:
            fn = os.path.join(outdir, f"{g['groupname']}.txt")
            open(fn, "w", encoding="utf-8").write(f"=== {g['groupname']} ===\n" + text)
            entry["text_path"] = fn
            entry["chars"] = len(text)
        manifest.append(entry)
        print(f"  {entry['group']}: {'OK' if text else 'NO-BODY'} chars={entry.get('chars',0)} {entry['note']}")

    json.dump(manifest, open(os.path.join(outdir, "manifest.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("\nmanifest ->", os.path.join(outdir, "manifest.json"))

if __name__ == "__main__":
    main()
