"""資料契約。每張表一份欄位規格，CSV 匯入與官方接頭都走同一套驗證。"""
import datetime as dt
import re
from decimal import Decimal, InvalidOperation

# 型別代號後面加 ? 代表可留空
SPEC = {
 'document': dict(pk=['doc_id'], cols=dict(doc_id='id', source_key='id', uri='url', published_at='date?', fetched_at='ts',
    revision='text', rights='enum:open_gov|public_cite|internal_only|internal_draft|synthetic')),
 'issuer': dict(pk=['issuer_id'], cols=dict(issuer_id='id', name='text', jurisdiction='text?', tax_id='text?'), mutable=['name', 'tax_id']),
 'security': dict(pk=['sid'], cols=dict(sid='id', issuer_id='id', venue='id', ticker='id', kind='id', start_date='date', end_date='date?'),
    closing=['end_date'], fk=dict(issuer_id='issuer')),
 'session': dict(pk=['venue', 'trade_day'], cols=dict(venue='id', trade_day='date', open_flag='flag'), mutable=['open_flag']),
 'theme': dict(pk=['theme_id'], cols=dict(theme_id='id', name='text', definition='text', owner='text', layer='enum:industry|research'),
    default=dict(layer='research'), mutable=['name', 'definition', 'owner']),
 'membership': dict(pk=['theme_id', 'sid', 'valid_from', 'known_at'], cols=dict(theme_id='id', sid='id', valid_from='date', valid_to='date?',
    known_at='ts', superseded_at='ts?', weight='dec', doc_id='id'), closing=['valid_to', 'superseded_at'],
    fk=dict(theme_id='theme', sid='security', doc_id='document')),
 'quote': dict(pk=['sid', 'trade_day', 'known_at'], cols=dict(sid='id', trade_day='date', close_twd='dec?', change_twd='dec?', turnover_twd='int?',
    status='enum:traded|no_trade|halted|missing', known_at='ts', doc_id='id'), optional=['change_twd'], fk=dict(sid='security', doc_id='document')),
 'flow': dict(pk=['sid', 'trade_day', 'scope', 'known_at'], cols=dict(sid='id', trade_day='date', scope='id', foreign_ex_dealer='int?', trust='int?',
    dealer_own='int?', dealer_hedge='int?', dealer_total='int?', official_net='int?', known_at='ts', doc_id='id'),
    optional=['dealer_total'], fk=dict(sid='security', doc_id='document')),
 'arrival': dict(pk=['source_key', 'venue', 'trade_day', 'dataset', 'scope', 'known_at'], cols=dict(source_key='id', venue='id', trade_day='date',
    dataset='enum:quote|flow', scope='id', row_count='int', complete='flag', known_at='ts', doc_id='id'), fk=dict(doc_id='document')),
 'corporate_action': dict(pk=['sid', 'ex_date', 'known_at'], cols=dict(sid='id', ex_date='date', share_factor='dec', kind='id', known_at='ts', doc_id='id'),
    fk=dict(sid='security', doc_id='document')),
 'fact': dict(pk=['issuer_id', 'period_start', 'period_end', 'metric', 'scope', 'known_at'], cols=dict(issuer_id='id', period_start='date', period_end='date',
    metric='id', scope='id', value='dec?', unit='id', known_at='ts', doc_id='id'), fk=dict(issuer_id='issuer', doc_id='document')),
 'relationship': dict(pk=['rel_id'], cols=dict(rel_id='id', src='id', dst='id', kind='enum:supplies|manufactures|adopts|platform|plan', product='text?', sku='text?',
    valid_from='date?', valid_to='date?', status='enum:disclosed|planned|withdrawn', reviewed_at='date', known_at='ts', superseded_at='ts?'),
    closing=['valid_to', 'superseded_at'], fk=dict(src='issuer', dst='issuer')),
 'evidence': dict(pk=['rel_id', 'doc_id', 'locator'], cols=dict(rel_id='id', doc_id='id', locator='text', claim='text', limitation='text', reviewer='text'),
    fk=dict(rel_id='relationship', doc_id='document')),
 'facility': dict(pk=['site_id'], cols=dict(site_id='id', issuer_id='id', city='text', site_name='text', site_kind='text', doc_id='id', known_at='ts',
    valid_from='date?', valid_to='date?'), closing=['valid_to'], mutable=['city', 'site_name'], fk=dict(issuer_id='issuer', doc_id='document')),
}
ORDER = list(SPEC)          # 已依外鍵相依排好；匯入順序由這裡決定，與使用者選檔順序無關
UNIT = {'TWD': ('TWD', Decimal(1)), 'TWD_thousand': ('TWD', Decimal(1000)), 'TWD_million': ('TWD', Decimal(10) ** 6),
        'TWD_100m': ('TWD', Decimal(10) ** 8), 'pct': ('pct', Decimal(1)), 'TWD_per_share': ('TWD_per_share', Decimal(1)), 'shares': ('shares', Decimal(1))}
_num = re.compile(r'^[+-]?\d+(\.\d+)?$')


class Bad(ValueError):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code, self.detail = code, detail


def _date(v):
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', v):
        raise ValueError
    return dt.date.fromisoformat(v).isoformat()


def _ts(v):
    t = dt.datetime.fromisoformat(v.replace('Z', '+00:00'))
    if t.tzinfo is None:
        raise ValueError('時間缺少時區')
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def plain(d):
    """Decimal → 不帶科學記號與尾零的字串，讓同一個數字只有一種寫法。"""
    s = format(d, 'f')
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    return '0' if s in ('', '-0') else s


def value(kind, v):
    opt = kind.endswith('?')
    kind = kind.rstrip('?')
    v = '' if v is None else str(v).strip()
    if v == '':
        if opt:
            return None
        raise Bad('blank', '必要欄位空白')
    try:
        if kind == 'date':
            return _date(v)
        if kind == 'ts':
            return _ts(v)
        if kind in ('dec', 'int'):
            if not _num.match(v):
                raise ValueError
            d = Decimal(v)
            if kind == 'int':
                if d != d.to_integral_value():
                    raise ValueError
                return int(d)
            return plain(d)
        if kind == 'flag':
            return {'0': 0, '1': 1}[v]
        if kind == 'url':
            if not re.match(r'^https://[^\s<>"\']+$', v):
                raise Bad('url', '連結必須是 https 網址')
            return v
        if kind.startswith('enum:'):
            if v not in kind[5:].split('|'):
                raise Bad('enum', f'「{v}」不在允許值 {kind[5:]}')
            return v
        if kind == 'id' and re.search(r'[\s<>"\']', v):
            raise Bad('id', f'代號含空白或特殊字元：{v}')
        return v
    except Bad:
        raise
    except (ValueError, KeyError, InvalidOperation):
        raise Bad('format', f'「{v}」不是合法的 {kind}')


def clean(table, raw):
    """一列原始字串 → 標準值。違規丟 Bad。"""
    spec, out = SPEC[table], {}
    for c, kind in spec['cols'].items():
        v = raw.get(c)
        if v in (None, '') and c in spec.get('default', {}):
            v = spec['default'][c]
        try:
            out[c] = value(kind, v)
        except Bad as e:
            raise Bad(e.code, f'{c}：{e.detail}')
    _rules(table, out)
    return out


def _rules(t, r):
    if t == 'quote':
        if r['status'] == 'traded' and r['close_twd'] is None:
            raise Bad('price', 'status 為 traded 但沒有收盤價')
        if r['close_twd'] is not None and Decimal(r['close_twd']) <= 0:
            raise Bad('price', '收盤價必須大於零')
        if (r['turnover_twd'] or 0) < 0:
            raise Bad('price', '成交額不可為負')
    elif t == 'flow':
        own, hedge, tot = r['dealer_own'], r['dealer_hedge'], r['dealer_total']
        if own is not None and hedge is not None:
            if tot is not None and tot != own + hedge:
                raise Bad('unreconciled', f'自營商合計 {tot} 不等於自行 {own} 加避險 {hedge}')
            r['dealer_total'] = tot = own + hedge
        if r['official_net'] is None:
            raise Bad('unreconciled', '缺少官方三大法人合計，無法核平')
        parts = (r['foreign_ex_dealer'], r['trust'], tot)
        if None in parts:
            raise Bad('unreconciled', '法人分項不齊，無法核平')
        if sum(parts) != r['official_net']:
            raise Bad('unreconciled', f'分項合計 {sum(parts)} 與官方總計 {r["official_net"]} 相差 {sum(parts) - r["official_net"]} 股')
    elif t == 'fact':
        if r['unit'] not in UNIT:
            raise Bad('unit', f'未知單位 {r["unit"]}')
        base, k = UNIT[r['unit']]
        r['unit'] = base
        if r['value'] is not None:
            r['value'] = plain(Decimal(r['value']) * k)
        if r['period_end'] < r['period_start']:
            raise Bad('period', '期末早於期初')
    elif t == 'membership':
        if not 0 < Decimal(r['weight']) <= 1:
            raise Bad('weight', '權重須大於 0 且不超過 1')
        if r['valid_to'] and r['valid_to'] <= r['valid_from']:
            raise Bad('period', '迄日須晚於起日')
    elif t == 'security':
        if r['end_date'] and r['end_date'] <= r['start_date']:
            raise Bad('period', '迄日須晚於起日')
    elif t == 'relationship':
        if r['src'] == r['dst']:
            raise Bad('self', '關係兩端是同一家公司')
        if (r['kind'] == 'plan') != (r['status'] == 'planned') and r['status'] != 'withdrawn':
            raise Bad('status', '計畫類關係的狀態必須是 planned，其餘不可')
    elif t == 'corporate_action' and Decimal(r['share_factor']) <= 0:
        raise Bad('factor', '股數調整倍數必須大於零')
