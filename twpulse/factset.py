"""FactSet 供應鏈關係。資料在 config/factset.csv（由 ops/make_factset.py 從匯出檔整理），獨立一份，刪掉就等於拿掉。

FactSet 不提供逐筆原文連結，所以這批關係不寫進 relationship 表，也不算「有原文」。
只放供應商與客戶；夥伴（投資、合作、通路）不是供應關係，不收。
"""
import csv
import json
from collections import defaultdict

from .db import ROOT


WHO = ['供應商揭露', '客戶揭露', '雙方揭露', '多種揭露', '未註明']


def rows(path=None):
    p = path or ROOT / 'config/factset.csv'
    if not p.exists():
        return []
    with open(p, encoding='utf-8') as f:
        return list(csv.DictReader(f))


def firms(path=None):
    p = path or ROOT / 'config/factset_firms.csv'
    with open(p, encoding='utf-8') as f:
        return {r['id']: r for r in csv.DictReader(f)}


def merge(A, rel=None, book=None):
    """把 FactSet 關係併進資金地圖。有原文的以原文為準，只加註 FactSet 也有。"""
    rel = rows() if rel is None else rel
    if not rel:
        return A
    book = firms() if book is None else book
    tick = {r['t']: r['id'] for r in A['rows']}
    known = {r['id'] for r in A['rows']} | {o['id'] for o in A['out']}
    cities = json.loads((ROOT / 'config/cities.json').read_text(encoding='utf-8'))

    def who(k):
        if k.startswith('T:'):
            return tick.get(k[2:])                       # 已下市或改代號就不畫
        if k not in known:
            b = book.get(k)
            if b is None or not b['name']:               # 指向本站其他來源的公司，那個來源這次沒到
                return None
            p = cities.get(k) or ([b['city'], float(b['lon']), float(b['lat'])] if b['lon'] else [None] * 3)
            A['out'].append(dict(id=k, n=b['name'], k=b['country'], p=p[0], lo=p[1], la=p[2]))
            known.add(k)
        return k

    docs = defaultdict(list)
    for e in A['edges']:
        docs[e[0], e[1]].append(e)
    only, both, lost, at = [], 0, 0, max(r['read_at'] for r in rel)
    for r in rel:
        if any(k.startswith('T:') and k[2:] not in tick for k in (r['src'], r['dst'])):
            lost += 1
            continue
        a, b = who(r['src']), who(r['dst'])
        if not a or not b:
            lost += 1
            continue
        v = dict(w=r['who'])
        if docs.get((a, b)) or docs.get((b, a)):
            both += 1
            for e in docs.get((a, b), []) + docs.get((b, a), []):
                opposite = int((e[0], e[1]) != (a, b))
                if len(e) < 8:
                    e += [None] * (7 - len(e)) + [dict(v, x=opposite)]
                elif not opposite:
                    e[7] = dict(v, x=0)  # 雙向往來以同方向為準，不依 CSV 讀取順序。
            continue
        only.append((a, b, WHO.index(r['who'])))
    for o in A['out']:                                       # 產業別：首頁把國際大廠分組用
        s = book.get(o['id'], {}).get('sector')
        if s:
            o['sec'] = s
    # 只有 FactSet 的關係上萬筆，用公司序號存，前端載入時再展開成一般的關係
    ix = {x['id']: k for k, x in enumerate([*A['rows'], *A['out']])}
    A['fs'] = dict(rel=[[ix[a], ix[b], w] for a, b, w in only], who=WHO, only=len(only), both=both, lost=lost, at=at)
    return A
