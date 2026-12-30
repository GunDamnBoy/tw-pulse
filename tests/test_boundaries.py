"""邊界情境均使用合成資料；CI 只在暫存目錄執行且以 stub 取代下載。"""
import datetime as dt
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from twpulse import daily, health, importer, metrics, normalize, sources
from tests.helpers import AT, DAY, LATER, NEXT, fixture, flow_rows, put, quotes, run_daily

ROOT = Path(__file__).resolve().parents[1]


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.c = fixture()
        self.addCleanup(self.c.close)

    def test_expected_session_holiday_weekend_makeup_typhoon(self):
        calendar = {'2026-12-25': 1, '2026-12-26': 0, '2026-12-27': 0,
                    '2026-12-28': 0, '2026-12-29': 1}
        self.assertEqual(health.expected_day(calendar, dt.date(2026, 12, 28)), '2026-12-25')
        calendar['2026-12-26'] = 1  # 合成補行交易日；不以星期判斷。
        self.assertEqual(health.expected_day(calendar, dt.date(2026, 12, 28)), '2026-12-26')
        self.assertIsNone(health.expected_day(calendar, dt.date(2026, 12, 30)))
        self.assertEqual(str(health.due_day('2026-12-29T09:59:59Z')), DAY)
        self.assertEqual(str(health.due_day('2026-12-29T10:00:00Z')), NEXT)
        self.assertEqual(str(health.due_day('2026-12-30T00:21:00Z')), NEXT)

    def test_healthy_newer_market_preserved_with_stale_warning(self):
        code, st = run_daily(self.c, {'P01': quotes('TWSE', DAY), 'P02': quotes('TPEX')})
        self.assertEqual(code, 10)
        self.assertEqual(st['published']['public']['trade_day'], DAY)
        self.assertEqual(self.c.execute('select count(*) from quote where trade_day=?', (NEXT,)).fetchone()[0], 2)
        self.assertTrue(any(i['source'] == 'P01' and i['code'] == 'stale' for i in st['health']['issues']))

    def test_bad_batch_rolls_back_arrival_but_keeps_other_market(self):
        code, st = run_daily(self.c, {'P01': quotes('TWSE'), 'P02': quotes('TPEX', amount='1000000000')})
        self.assertEqual(code, 30)
        self.assertEqual(self.c.execute("select max(trade_day) from arrival where source_key='P02'").fetchone()[0], DAY)
        self.assertEqual(self.c.execute("select max(trade_day) from quote where sid='TWSE:1001'").fetchone()[0], NEXT)
        self.assertTrue(health.alarm(st, '43 10 * * 1-5'))

    def test_complete_flow_omitted_stock_is_legitimate_zero(self):
        self.c.execute("delete from flow where sid='TPEX:2002'")
        p = metrics.Panel(self.c, DAY, AT)
        self.assertEqual(p.shares('TPEX:2002', DAY), (dict.fromkeys(metrics.INVESTORS, 0), None))

    def test_partial_then_complete_restores_values_and_asof(self):
        for rows, sha, at in [(flow_rows()[:1], 'partial', '2026-12-29T10:00:00Z'),
                               (flow_rows(), 'full', LATER)]:
            tables, _ = normalize.flow_tpex(self.c, 'F02', rows, sha, at)
            self.assertEqual(importer.commit(self.c, tables, sha)['isolated'], 0)
        before = metrics.Panel(self.c, NEXT, '2026-12-29T11:00:00Z')
        after = metrics.Panel(self.c, NEXT, LATER)
        self.assertEqual(before.shares('TPEX:2001', NEXT), (None, 'flow_partial'))
        self.assertEqual(after.shares('TPEX:2001', NEXT)[0]['total'], 100)
        self.assertEqual(after.shares('TPEX:2002', NEXT)[0]['total'], 100)

    def test_same_day_flow_truncation_and_public_missing_values(self):
        cut = flow_rows(DAY)[:1]
        cut[0]['SecuritiesInvestmentTrustCompanies-Difference'] = '900'
        cut[0]['TotalDifference'] = '1000'
        _, status = run_daily(self.c, {'F02': cut}, clock=LATER)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM arrival WHERE source_key='F02'").fetchone()[0], 1)
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM flow').fetchone()[0], 2)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM document WHERE source_key='F02'").fetchone()[0], 0)
        self.assertEqual(status['health']['sources']['F02']['state'], 'warning')
        self.assertIn('保留', health.alarm(status, health.FINAL_SLOT))
        panel = metrics.Panel(self.c, DAY, LATER)
        for sid in ('TPEX:2001', 'TPEX:2002'):
            self.assertEqual(panel.shares(sid, DAY)[0]['total'], 100)
        _, st = run_daily(self.c, {'P01': quotes('TWSE'), 'P02': quotes('TPEX'), 'F02': flow_rows()[:1]})
        from tests.helpers import snapshot
        _, a = snapshot(self.c)
        self.assertTrue(all(r['fl'] is None for r in a['rows'] if r['v'] == 1))
        self.assertEqual(st['health']['sources']['F02']['state'], 'partial')
        self.assertIn('法人', health.alarm(st, health.FINAL_SLOT))

    def test_flow_threshold_uses_recent_complete_days_and_ninety_percent(self):
        # 合成 10 檔基準；較舊的 100 檔與最近 partial 不能扭曲五日中位數。
        for k in range(2003, 2011):
            put(self.c, {'issuer': [dict(issuer_id=f'TEST-{k}', name=f'合成{k}', jurisdiction='TW', tax_id='')],
                         'security': [dict(sid=f'TPEX:{k}', issuer_id=f'TEST-{k}', venue='TPEX', ticker=str(k), kind='common', start_date='2020-01-01', end_date='')]})
        self.c.execute("delete from arrival where source_key='F02'")
        for d, count, complete in [('17', 100, 1), ('18', 10, 1), ('21', 10, 1), ('22', 100, 1), ('23', 10, 1), ('24', 10, 1), ('28', 1, 0)]:
            put(self.c, {'arrival': [dict(source_key='F02', venue='TPEX', trade_day=f'2026-12-{d}', dataset='flow', scope='TPEX_OPENAPI', row_count=count, complete=complete, known_at=AT, doc_id='BASE')]})
        rows = [dict(flow_rows()[0], SecuritiesCompanyCode=str(k)) for k in range(2001, 2010)]
        t, _ = normalize.flow_tpex(self.c, 'F02', rows, 'boundary', LATER)
        self.assertEqual(t['arrival'][0][1]['complete'], '1')
        t, notes = normalize.flow_tpex(self.c, 'F02', rows[:8], 'short', LATER)
        self.assertEqual(t['arrival'][0][1]['complete'], '0')
        self.assertTrue(any(n.startswith('警示：') for n in notes))

    def flow_series(self, counts):
        # 先有五個完整日各 100 檔，之後用實際正規化與匯入逐日重播。
        self.c.execute("UPDATE arrival SET row_count=100 WHERE source_key='F02'")
        for d in ('21', '22', '23', '24'):
            put(self.c, {'arrival': [dict(source_key='F02', venue='TPEX', trade_day=f'2026-12-{d}',
                    dataset='flow', scope='TPEX_OPENAPI', row_count=100, complete=1, known_at=AT, doc_id='BASE')]})
        stocks = range(2003, 2101)
        put(self.c, {'issuer': [dict(issuer_id=f'TEST-{k}', name=f'合成{k}', jurisdiction='TW', tax_id='') for k in stocks],
                     'security': [dict(sid=f'TPEX:{k}', issuer_id=f'TEST-{k}', venue='TPEX', ticker=str(k),
                                       kind='common', start_date='2020-01-01', end_date='') for k in stocks]})
        days = [dt.date(2026, 12, 29) + dt.timedelta(days=i) for i in range(21)]
        days = [d.isoformat() for d in days if d.weekday() < 5]
        self.c.executemany("INSERT OR IGNORE INTO session VALUES('TPEX',?,1,'test')", [(d,) for d in days])
        flags, warnings = [], []
        for j, count in enumerate(counts):
            day = days[j]
            if count is None:
                continue
            rows = [dict(flow_rows(day)[0], SecuritiesCompanyCode=str(k)) for k in range(2001, 2001 + count)]
            t, notes = normalize.flow_tpex(self.c, 'F02', rows, f'series{j}', day+'T10:00:00Z')
            self.assertEqual(importer.commit(self.c, t, day)['isolated'], 0)
            flags.append(int(t['arrival'][0][1]['complete']))
            warnings.extend(n for n in notes if n.startswith('警示：') and '新基準' in n)
        return flags, warnings

    def test_flow_stable_drop_resets_once_and_survives_rerun(self):
        flags, notices = self.flow_series([85] * 12)
        self.assertEqual(flags, [0, 0] + [1] * 10)
        self.assertEqual(len(notices), 1)
        day = '2026-12-31'
        rows = [dict(flow_rows(day)[0], SecuritiesCompanyCode=str(k)) for k in range(2001, 2086)]
        t, notes = normalize.flow_tpex(self.c, 'F02', rows, 'rerun', day+'T13:00:00Z')
        self.assertEqual(t['arrival'][0][1]['complete'], '1')
        self.assertFalse(any('新基準' in n for n in notes))
        self.assertEqual([r[0] for r in self.c.execute("SELECT complete FROM arrival WHERE source_key='F02' AND trade_day>? ORDER BY trade_day", (DAY,))], flags)
        self.assertIsNone(metrics.Panel(self.c, NEXT, LATER).shares('TPEX:2001', NEXT)[0])

    def test_flow_new_baseline_requires_consecutive_sessions_and_strict_spread(self):
        flags, notices = self.flow_series([85, None, 80, 82, 84, 81, 83, 82])
        # 80 到 84 剛好 5%，不切換。接著 82、84、81 的差距小於 5%。
        self.assertEqual(flags, [0, 0, 0, 0, 1, 1, 1])
        self.assertEqual(len(notices), 1)

    def test_flow_regular_recovery_does_not_reset_baseline(self):
        # 第三天回到原門檻以上，不得將隨後 83 檔誤判為完整。
        flags, notices = self.flow_series([88, 89, 91, 83])
        self.assertEqual(flags, [0, 0, 1, 0])
        self.assertFalse(notices)

    def test_flow_same_day_retries_are_not_three_sessions(self):
        self.flow_series([85, 85])
        for h in [11, 12]:
            rows = [dict(flow_rows('2026-12-30')[0], SecuritiesCompanyCode=str(k)) for k in range(2001, 2086)]
            t, _ = normalize.flow_tpex(self.c, 'F02', rows, f'retry{h}', f'2026-12-30T{h}:00:00Z')
            self.assertEqual(t['arrival'][0][1]['complete'], '0')
            importer.commit(self.c, t, '同日重跑')

    def test_archive_preserves_first_fetch_and_new_observation(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = sources.archive('P01', b'[]', 'https://example.org', tmp, observed_at=AT)
            b = sources.archive('P01', b'[]', 'https://example.org', tmp, observed_at=LATER)
            self.assertEqual(a[:2], b[:2])
            self.assertEqual(b, (a[0], AT, LATER))

    def test_same_second_reobservation_after_universe_change_has_no_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            row = quotes('TPEX')
            extra = dict(row[0], SecuritiesCompanyCode='2003'); row.append(extra)
            run_daily(self.c, {'P02': row}, root=tmp)
            put(self.c, {'issuer': [dict(issuer_id='TEST-2003', name='合成新股', jurisdiction='TW', tax_id='')],
                         'security': [dict(sid='TPEX:2003', issuer_id='TEST-2003', venue='TPEX', ticker='2003', kind='common', start_date=NEXT, end_date='')]})
            run_daily(self.c, {'P02': row}, root=tmp)
            self.assertEqual(self.c.execute("select row_count from arrival where source_key='P02' order by known_at desc limit 1").fetchone()[0], 3)
            self.assertEqual(self.c.execute("select count(*) from quarantine where status='open'").fetchone()[0], 0)

    def test_finance_blank_cells_warn_only_same_source_same_quarter(self):
        r = {'年度': '115', '季別': '3', '公司代號': '1001', '營業利益（損失）': '10', '基本每股盈餘（元）': '1'}
        t, _ = normalize.finance(self.c, 'Q01', [r], 'first', AT)
        importer.commit(self.c, t, '合成')
        t, notes = normalize.finance(self.c, 'Q01', [dict(r, **{'營業利益（損失）': ''})], 'blank', LATER)
        self.assertTrue(any('fin_operating' in n and n.startswith('警示：') for n in notes))
        for sid, row in [('Q02', {'年度': '115', '季別': '3', '公司代號': '1001', '每股參考淨值': '10'}),
                         ('Q01', {'年度': '115', '季別': '4', '公司代號': '1001', '基本每股盈餘（元）': '2'})]:
            _, notes = normalize.finance(self.c, sid, [row], 'next', LATER)
            self.assertFalse(any(n.startswith('警示：') for n in notes))
        _, notes = normalize.finance(self.c, 'Q01', [{'年度': '115', '季別': '3', '公司代號': '1001'}], 'allgone', LATER)
        self.assertTrue(any(n.startswith('警示：') for n in notes))

    def test_ci_save_deploy_and_alerts_are_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp); (p/'ops').mkdir(); (p/'bin').mkdir(); (p/'site/data/internal').mkdir(parents=True)
            for name in ('ci.sh', 'check_status.py'): shutil.copy(ROOT/'ops'/name, p/'ops'/name)
            shutil.copytree(ROOT/'twpulse', p/'twpulse', ignore=shutil.ignore_patterns('__pycache__'))
            # 只執行暫存 CI：沒有 state.sh、網路下載、GitHub CLI 或部署程式。
            stub = p/'bin/python3'
            stub.write_text('#!/bin/bash\nif [[ "$1" == "-m" && "$3" == "daily" ]]; then exit "$TEST_CODE"; fi\nif [[ "$1" == "ops/check_status.py" ]]; then exec "'+shutil.which('python3')+'" "$@"; fi\nexit 0\n')
            stub.chmod(0o755)
            for code, urgent, slot, saved, deployed, alerted in [
                (10, False, '43 10 * * 1-5', 'yes', 'yes', False),
                (10, False, health.FINAL_SLOT, 'yes', 'yes', True),
                (30, True, '43 10 * * 1-5', 'yes', 'no', True),
                (20, True, health.FINAL_SLOT, 'no', 'no', True),
            ]:
                with self.subTest(code=code, slot=slot):
                    (p/'site/data/internal/status.json').write_text(json.dumps({'health': {'issues': [{'message':'合成來源異常', 'urgent':urgent}]}}))
                    result = subprocess.run(['bash', 'ops/ci.sh'], cwd=p, env=dict(os.environ, PATH=str(p/'bin')+':'+os.environ['PATH'], TEST_CODE=str(code), SLOT=slot, GITHUB_OUTPUT=str(p/'output')), text=True, capture_output=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    lines = dict(line.split('=', 1) for line in (p/'output').read_text().splitlines())
                    self.assertEqual((lines['save'], lines['deploy'], bool(lines['alarm'])), (saved, deployed, alerted))
                    (p/'output').unlink()

    def test_frontend_overdue_uses_calendar_without_waiting_five_days(self):
        js = (ROOT/'web/atlas.js').read_text().split('(async()=>{', 1)[0]
        script = js + '''
const assert=require('node:assert/strict');
const calendar={'2026-12-24':1,'2026-12-25':1,'2026-12-26':0,'2026-12-27':0,'2026-12-28':1,'2026-12-29':1};
const a={day:'2026-12-28',health:{calendar:{TWSE:calendar,TPEX:calendar},
  issues:[{code:'stale',message:'提前過期'},{code:'calendar_unknown',message:'提前報缺日曆'}]}};
const at=t=>dataWarnings(a,Date.parse(t+'+08:00'));
for(const t of ['2026-12-29T18:01','2026-12-30T05:54','2026-12-30T08:59'])assert.deepEqual(at(t),[],t);
assert.equal(at('2026-12-30T09:01').filter(x=>x.includes('應到 2026-12-29')).length,2);
a.day='2026-12-29';
assert.deepEqual(at('2026-12-30T09:01'),[]);
a.health.sources={F02:{state:'ok',data_day:'2026-12-28'},N01:{state:'ok',data_day:'2026-12-28'}};
assert.deepEqual(at('2026-12-30T08:59'),[]);
assert.equal(at('2026-12-30T09:01').filter(x=>x.includes('應到 2026-12-29')).length,2);
a.health.sources={};
assert.equal(at('2026-12-31T09:01').filter(x=>x.includes('日曆不足')).length,2);
a.day='2026-12-24';
assert.deepEqual(at('2026-12-26T08:59'),[]);
assert.equal(at('2026-12-26T09:00').filter(x=>x.includes('應到 2026-12-25')).length,2);
a.day='2026-12-25';
assert.deepEqual(at('2026-12-28T18:01'),[]);
const immediate=['fetch_failed','quote_rejected','flow_partial','source_warning'];
a.health.issues.push(...immediate.map(code=>({code,message:code})));
assert.deepEqual(at('2026-12-28T18:01'),immediate);
'''
        r = subprocess.run(['node', '-e', script], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
