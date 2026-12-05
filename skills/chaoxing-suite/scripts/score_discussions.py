# -*- coding: utf-8 -*-
"""chaoxing-suite · 主题讨论学生评论参与评分
从超星课程读取全部主题讨论回复，按学生聚合打分，输出 Markdown。
用法:
  python score_discussions.py <cookie_file> <courseId> <classId> <cpi> [out.md]
依赖: requests
评分规则见 ../references/discussion-comments.md（透明可调）。
"""
import sys, re, time, json
from collections import defaultdict

# 统一 stdout 为 UTF-8：Windows 控制台/管道默认 cp936，中文输出会被上游误判为乱码。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

def cjk_len(s): return len(re.findall(r'[\u4e00-\u9fff]', s or ''))

def build_session(cookie_file, referer='https://groupweb.chaoxing.com/'):
    import requests
    s = requests.Session()
    s.headers.update({
        'Cookie': open(cookie_file, encoding='utf-8').read().strip(),
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122 Safari/537.36',
        'X-Requested-With': 'XMLHttpRequest', 'Referer': referer,
    })
    return s

def get_discussions(s, courseId, classId, cpi):
    u = f'https://mobilelearn.chaoxing.com/v2/apis/active/pcActivelist?courseId={courseId}&classId={classId}&cpi={cpi}'
    al = s.get(u, timeout=20).json()['data']['activeList']
    return [a for a in al if a.get('activeType') == 5]

def get_bbsid_uuid(s, aid, courseId, classId, cpi):
    u = f'https://mobilelearn.chaoxing.com/v2/apis/discuss/getTopicDiscussInfo?activeId={aid}&courseId={courseId}&classId={classId}&cpi={cpi}'
    d = s.get(u, timeout=20).json()['data']
    return d.get('bbsid'), d.get('uuid')

def get_all_replies(s, bbsid, uuid, courseId, classId, cpi):
    out, last = [], None
    while True:
        q = 'pageSize=20' + (f'&lastValue={last}' if last is not None else '')
        u = (f'https://groupweb.chaoxing.com/pc/invitation/getReplyList?bbsid={bbsid}&uuid={uuid}'
             f'&courseId={courseId}&classId={classId}&cpi={cpi}&{q}')
        j = s.get(u, timeout=20).json()
        ds = j.get('datas') or []
        if not ds: break
        out.extend(ds)
        if (j.get('poff') or {}).get('lastPage') == 1 or len(ds) < 20: break
        last = ds[-1]['id']; time.sleep(0.25)
    return out

def reply_q(cjk, praise, media):
    base = 50 if cjk >= 4 else (40 if cjk >= 2 else 20)
    return min(100, base + min(cjk * 0.8, 30) + min(praise * 4, 10) + min(media * 6, 10))

def main():
    cookie, courseId, classId, cpi = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    out_md = sys.argv[5] if len(sys.argv) > 5 else '评论评分.MD'
    s = build_session(cookie)
    disc = get_discussions(s, courseId, classId, cpi)
    print('主题讨论数:', len(disc))
    R = []
    for a in disc:
        aid, tt = str(a['activeId']), a.get('typeTitle', '')
        try:
            bbsid, uuid = get_bbsid_uuid(s, aid, courseId, classId, cpi)
            if not bbsid: continue
            rl = get_all_replies(s, bbsid, uuid, courseId, classId, cpi)
            for r in rl:
                R.append({'discuss_title': tt, 'name': r.get('creater_name') or '',
                          'puid': str(r.get('createrPuid') or r.get('create_puid') or ''),
                          'content': r.get('content') or '', 'praise': int(r.get('praiseCount') or 0),
                          'imgs': len(r.get('img_data') or []), 'atts': len(r.get('attachment') or [])})
            time.sleep(0.3)
        except Exception as e:
            print(f'[{aid}] ERR {e}')
    json.dump(R, open('_comments_raw.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    n_disc = len(disc)
    st = defaultdict(lambda: {'name': '', 'count': 0, 'discs': set(), 'chars': 0, 'lens': [],
                              'praise': 0, 'media': 0, 'qsum': 0.0})
    for r in R:
        k = r['puid'] or r['name'] or '未知'
        st[k]['name'] = r['name'] or '匿名'
        st[k]['count'] += 1; st[k]['discs'].add(r['discuss_title'])
        c = cjk_len(r['content']); st[k]['chars'] += len(r['content']); st[k]['lens'].append(c)
        st[k]['praise'] += r['praise']; st[k]['media'] += r['imgs'] + r['atts']
        st[k]['qsum'] += reply_q(c, r['praise'], r['imgs'] + r['atts'])
    rows = []
    for k, v in st.items():
        N = v['count']
        rows.append({'name': v['name'], 'count': N, 'discs': len(v['discs']), 'chars': v['chars'],
                     'avg_len': sum(v['lens']) / N, 'praise': v['praise'], 'media': v['media'],
                     'q': round(v['qsum'] / N, 1), 'dscore': round(len(v['discs']) / n_disc * 100, 1)})
    mx = max((r['count'] for r in rows), default=1)
    for r in rows:
        r['qty'] = round(0.6 * (r['count'] / mx * 100) + 0.4 * r['dscore'], 1)
        r['comp'] = round(0.5 * r['qty'] + 0.5 * r['q'], 1)
        r['grade'] = '优秀' if r['comp'] >= 70 else '良好' if r['comp'] >= 60 else '合格' if r['comp'] >= 50 else '需加强'
    rows.sort(key=lambda r: -r['comp'])

    md = [f'# 学生讨论（主题讨论）参与情况评分\n',
          f'> 课程ID {courseId} 班级 {classId}｜共 **{len(R)} 条回复**，分布于 **{len({x["discuss_title"] for x in R})} 个讨论**，**{len(rows)} 名学生**参与发言。\n',
          '## 评分维度与规则（透明可复核）\n',
          '- **数量分 = 0.6×回复次数归一 + 0.4×讨论参与广度**。',
          '- **质量分 = 各条回复质量均值**：单条 = 内容基础分(4+中文字50/2–3字40/近空20) + 长度奖励(每中文字+0.8上限30) + 获赞(每个+4上限10) + 含图/附件(每个+6上限10)。',
          '- **综合分 = 0.5×数量分 + 0.5×质量分**。等级：≥70 优秀 / 60–69 良好 / 50–59 合格 / <50 需加强。',
          '- ⚠️ 质量为代理指标，可反映"是否认真写了内容"，不替代语义深度判断。\n',
          '## 学生排名\n',
          '| 排名 | 学生 | 发言次数 | 参与讨论数 | 累计字数 | 平均每条字数 | 获赞 | 含图/附件 | 数量分 | 质量分 | 综合分 | 等级 |',
          '|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    for i, r in enumerate(rows, 1):
        md.append(f"| {i} | {r['name']} | {r['count']} | {r['discs']} | {r['chars']} | {round(r['avg_len'],0)} | {r['praise']} | {r['media']} | {r['qty']} | {r['q']} | {r['comp']} | {r['grade']} |")
    md.append('\n## 讨论概览\n')
    dn = defaultdict(int)
    for x in R: dn[x['discuss_title']] += 1
    md.append('| 讨论主题 | 回复数 |\n|---|---|')
    for t, n in sorted(dn.items(), key=lambda kv: -kv[1]):
        md.append(f"| {t[:40]} | {n} |")
    open(out_md, 'w', encoding='utf-8').write('\n'.join(md))
    print(f'已写入 {out_md}（{len(rows)} 名学生，{len(R)} 条回复）')

if __name__ == '__main__':
    main()
