"""各來源的原始欄位 → 契約列。輸出一律 {表名: [(列號, 字串列)]}，由 importer 驗證。"""
import csv
import datetime as dt
import io
import json
import re
from collections import defaultdict
from statistics import median

from . import disclosure
from .db import ROOT
from .health import TAIPEI
from .sources import OFFICIAL

INDUSTRY = {'01': '水泥', '02': '食品', '03': '塑膠', '04': '紡織', '05': '電機機械', '06': '電器電纜', '08': '玻璃陶瓷', '09': '造紙', '10': '鋼鐵', '11': '橡膠',
 '12': '汽車', '14': '建材營造', '15': '航運', '16': '觀光餐旅', '17': '金融保險', '18': '貿易百貨', '20': '其他', '21': '化學', '22': '生技醫療', '23': '油電燃氣',
 '24': '半導體', '25': '電腦及週邊', '26': '光電', '27': '通信網路', '28': '電子零組件', '29': '電子通路', '30': '資訊服務', '31': '其他電子', '32': '文化創意',
 '33': '農業科技', '35': '綠能環保', '36': '數位雲端', '37': '運動休閒', '38': '居家生活', '91': '存託憑證'}


class FormatError(ValueError):
    pass


def roc(s):
    s = re.sub(r'\D', '', str(s))
    if len(s) not in (6, 7):
        raise FormatError(f'不是民國日期：{s}')
    return dt.date(int(s[:-4]) + 1911, int(s[-4:-2]), int(s[-2:])).isoformat()


def day8(s):
    s = re.sub(r'\D', '', str(s))
    return dt.date(int(s[:4]), int(s[4:6]), int(s[6:8])).isoformat() if len(s) == 8 else None


def num(s):
    """千分位、空白、破折號 → 純數字字串或空字串。"""
    s = str(s or '').replace(',', '').strip()
    return s if re.fullmatch(r'[+-]?\d+(\.\d+)?', s) else ''


def need(rows, cols, sid):
    lack = [c for c in cols if c not in rows[0]]
    if lack:
        raise FormatError(f'{sid} 欄位改名或消失：{"、".join(lack)}。停止這個來源，保留上次完整版本')


def one_day(rows, col, sid):
    days = {r[col] for r in rows}
    if len(days) != 1:
        raise FormatError(f'{sid} 同一檔混有 {len(days)} 個交易日')
    return roc(days.pop())


def _doc(sid, sha, at, uri=None, rights='open_gov', source_key=None):
    return dict(doc_id=f'{sid}-{sha}', source_key=source_key or sid, uri=uri or OFFICIAL[sid][2], published_at='', fetched_at=at, revision=sha, rights=rights)


def lines(d):
    return {t: list(enumerate(rows, 1)) for t, rows in d.items() if rows}


def current(con):
    """目前有效的證券：{(市場, 代號): sid, …}"""
    return {(r['venue'], r['ticker']): r for r in con.execute('SELECT * FROM security WHERE end_date IS NULL')}


def _places():
    global _P
    try:
        return _P
    except NameError:
        P = json.loads((ROOT / 'config/places.json').read_text(encoding='utf-8'))
        low = lambda s: re.sub(r'[^a-z]', '', s.lower())
        eng = defaultdict(list)
        for k, v in P.items():
            t = low(re.sub(r' (District|Township|City)$', '', v[3]))
            eng[t].append((k, low(re.sub(r' (City|County)$', '', v[4]))))
        _P = P, eng
        return _P


PARK = (('科學工業園區', '新竹市', '東區'), ('新竹科學', '新竹市', '東區'), ('新竹市科學園區', '新竹市', '東區'), ('南部科學', '臺南市', '新市區'), ('南科', '臺南市', '新市區'), ('中部科學', '臺中市', '西屯區'), ('橋頭科學', '高雄市', '橋頭區'))
# 英文地址：縣市寫法 → 可能的縣市（舊制臺北縣寫 Taipei，所以 Taipei 可以是新北）
CITY_EN = (('newtaipei', ['新北市']), ('taipei', ['臺北市', '新北市']), ('taoyuan', ['桃園市']), ('hsinchu', ['新竹市', '新竹縣']), ('miaoli', ['苗栗縣']), ('taichung', ['臺中市']), ('changhua', ['彰化縣']),
           ('nantou', ['南投縣']), ('yunlin', ['雲林縣']), ('chiayi', ['嘉義市', '嘉義縣']), ('tainan', ['臺南市']), ('kaohsiung', ['高雄市']), ('pingtung', ['屏東縣']), ('ilan', ['宜蘭縣']), ('yilan', ['宜蘭縣']),
           ('hualien', ['花蓮縣']), ('taitung', ['臺東縣']), ('keelung', ['基隆市']))
OLD = {'panchiao': '板橋區', 'hsichih': '汐止區', 'sijhih': '汐止區', 'chungho': '中和區', 'jhonghe': '中和區', 'chungli': '中壢區', 'hsintien': '新店區', 'sindian': '新店區', 'tucheng': '土城區', 'neihu': '內湖區', 'nankang': '南港區',
       'hsinchuang': '新莊區', 'shulin': '樹林區', 'wuku': '五股區', 'sanchung': '三重區', 'sanchong': '三重區', 'yungho': '永和區', 'tamsui': '淡水區', 'linkou': '林口區', 'kueishan': '龜山區', 'kweishan': '龜山區', 'lujhu': None,
       'luchu': '蘆竹區', 'chupei': '竹北市', 'jhubei': '竹北市', 'jhunan': '竹南鎮', 'hukou': '湖口鄉', 'chunan': '竹南鎮', 'toufen': '頭份市', 'bali': '八里區', 'pate': '八德區', 'yangmei': '楊梅區', 'pingchen': '平鎮區', 'tayuan': '大園區', 'kuanyin': '觀音區',
       'situn': '西屯區', 'nantun': '南屯區', 'nuntun': '南屯區', 'taya': '大雅區', 'shengang': '神岡區', 'tali': '大里區', 'hsihu': '溪湖鎮', 'lukang': '鹿港鎮', 'lugang': '鹿港鎮', 'yungkang': '永康區', 'jente': '仁德區',
       'hsinying': '新營區', 'hsinshi': '新市區', 'jhongjheng': '中正區', 'jhongshan': '中山區', 'zongshan': '中山區', 'cidu': '七堵區', 'douleu': '斗六市'}
CENTER = {'臺北市': (121.545, 25.045), '新北市': (121.465, 25.012), '桃園市': (121.301, 24.993), '新竹市': (120.968, 24.807), '新竹縣': (121.012, 24.830), '苗栗縣': (120.820, 24.565), '臺中市': (120.666, 24.150), '彰化縣': (120.542, 24.080),
          '南投縣': (120.685, 23.910), '雲林縣': (120.540, 23.708), '嘉義市': (120.449, 23.480), '嘉義縣': (120.330, 23.460), '臺南市': (120.205, 22.992), '高雄市': (120.312, 22.630), '屏東縣': (120.488, 22.673), '宜蘭縣': (121.753, 24.752),
          '花蓮縣': (121.605, 23.980), '臺東縣': (121.145, 22.755), '基隆市': (121.742, 25.130)}


def locate(addr):
    """登記地址 → (縣市, 鄉鎮市區)。只讀得到縣市時第二項為空字串；登記在海外或讀不出來回 None。不猜。"""
    P, eng = _places()
    a = re.sub(r'\s', '', str(addr)).replace('巿', '市').replace('台', '臺').replace('桃園縣', '桃園市')
    if len(re.findall(r'[\u4e00-\u9fff]', a)) >= 5:
        a = re.sub(r'^\d+', '', a)
        a = '臺' + a if a.startswith('北市') else a
        best = None
        for k in P:
            c, t = k[:3], k[3:]
            if 0 <= a.find(c) <= 12 and a.find(t, a.find(c) + 3) in range(a.find(c) + 3, a.find(c) + 7) and (best is None or len(t) > len(best[1])):
                best = (c, t)
        if best:
            return best
        if '新竹' in a[:6] and '科學' in a[:14]:
            return '新竹市', '東區'
        return next(((c, t) for w, c, t in PARK[1:] if w in a), None) or next(((c, '') for c in CENTER if a.startswith(c)), None)
    low = re.sub(r'[^a-z]', '', str(addr).lower())
    if 'cayman' in low or 'singapore' in low or 'samoa' in low or 'bermuda' in low:
        return None
    cities = next((v for k, v in CITY_EN if k in low), None)
    if cities is None:
        return None
    if re.search(r'hsinchu(county|hsien|hsiang)', low) and 'science' not in low:
        cities = ['新竹縣']
    if 'science' in low and cities[0] == '新竹市':
        return '新竹市', '東區'
    if 'centraltaiwanscience' in low:
        return '臺中市', '西屯區'
    s = low.replace('centraltaiwan', '')
    hit = [(('dist' in s[i + len(t):i + len(t) + 9] or 'township' in s[i + len(t):i + len(t) + 9] or 'city' in s[i + len(t):i + len(t) + 5]), i, len(t), k)
           for t, ks in eng.items() if len(t) > 3 for k, c in ks for i in [s.rfind(t)] if i >= 0 and t != c and k[:3] in cities]
    hit += [(False, s.rfind(o), len(o), c + t) for o, t in OLD.items() if t and o in s for c in cities if c + t in P]
    if hit:                                          # 後面接 Dist／Township 的優先，其次取最靠近地址尾端的
        k = max(hit)[3]
        return k[:3], k[3:]
    if 'lujhu' in s:
        return ('高雄市', '路竹區') if cities == ['高雄市'] else ('桃園市', '蘆竹區')
    return cities[0], ''


def point(city, town):
    """(縣市, 鄉鎮市區) → (經度, 緯度, 散開半徑°)。"""
    P = _places()[0]
    if town:
        if (city, town) == ('新竹市', '東區'):
            return 121.003, 24.779, .017             # 東區的公司多在科學園區，重心移到園區
        return tuple(P[city + town][:3])
    return (*CENTER[city], .02)


def basic(con, sid, rows, sha, at):
    venue = OFFICIAL[sid][0]
    C = dict(TWSE=('公司代號', '公司簡稱', '營利事業統一編號', '產業別', '上市日期', '外國企業註冊地國', '住址', '已發行普通股數或TDR原股發行股數', '出表日期'),
             TPEX=('SecuritiesCompanyCode', 'CompanyAbbreviation', 'UnifiedBusinessNo.', 'SecuritiesIndustryCode', 'DateOfListing', 'Registration', 'Address', 'IssueShares', 'Date'))[venue]
    need(rows, C[:6], sid)                       # 地址與股數只影響地圖，缺了不擋名單
    doc, today = _doc(sid, sha, at), at[:10]
    hq = {r['issuer_id']: r for r in con.execute("SELECT * FROM facility WHERE site_kind='hq'")}
    sh = {r['issuer_id']: r['value'] for r in con.execute("SELECT * FROM fact WHERE metric='shares_outstanding' ORDER BY known_at")}
    have, out, notes, lost = current(con), defaultdict(list), [], []
    names = {r['issuer_id']: r['name'] for r in con.execute('SELECT * FROM issuer')}
    by_issuer = defaultdict(list)
    for r in have.values():
        by_issuer[r['issuer_id']].append(r)
    old_m = {r['sid']: r for r in con.execute("SELECT m.* FROM membership m JOIN theme USING(theme_id) WHERE layer='industry' AND valid_to IS NULL AND superseded_at IS NULL")}
    known_t = {r[0] for r in con.execute('SELECT theme_id FROM theme')}
    for r in rows:
        tk, name, tax, ind, listed, reg, addr, shares, asof = (str(r.get(c, '')).strip() for c in C)
        tax = '' if tax == '00000000' else tax       # 存託憑證的統編一律填 0，不能拿來當公司鍵
        iid = f'TW-{tax}' if re.fullmatch(r'\d{8}', tax) else f'TWX-{tk}'
        if ind not in INDUSTRY:
            notes.append(f'{tk} {name} 產業代碼 {ind} 不在對照表，暫不歸類')
        disclosure.learn([r], '公司名稱' if venue == 'TWSE' else 'CompanyName', lambda _: iid)
        start = day8(listed)
        if not start:
            notes.append(f'{tk} {name} 沒有上市櫃日期，略過')
            continue
        if names.get(iid) != name:
            j = re.sub(r'[－\s]', '', reg)
            row = dict(issuer_id=iid, name=name, jurisdiction=j or 'TW', tax_id=tax if tax.isdigit() else '')
            if iid in names:                         # 更名：沿用原欄位，只改 name，舊名留在 change_log
                o = con.execute('SELECT * FROM issuer WHERE issuer_id=?', (iid,)).fetchone()
                row.update(jurisdiction=o['jurisdiction'] or '', tax_id=o['tax_id'] or '')
                notes.append(f'{tk} 更名：{names[iid]} → {name}')
            out['issuer'].append(row)
            names[iid] = name
        place = locate(addr)
        o = hq.get(iid)
        if place:
            place = (place[0], place[1] or '（僅到縣市）')
        if place and (o is None or (o['city'], o['site_name']) != place):
            out['facility'].append({**dict(site_id=f'HQ-{iid}', issuer_id=iid, site_kind='hq', doc_id=doc['doc_id'], known_at=at, valid_from='', valid_to=''),
                                    **({k: o[k] or '' for k in ('doc_id', 'known_at')} if o else {}), 'city': place[0], 'site_name': place[1]})
        elif not place:
            lost.append(tk)
        if num(shares) and float(shares) > 0 and float(sh.get(iid) or 0) != float(num(shares)):
            out['fact'].append(dict(issuer_id=iid, period_start=roc(asof) if asof else today, period_end=roc(asof) if asof else today, metric='shares_outstanding', scope='common', value=num(shares), unit='shares', known_at=at, doc_id=doc['doc_id']))
        s = have.get((venue, tk))
        if s is None:
            key = f'{venue}:{tk}'
            if con.execute('SELECT 1 FROM security WHERE sid=?', (key,)).fetchone():
                key += '@' + start.replace('-', '')
            for o in by_issuer[iid]:                 # 同公司、同代號、另一市場 → 轉板
                if o['venue'] != venue and o['ticker'] == tk and start > o['start_date']:
                    out['security'].append({c: o[c] or '' for c in ('sid', 'issuer_id', 'venue', 'ticker', 'kind', 'start_date')} | dict(end_date=start))
                    notes.append(f'{tk} {name} 由 {o["venue"]} 轉 {venue}，{start} 生效')
            out['security'].append(dict(sid=key, issuer_id=iid, venue=venue, ticker=tk, kind='common', start_date=start, end_date=''))
        else:
            key = s['sid']
        if ind in INDUSTRY:
            tid, o = f'IND{ind}', old_m.get(key)
            if tid not in known_t:
                known_t.add(tid)
                out['theme'].append(dict(theme_id=tid, name=INDUSTRY[ind], definition=f'交易所產業別代碼 {ind}。一家公司只屬一個產業，可直接加總。', owner='交易所分類', layer='industry'))
            if o is None or o['theme_id'] != tid:
                if o is not None:                    # 改產業別：舊列封口、另開新列
                    out['membership'].append({c: o[c] if o[c] is not None else '' for c in ('theme_id', 'sid', 'valid_from', 'known_at', 'weight', 'doc_id')} | dict(valid_to=today, superseded_at=''))
                    notes.append(f'{tk} {name} 產業別改為 {INDUSTRY[ind]}')
                out['membership'].append(dict(theme_id=tid, sid=key, valid_from=max(start, today) if o is not None else start, valid_to='', known_at=at, superseded_at='', weight='1', doc_id=doc['doc_id']))
    gone = [r for (v, tk), r in have.items() if v == venue and tk not in {str(x[C[0]]).strip() for x in rows}]
    notes += [f'{r["ticker"]} 不在最新名單，可能下市或轉板，請人工確認迄日' for r in gone[:20]]
    if lost:
        notes.append(f'{len(lost)} 家登記在海外或地址無法判讀，不上地圖：' + '、'.join(lost[:12]))
    if any(out.values()):
        out['document'].append(doc)
    return lines(out), notes


def quote(con, sid, rows, sha, at):
    venue = OFFICIAL[sid][0]
    C = dict(TWSE=('Date', 'Code', 'ClosingPrice', 'Change', 'TradeValue', 'TradeVolume'),
             TPEX=('Date', 'SecuritiesCompanyCode', 'Close', 'Change', 'TransactionAmount', 'TradingShares'))[venue]
    need(rows, C, sid)
    day, have, doc = one_day(rows, C[0], sid), current(con), _doc(sid, sha, at)
    prev = latest(con, 'quote', day)
    out, seen, skip, incomplete = defaultdict(list), set(), 0, []
    for r in rows:
        s = have.get((venue, r[C[1]].strip()))
        if s is None:
            skip += 1
            continue
        px, chg, amt, vol = (num(r[c]) for c in C[2:])
        seen.add(s['sid'])
        traded = bool(px) and float(px) > 0 and float(vol or 0) > 0
        missing = traded and amt == ''
        if missing:
            incomplete.append(s['ticker'])
        row = dict(sid=s['sid'], trade_day=day, close_twd=px if px and float(px) > 0 else '', change_twd=chg, turnover_twd=amt,
                   status='missing' if missing else 'traded' if traded else 'no_trade', known_at=at, doc_id=doc['doc_id'])
        _emit(out['quote'], row, prev.get(s['sid']), ('close_twd', 'change_twd', 'turnover_twd', 'status'))
    miss = [r for (v, _), r in have.items() if v == venue and r['sid'] not in seen and r['start_date'] <= day]
    for r in miss:                                   # 名單有、行情檔沒有：明確記成缺，不補前一日
        _emit(out['quote'], dict(sid=r['sid'], trade_day=day, close_twd='', change_twd='', turnover_twd='', status='missing', known_at=at, doc_id=doc['doc_id']), prev.get(r['sid']), ('status',))
    out['document'].append(doc)
    out['arrival'].append(dict(source_key=sid, venue=venue, trade_day=day, dataset='quote', scope='ALL', row_count=str(len(seen)), complete='1', known_at=at, doc_id=doc['doc_id']))
    _sessions(con, venue, day, out)
    notes = [f'{day} 行情 {len(seen)} 檔，略過 ETF、權證、特別股等 {skip} 檔']
    if miss:
        notes.append('行情檔沒有：' + '、'.join(r['ticker'] for r in miss[:20]))
    if incomplete:
        notes.append(f'警示：{day} {len(incomplete)} 檔有成交但成交額缺漏，該檔標為缺值：' + '、'.join(incomplete[:20]))
    return lines(out), notes


def latest(con, table, day):
    q = f'SELECT * FROM {table} WHERE trade_day=? ORDER BY known_at'
    return {r['sid']: r for r in con.execute(q, (day,))}


def _emit(rows, new, old, cols):
    """只有內容變了才寫新版本。更正會多一列，舊列保留。"""
    f = lambda v: '' if v in (None, '') else (str(float(v)) if re.fullmatch(r'[+-]?\d+(\.\d+)?', str(v)) else str(v))
    if old is None or any(f(new[c]) != f(old[c]) for c in cols):
        rows.append(new)


def _sessions(con, venue, day, out):
    """行情到檔 → 當日確定開市。上次開市日到今天之間沒有紀錄的平日，先當開市日，
    這樣漏抓會變成看得見的缺口。颱風等臨時休市用 session.csv 改成 0。"""
    known = {r['trade_day']: r['open_flag'] for r in con.execute('SELECT * FROM session WHERE venue=?', (venue,))}
    got = [d for d, o in known.items() if o and d < day and con.execute("SELECT 1 FROM arrival WHERE venue=? AND dataset='quote' AND trade_day=?", (venue, d)).fetchone()]
    d = dt.date.fromisoformat(max(got)) + dt.timedelta(1) if got else dt.date.fromisoformat(day)
    end = dt.date.fromisoformat(day)
    while d <= end:
        i = d.isoformat()
        if i == day and known.get(i) != 1 or i not in known and d.weekday() < 5:
            out['session'].append(dict(venue=venue, trade_day=i, open_flag='1'))
        d += dt.timedelta(1)


def flow_tpex(con, sid, rows, sha, at):
    F = 'Foreign Investors include Mainland Area Investors (Foreign Dealers excluded)-Difference'
    C = ('Date', 'SecuritiesCompanyCode', F, 'ForeignDealers-Difference', 'SecuritiesInvestmentTrustCompanies-Difference', 'Dealers-Difference', 'TotalDifference')
    need(rows, C, sid)
    day = one_day(rows, 'Date', sid)
    recs = [dict(ticker=r[C[1]].strip(), foreign_ex_dealer=num(r[F]), trust=num(r[C[4]]), dealer_own='', dealer_hedge='', dealer_total=num(r[C[5]]), official_net=num(r[C[6]])) for r in rows]
    return _flows(con, 'TPEX', 'TPEX_OPENAPI', day, recs, _doc(sid, sha, at), at)


def t86(con, raw, sha, at, scope='EX_BLOCK', rights='internal_only', uri='https://www.twse.com.tw/zh/trading/foreign/t86.html'):
    """證交所「三大法人買賣超日報」CSV（人工下載，Big5 或 UTF-8）。

    欄位順序以標題列為準。外資自營商已含在自營商內，只讀不加，靠官方合計核平。
    """
    if scope not in ('EX_BLOCK', 'IN_BLOCK'):
        raise FormatError('請指明版本：EX_BLOCK（18 時、不含鉅額）或 IN_BLOCK（20 時、含鉅額）')
    for enc in ('utf-8-sig', 'cp950'):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise FormatError('編碼不是 UTF-8 或 Big5')
    m = re.search(r'(\d{2,3})年(\d{1,2})月(\d{1,2})日', text[:400])
    if not m or '三大法人' not in text[:400]:
        raise FormatError('第一列找不到「○○○年○月○日 三大法人買賣超日報」')
    day = dt.date(int(m[1]) + 1911, int(m[2]), int(m[3])).isoformat()
    rd = [[c.strip().strip('="').strip() for c in r] for r in csv.reader(io.StringIO(text))]
    h = next((i for i, r in enumerate(rd) if r and r[0] == '證券代號'), None)
    if h is None:
        raise FormatError('找不到標題列「證券代號」')
    H = rd[h]

    def col(*words):
        hit = [i for i, c in enumerate(H) if all(w in c for w in words) and '買賣超' in c]
        if len(hit) != 1:
            raise FormatError(f'欄位「{"、".join(words)}買賣超」對到 {len(hit)} 欄，可能改名')
        return hit[0]
    ix = dict(foreign_ex_dealer=col('不含外資自營商'), trust=col('投信'), dealer_own=col('自行買賣'), dealer_hedge=col('避險'), official_net=col('三大法人'))
    recs = [dict(ticker=r[0], dealer_total='', **{k: num(r[i]) for k, i in ix.items()}) for r in rd[h + 1:] if len(r) >= len([c for c in H if c]) and re.match(r'^\d{4}', r[0])]
    doc = _doc('F01', sha, at, uri=uri, rights=rights)
    return _flows(con, 'TWSE', scope, day, recs, doc, at)


def _flow_history(con, source, venue, scope, day, count):
    """每個交易日只看最後一版。以到檔紀錄重建基準，回復批次後也能重算。"""
    records = {}
    same_day = None
    for r in con.execute("""SELECT trade_day,row_count,complete FROM arrival
            WHERE source_key=? AND venue=? AND scope=? AND dataset='flow' AND trade_day<=?
            ORDER BY trade_day DESC,known_at DESC""", (source, venue, scope, day)):
        if r['trade_day'] == day and r['complete'] and same_day is None:
            same_day = r['row_count']
        records.setdefault(r['trade_day'], r)
    sessions = [r[0] for r in con.execute("""SELECT trade_day FROM session
                WHERE venue=? AND open_flag=1 AND trade_day<=? ORDER BY trade_day""", (venue, day))]
    prior = {sessions[i]: sessions[i-2:i] for i in range(2, len(sessions))}

    def stable_after_two_partial(d, n):
        previous = [records.get(x) for x in prior.get(d, [])]
        if len(previous) != 2 or any(r is None or r['complete'] for r in previous):
            return False
        counts = [n, *(r['row_count'] for r in previous)]
        return min(counts) > 0 and 100 * max(counts) < 105 * min(counts)

    # 只在第三天仍低於原門檻時重設。若第三天已正常回升，繼續使用原來的五日視窗。
    history = []
    for d, r in reversed(records.items()):
        if not r['complete'] or not r['row_count']:
            continue
        reset = (history and r['row_count'] < median(history) * .9
                 and stable_after_two_partial(d, r['row_count']))
        if reset:
            history.clear()
        if d < day or reset:
            history.append(r['row_count'])
            history = history[-5:]
    baseline = median(history) if history else same_day
    return baseline, same_day, stable_after_two_partial(day, count)


def _flows(con, venue, scope, day, recs, doc, at):
    have, out, skip, seen = current(con), defaultdict(list), 0, set()
    old = {r['sid']: r for r in con.execute('SELECT * FROM flow WHERE trade_day=? AND scope=? ORDER BY known_at', (day, scope))}
    for r in recs:
        s = have.get((venue, r['ticker']))
        if s is None:
            skip += 1
            continue
        seen.add(s['sid'])
        row = dict(r, sid=s['sid'], trade_day=day, scope=scope, known_at=at, doc_id=doc['doc_id'])
        row.pop('ticker')
        _emit(out['flow'], row, old.get(s['sid']), ('foreign_ex_dealer', 'trust', 'official_net'))
    n = len(seen)
    baseline, same_day, stable = _flow_history(con, doc['source_key'], venue, scope, day, n)
    threshold = baseline * .9 if baseline is not None else (400 if doc['source_key'] == 'F02' else 1)
    complete = n > 0 and n >= threshold
    notes = [f'{day} 法人 {n} 檔，略過 ETF 等 {skip} 檔']
    if not complete and same_day is not None:
        notes.append(f'警示：{venue} {day} 法人重抓只有 {n} 檔，略過本批，保留同日完整檔 {same_day} 檔。')
        return {}, notes
    if not complete and baseline is not None and stable:
        complete = True
        notes.append(f'警示：{venue} {day} 法人連續三個交易日低於原基準 {baseline:g} 的 90%，'
                     f'檔數差距小於 5%，今日起採 {n} 檔為新基準，前兩日仍為缺值。')
    elif not complete:
        rule = f'完整日基準 {baseline:g} 的 90%' if baseline is not None else f'首次取得下限 {threshold} 檔'
        notes.append(f'警示：{venue} {day} 法人只有 {n} 檔，低於{rule}，全市場當日法人標為缺值。')
    out['document'].append(doc)
    out['arrival'].append(dict(source_key=doc['source_key'], venue=venue, trade_day=day, dataset='flow', scope=scope, row_count=str(n), complete=str(int(complete)), known_at=at, doc_id=doc['doc_id']))
    return lines(out), notes


def revenue(con, sid, rows, sha, at):
    C = ('資料年月', '公司代號', '營業收入-當月營收', '營業收入-去年當月營收', '營業收入-去年同月增減(%)', '累計營業收入-當月累計營收', '累計營業收入-去年累計營收')
    need(rows, C, sid)
    venue, have, doc, out, skip = OFFICIAL[sid][0], current(con), _doc(sid, sha, at), defaultdict(list), 0
    old = {(r['issuer_id'], r['period_start'], r['period_end'], r['metric']): r for r in con.execute("SELECT * FROM fact WHERE metric LIKE 'revenue%' ORDER BY known_at")}
    observed = dt.datetime.fromisoformat(at.replace('Z', '+00:00')).astimezone(TAIPEI)
    months, warnings = set(), []
    for r in rows:
        s = have.get((venue, r['公司代號'].strip()))
        if s is None:
            skip += 1
            continue
        ym = r['資料年月']
        y, m = int(ym[:-2]) + 1911, int(ym[-2:])
        if (y, m) >= (observed.year, observed.month):
            warnings.append(f'警示：{sid} {s["ticker"]} 營收月份 {y}-{m:02d} 尚未結束（台北觀察月份 {observed:%Y-%m}），略過此列。')
            skip += 1
            continue
        months.add(f'{y}-{m:02d}')
        end = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(1)).isoformat()
        for metric, c, start, unit in (('revenue_month', C[2], f'{y}-{m:02d}-01', 'TWD_thousand'), ('revenue_month_prior', C[3], f'{y}-{m:02d}-01', 'TWD_thousand'),
                                       ('revenue_yoy_reported', C[4], f'{y}-{m:02d}-01', 'pct'),
                                       ('revenue_ytd', C[5], f'{y}-01-01', 'TWD_thousand'), ('revenue_ytd_prior', C[6], f'{y}-01-01', 'TWD_thousand')):
            v, k = num(r[c]), 1000 if unit == 'TWD_thousand' else 1
            o = old.get((s['issuer_id'], start, end, metric))
            if o is not None and (o['value'] is None) == (v == '') and (v == '' or abs(float(o['value']) - float(v) * k) < 1e-6):
                continue
            out['fact'].append(dict(issuer_id=s['issuer_id'], period_start=start, period_end=end, metric=metric, scope='consolidated', value=v, unit=unit, known_at=at, doc_id=doc['doc_id']))
    if out['fact']:
        out['document'].append(doc)
    return lines(out), [f'營收月份 {"、".join(sorted(months))}，{len(rows) - skip} 家', *warnings]


def calendar(con, sid, rows, sha, at):
    need(rows, ('Date', 'Name', 'Description'), sid)
    closed, years = set(), set()
    for r in rows:
        d = roc(r['Date'])
        years.add(int(d[:4]))
        if '開始交易日' not in r['Name'] and '最後交易日' not in r['Name']:
            closed.add(d)
    out = defaultdict(list)
    have = {(r['venue'], r['trade_day']) for r in con.execute('SELECT * FROM session')}
    for y in sorted(years):
        d = dt.date(y, 1, 1)
        while d.year == y:
            for v in ('TWSE', 'TPEX'):
                if (v, d.isoformat()) not in have:
                    out['session'].append(dict(venue=v, trade_day=d.isoformat(), open_flag='0' if d.weekday() > 4 or d.isoformat() in closed else '1'))
            d += dt.timedelta(1)
    return lines(out), [f'開休市日曆 {"、".join(map(str, sorted(years)))} 年']


def finance(con, sid, rows, sha, at):
    """季報。數字是當年累計（第三季＝前三季），金額仟元。欄名各業別不同，只取有的。"""
    col = lambda *names: next((c for c in names if c in rows[0]), None)
    yr, qt, tk = col('年度', 'Year'), col('季別', 'Season'), col('公司代號', 'SecuritiesCompanyCode')
    M = {k: v for k, v in dict(fin_revenue=col('營業收入'), fin_gross=col('營業毛利（毛損）淨額', '營業毛利（毛損）'), fin_operating=col('營業利益（損失）'), fin_net=col('淨利（淨損）歸屬於母公司業主', '淨利（損）歸屬於母公司業主'),
                               fin_eps=col('基本每股盈餘（元）'), fin_bvps=col('每股參考淨值')).items() if v}
    if None in (yr, qt, tk):
        raise FormatError(f'{sid} 欄位改名或消失。停止這個來源，保留上次完整版本')
    venue, have, doc, out = OFFICIAL[sid][0], current(con), _doc(sid, sha, at), defaultdict(list)
    old = {(r['issuer_id'], r['period_end'], r['metric']): r['value'] for r in con.execute("SELECT * FROM fact WHERE metric LIKE 'fin%' ORDER BY known_at")}
    previous = defaultdict(set)
    for r in con.execute("""SELECT f.* FROM fact f JOIN document d USING(doc_id)
                             WHERE d.source_key=? AND f.value IS NOT NULL""", (sid,)):
        previous[r['issuer_id'], r['period_end']].add(r['metric'])
    lost = defaultdict(list)
    n = 0
    periods = set()
    for r in rows:
        s = have.get((venue, r[tk].strip()))
        if s is None:
            continue
        n += 1
        y, q = int(r[yr]) + 1911, int(r[qt])
        end = (dt.date(y + (q == 4), q * 3 % 12 + 1, 1) - dt.timedelta(1)).isoformat()
        periods.add(f'{y} 年第 {q} 季')
        present = {m for m, c in M.items() if num(r.get(c)) != ''}
        for m in previous[s['issuer_id'], end] - present:
            lost[m].append(s['ticker'])
        for m, c in M.items():
            v = num(r.get(c))
            unit = 'TWD_per_share' if m in ('fin_eps', 'fin_bvps') else 'TWD_thousand'
            o = old.get((s['issuer_id'], end, m))
            if v == '' or o is not None and abs(float(o) - float(v) * (1000 if unit == 'TWD_thousand' else 1)) < 1e-6:
                continue
            out['fact'].append(dict(issuer_id=s['issuer_id'], period_start=f'{y}-01-01', period_end=end, metric=m, scope='consolidated', value=v, unit=unit, known_at=at, doc_id=doc['doc_id']))
    if out['fact']:
        out['document'].append(doc)
    notes = [f'{"、".join(sorted(periods))}，{n} 家']
    notes += [f'警示：{sid} 同季財報 {metric} 有 {len(tickers)} 家欄位或數值消失，暫沿用舊值，請查核：' + '、'.join(tickers[:10])
              for metric, tickers in sorted(lost.items())]
    return lines(out), notes


HANDLER = dict(news=disclosure.news, basic=basic, quote=quote, flow=flow_tpex, revenue=revenue, calendar=calendar, finance=finance)
