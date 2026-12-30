"""所有行情、公司及公告均為合成資料；不讀寫正式資料庫或連線。"""
import datetime as dt
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from twpulse import atlas, daily, db, importer, normalize, publish

DAY = '2026-12-28'
NEXT = '2026-12-29'
AT = '2026-12-28T10:00:00Z'
LATER = '2026-12-30T01:00:00Z'


def put(con, tables):
    rep = importer.commit(con, normalize.lines(tables), '合成回歸測試')
    assert rep['isolated'] == 0, rep
    return rep


def fixture():
    c = db.connect('official', ':memory:')
    stocks = [('TWSE', '1001'), ('TPEX', '2001'), ('TPEX', '2002')]
    t = dict(document=[dict(doc_id='BASE', source_key='TEST', uri='https://example.org/test', published_at=DAY,
                           fetched_at=AT, revision='1', rights='open_gov')],
             issuer=[], security=[], membership=[], quote=[], flow=[], arrival=[], session=[],
             theme=[dict(theme_id='IND24', name='合成產業', definition='合成測試', owner='測試', layer='industry')])
    for venue, tk in stocks:
        iid, sid = 'TEST-' + tk, venue + ':' + tk
        t['issuer'].append(dict(issuer_id=iid, name='合成公司' + tk, jurisdiction='TW', tax_id=''))
        t['security'].append(dict(sid=sid, issuer_id=iid, venue=venue, ticker=tk, kind='common', start_date='2020-01-01', end_date=''))
        t['membership'].append(dict(theme_id='IND24', sid=sid, valid_from='2020-01-01', valid_to='', known_at=AT,
                                    superseded_at='', weight='1', doc_id='BASE'))
        t['quote'].append(dict(sid=sid, trade_day=DAY, close_twd='100', change_twd='1', turnover_twd='1000000',
                               status='traded', known_at=AT, doc_id='BASE'))
        if venue == 'TPEX':
            t['flow'].append(dict(sid=sid, trade_day=DAY, scope='TPEX_OPENAPI', foreign_ex_dealer='100', trust='0',
                                  dealer_own='', dealer_hedge='', dealer_total='0', official_net='100', known_at=AT, doc_id='BASE'))
    for venue in ('TWSE', 'TPEX'):
        for n in range(17):
            day = dt.date(2026, 12, 25) + dt.timedelta(days=n)
            t['session'].append(dict(venue=venue, trade_day=day.isoformat(), open_flag=int(day.weekday() < 5)))
        for kind in (['quote'] if venue == 'TWSE' else ['quote', 'flow']):
            t['arrival'].append(dict(source_key={'TWSE': 'P01', 'TPEX': 'P02'}[venue] if kind == 'quote' else 'F02',
                                     venue=venue, trade_day=DAY, dataset=kind, scope='ALL' if kind == 'quote' else 'TPEX_OPENAPI',
                                     row_count=1 if venue == 'TWSE' else 2, complete=1, known_at=AT, doc_id='BASE'))
    put(c, t)
    return c


def quotes(venue, day=NEXT, amount='1000000', change='1', close='100'):
    roc = str(int(day[:4]) - 1911) + day[5:7] + day[8:10]
    if venue == 'TWSE':
        return [dict(Date=roc, Code='1001', ClosingPrice=close, Change=change, TradeValue=amount, TradeVolume='10000')]
    return [dict(Date=roc, SecuritiesCompanyCode=tk, Close=close, Change=change, TransactionAmount=amount, TradingShares='10000')
            for tk in ('2001', '2002')]


def flow_rows(day=NEXT):
    return [dict(Date=str(int(day[:4]) - 1911) + day[5:7] + day[8:10], SecuritiesCompanyCode=tk,
                 **{'Foreign Investors include Mainland Area Investors (Foreign Dealers excluded)-Difference': '100',
                    'ForeignDealers-Difference': '0', 'SecuritiesInvestmentTrustCompanies-Difference': '0',
                    'Dealers-Difference': '0', 'TotalDifference': '100'}) for tk in ('2001', '2002')]


def news():
    return [{'公司代號': '1001', '主旨 ': '取得設備', '發言日期': '1151229', '發言時間': '120000',
             '說明': '1.標的物之名稱:生產設備\n2.交易相對人及其與公司之關係:合成設備股份有限公司，其與公司之關係:無關係\n'}]


def run_daily(c, inputs, clock=LATER, root=None):
    def fetcher(k, log=print):
        r = inputs[k]
        if isinstance(r, Exception):
            raise r
        return json.dumps(r, ensure_ascii=False).encode(), r
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(root or tmp)
        with patch.object(daily, 'seed', return_value={}), patch.object(daily, 'now', return_value=clock):
            code = daily.run(c, profiles=('public',), fetcher=fetcher, raw_root=p / 'raw', out=p / 'site/data',
                             only=list(inputs), log=lambda *a: None)
        status = json.loads((p / 'site/data/internal/status.json').read_text())
        return code, status


def snapshot(c, profile='public'):
    s = publish.build(c, profile)
    with patch.object(atlas.factset, 'merge', side_effect=lambda a: a):
        return s, atlas.build(c, s)
