"""Probe Chaoxing (超星学习通) private WebApp endpoints with a session cookie.

Usage:
    python probe_chaoxing.py <cookie_file> list
    python probe_chaoxing.py <cookie_file> tree <courseId>
    python probe_chaoxing.py <cookie_file> graph <courseid> <clazzid> <cpi> [out.json]
    python probe_chaoxing.py <cookie_file> <https-url>   # generic GET

cookie_file: file containing the raw Cookie header string (one line, from DevTools).
'list'  -> course list from /mooc2-ans/visit/courselistdata
'tree'  -> chapter knowledge tree from mooc1 course home page
'graph' -> full 课程图谱 JSON via /questionBankTopic/topicnewgraphdiagramdata
           (READ-ONLY; no write endpoint is exposed here)
"""
import sys, re, requests, json

# 统一 stdout 为 UTF-8：Windows 控制台/管道默认 cp936，中文输出会被上游误判为乱码。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

requests.packages.urllib3.disable_warnings()

def make_session(ck_file):
    ck = open(ck_file, encoding='utf-8').read().strip()
    s = requests.Session()
    s.headers.update({
        'Cookie': ck,
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36',
        'Referer': 'https://mooc2-ans.chaoxing.com/visit/interaction',
    })
    return s

def main():
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    ck_file, action = sys.argv[1], sys.argv[2]
    s = make_session(ck_file)

    if action == 'list':
        url = 'https://mooc2-ans.chaoxing.com/mooc2-ans/visit/courselistdata'
        r = s.get(url, timeout=25, verify=False)
        print(f"[{r.status_code}] len={len(r.text)}")
        for m in re.finditer(r'id="c_(\d+)".*?title="([^"]+)"', r.text, re.S):
            print(f"  courseId={m.group(1)}  name={m.group(2)}")
    elif action == 'tree':
        cid = sys.argv[3]
        url = f'https://mooc1.chaoxing.com/course/{cid}.html'
        r = s.get(url, timeout=25, verify=False)
        print(f"[{r.status_code}] len={len(r.text)}")
        rows = sorted(
            (int(m.group(1)), m.group(2), m.group(3).strip())
            for m in re.finditer(r'class="g(\d+)"[^>]*knowledgeId=(\d+)"[^>]*>\s*([^<]+)', r.text)
        )
        low = min((x[0] for x in rows), default=0)
        for lvl, kid, name in rows:
            print(f"{'  '*(lvl-low)}[g{lvl}] {kid} {name}")
    elif action == 'graph':
        courseid, clazzid, cpi = sys.argv[3], sys.argv[4], sys.argv[5]
        out = sys.argv[6] if len(sys.argv) > 6 else None
        s.headers['X-Requested-With'] = 'XMLHttpRequest'
        s.headers['Referer'] = (f'https://mooc2-ans.chaoxing.com/mooc2-ans/questionBankTopic/'
                                f'knowledgegraphframe?courseid={courseid}&clazzid={clazzid}&cpi={cpi}&ut=t')
        r = s.get('https://mooc2-ans.chaoxing.com/mooc2-ans/questionBankTopic/topicnewgraphdiagramdata',
                  params={'courseid': courseid, 'clazzid': clazzid, 'cpi': cpi, 'ut': 't', 'topicId': 0},
                  timeout=30, verify=False)
        print(f"[{r.status_code}] ct={r.headers.get('Content-Type','')}")
        data = r.json()
        print(f"nodes={len(data.get('nodes', []))} edges={len(data.get('links', []))}")
        for n in data.get('nodes', []):
            print("  " * n.get('level', 0) + f"[L{n.get('level')}] {n.get('topicid')} {n.get('name')}")
        if out:
            with open(out, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            print("saved:", out)
    else:
        r = s.get(action, timeout=25, verify=False)
        print(f"[{r.status_code}] ct={r.headers.get('Content-Type','')} len={len(r.text)}")
        print(r.text[:800])

if __name__ == '__main__':
    main()
