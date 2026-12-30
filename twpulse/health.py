"""來源健康與交易日新鮮度。公開內容只含狀態，不帶下載錯誤的內部細節。"""
import datetime as dt
import json

from .sources import NAMES

TAIPEI = dt.timezone(dt.timedelta(hours=8))
FINAL_SLOT = '21 0 * * 2-6'
KEY = 'pipeline_health'


def due_day(at):
    # 18:00 以前仍等待前一交易日；涵蓋隔日 03:23、06:47、08:21 的補抓。
    local = dt.datetime.fromisoformat(at.replace('Z', '+00:00')).astimezone(TAIPEI)
    return (local - dt.timedelta(hours=18)).date()


def expected_day(calendar, due):
    d = due
    for _ in range(366):
        flag = calendar.get(d.isoformat())
        if flag is None:
            return None
        if flag:
            return d.isoformat()
        d -= dt.timedelta(days=1)
    return None


def load(con):
    r = con.execute('SELECT value FROM meta WHERE key=?', (KEY,)).fetchone()
    # 離線 publish 也輸出既有日曆；沒有 daily 紀錄時，不捏造來源成功狀態。
    return json.loads(r[0]) if r else dict(calendar=calendars(con), sources={}, issues=[], checked_at=None)


def calendars(con):
    return {v: {r['trade_day']: r['open_flag'] for r in con.execute('SELECT * FROM session WHERE venue=?', (v,))}
            for v in ('TWSE', 'TPEX')}


def save(con, at, sources):
    calendar = calendars(con)
    expected = {v: expected_day(days, due_day(at)) for v, days in calendar.items()}
    quote_days = {v: con.execute("SELECT MAX(trade_day) FROM arrival WHERE venue=? AND dataset='quote'", (v,)).fetchone()[0]
                  for v in calendar}
    issues, public_sources = [], {}

    def issue(source, code, message, urgent=False):
        issues.append(dict(source=source, code=code, message=message, urgent=urgent))

    for k, s in sources.items():
        warnings = s.get('warnings', [])
        state = 'failed' if not s['ok'] else 'partial' if s.get('partial') else 'warning' if warnings or s.get('isolated') else 'ok'
        public_sources[k] = dict(state=state, checked_at=at, data_day=s.get('data_day'))
        if s.get('rejected'):
            issue(k, 'quote_rejected', f'{NAMES[k]}異常，本批已回復；其他來源已保留。' + '；'.join(s['rejected']), True)
        elif not s['ok']:
            issue(k, 'fetch_failed', f'{NAMES.get(k, k)}本次更新失敗，資料可能停留在較早日期。')
        if s.get('isolated'):
            issue(k, 'isolated', f'{NAMES[k]}有 {s["isolated"]} 列隔離，請檢查來源。')
        for message in warnings:
            issue(k, 'source_warning', message.removeprefix('警示：'))

    for venue, target in expected.items():
        k = 'P01' if venue == 'TWSE' else 'P02'
        if target is None:
            issue(k, 'calendar_unknown', f'{venue}交易日曆不足，無法確認應到交易日；行情截至 {quote_days[venue] or "未取得"}。')
        elif quote_days[venue] is None or quote_days[venue] < target:
            issue(k, 'stale', f'{NAMES[k]}應到 {target}，目前 {quote_days[venue] or "未取得"}。')
    target = expected['TPEX']
    flow = con.execute("SELECT * FROM arrival WHERE venue='TPEX' AND dataset='flow' ORDER BY trade_day DESC,known_at DESC LIMIT 1").fetchone()
    if target and (flow is None or flow['trade_day'] < target):
        issue('F02', 'stale', f'上櫃法人應到 {target}，目前 {flow["trade_day"] if flow else "未取得"}。')
    elif flow and not flow['complete']:
        issue('F02', 'flow_partial', f'上櫃 {flow["trade_day"]} 法人檔不完整，當日全市場法人顯示缺值。')
    for k, venue in (('N01', 'TWSE'), ('N02', 'TPEX')):
        s = sources.get(k, {})
        if s.get('ok') and expected[venue] and s.get('data_day') and s['data_day'] < expected[venue]:
            issue(k, 'stale', f'{NAMES[k]}資料日期 {s["data_day"]}，未達應到日 {expected[venue]}。')
    result = dict(checked_at=at, expected=expected, quote_days=quote_days, calendar=calendar,
                  sources=public_sources, issues=issues)
    con.execute('INSERT OR REPLACE INTO meta VALUES(?,?)', (KEY, json.dumps(result, ensure_ascii=False)))
    return result


def alarm(status, slot):
    final = not slot or slot == FINAL_SLOT
    return '；'.join(dict.fromkeys(i['message'] for i in status['health']['issues'] if final or i['urgent']))
