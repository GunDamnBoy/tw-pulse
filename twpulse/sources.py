"""來源登記與下載。只收政府資料開放授權的端點；原檔依內容雜湊存查。

證交所網站（www.twse.com.tw）的使用條款禁止未經同意的自動化下載，所以這裡沒有它。
上市三大法人因此沒有自動來源，改由合約檔或人工下載檔匯入（見 normalize.t86）。
"""
import gzip
import hashlib
import json
import time
import urllib.request
from pathlib import Path

from .db import ROOT, now

TW, TP = 'https://openapi.twse.com.tw/v1/', 'https://www.tpex.org.tw/openapi/v1/'
# id: (市場, 種類, 網址, 開放資料頁, 最少列數)
OFFICIAL = {
 'M01': ('TWSE', 'basic', TW + 'opendata/t187ap03_L', 'https://data.gov.tw/dataset/18419', 900),
 'M02': ('TPEX', 'basic', TP + 'mopsfin_t187ap03_O', 'https://data.gov.tw/dataset/25036', 700),
 'P01': ('TWSE', 'quote', TW + 'exchangeReport/STOCK_DAY_ALL', 'https://data.gov.tw/dataset/11549', 900),
 'P02': ('TPEX', 'quote', TP + 'tpex_mainboard_quotes', 'https://data.gov.tw/dataset/11371', 700),
 'F02': ('TPEX', 'flow', TP + 'tpex_3insti_daily_trading', 'https://data.gov.tw/dataset/11856', 400),
 'R01': ('TWSE', 'revenue', TW + 'opendata/t187ap05_L', 'https://data.gov.tw/dataset/18420', 900),
 'R02': ('TPEX', 'revenue', TP + 'mopsfin_t187ap05_O', 'https://data.gov.tw/dataset/56510', 700),
 'Q01': ('TWSE', 'finance', TW + 'opendata/t187ap06_L_ci', 'https://data.gov.tw/dataset/91998', 800),
 'Q02': ('TWSE', 'finance', TW + 'opendata/t187ap07_L_ci', 'https://data.gov.tw/dataset/94831', 800),
 'Q03': ('TWSE', 'finance', TW + 'opendata/t187ap06_L_fh', 'https://data.gov.tw/dataset/91999', 8),
 'Q04': ('TWSE', 'finance', TW + 'opendata/t187ap07_L_fh', 'https://openapi.twse.com.tw/', 8),
 'Q05': ('TWSE', 'finance', TW + 'opendata/t187ap06_L_basi', 'https://openapi.twse.com.tw/', 4),
 'Q06': ('TPEX', 'finance', TP + 'mopsfin_t187ap06_O_ci', 'https://www.tpex.org.tw/openapi/', 600),
 'Q07': ('TPEX', 'finance', TP + 'mopsfin_t187ap07_O_ci', 'https://www.tpex.org.tw/openapi/', 600),
 'N01': ('TWSE', 'news', TW + 'opendata/t187ap04_L', 'https://openapi.twse.com.tw/', 1),
 'N02': ('TPEX', 'news', TP + 'mopsfin_t187ap04_O', 'https://www.tpex.org.tw/openapi/', 1),
 'H00': ('TWSE', 'calendar', TW + 'holidaySchedule/holidaySchedule', 'https://data.gov.tw/dataset/11761', 10),
}
NAMES = {'M01': '上市公司基本資料', 'M02': '上櫃公司基本資料', 'P01': '上市個股成交', 'P02': '上櫃個股收盤行情', 'F02': '上櫃三大法人明細',
         'R01': '上市月營收', 'R02': '上櫃月營收', 'Q01': '上市損益表（一般業）', 'Q02': '上市資產負債表（一般業）', 'Q03': '上市損益表（金控）', 'Q04': '上市資產負債表（金控）',
         'Q05': '上市損益表（銀行）', 'Q06': '上櫃損益表（一般業）', 'Q07': '上櫃資產負債表（一般業）', 'H00': '開休市日期', 'G01': '政府採購決標', 'N01': '上市每日重大訊息', 'N02': '上櫃每日重大訊息', 'F01': '上市三大法人買賣超（合約檔或人工下載）'}


class FetchError(RuntimeError):
    pass


def fetch(sid, tries=3, timeout=240, log=print):
    venue, kind, url, page, floor = OFFICIAL[sid]
    err = None
    for i in range(tries):
        try:
            t = time.time()
            req = urllib.request.Request(url, headers={'User-Agent': 'tw-pulse/1.0 (open-data research)', 'Accept': 'application/json', 'Accept-Encoding': 'gzip'})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                if r.headers.get('Content-Encoding') == 'gzip':
                    raw = gzip.decompress(raw)
            rows = json.loads(raw.decode('utf-8-sig'))
            if not isinstance(rows, list) or len(rows) < floor:
                raise FetchError(f'只回 {len(rows) if isinstance(rows, list) else "非清單"} 列，低於下限 {floor}')
            log(f'  {sid} {NAMES[sid]}　{len(rows)} 列　{time.time() - t:.1f} 秒')
            return raw, rows
        except Exception as e:                      # 逾時、斷線、壞 JSON 都重試，最後一次才放棄
            err = e
            log(f'  {sid} 第 {i + 1} 次失敗：{type(e).__name__} {e}')
            if i + 1 < tries:
                time.sleep(5 * (i + 1))
    raise FetchError(f'{sid} {NAMES[sid]}：{err}')


def archive(sid, raw, url, root=None):
    """原檔區：同內容只存一份。回傳 (sha12, 取得時間)。取得時間以第一次為準。"""
    sha = hashlib.sha256(raw).hexdigest()
    d = Path(root or ROOT / 'data' / 'raw') / sid
    d.mkdir(parents=True, exist_ok=True)
    side = d / f'{sha[:12]}.meta.json'
    if side.exists():
        return sha[:12], json.loads(side.read_text(encoding='utf-8'))['fetched_at']
    at = now()
    (d / f'{sha[:12]}.gz').write_bytes(gzip.compress(raw, mtime=0))
    side.write_text(json.dumps(dict(source=sid, url=url, sha256=sha, bytes=len(raw), fetched_at=at), ensure_ascii=False), encoding='utf-8')
    return sha[:12], at
