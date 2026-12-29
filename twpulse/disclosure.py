"""每日重大訊息 → 供應關係。官方開放資料，每天涵蓋全部上市櫃公司，但只給最新一天，漏收就沒了。

只收一種最明確的情況：公司公告「取得設備或工程」，寫出交易相對人，而且對方不是關係人。
其他提到訂單、合約的公告只列入待看清單，不自動成為關係。名稱對不到上市櫃公司時照原文登錄，不猜。
"""
import csv
import gzip
import hashlib
import json
import re
from collections import defaultdict

from .db import ROOT
from .sources import OFFICIAL

MOPS = 'https://mops.twse.com.tw/mops/#/web/t05st01'          # 歷史重大訊息查詢頁
WHO = '程式依公告欄位自動抽取，待研究員簽核'
_full = {}                                                     # 公司全名 → issuer_id，由 M01／M02 順手帶進來

_TAIL = re.compile(r'股份有限公司$')        # 只去掉這個；「某某有限公司」是另一家，不能混
_ETAIL = re.compile(r'\b(INCORPORATED|INC|CORPORATION|CORP|COMPANY|CO|LIMITED|LTD|LLC|PLC|GMBH|AG|BV|NV|PTE|SA|KK|KG)\b')


def key(name):
    """公司名 → 比對用的鍵。中文去掉組織型態，英文去掉標點與尾綴；只用在完全相等的比對。"""
    s = re.sub(r'[\s　]', '', str(name)).replace('（', '(').replace('）', ')').replace('(股)公司', '股份有限公司').replace('臺', '台')
    if re.search(r'[\u4e00-\u9fff]', s):
        return _TAIL.sub('', s)
    e = re.sub(r'[^A-Z0-9 ]', ' ', re.sub(r'\.', '', str(name).upper()))
    return re.sub(r'\s+', ' ', _ETAIL.sub(' ', e)).strip()


def learn(rows, col, iid):
    for r in rows:
        _full[key(r.get(col, ''))] = iid(r)


def directory(con):
    """公司名對照：官方公司全名，加上 config/aliases.csv 的外文名。"""
    tk = {(r['venue'], r['ticker']): r['issuer_id'] for r in con.execute('SELECT * FROM security WHERE end_date IS NULL')}
    out = dict(_full)
    if not out:                                                # 今天沒抓到公司名單時，用最近一份存檔
        for sid, c, n in (('M01', '公司代號', '公司名稱'), ('M02', 'SecuritiesCompanyCode', 'CompanyName')):
            fs = sorted((ROOT / 'data/raw' / sid).glob('*.gz'), key=lambda p: p.stat().st_mtime)
            if fs:
                for r in json.loads(gzip.decompress(fs[-1].read_bytes()).decode('utf-8-sig')):
                    i = tk.get((OFFICIAL[sid][0], r[c].strip()))
                    if i:
                        out[key(r[n])] = i
    p, by = ROOT / 'config/aliases.csv', {t: i for (_, t), i in tk.items()}
    if p.exists():
        for r in csv.DictReader(p.open(encoding='utf-8')):
            if r['ticker'] in by:
                out.setdefault(key(r['name']), by[r['ticker']])
    out.pop('', None)
    return out


def items(text):
    """公告說明 → [(欄位名, 內容)]。欄位名會折行，也會帶括號說明，第一個冒號以前都算欄位名。"""
    out = []
    for p in re.split(r'(?m)^\s*\d{1,2}\s*[\.、．](?=\D)', text.replace('\r', ''))[1:]:
        m = re.search(r'[:：]', p)
        if m:
            out.append((re.sub(r'\s', '', p[:m.start()]), p[m.end():].strip()))
    return out


def parties(v):
    """交易相對人欄 → (名稱清單, 是否確定為非關係人)。讀不清楚就回空清單。"""
    m = re.split(r'其?與(?:本)?公司(?:間)?之?關係', v)
    if len(m) != 2:                                            # 沒寫關係，或一次列好幾組，不自動處理
        return [], False
    rel = re.sub(r'[\s:：。；;，,]', '', m[1])
    free = bool(re.match(r'(皆|均)?(無$|無關係|無任何|非(本公司)?(之)?關係人|非本公司關係人|非關係人|不適用$)', rel))
    s = re.sub(r'(?m)^\s*(交易|契約)?相對人[:：]', '', m[0]).strip()
    join = '' if re.search(r'[\u4e00-\u9fff]', s) else ' '
    names = [re.sub(r'\s+', join or '', x) if join == '' else re.sub(r'\s+', ' ', x) for x in re.split(r'[、；;]|(?<=公司)[，,\s]+', s)]
    names = [re.sub(r'^[(（]?\d+[)）\.]\s*', '', x).strip(' ，,。:：') for x in names]
    names = [x for x in names if x]
    ok = lambda x: re.search(r'公司$', x) and 5 <= len(x) <= 40 or not re.search(r'[\u4e00-\u9fff]', x) and _ETAIL.search(x.upper().replace('.', '')) and 6 <= len(x) <= 80
    return (names if names and all(ok(x) for x in names) else []), free


_MONEY = re.compile(r'(?:交易總金額|契約總金額|總金額|交易金額)[^\d\n]{0,14}?((?:新[台臺]幣|美金|美元|人民幣|日[幣圓]|歐元|NTD|USD|RMB|JPY|EUR|NT\$|US\$)\s*[\d,]+(?:\.\d+)?\s*(?:佰萬元|百萬元|仟元|千元|億元|萬元|元)?)')


def read(row):
    """單則公告 → 關係草稿；不是「取得設備或工程」回 None。"""
    s = re.sub(r'\s', '', row['subject'])
    if not re.search(r'取得|採購|購置|購買|發包', s) or re.search(r'處分|出售|出租|承租|租賃|使用權|不動產|土地|有價證券|股權|股票|債券|基金|背書|資金貸與|取消|終止|未取得', s):
        return None
    f = items(row['text'])
    what = next((v for k, v in f if k.startswith(('標的物之名稱', '契約種類', '標的物名稱'))), '')
    what = re.sub(r'\s', '', what).strip('。')
    if not re.search(r'設備|工程|機台|機器', what) or re.search(r'不動產|土地|使用權|房屋|建物', what):
        return None
    who = next((v for k, v in f if '相對人' in k and '關係' in k and '應公告' not in k), '')
    names, free = parties(who)
    m = _MONEY.search(row['text'])
    sub = re.search(r'代(?:重要)?子公司(.+?)(?:公告|取得|依)', s)
    return dict(names=names, free=free, what=what[:24], money=re.sub(r'\s', '', m.group(1)) if m else '', sub=sub.group(1) if sub else '')


def news(con, sid, rows, sha, at):
    from .normalize import FormatError, lines, need, roc
    C = dict(TWSE=('公司代號', '主旨 ', '說明', '發言日期', '發言時間'), TPEX=('SecuritiesCompanyCode', '主旨', '說明', '發言日期', '發言時間'))[OFFICIAL[sid][0]]
    need(rows, C, sid)
    venue = OFFICIAL[sid][0]
    tk = {r['ticker']: r['issuer_id'] for r in con.execute('SELECT * FROM security WHERE venue=? AND end_date IS NULL', (venue,))}
    names = {r['issuer_id']: r['name'] for r in con.execute('SELECT * FROM issuer')}
    have = {(r['src'], r['dst']): r['rel_id'] for r in con.execute("SELECT * FROM relationship WHERE kind='supplies' AND sku IS NULL AND superseded_at IS NULL")}
    seen = {r[0] for r in con.execute('SELECT doc_id FROM document WHERE source_key=?', (sid,))}
    who, out, note, look = directory(con), defaultdict(list), [], 0
    for r in rows:
        t, subject, text, day, tm = (str(r[c]) for c in C)
        t = t.strip()
        if t not in tk:
            continue
        d = read(dict(subject=subject, text=text))
        if d is None:
            look += bool(re.search(r'訂單|供應合約|採購合約|經銷|供貨|長期合約', subject))
            continue
        if not d['names'] or not d['free']:
            note.append(f'待看：{t} {names[tk[t]]}　{re.sub(chr(92) + "s", "", subject)[:40]}（{"對方是關係人或未寫明" if d["names"] else "讀不出交易相對人"}）')
            continue
        day = roc(day)
        doc = f'{sid}-{t}-{day.replace("-", "")}-{hashlib.sha256((subject + text).encode()).hexdigest()[:8]}'
        if doc in seen:
            continue
        seen.add(doc)
        dst, n = tk[t], 0
        for name in d['names']:
            src = who.get(key(name))
            if src is None:
                zh = bool(re.search(r'[\u4e00-\u9fff]', name))
                src = ('TWP-N' if zh else 'XX-N') + hashlib.sha256(key(name).encode()).hexdigest()[:8]
                if src not in names:
                    names[src] = _TAIL.sub('', name) if zh else name
                    out['issuer'].append(dict(issuer_id=src, name=names[src], jurisdiction='TW' if zh else 'ZZ', tax_id=''))
            if src == dst:
                continue
            rel = have.get((src, dst))
            if rel is None:
                rel = have[src, dst] = 'N' + hashlib.sha256(f'{src}>{dst}'.encode()).hexdigest()[:10]
                out['relationship'].append(dict(rel_id=rel, src=src, dst=dst, kind='supplies', product=d['what'], sku='', valid_from=day, valid_to='', status='disclosed', reviewed_at=day, known_at=at, superseded_at=''))
            buyer = names[dst] + (f'代子公司{d["sub"]}' if d['sub'] else '')
            out['evidence'].append(dict(rel_id=rel, doc_id=doc, locator=f'重大訊息，{day} {tm.strip().zfill(6)[:2]}:{tm.strip().zfill(6)[2:4]}，公司代號 {t}',
                                        claim=f'{buyer}公告向{name}取得{d["what"]}' + (f'，金額 {d["money"]}' if d['money'] else '') + '。',
                                        limitation='只有達公告門檻的交易才會揭露，不代表長期供應。' + ('買方是子公司。' if d['sub'] else ''), reviewer=WHO))
            n += 1
        if n:
            out['document'].append(dict(doc_id=doc, source_key=sid, uri=MOPS, published_at=day, fetched_at=at, revision=doc.rsplit('-', 1)[1], rights='open_gov'))
    k = len(out['evidence'])
    return lines(out), [f'{len(rows)} 則公告，抽出供應關係 {k} 筆' + (f'，另有 {look} 則提到訂單或合約' if look else '')] + note
