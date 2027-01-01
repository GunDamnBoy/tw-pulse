"""首頁：把 atlas.json 整理成文字、圖與 home.json。只讀資料，不改任何計算。"""
import json
import math
import re
from collections import defaultdict
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from html import escape as E
from zoneinfo import ZoneInfo

DIGITS = '零一二三四五六七八九'
DOMESTIC = ('政府與國營', '台灣')


def cn(n):
    if n >= 100:
        return '一百'
    if n < 10:
        return DIGITS[n]
    return ('' if n < 20 else DIGITS[n // 10]) + '十' + (DIGITS[n % 10] if n % 10 else '')


def fix(v, d=1):
    """四捨五入到小數第 d 位。用十進位算，和網頁上的 toLocaleString 一致，同一個數字不會一處 1.1、一處 1.2。"""
    return str(Decimal(str(v)).quantize(Decimal(1).scaleb(-d), ROUND_HALF_UP))


def signed(v, d=1):
    if v is None:
        return '—'
    if abs(v) < .5 * 10 ** -d:
        return f'{0:.{d}f}%'
    return ('＋' if v > 0 else '−') + fix(abs(v), d) + '%'


def verb(v, d=1):
    return '持平' if abs(v) < .5 * 10 ** -d else ('漲 ' if v > 0 else '跌 ') + fix(abs(v), d) + '%'


def tone(v):
    return '' if not v else 'up' if v > 0 else 'dn'


def money(v):
    return '—' if v is None else f'{v / 1e4:.1f} 兆' if v >= 1e4 else f'{v:,.0f} 億'


def breadth(up, dn):
    r = up / (up + dn) if up + dn else .5
    for cut, text in ((.7, '大多數公司上漲。'), (.53, '漲的比跌的多。'), (.47, '漲跌家數相當。'), (.3, '跌的比漲的多。')):
        if r >= cut:
            return text
    return '大多數公司下跌。'


def summarize(A):
    R = A['rows']
    total = sum(r['a'] or 0 for r in R)
    inds = [d for d in A['inds'] if d.get('a') and d.get('c') is not None]
    if not total or not inds:
        return None
    lead = max(inds, key=lambda d: d['a'])
    order = sorted(inds, key=lambda d: d['c'])
    known = [r for r in R if r['c'] is not None]
    by = {r['id']: r for r in R} | {o['id']: o for o in A['out']}
    customers, public = defaultdict(set), defaultdict(set)
    for e in A['edges']:
        a, b = by[e[0]], by[e[1]]
        if e[5] and 't' in a and 't' not in b:
            (public if b['k'] in DOMESTIC else customers)[b['id']].add(a['id'])
    rank = lambda d: sorted(d.items(), key=lambda x: (-len(x[1]), by[x[0]]['n']))
    return dict(day=A['day'], total=total, inds=inds, lead=lead, share=round(lead['a'] / total * 100), hi=order[-1], lo=order[0],
                up=sum(r['c'] > 0 for r in known), dn=sum(r['c'] < 0 for r in known), flat=sum(r['c'] == 0 for r in known),
                top20=round(sum(sorted((r['a'] or 0 for r in R), reverse=True)[:20]) / total * 100),
                customers=[(by[k], v) for k, v in rank(customers)], public=[(by[k], v) for k, v in rank(public)],
                active=sorted((r for r in R if r['a']), key=lambda r: -r['a']))


def export(A, H):
    """首頁程式要用的欄位。公司列的順序：代號、名稱、產業、地點、經度、緯度、成交額、漲跌、市值。"""
    places, inds, index = {}, {}, {}
    rows = []
    for i, r in enumerate(A['rows']):
        index[r['id']] = i
        ind = A['inds'][r['i']]['n'] if r.get('i') is not None else ''
        rows.append([r['t'], r['n'], inds.setdefault(ind, len(inds)), places.setdefault(r.get('p') or '', len(places)),
                     r.get('lo'), r.get('la'), r['a'], r['c'], r['m']])
    return dict(day=A['day'], health=A.get('health'), rows=rows, inds=list(inds), places=list(places),
                customers=[dict(id=c['id'], n=c['n'], l=sorted(index[i] for i in l)) for c, l in H['customers']])


def swarm(H, wide):
    """各產業排在同一條漲跌尺上。面積是成交額；放不下時往兩側讓位，不改漲跌位置。"""
    W, T = (1300, 560) if wide else (354, 820)
    length, low, high, pad, em = (W, 0, T - 44, 70, 15) if wide else (T, 48, W, 40, 14)
    lo, hi = min(-1, min(d['c'] for d in H['inds'])), max(1, max(d['c'] for d in H['inds']))
    span, mid = hi - lo, (low + high) / 2
    along = lambda v: pad + ((v - lo) if wide else (hi - v)) / span * (length - 2 * pad)
    biggest, edge = (112 if wide else 66), pad
    while True:                             # 先用最大的圓試排。有圓找不到空位，就整組縮小再排一次。
        k, pad = biggest / math.sqrt(H['lead']['a']), edge
        size = lambda d: max(4 if wide else 3, k * math.sqrt(d['a']))
        while any(not size(d) <= along(d['c']) <= length - size(d) for d in H['inds']):
            pad += 2                        # 最大的產業剛好最強或最弱時，尺的兩端往內縮。
        put, marks = [], []
        for d in sorted(H['inds'], key=lambda d: -d['a']):
            r, x = size(d), along(d['c'])
            y = next((y for step in range(int(high - low)) for y in (mid - step, mid + step)
                      if low + r <= y <= high - r and all((x - a) ** 2 + (y - b) ** 2 >= (r + q + 2) ** 2 for a, b, q in put)), None)
            if y is None:
                break
            put.append((x, y, r))
            marks.append((d, r, *((x, y) if wide else (y, x))))
        if len(marks) == len(H['inds']) or biggest < 20:
            break
        biggest *= .95
    out, words = [], []
    for d, r, x, y in marks:
        name = E(d['n'])
        out.append(f'<a href="map.html#ind-{d["id"]}"><title>{name} {signed(d["c"])}，成交占 {d["a"] / H["total"] * 100:.1f}%</title><circle class="{tone(d["c"])}" cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}"/></a>')
        half = len(d['n']) * em / 2 + 3
        if math.hypot(half, 14) < r:
            words.append(f'<text x="{x:.0f}" y="{y - 1:.0f}" class="in">{name}</text><text x="{x:.0f}" y="{y + 18:.0f}" class="in v">{signed(d["c"])}</text>')
        elif d in (H['hi'], H['lo']):       # 最強與最弱一定要有名字，找一塊不壓到圓的位置。
            half = max(half, 26)
            spots = [(x, y - r - 26), (x, y + r + 22), (x + r + half + 6, y - 2), (x - r - half - 6, y - 2), (x, y - r - 60), (x, y + r + 56)]
            clear = lambda s: min(math.hypot(max(abs(s[0] - a) - half, 0), max(abs(s[1] + 4 - b) - 20, 0)) - q for _, q, a, b in marks) - 999 * (s[0] - half < 0 or s[0] + half > W or s[1] < 14)
            a, b = next((s for s in spots if clear(s) > 1), max(spots, key=clear))
            words.append(f'<text x="{a:.0f}" y="{b:.0f}">{name}</text><text x="{a:.0f}" y="{b + 18:.0f}" class="v">{signed(d["c"])}</text>')
    unit = next(u for u in (1, 2, 5, 10, 20) if span / u <= 8)
    ticks = [i * unit for i in range(math.ceil(lo / unit), math.floor(hi / unit) + 1)]
    grid = ''.join((f'<path class="{"zero" if not t else ""}" d="M{along(t):.0f} 0V{T - 34}"/><text x="{along(t):.0f}" y="{T - 8}" class="tick">{signed(t, 0)}</text>' if wide else
                    f'<path class="{"zero" if not t else ""}" d="M44 {along(t):.0f}H{W}"/><text x="0" y="{along(t) + 5:.0f}" class="tick l">{signed(t, 0)}</text>') for t in ticks)
    return f'<svg class="swarm {"wide" if wide else "tall"}" viewBox="0 0 {W} {T}" role="img" aria-label="各產業漲跌與成交額，完整數字見下方清單"><g class="grid">{grid}</g>{"".join(out)}<g class="words">{"".join(words)}</g></svg>'


def company(r, A, rank):
    ind = A['inds'][r['i']]['n'] if r.get('i') is not None else ''
    return (f'<li><a href="map.html#co-{E(r["t"])}"><i>{rank}</i><b>{E(r["n"])}</b><small>{E(r["t"])}　{E(ind)}</small>'
            f'<span class="{tone(r["c"])}">{signed(r["c"])}</span><em>{money(r["a"])}</em></a></li>')


def spaced(s):
    return re.sub(r'(?<=[\u4e00-\u9fff])(?=\d)', ' ', s)


def fact(f, A):
    tick = {r['id']: r['t'] for r in A['rows']}
    link = f'co-{tick.get(f["id"], f["id"])}' if f.get('id') else f'ind-{f["ind"]}'
    return f'<a class="fact" href="map.html#{E(link)}"><small>{E(f["tag"])}</small><p>{E(spaced(f["text"]))}</p></a>'


def fields(A, H):
    hi, lo, lead = H['hi'], H['lo'], H['lead']
    second = f'{cn(H["share"])}元在{lead["n"]}。'
    top = H['customers'][0] if H['customers'] else None
    lines = sum(len(v) for _, v in H['customers'])
    link = lambda c, v: f'<li><a href="map.html#co-{E(c["id"])}">{E(c["n"])} <b>{len(v)}</b></a></li>'
    at = datetime.fromisoformat(A['as_of'].replace('Z', '+00:00')).astimezone(ZoneInfo('Asia/Taipei')).strftime('%Y-%m-%d %H:%M') if A.get('as_of') else '時間不明'
    return dict(
        day=H['day'], share=H['share'], lead=E(lead['n']), second=E(second), long='long' if len(second) > 9 else '',
        copy=f'上漲 {H["up"]:,} 家，下跌 {H["dn"]:,} 家。{E(hi["n"])}最強，{verb(hi["c"])}。{E(lo["n"])}最弱，{verb(lo["c"])}。成交最多的二十家公司，占全市場 {H["top20"]}%。全市場成交 {money(H["total"])}元，上市與上櫃合計。',
        breadth=breadth(H['up'], H['dn']), up=f'{H["up"]:,}', dn=f'{H["dn"]:,}', flat=f'{H["flat"]:,}', ups=H['up'], dns=H['dn'], flats=H['flat'],
        facts=''.join(fact(f, A) for f in A['facts']),
        extremes=f'{E(hi["n"])}最強，<wbr>{E(lo["n"])}最弱。' if hi['c'] > 0 > lo['c'] else f'所有產業都上漲，<wbr>{E(hi["n"])}最多。' if lo['c'] >= 0 else f'所有產業都下跌，<wbr>{E(lo["n"])}最多。',
        ind_count=cn(len(H['inds'])) if len(H['inds']) < 100 else len(H['inds']), swarm=swarm(H, True) + swarm(H, False),
        ind_rows=''.join(f'<li><a href="map.html#ind-{d["id"]}"><b>{E(d["n"])}</b><span class="{tone(d["c"])}">{signed(d["c"])}</span><em>{d["a"] / H["total"] * 100:.1f}%</em></a></li>' for d in sorted(H['inds'], key=lambda d: -d['c'])),
        supply=f'往來最多的是{E(top[0]["n"])}。' if top else '供應鏈資料尚未到齊。', customers=len(H['customers']), lines=lines,
        customer_rows=''.join(link(c, v) for c, v in H['customers']), public_rows=''.join(link(c, v) for c, v in H['public'][:12]),
        busiest=E(H['active'][0]['n']), companies=''.join(company(r, A, i + 1) for i, r in enumerate(H['active'][:20])), company_count=f'{len(A["rows"]):,}',
        ind_note=f'另有 {len(A["inds"]) - len(H["inds"])} 個產業當天沒有成交。' if len(A['inds']) > len(H['inds']) else '',
        idle=f'其中 {len(A["rows"]) - H["up"] - H["dn"] - H["flat"]:,} 家當天沒有漲跌資料，多半是沒有成交。' if len(A['rows']) > H['up'] + H['dn'] + H['flat'] else '',
        revenue=E(f'{A["revenue_period"][:4]} 年 {int(A["revenue_period"][5:7])} 月') if A.get('revenue_period') else '尚未取得', docs=sum(bool(e[5]) for e in A['edges']), lost=A.get('lost', 0), at=at)


def hero(path, A, H):
    """把首頁標題寫進索引，日軌門面讀這一段。只改打包後的副本，不動累積的歷史。"""
    if not path.exists():
        return
    I = json.loads(path.read_text(encoding='utf-8'))
    hi, lo, lead = H['hi'], H['lo'], H['lead']
    I['hero'] = dict(date=H['day'], headline=f'每一百元成交，{cn(H["share"])}元在{lead["n"]}。', breadth=breadth(H['up'], H['dn']),
                     total=round(H['total'], 1), up=H['up'], dn=H['dn'], flat=H['flat'], top20=H['top20'],
                     lead=dict(name=lead['n'], share=H['share']), best=dict(name=hi['n'], chg=hi['c']), worst=dict(name=lo['n'], chg=lo['c']))
    path.write_text(json.dumps(I, ensure_ascii=False, indent=1), encoding='utf-8')


def write(dest):
    """在打包好的資料夾裡完成首頁。資料不足時不動範本，由發布前檢查擋下。"""
    source, page = dest / 'data/public/official/atlas.json', dest / 'index.html'
    if not source.exists() or not page.exists():
        return False
    A = json.loads(source.read_text(encoding='utf-8'))
    H = summarize(A)
    if not H:
        return False
    html = page.read_text(encoding='utf-8')
    for k, v in fields(A, H).items():
        html = html.replace('{{' + k + '}}', str(v))
    page.write_text(html, encoding='utf-8')
    (dest / 'home.json').write_text(json.dumps(export(A, H), ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    hero(dest / 'data/public/index.json', A, H)
    # 資料過期的判斷與互動地圖共用同一段程式。
    (dest / 'quality.js').write_text((dest / 'atlas.js').read_text(encoding='utf-8').split('(async()=>{', 1)[0], encoding='utf-8')
    return True
