"""政府採購決標 → 上市櫃公司與政府、國營事業的供應關係。

來源是政府電子採購網的資料集下載（政府資料開放授權），半月一檔，每月 5 號產出兩個月前的資料。
上游只公開部分決標案，所以沒有列出不代表沒有往來。
原檔含承辦人姓名與電話，這裡只取公司、機關、案名、金額、日期，不保存原檔。
"""
import csv
import datetime as dt
import hashlib
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

from . import importer
from .db import ROOT, now
from .disclosure import WHO, directory, key
from .normalize import lines, locate

URL = 'https://web.pcc.gov.tw/tps/tp/OpenData/downloadFile?fileName={}.xml'
FLOOR = 5e7                      # 單筆 5,000 萬元以上才收
MONTHS = 24
AGENT = re.compile(r'[台臺]灣銀行股份|同業公會|創新創業總會')          # 代辦採購，真正的客戶不是它
UNIT = re.compile(r'^(.*?(?:股份有限公司|公路局|捷運工程局|科學園區管理局|工務局|疾病管制署|健康保險署))')
SHORT = (('台灣電力', '台電'), ('台灣中油', '中油'), ('台灣鐵路', '台鐵'), ('台灣自來水', '台水'), ('台灣港務', '港務公司'), ('桃園國際機場', '桃園機場'),
         ('國家科學及技術委員會', '國科會'), ('衛生福利部', '衛福部'), ('國立台灣大學醫學院附設醫院', '台大醫院'), ('國立成功大學醫學院附設醫院', '成大醫院'))


def periods(today):
    """應該已經產出的檔名，新到舊。"""
    y, m = today.year, today.month - (2 if today.day >= 6 else 3)
    out = []
    for _ in range(MONTHS):
        while m < 1:
            y, m = y - 1, m + 12
        out += [f'award_{y}{m:02d}02', f'award_{y}{m:02d}01']
        m -= 1
    return out


def agency(name):
    """施工處、分局歸到母機關；(比對鍵, 顯示名)。"""
    n = re.sub(r'\s', '', name).replace('臺', '台')
    m = UNIT.match(n)
    n = re.sub(r'^國營', '', m.group(1) if m else n)
    s = re.sub(r'股份有限公司$', '', n)
    for a, b in SHORT:
        s = s.replace(a, b)
    return n, s


def places(awards):
    """機關 → 所在地。先查 config/agencies.csv（兩年公告裡最常見的地址），沒有才看這一期機關自己公告的地址；只有分支單位的地址就留空。"""
    n = defaultdict(Counter)
    for a in awards:
        full = agency(a['org'])[0]
        at = locate(a['addr'])
        if at and re.sub(r'^國營', '', re.sub(r'\s', '', a['org']).replace('臺', '台')) == full:
            n[full][at] += 1
    out = {k: c.most_common(1)[0][0] for k, c in n.items()}
    with open(ROOT / 'config/agencies.csv', encoding='utf-8') as f:
        out.update({r['name']: (r['city'], r['town']) for r in csv.DictReader(f)})
    return out


def parse(xml):
    for t in ET.fromstring(xml).iter('TENDER'):
        g = lambda k: re.sub(r'\s+', ' ', t.findtext(k) or '').strip()
        won = {re.sub(r'\s*[(（][A-Za-z].*$', '', (x.text or '').strip()) for x in t.iter('BIDDER_SUPP_NAME')}
        price = g('TENDER_AWARD_PRICE')
        if len(won) == 1 and re.fullmatch(r'\d+(\.\d+)?', price):      # 多家得標時分不出各自金額，不收
            yield dict(no=g('TENDER_CASE_NO'), org=g('TENDER_ORG_NAME'), addr=g('TENDER_ORG_ADDR'), title=g('TENDER_NAME'), price=float(price), day=g('AWARD_NOTICE_DATE').replace('/', '-'), won=won.pop())


def tables(con, name, xml, at):
    who = directory(con)
    names = {r['issuer_id']: r['name'] for r in con.execute('SELECT * FROM issuer')}
    have = {(r['src'], r['dst']): r['rel_id'] for r in con.execute("SELECT * FROM relationship WHERE kind='supplies' AND sku IS NULL AND superseded_at IS NULL")}
    y, m, h = int(name[6:10]), int(name[10:12]), name[-1]
    end = f'{y}-{m:02d}-15' if h == '1' else (dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(1)).isoformat()
    doc, out, seen = f'G01-{name}', defaultdict(list), set()
    out['document'].append(dict(doc_id=doc, source_key='G01', uri=URL.format(name), published_at=end, fetched_at=at, revision=hashlib.sha256(xml).hexdigest()[:12], rights='open_gov'))
    awards = sorted(parse(xml), key=lambda a: a['no'])
    where = places(awards)
    sited = {r[0] for r in con.execute("SELECT issuer_id FROM facility WHERE site_kind='org'")}
    for a in awards:
        src = who.get(key(a['won'])) if a['won'].endswith('股份有限公司') else None
        if src is None or a['price'] < FLOOR or AGENT.search(a['org']) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', a['day']) or not a['no']:
            continue
        full, short = agency(a['org'])
        dst = who.get(key(full)) or 'GOV-' + hashlib.sha256(full.encode()).hexdigest()[:8]
        if dst == src:
            continue
        if dst not in names:
            names[dst] = short
            out['issuer'].append(dict(issuer_id=dst, name=short, jurisdiction='GOV', tax_id=''))
        if dst.startswith('GOV-') and dst not in sited and full in where:
            sited.add(dst)
            out['facility'].append(dict(site_id=f'{dst}-org', issuer_id=dst, city=where[full][0], site_name=where[full][1] or '（僅到縣市）', site_kind='org', doc_id=doc, known_at=at, valid_from='', valid_to=''))
        loc = f'案號 {a["no"]}，{a["day"]} 決標公告'
        rel = have.get((src, dst))
        if rel is None:
            rel = have[src, dst] = 'G' + hashlib.sha256(f'{src}>{dst}'.encode()).hexdigest()[:10]
            out['relationship'].append(dict(rel_id=rel, src=src, dst=dst, kind='supplies', product='政府採購', sku='', valid_from=a['day'], valid_to='', status='disclosed', reviewed_at=a['day'], known_at=at, superseded_at=''))
        if (rel, loc) not in seen:
            seen.add((rel, loc))
            out['evidence'].append(dict(rel_id=rel, doc_id=doc, locator=loc, claim=f'{names[src]}得標「{a["title"][:44]}」，決標金額 {a["price"] / 1e4:,.0f} 萬元。', limitation='採購網只公開部分決標案，且只收單筆 5,000 萬元以上。', reviewer=WHO))
    return lines(out), len(out['evidence'])


def get(name):
    req = urllib.request.Request(URL.format(name), headers={'User-Agent': 'tw-pulse/1.0 (open-data research)'})
    with urllib.request.urlopen(req, timeout=60) as r:
        b = r.read()
    if not b.lstrip().startswith(b'<?xml'):
        raise ValueError('回傳的不是 XML')
    return b


def update(con, log=print, getter=get, today=None, wait=1.5):
    done = {r[0] for r in con.execute("SELECT doc_id FROM document WHERE source_key='G01'")}
    todo = [p for p in periods(today or dt.date.today()) if f'G01-{p}' not in done]
    ok = n = bad = 0
    for p in todo:
        try:
            xml = getter(p)
            t, k = tables(con, p, xml, now())
            importer.commit(con, t, f'G01 政府採購決標 {p}')
        except Exception as e:
            bad += 1
            log(f'     {p} 沒收到：{type(e).__name__} {e}')
            if bad >= 2:                                               # 對方不給就停，明天再試
                break
        else:
            ok, n = ok + 1, n + k
        time.sleep(wait)
    if todo:
        log(f'  G01 政府採購決標　{ok} 期，{n} 筆得標' + (f'，尚缺 {len(todo) - ok} 期' if ok < len(todo) else ''))
    return dict(ok=bad == 0, got=ok, awards=n, missing=len(todo) - ok)
