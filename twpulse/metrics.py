"""研究指標。唯一的計算位置：前端只顯示，不重算。

金額全程用 Decimal，單位元。每個加總都帶「有值／應有」筆數；缺任何一格，
value 就是 None，只在 partial 給出已涵蓋部分，不拿前一日或零去補。

口徑
  G（逐日收盤）＝ Σ_日 Σ_股 權重 × 淨股數 × 當日收盤。可跨日、跨法人加總，預設。
  F（期末收盤）＝ Σ_股 期末收盤 × Σ_日 權重 × 淨股數。跨分割先換算股數，未登錄的公司行動一律中斷。
"""
import datetime as dt
import json
from collections import defaultdict
from decimal import Decimal as D
from statistics import median

FORMULA = '2026.12-1'
INVESTORS = ('total', 'foreign', 'trust', 'dealer')
WINDOWS = (1, 5, 20)
ZERO = D(0)


def dec(v):
    return None if v is None else D(str(v))


def phase(x, y):
    if x is None or y is None:
        return None
    if abs(x) < D('0.1') or abs(y) < D('0.1'):       # 單位元，等同落在軸上
        return '軸上'
    return ('買超增強' if y > 0 else '買超放緩') if x > 0 else ('賣超緩和' if y > 0 else '賣超加深')


class Agg:
    """帶涵蓋率的加總。"""
    __slots__ = ('sum', 'have', 'need', 'why')

    def __init__(self):
        self.sum, self.have, self.need, self.why = ZERO, 0, 0, defaultdict(int)

    def add(self, v, why=None):
        self.need += 1
        if v is None:
            self.why[why or 'missing'] += 1
        else:
            self.sum += v
            self.have += 1

    @property
    def value(self):
        return self.sum if self.need and self.have == self.need else None

    @property
    def partial(self):
        return self.sum if self.have else None


class Panel:
    """某個 as_of 看得到的一段交易資料。rights 不在 allow 內的來源視為未取得。"""

    def __init__(self, con, trade_day, as_of, depth=20, allow=None):
        self.con, self.day, self.as_of, self.allow = con, trade_day, as_of, allow
        q = lambda s, *a: con.execute(s, a).fetchall()
        self.rights = {r['doc_id']: r['rights'] for r in q('SELECT doc_id,rights FROM document')}
        ok = lambda r: allow is None or self.rights[r['doc_id']] in allow
        self.sec = {r['sid']: dict(r) for r in q('SELECT * FROM security')}
        self.days = {}
        for r in q('SELECT venue,trade_day FROM session WHERE open_flag=1 AND trade_day<=? ORDER BY trade_day DESC', trade_day):
            d = self.days.setdefault(r['venue'], [])
            if len(d) < depth:
                d.append(r['trade_day'])
        first_quote = {r['venue']: r['d'] for r in q("SELECT venue,MIN(trade_day) d FROM arrival WHERE dataset='quote' AND known_at<=? GROUP BY venue", as_of)}
        for v, d in self.days.items():
            d.reverse()
            # 開始收集以前的日曆日不算缺漏，算歷史不足
            self.days[v] = [x for x in d if x >= first_quote.get(v, '9999')]
        lo = min((d[0] for d in self.days.values() if d), default=trade_day)
        self.quote, self.flow, self.fdoc, self.arr = {}, {}, {}, {}
        for r in q('SELECT * FROM quote WHERE trade_day BETWEEN ? AND ? AND known_at<=? ORDER BY known_at', lo, trade_day, as_of):
            if ok(r):
                self.quote[r['sid'], r['trade_day']] = (dec(r['close_twd']), dec(r['change_twd']), r['turnover_twd'], r['status'])
        self.scopes = defaultdict(set)
        # 同一市場同一日有兩種範圍時，整個市場擇一，不逐股混用
        pick, flow_arrivals = {}, {}
        for r in q("SELECT * FROM arrival WHERE trade_day BETWEEN ? AND ? AND known_at<=? ORDER BY known_at", lo, trade_day, as_of):
            if not ok(r):
                self.arr.setdefault((r['venue'], r['trade_day'], r['dataset']), 'withheld')
                continue
            self.arr[r['venue'], r['trade_day'], r['dataset']] = 'complete' if r['complete'] else 'partial'
            if r['dataset'] == 'flow':
                flow_arrivals[r['venue'], r['trade_day'], r['scope']] = 'complete' if r['complete'] else 'partial'
                pick.setdefault(r['venue'], defaultdict(set))[r['scope']].add(r['trade_day'])
        self.scope = {}
        for v, by in pick.items():
            self.scope[v] = max(sorted(by), key=lambda s: (trade_day in by[s], len(by[s]), s == 'EX_BLOCK'))
        self.arrived_flow = {(v, d) for v, by in pick.items() for d in by[self.scope[v]]}
        for v, d in self.arrived_flow:
            self.arr[v, d, 'flow'] = flow_arrivals[v, d, self.scope[v]]
        for r in q('SELECT * FROM flow WHERE trade_day BETWEEN ? AND ? AND known_at<=? ORDER BY known_at', lo, trade_day, as_of):
            v = self.sec[r['sid']]['venue']
            if ok(r) and self.scope.setdefault(v, r['scope']) == r['scope']:
                self.flow[r['sid'], r['trade_day']] = dict(foreign=r['foreign_ex_dealer'], trust=r['trust'], dealer=r['dealer_total'], total=r['official_net'])
                self.fdoc[r['sid'], r['trade_day']] = r['doc_id']
        # 被隔離的列不是「沒有買賣」，是「有資料但不可信」，必須算缺漏
        self.isolated = set()
        for r in q("SELECT raw FROM quarantine WHERE tbl='flow' AND status='open'"):
            x = json.loads(r['raw'])
            if (x.get('known_at') or '') and x.get('trade_day'):
                self.isolated.add((x.get('sid'), x['trade_day']))
        self.act = defaultdict(dict)
        for r in q('SELECT * FROM corporate_action WHERE known_at<=? ORDER BY known_at', as_of):
            self.act[r['sid']][r['ex_date']] = dec(r['share_factor'])
        self.member = defaultdict(list)
        for r in q('SELECT * FROM membership WHERE known_at<=? AND (superseded_at IS NULL OR superseded_at>?) ORDER BY theme_id,sid,valid_from', as_of, as_of):
            if ok(r):
                self.member[r['theme_id']].append(dict(r, weight=dec(r['weight'])))
        self.theme = {r['theme_id']: dict(r) for r in q('SELECT * FROM theme')}
        self._g = {}
        self._gap = {}

    # ---- 逐格 ----
    def listed(self, sid, d):
        s = self.sec[sid]
        return s['start_date'] <= d and (s['end_date'] is None or d < s['end_date'])

    def shares(self, sid, d):
        """(淨股數 dict, None) 或 (None, 原因)。檔案已到但沒列名＝當日法人無買賣，記零。"""
        v = self.sec[sid]['venue']
        if self.arr.get((v, d, 'flow')) == 'partial':
            return None, 'flow_partial'
        f = self.flow.get((sid, d))
        if f:
            return f, None
        if (sid, d) in self.isolated:
            return None, 'flow_isolated'
        v = self.sec[sid]['venue']
        if (v, d) in self.arrived_flow and self.arr.get((v, d, 'flow')) == 'complete':
            return dict.fromkeys(INVESTORS, 0), None
        return None, 'flow_withheld' if self.arr.get((v, d, 'flow')) == 'withheld' else 'flow_missing'

    def cell(self, sid, d):
        """G 口徑當日金額：({法人: 元}, None) 或 (None, 原因)。"""
        k = (sid, d)
        if k not in self._g:
            q, why = self.shares(sid, d)
            if q is None:
                self._g[k] = (None, why)
            elif not any(q.values()):
                self._g[k] = (dict.fromkeys(INVESTORS, ZERO), None)
            else:
                p = self.quote.get(k, (None,))[0]
                self._g[k] = ({i: q[i] * p for i in INVESTORS}, None) if p is not None else (None, 'price_missing')
        return self._g[k]

    def gap(self, sid):
        """未登錄的公司行動：參考價與前收差超過一成，或缺參考價但漲跌超過漲跌幅上限。回傳日期清單。"""
        if sid not in self._gap:
            out, prev = [], None
            for d in self.days.get(self.sec[sid]['venue'], []):
                p, c, _, st = self.quote.get((sid, d), (None, None, None, None))
                if p is None:
                    continue
                if prev is not None and d not in self.act.get(sid, {}):
                    ref = p - c if c is not None else p
                    if ref <= 0 or abs(ref / prev - 1) > D('0.11'):
                        out.append(d)
                prev = p
            self._gap[sid] = out
        return self._gap[sid]

    def factor(self, sid, d, end):
        k = D(1)
        for ex, f in self.act.get(sid, {}).items():
            if d < ex <= end:
                k *= f
        return k

    def cell_f(self, sid, d, end):
        q, why = self.shares(sid, d)
        if q is None:
            return None, why
        if not any(q.values()):
            return dict.fromkeys(INVESTORS, ZERO), None
        if any(d < x <= end for x in self.gap(sid)):
            return None, 'unregistered_action'
        p = self.quote.get((sid, end), (None,))[0]
        if p is None:
            return None, 'end_price_missing'
        k = self.factor(sid, d, end)
        return {i: q[i] * k * p for i in INVESTORS}, None

    # ---- 視窗 ----
    def window(self, venue, n):
        return self.days.get(venue, [])[-n:]

    def rows(self, members, n, val, inv, end=None):
        """逐股、逐日的有號金額。members: [(sid, 有效判斷(d)→權重或 None)]"""
        out = {}
        for sid, w in members:
            ds = self.window(self.sec[sid]['venue'], n)
            a, daily = Agg(), {}
            short = n - len(ds)
            for d in ds:
                k = w(d)
                if k is None or not self.listed(sid, d):
                    continue
                c, why = self.cell(sid, d) if val == 'G' else self.cell_f(sid, d, ds[-1])
                v = None if c is None else c[inv] * k
                a.add(v, why)
                daily[d] = v
            if short > 0 and self.sec[sid]['start_date'] < (ds[0] if ds else self.day):
                for _ in range(short):
                    a.add(None, 'history_short')
            out[sid] = (a, daily)
        return out

    def members(self, theme, mode='full', layer='research', venue=None):
        """有效權重函式。mode: full 每主題全額；split 按當日有效研究標籤數均分。venue 限定單一市場。"""
        rows = defaultdict(list)
        for m in self.member.get(theme, []):
            if venue in (None, self.sec[m['sid']]['venue']):
                rows[m['sid']].append(m)

        def fn(sid, ms):
            def w(d):
                for m in ms:
                    if m['valid_from'] <= d and (m['valid_to'] is None or d < m['valid_to']):
                        return m['weight'] / self.tags(sid, d, layer) if mode == 'split' else m['weight']
            return w
        return [(sid, fn(sid, ms)) for sid, ms in sorted(rows.items())]

    def tags(self, sid, d, layer):
        if not hasattr(self, '_tag'):
            self._tag = defaultdict(list)
            for t, ms in self.member.items():
                for m in ms:
                    self._tag[m['sid'], self.theme[t]['layer']].append(m)
        return sum(1 for m in self._tag[sid, layer] if m['valid_from'] <= d and (m['valid_to'] is None or d < m['valid_to']))


def leader(vals):
    """最大同向股與占比。vals: {sid: 金額}。淨額為零不選。"""
    net = sum(vals.values(), ZERO)
    if net == 0:
        return None, None, None
    same = {s: v for s, v in vals.items() if (v > 0) == (net > 0) and v != 0}
    s = min(same, key=lambda k: (-abs(same[k]), k))
    return s, abs(same[s]) / abs(sum(same.values())), net - same[s]


def summarise(rows_by_n):
    """{n: rows()} → 主題指標。"""
    out = {}
    for n, rows in rows_by_n.items():
        t = Agg()
        for a, _ in rows.values():
            t.sum += a.sum
            t.have += a.have
            t.need += a.need
            for k, c in a.why.items():
                t.why[k] += c
        # 廣度與領先股只看這個視窗完全有值的股票
        full = {s: a.sum for s, (a, _) in rows.items() if a.value is not None}
        live = [s for s, (a, _) in rows.items() if a.need]
        top, conc, resid = leader(full)
        # 逐日扣當日最大：每天各自找領先股
        days = sorted({d for _, dl in rows.values() for d in dl})
        rd, okd = ZERO, bool(days)
        for d in days:
            dv = {s: dl[d] for s, (_, dl) in rows.items() if d in dl}
            if None in dv.values():
                okd = False
                break
            r = leader(dv)[2]
            rd += r if r is not None else ZERO
        whole = t.value is not None
        out[n] = dict(value=t.value, partial=t.partial, have=t.have, need=t.need, why=dict(t.why),
                      up=sum(v > 0 for v in full.values()), down=sum(v < 0 for v in full.values()), flat=sum(v == 0 for v in full.values()),
                      valid=len(full), expected=len(live), top=top, concentration=conc, residual=resid, whole=whole,
                      residual_daily=rd if okd and t.value is not None else None)
    return out


def rotation(s):
    """X＝五日淨額，Y＝五日日均－二十日日均（二十日含最近五日）。"""
    f5, f20 = s[5]['value'], s[20]['value']
    y = None if f5 is None or f20 is None else f5 / 5 - f20 / 20
    return f5, y, phase(f5, y)


def theme(panel, tid, inv='total', val='G', mode='full', venue=None):
    m = panel.members(tid, mode, venue=venue)
    s = summarise({n: panel.rows(m, n, val, inv) for n in WINDOWS})
    x, y, ph = rotation(s)
    return dict(id=tid, windows=s, x=x, y=y, phase=ph)


def turnover_ratio(panel, members, n, inv='total'):
    """淨額 ÷ 同一批股票、同一批日子的成交額。分母為零留空。"""
    net, amt = ZERO, 0
    for sid, w in members:
        for d in panel.window(panel.sec[sid]['venue'], n):
            if w(d) is None or not panel.listed(sid, d):
                continue
            c, _ = panel.cell(sid, d)
            q = panel.quote.get((sid, d))
            if c is None or q is None or q[2] is None:
                continue
            net, amt = net + c[inv], amt + q[2]
    return (net / amt if amt else None), amt


def union(panel, tids, inv='total', val='G', n=1):
    """跨題材去重：同一檔、同一日只算一次。回傳去重淨額與每檔被扣掉的有號金額。"""
    once, times = {}, defaultdict(int)
    single = ZERO
    whole = True
    for t in tids:
        for sid, (a, _) in panel.rows(panel.members(t), n, val, inv).items():
            if not a.need:
                continue
            if a.value is None:
                whole = False
                continue
            single += a.sum
            times[sid] += 1
            once[sid] = a.sum
    net = sum(once.values(), ZERO)
    dup = {s: once[s] * (times[s] - 1) for s in once if times[s] > 1}
    return dict(gross=single, net=net, removed=single - net, shared=dup, whole=whole)


def percentile(x, hist, need=60):
    """自身百分位。樣本不足 need 就不排名，但揭露樣本數。"""
    h = [v for v in hist if v is not None]
    if x is None or len(h) < need:
        return None, len(h)
    return D(sum(v <= x for v in h[-need:])) / need, need


def revenue(con, as_of, rights=None, allow=None):
    """{issuer_id: {期末日: 月營收與年增率}}，只取 as_of 已知的最後版本。基期為零或負時不算年增率。"""
    raw = defaultdict(lambda: defaultdict(dict))
    for r in con.execute("SELECT * FROM fact WHERE metric LIKE 'revenue%' AND known_at<=? ORDER BY known_at", (as_of,)):
        if allow is None or rights[r['doc_id']] in allow:
            raw[r['issuer_id']][r['period_end']][r['metric']] = (dec(r['value']), r['doc_id'], r['known_at'])
    out = {}
    for i, per in raw.items():
        out[i] = {}
        for p, m in per.items():
            g = lambda k: m.get(k, (None,))[0]
            cur, prev = g('revenue_month'), g('revenue_month_prior')
            yoy, why = yoy_of(cur, prev)
            y2, _ = yoy_of(g('revenue_ytd'), g('revenue_ytd_prior'))
            out[i][p] = dict(value=cur, prior=prev, yoy=yoy, why=why, ytd=g('revenue_ytd'), ytd_yoy=y2, reported=g('revenue_yoy_reported'),
                             doc=m['revenue_month'][1] if 'revenue_month' in m else None)
    return out


def yoy_of(cur, prev):
    if cur is None or prev is None:
        return None, '未公告或缺基期'
    if prev == 0:
        return None, '基期為零'
    if prev < 0:
        return None, '基期為負'
    if cur < 0:                                      # 券商、投資公司的月營收含評價損益，可能為負
        return None, '當月為負'
    return (cur / prev - 1) * 100, None


def revenue_periods(rev, issuer_ids, trade_day, value_key='v'):
    """全市場共用比較月份。分母涵蓋尚未公布或沒有年增率的在市公司。"""
    issuers = set(issuer_ids)
    latest = max((p for i in issuers for p in rev.get(i, {}) if p[:7] <= trade_day[:7]), default=None)
    if not latest:
        return None, None, 0
    count = sum(rev.get(i, {}).get(latest, {}).get(value_key) is not None for i in issuers)
    period = latest
    if 2 * count < len(issuers):
        period = (dt.date.fromisoformat(latest).replace(day=1) - dt.timedelta(days=1)).isoformat()
    return period, latest, count


def operating(panel, members, rev, period, net=None):
    """已公告且同月份的營收中位數、正成長家數與 n/N。net: {sid: 淨額} 用來算交集。"""
    iss = {}
    for sid, w in members:
        if w(panel.day) is not None and panel.listed(sid, panel.day):
            iss[panel.sec[sid]['issuer_id']] = sid
    p = period
    y = {i: rev[i][p]['yoy'] for i in iss if p in rev.get(i, {}) and rev[i][p]['yoy'] is not None}
    both = None
    if net:
        both = sum(1 for i, v in y.items() if v > 0 and net.get(iss[i]) is not None and net[iss[i]] > 0)
    return dict(period=p, n=len(y), N=len(iss), median=median(y.values()) if y else None, up=sum(v > 0 for v in y.values()), both=both)
