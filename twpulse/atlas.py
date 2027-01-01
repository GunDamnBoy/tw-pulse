"""資金地圖的資料：把快照、公司位置、市值、季報、關係併成一份前端可直接畫的 JSON。所有比率在這裡算完。"""
import json
import math
import re
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal as D
from statistics import median

from . import factset, metrics as M, publish
from .db import ROOT
from .metrics import dec
from .normalize import point

COUNTRY = {'US': '美國', 'JP': '日本', 'NL': '荷蘭', 'CH': '瑞士', 'DE': '德國', 'IT': '義大利', 'DK': '丹麥', 'CN': '中國', 'KR': '韓國', 'ZZ': '海外，所在地未查', 'TW': '台灣', 'GOV': '政府與國營'}
f = publish.f


def pct(a, b):
    return None if a is None or not b else f(D(str(a)) / D(str(b)) * 100, 2)


def won(e):
    """政府採購的關係，品項改寫成筆數與合計金額（只加原文寫明的決標金額）。"""
    v = [re.search(r'決標金額 ([\d,]+) 萬元', x['claim']) for x in e['ev'] if x['doc'].startswith('G01-')]
    if not v or not all(v):
        return e['product']
    return f'政府採購 {len(v)} 筆，共 {sum(int(m[1].replace(",", "")) for m in v) / 1e4:,.1f} 億元'


def build(con, snap):
    allow, as_of = publish.ALLOW[snap['profile']], snap['as_of']
    rights = {r[0]: r[1] for r in con.execute('SELECT doc_id,rights FROM document')}
    hq = {r['issuer_id']: (r['city'], r['site_name']) for r in con.execute("SELECT * FROM facility WHERE site_kind='hq' AND known_at<=?", (as_of,))
          if allow is None or rights[r['doc_id']] in allow}
    fact = defaultdict(dict)
    for r in con.execute("SELECT * FROM fact WHERE (metric LIKE 'fin%' OR metric='shares_outstanding') AND known_at<=? ORDER BY period_end,known_at", (as_of,)):
        if allow is None or rights[r['doc_id']] in allow:
            if r['period_end'] != fact[r['issuer_id']].get('_p' + r['metric']) or r['value'] is not None:
                fact[r['issuer_id']][r['metric']] = dec(r['value'])
                fact[r['issuer_id']]['_p' + r['metric']] = r['period_end']
    ind_name = {t['id']: t['name'] for t in snap['themes'] if t['layer'] == 'industry'}
    ind_ids = sorted(ind_name)
    issuers = {s[3] for s in snap['sec']}
    period, latest, new_count = M.revenue_periods(snap['revenue'], issuers, snap['trade_day'])
    comparison = {i: snap['revenue'].get(i, {}).get(period, {}) for i in issuers}
    reported = {i for i, data in comparison.items() if data.get('v') is not None}
    growth = {i: comparison[i]['yoy'] for i in reported if comparison[i].get('yoy') is not None}
    rows, groups = [], defaultdict(list)
    for sid, tk, name, iid, ven, ind, px, chg, amt, st in snap['sec']:
        x, rv = fact[iid], snap['revenue'].get(iid, {})
        revenue_period = max((p for p, data in rv.items()
                              if p[:7] <= snap['trade_day'][:7] and data.get('v') is not None), default=None)
        rv = rv.get(revenue_period, {})
        sh = x.get('shares_outstanding')
        mcap = float(sh * D(str(px))) if sh and px else None
        prev = D(str(px)) - D(str(chg)) if px is not None and chg is not None else None
        c = f((D(str(px)) / prev - 1) * 100, 2) if prev and prev > 0 else None
        flow = snap['flows'].get(sid, {}).get('total', {}).get('G', [None])[0]
        fin = None
        if x.get('fin_eps') is not None:
            end = x['_pfin_eps']
            same = lambda k: x.get(k) if x.get('_p' + k) == end else None
            fin = [int(end[:4]), int(end[5:7]) // 3, f(same('fin_revenue'), 0), pct(same('fin_gross'), same('fin_revenue')), pct(same('fin_operating'), same('fin_revenue')), pct(same('fin_net'), same('fin_revenue')),
                   f(same('fin_eps')), f(same('fin_bvps'))]
        rows.append(dict(id=iid, sid=sid, t=tk, n=name, v=0 if ven == 'TWSE' else 1, i=ind_ids.index(ind) if ind in ind_name else None, px=px, c=c, m=mcap and round(mcap / 1e8, 2), a=amt and round(amt / 1e8, 3),
                         fl=None if flow is None else round(flow / 1e8, 3), rv=None if rv.get('v') is None else round(rv['v'] / 1e8, 2), g=f(rv.get('yoy'), 1), f=fin,
                         revenue_period=revenue_period, comparison_yoy=f(growth.get(iid), 1)))
        if iid in hq:
            groups[hq[iid]].append(rows[-1])
    # 同一個鄉鎮市區的公司由市值大到小，從中心往外螺旋散開
    for (city, town), g in groups.items():
        town = '' if town.startswith('（') else town
        lon, lat, rad = point(city, town)
        g.sort(key=lambda r: -(r['m'] or 0))
        rad = min(rad, .055) * min(1, .35 + len(g) / 60)
        for k, r in enumerate(g):
            q, a = rad * math.sqrt(k / max(len(g), 6)), k * 2.399963
            r['lo'], r['la'] = round(lon + q * math.cos(a) / math.cos(math.radians(lat)), 4), round(lat + q * math.sin(a), 4)
            r['p'] = city + town if town else city + '（僅到縣市）'
    cities = json.loads((ROOT / 'config/cities.json').read_text(encoding='utf-8'))
    have = {r['id'] for r in rows}
    jur = {r[0]: r[1] for r in con.execute('SELECT issuer_id,jurisdiction FROM issuer')}
    org = {r['issuer_id']: (r['city'], r['site_name']) for r in con.execute("SELECT * FROM facility WHERE site_kind='org' AND known_at<=?", (as_of,))
           if allow is None or rights[r['doc_id']] in allow}
    out = []
    for i, n in sorted(snap['issuers'].items()):
        if i not in have:
            c = cities.get(i)
            if i in org:
                city, town = org[i]
                town = '' if town.startswith('（') else town
                c = [city + town, *point(city, town)[:2]]
            out.append(dict(id=i, n=n, k=COUNTRY.get(jur.get(i), jur.get(i)), p=c and c[0], lo=c and c[1], la=c and c[2]))
    # 既有證據不改寫；同一筆關係後來補了名單原件，顯示時才更新這句說明
    note = lambda e, v: v['limitation'].replace('尚未直接核對名單原件', '名單原件已另附') if any(x['doc'] == 'DOC-apple22' for x in e['ev']) else v['limitation']
    edges = [[e['src'], e['dst'], e['kind'], won(e), e['sku'], [[v['doc'], v['claim'], note(e, v), v['locator']] for v in e['ev']]] for e in snap['edges']]
    docs = {d: [v['uri'], v['published'] or ''] for d, v in snap['docs'].items() if any(d == x[0] for e in edges for x in e[5])}

    # 產業彙總：漲跌以成交額加權，營收取中位數
    inds = []
    for k, t in enumerate(ind_ids):
        g = [r for r in rows if r['i'] == k]
        w = [r for r in g if r['c'] is not None and r['a']]
        amt = sum(r['a'] for r in w)
        members = {r['id'] for r in g} & reported
        y = [growth[i] for i in members if i in growth]
        fl = [r['fl'] for r in g if r['fl'] is not None]
        inds.append(dict(id=t, n=ind_name[t], c=round(sum(r['c'] * r['a'] for r in w) / amt, 2) if amt else None, y=round(median(y), 1) if y else None, a=round(sum(r['a'] or 0 for r in g), 1), k=len(g),
                         up=sum(r['c'] > 0 for r in w), dn=sum(r['c'] < 0 for r in w), m=round(sum(r['m'] or 0 for r in g), 0), fl=round(sum(fl), 2) if fl else None, fk=len(fl),
                         revenue_period=period, revenue_reported=len(members), revenue_comparable=len(y)))
    ally = list(growth.values())
    A = dict(mid=round(median(ally), 1) if ally else None, id=snap['id'], cls=snap['cls'], day=snap['trade_day'], as_of=as_of, status=snap['status'], month=period and int(period[5:7]),
             revenue_period=period, revenue_reported=len(reported), revenue_comparable=len(ally),
             latest_revenue_period=latest, latest_revenue_reported=new_count, revenue_total=len(issuers),
             rows=rows, out=out, edges=edges, docs=docs, inds=inds, facts=recap(rows, inds, edges, period),
                lost=sum('lo' not in r for r in rows), health=snap.get('health', {}))
    if snap['cls'] == 'official':
        A.update(rotation(con, snap, allow, {i['id']: i['n'] for i in inds}))
    if snap['cls'] == 'official':
        factset.merge(A)                                 # 使用者 2026-12-29 確認合約允許公開顯示與批量匯出
    if snap['profile'] == 'internal' and snap['cls'] == 'official' and (ROOT / 'data/lseg.sqlite').exists():
        from . import lseg                               # 選用：Refinitiv 只進內部版，公開站的程式庫沒有這個模組
        return lseg.merge(A)
    return A


def rotation(con, snap, allow, names, frames=20):
    """板塊輪動。只用有法人檔的市場；每一幀只用次一交易日開盤前（台北 07:59）已知的資料。

    單一公司缺一天不讓整個產業消失：五日視窗到齊 97%、二十日視窗到齊 90% 才算，取實際有資料的平均。
    """
    ven = [v for v in snap['venues'] if snap['has'][v]]
    if not ven:
        return {}
    ven = ven if len(ven) == 1 else [None]               # 兩市場都有就看全市場
    v = ven[0]
    base = [x for x in snap['venues'] if v in (None, x)]
    got = {x: {r[0] for r in con.execute("SELECT trade_day FROM arrival WHERE venue=? AND dataset='flow' AND complete=1 AND trade_day<=?", (x, snap['trade_day']))} for x in base}
    days = sorted(set.intersection(*got.values()))
    out = dict(hist=dict(have=len(days), need=20, scope=v or 'ALL'))
    seq = []
    for d in days[19:][-frames:]:
        P = M.Panel(con, d, f'{d}T23:59:59Z', 20, allow)
        rec = {}
        for t in names:
            w = M.theme(P, t, venue=v)['windows']
            a, b = w[5], w[20]
            if not a['need'] or a['have'] / a['need'] < .97 or b['have'] / b['need'] < .9:
                continue
            x, z = a['partial'], b['partial']
            y = x / (D(5) * a['have'] / a['need']) - z / (D(20) * b['have'] / b['need'])
            rec[t] = [None, f(x), f(y), f(z), None]
        if rec:
            seq.append([d, rec])
    if seq:
        size = {k: max((max(abs(r[k][1] or 0), abs(r[k][3] or 0)) for _, r in seq if k in r), default=0) for k in names}
        top = sorted((k for k in names if size[k]), key=lambda k: -size[k])[:12]      # 只畫金額最大的 12 個產業，其餘擠在原點看不清楚
        seq = [[d, {k: r[k] for k in top if k in r}] for d, r in seq]
        out['frames'] = dict(names={k: names[k] for k in top}, frames=seq, scope=v or 'ALL')
    return out


def recap(rows, inds, edges, period):
    """今天三件事。每件事都由上面的數字挑出來，不寫原因。"""
    up = lambda v, d=1: f'{D(str(abs(v))).quantize(D(1).scaleb(-d), ROUND_HALF_UP):,}'      # 和網頁的進位一致
    s = lambda v, d=1: ('＋' if v > 0 else '−' if v < 0 else '') + up(v, d)
    out = []
    big = [i for i in inds if i['a'] >= 50 and i['c'] is not None]
    if big:
        hi, lo = max(big, key=lambda i: i['c']), min(big, key=lambda i: i['c'])
        out.append(dict(tag='產業兩端', ind=hi['id'], text=f'{hi["n"]}最強，成交額加權 {s(hi["c"])}%。{lo["n"]}最弱，{s(lo["c"])}%。'))
    odd = [r for r in rows if r['c'] is not None and r['comparison_yoy'] is not None and r['m'] and r['m'] > 1000 and r['c'] <= -3 and r['comparison_yoy'] >= 30]
    if odd:
        r = max(odd, key=lambda r: r['m'])
        period = period[:7].replace('-', ' 年 ') + ' 月'
        out.append(dict(tag='股價與營收反向', id=r['id'], text=f'{r["n"]}跌 {up(r["c"])}%，但{period}營收年增 {r["comparison_yoy"]:.0f}%。市值千億以上有 {len(odd)} 家這樣。'))
    by = {r['id']: r for r in rows}
    hub = defaultdict(set)
    for a, b, *_ in edges:
        if a in by:
            hub[b].add(a)
    ok = [(h, [by[x]['c'] for x in v if by[x]['c'] is not None]) for h, v in hub.items() if h in by]
    ok = [(h, c) for h, c in ok if len(c) >= 5]
    if ok:
        h, c = max(ok, key=lambda x: len(x[1]))
        out.append(dict(tag='供應鏈', id=h, text=f'{by[h]["n"]}當日 {s(by[h]["c"] or 0)}%。有原文的上市櫃供應商 {len(c)} 家，{sum(x > 0 for x in c)} 家漲、{sum(x < 0 for x in c)} 家跌。'))
    return out
