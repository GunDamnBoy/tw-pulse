import copy
import gzip
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from twpulse import atlas, daily, db, factset, importer, metrics, normalize, publish, sources, standalone
from tests.helpers import AT, DAY, LATER, NEXT, fixture, flow_rows, news, put, quotes, run_daily, snapshot


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.c = fixture()
        self.addCleanup(self.c.close)

    def test_revenue_period_and_comparable_median(self):
        s, _ = snapshot(self.c)
        from ops.check_site import revenue_errors
        nov, dec = '2026-11-30', '2026-12-31'
        for total, early, expected, mid in [(3, 1, nov, 2), (100, 3, nov, 50.5),
                                            (100, 49, nov, 50.5), (100, 50, dec, 200)]:
            with self.subTest(total=total, early=early):
                s['sec'] = [[f'TWSE:{i}', str(i), '合成', f'C{i}', 'TWSE', 'IND24', 10, 1, 100, 'traded']
                            for i in range(1, total + 1)]
                s['revenue'] = {f'C{i}': {nov: dict(v=100, yoy=i)} for i in range(1, total + 1)}
                for i in range(1, early + 1):
                    s['revenue'][f'C{i}'][dec] = dict(v=200, yoy=200)
                with patch.object(atlas.factset, 'merge'):
                    a = atlas.build(self.c, s)
                self.assertEqual(a['revenue_period'], expected)
                self.assertEqual((a['mid'], a['inds'][0]['y']), (mid, mid))
                self.assertEqual(a['rows'][0]['revenue_period'], dec)
                self.assertEqual(a['rows'][0]['g'], 200)
                self.assertEqual(a['rows'][-1]['revenue_period'], nov)
                self.assertEqual(a['latest_revenue_reported'], early)
                self.assertEqual(a['latest_revenue_period'], dec)
                self.assertEqual(a['revenue_reported'], total if expected == nov else early)
                self.assertEqual(revenue_errors(a, s), [])
                for key in ['latest_revenue_reported', 'revenue_period', 'mid']:
                    self.assertTrue(revenue_errors(dict(a, **{key: '錯誤'}), s))
                broken = copy.deepcopy(a)
                broken['inds'][0]['y'] = -1
                self.assertTrue(revenue_errors(broken, s))
                broken = copy.deepcopy(a)
                broken['rows'][-1]['revenue_period'] = dec
                self.assertTrue(revenue_errors(broken, s))

    def test_comparison_threshold_counts_companies_without_yoy_and_without_filings(self):
        # 四家公司，一家完全未報。只有一月營收為零的公司先報，二家才達一半。
        from ops.check_site import revenue_errors
        s, _ = snapshot(self.c)
        s['trade_day'] = '2027-01-29'
        dec, jan = '2026-12-31', '2027-01-31'
        s['sec'].append(['TWSE:1002', '1002', '合成新股', 'TEST-1002', 'TWSE', 'IND24', 10, 1, 100, 'traded'])
        s['revenue'] = {'TEST-1001': {dec: dict(v=1, yoy=10), jan: dict(v=0, yoy=None)},
                        'TEST-2001': {dec: dict(v=2, yoy=20), jan: dict(v=None, yoy=None)},
                        'TEST-2002': {dec: dict(v=2, yoy=30)}}
        with patch.object(atlas.factset, 'merge'):
            a = atlas.build(self.c, s)
            self.assertEqual((a['revenue_period'], a['latest_revenue_reported'], a['mid']), (dec, 1, 20))
            self.assertEqual(next(r for r in a['rows'] if r['t'] == '2001')['revenue_period'], dec)
            self.assertEqual(revenue_errors(a, s), [])
            s['revenue']['TEST-2001'][jan] = dict(v=100, yoy=90)
            b = atlas.build(self.c, s)
            self.assertEqual((b['revenue_period'], b['latest_revenue_reported'], b['revenue_comparable'], b['mid']), (jan, 2, 1, 90))
            self.assertEqual(revenue_errors(b, s), [])

    def test_future_revenue_row_in_daily_keeps_all_industry_medians(self):
        # 隨附單日資料的記憶體副本，只有 1101 的未來月份是合成錯誤。
        with tarfile.open(db.ROOT / 'bootstrap/state.tar.xz') as archive:
            self.c.deserialize(archive.extractfile('data/official.sqlite').read())
            raw = next(m for m in archive if m.name.startswith('data/raw/R01/') and m.name.endswith('.gz'))
            rows = json.loads(gzip.decompress(archive.extractfile(raw).read()).decode('utf-8-sig'))
        _, before = snapshot(self.c)
        expected = {i['id']: i['y'] for i in before['inds'] if i['y'] is not None}
        self.assertEqual(len(expected), 35)
        next(r for r in rows if r['公司代號'] == '1101')['資料年月'] = '11612'
        with tempfile.TemporaryDirectory() as tmp:
            code, status = run_daily(self.c, {'R01': rows}, root=tmp)
            self.assertIn(code, (0, 10))
            a = json.loads((Path(tmp) / 'site/data/public/official/atlas.json').read_text())
        self.assertEqual({i['id']: i['y'] for i in a['inds']}, expected)
        self.assertEqual(a['mid'], before['mid'])
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM fact WHERE period_end='2027-12-31'").fetchone()[0], 0)
        warnings = status['sources']['R01']['warnings']
        self.assertEqual(len(warnings), 1)
        self.assertRegex(warnings[0], r'^警示：.*1101.*2027-12')

    def test_revenue_observation_uses_taipei_month_and_accepts_other_rows(self):
        row = {'資料年月': '11601', '公司代號': '2001', '營業收入-當月營收': '10',
               '營業收入-去年當月營收': '5', '營業收入-去年同月增減(%)': '100',
               '累計營業收入-當月累計營收': '10', '累計營業收入-去年累計營收': '5'}
        rows = [row, dict(row, 公司代號='2002', 資料年月='11512')]
        t, notes = normalize.revenue(self.c, 'R02', rows, 'early', '2027-01-31T15:59:59Z')
        self.assertEqual({r['issuer_id'] for _, r in t['fact']}, {'TEST-2002'})
        self.assertTrue(any('2001' in n and '2027-01' in n for n in notes))
        t, notes = normalize.revenue(self.c, 'R02', rows, 'ontime', '2027-01-31T16:00:00Z')
        self.assertEqual({r['issuer_id'] for _, r in t['fact']}, {'TEST-2001', 'TEST-2002'})
        self.assertFalse(any(n.startswith('警示：') for n in notes))

    def test_existing_future_fact_is_ignored_by_snapshot_atlas_and_checker(self):
        from ops.check_site import revenue_errors
        facts = []
        for ticker, period, revenue in [('1001', '2026-11', 110), ('2001', '2026-11', 120),
                                        ('2002', '2026-11', 130), ('1001', '2027-12', 999)]:
            for metric, value in [('revenue_month', revenue), ('revenue_month_prior', 100)]:
                facts.append(dict(issuer_id='TEST-' + ticker, period_start=period+'-01',
                                  period_end=period+('-30' if period.endswith('11') else '-31'),
                                  metric=metric, scope='consolidated', value=str(value), unit='TWD_thousand',
                                  known_at=AT, doc_id='BASE'))
        put(self.c, {'fact': facts})
        s, _ = snapshot(self.c)
        self.assertEqual(s['themes'][0]['op']['ALL']['median'], 20)
        self.assertNotIn('2027-12-31', s['revenue']['TEST-1001'])
        # 舊快照也可能已含錯誤資料，獨立驗證地圖和網站檢查。
        s['revenue']['TEST-1001']['2027-12-31'] = dict(v=999000, yoy=899)
        with patch.object(atlas.factset, 'merge'):
            a = atlas.build(self.c, s)
        self.assertEqual((a['revenue_period'], a['mid'], a['inds'][0]['y']), ('2026-11-30', 20, 20))
        own = next(r for r in a['rows'] if r['t'] == '1001')
        self.assertEqual((own['revenue_period'], own['g']), ('2026-11-30', 10))
        self.assertEqual(revenue_errors(a, s), [])
        own['revenue_period'] = '2027-12-31'
        self.assertTrue(revenue_errors(a, s))

    def test_site_rejects_missing_medians_even_when_snapshot_agrees(self):
        from ops.check_site import revenue_errors
        s, _ = snapshot(self.c)
        s['revenue'] = {r[3]: {'2026-11-30': dict(v=100, yoy=None)} for r in s['sec']}
        with patch.object(atlas.factset, 'merge'):
            errors = revenue_errors(atlas.build(self.c, s), s)
            self.assertTrue(any('全市場' in e for e in errors))
            s['revenue']['TEST-1001']['2026-11-30']['yoy'] = 0
            for n in (2, 3):
                s['themes'].append(dict(id=f'IND{n}', name=f'合成{n}', layer='industry'))
                a = atlas.build(self.c, s)
                self.assertEqual(a['mid'], 0)
                self.assertEqual(bool(revenue_errors(a, s)), n == 3)

    def test_snapshot_theme_uses_market_comparison_month(self):
        from twpulse import publish
        rev = {f'TEST-{k}': {'2026-11-30': dict(value=100, yoy=y, why=None, ytd_yoy=None, doc='BASE')}
               for k, y in [('1001', 10), ('2001', 20), ('2002', 30)]}
        rev['TEST-1001']['2026-12-31'] = dict(value=100, yoy=-50, why=None, ytd_yoy=None, doc='BASE')
        with patch.object(metrics, 'revenue', return_value=rev):
            s = publish.build(self.c, 'public')
        op = s['themes'][0]['op']
        self.assertEqual({v['period'] for v in op.values()}, {'2026-11-30'})
        self.assertEqual(op['ALL']['median'], 20)

    def test_guard_failed_market_preserves_news(self):
        code, status = run_daily(self.c, {'P01': sources.FetchError('合成失敗'),
                                        'P02': quotes('TPEX', amount='1000000000'), 'N01': news()})
        self.assertNotEqual(code, 20)
        self.assertEqual(self.c.execute('select count(*) from quote where trade_day=?', (NEXT,)).fetchone()[0], 0)
        self.assertGreater(self.c.execute("select count(*) from document where source_key='N01'").fetchone()[0], 0)
        self.assertTrue(status['sources']['P02']['rejected'])

    def test_guard_newer_market_even_when_common_day_is_old(self):
        code, status = run_daily(self.c, {'P01': quotes('TWSE', DAY),
                                        'P02': quotes('TPEX', amount='1000000000'), 'N01': news()})
        self.assertNotEqual(code, 20)
        self.assertEqual(self.c.execute('select count(*) from quote where trade_day=?', (NEXT,)).fetchone()[0], 0)
        self.assertGreater(self.c.execute("select count(*) from document where source_key='N01'").fetchone()[0], 0)
        self.assertTrue(status['sources']['P02']['rejected'])

    def test_stale_common_day_is_reported(self):
        _, st = run_daily(self.c, {'P01': quotes('TWSE', DAY), 'P02': quotes('TPEX', DAY)})
        self.assertTrue(any(x['code'] == 'stale' for x in st['health']['issues']))
        self.assertEqual(st['health']['expected']['TWSE'], NEXT)

    def test_optional_failures_are_public_and_alertable(self):
        _, st = run_daily(self.c, {'P01': quotes('TWSE'), 'P02': quotes('TPEX'),
                                  'F02': sources.FetchError('合成失敗'), 'R01': sources.FetchError('合成失敗'),
                                  'N01': sources.FetchError('合成失敗')})
        self.assertTrue({'F02', 'R01', 'N01'} <= {x['source'] for x in st['health']['issues']})
        s, a = snapshot(self.c)
        self.assertEqual(a['health']['sources']['N01']['state'], 'failed')
        self.assertNotEqual(next(r for r in s['sources'] if r['id'] == 'R01')['state'], '已接通')

    def test_partial_flow_withholds_entire_market(self):
        t, notes = normalize.flow_tpex(self.c, 'F02', flow_rows()[:1], 'partial', LATER)
        put(self.c, {k: [r for _, r in v] for k, v in t.items()})
        p = metrics.Panel(self.c, NEXT, LATER)
        self.assertEqual(p.arr['TPEX', NEXT, 'flow'], 'partial')
        self.assertIsNone(p.shares('TPEX:2001', NEXT)[0])
        self.assertIsNone(p.shares('TPEX:2002', NEXT)[0])
        self.assertTrue(any(n.startswith('警示：') for n in notes))

    def test_change_only_correction(self):
        t, _ = normalize.quote(self.c, 'P01', quotes('TWSE', DAY, change='-1'), 'change', LATER)
        importer.commit(self.c, t, '合成更正')
        self.assertEqual(self.c.execute("select change_twd from quote where sid='TWSE:1001' order by known_at desc limit 1").fetchone()[0], -1)

    def test_price_a_b_a_uses_observation_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            for close, at in [('100', '2026-12-29T10:00:00Z'), ('101', '2026-12-29T11:00:00Z'), ('100', '2026-12-29T12:00:00Z')]:
                run_daily(self.c, {'P01': quotes('TWSE', DAY, close=close)}, clock=at, root=tmp)
            self.assertEqual(self.c.execute("select close_twd from quote where sid='TWSE:1001' order by known_at desc limit 1").fetchone()[0], 100)
            self.assertEqual(self.c.execute("select count(*) from quarantine where status='open'").fetchone()[0], 0)

    def test_missing_turnover_marks_only_that_stock_missing(self):
        rows = quotes('TPEX'); rows[0]['TransactionAmount'] = ''
        t, _ = normalize.quote(self.c, 'P02', rows, 'blank', LATER)
        importer.commit(self.c, t, '合成缺值')
        rows = {r['sid']: r for r in self.c.execute('select * from quote where trade_day=?', (NEXT,))}
        self.assertEqual(rows['TPEX:2001']['status'], 'missing')
        self.assertIsNone(rows['TPEX:2001']['turnover_twd'])
        self.assertEqual(rows['TPEX:2002']['status'], 'traded')

    def test_private_facilities_do_not_reach_public(self):
        put(self.c, {'document': [dict(doc_id='PRIVATE', source_key='TEST', uri='https://example.org/private', published_at=DAY,
                                     fetched_at=AT, revision='1', rights='internal_only')],
                     'facility': [dict(site_id=k, issuer_id='TEST-1001', city='臺北市', site_name='信義區', site_kind=k,
                                       doc_id='PRIVATE', known_at=AT, valid_from='', valid_to='') for k in ('hq', 'factory')]})
        s, a = snapshot(self.c)
        self.assertNotIn('TEST-1001', s['facility'])
        self.assertNotIn('lo', next(r for r in a['rows'] if r['t'] == '1001'))
        self.assertNotIn('PRIVATE', s['docs'])
        si, ai = snapshot(self.c, 'internal')
        self.assertIn('TEST-1001', si['facility'])
        self.assertIn('lo', next(r for r in ai['rows'] if r['t'] == '1001'))

    def test_internal_draft_organization_location_stays_internal(self):
        put(self.c, {'document': [dict(doc_id='DRAFT', source_key='TEST', uri='https://example.org/draft', published_at=DAY,
                                     fetched_at=AT, revision='1', rights='internal_draft')],
                     'issuer': [dict(issuer_id='ORG', name='合成組織', jurisdiction='TW', tax_id='')],
                     'facility': [dict(site_id='draft-org', issuer_id='ORG', city='臺北市', site_name='信義區', site_kind='org',
                                       doc_id='DRAFT', known_at=AT, valid_from='', valid_to='')]})
        s, _ = snapshot(self.c)
        s['issuers']['ORG'] = '合成組織'
        a = atlas.build(self.c, s)
        self.assertIsNone(next(r for r in a['out'] if r['id'] == 'ORG')['lo'])
        s['profile'] = 'internal'
        a = atlas.build(self.c, s)
        self.assertIsNotNone(next(r for r in a['out'] if r['id'] == 'ORG')['lo'])

    def test_expired_and_withdrawn_relationships_are_excluded(self):
        for rid, end, status in [('expired', '2026-12-28', 'disclosed'), ('withdrawn', '', 'withdrawn'), ('live', '', 'disclosed')]:
            put(self.c, {'relationship': [dict(rel_id=rid, src='TEST-1001', dst='TEST-2001', kind='supplies', product='設備', sku='',
                                              valid_from='2026-01-01', valid_to=end, status=status, reviewed_at=DAY, known_at=AT, superseded_at='')],
                         'evidence': [dict(rel_id=rid, doc_id='BASE', locator=rid, claim='合成公告', limitation='合成測試', reviewer='測試')]})
        s, a = snapshot(self.c)
        self.assertEqual([e['id'] for e in s['edges']], ['live'])
        self.assertEqual(len(a['edges']), 1)

    def test_finance_disappearing_column_warns_without_rejecting(self):
        row = {'年度': '115', '季別': '3', '公司代號': '1001', '營業收入': '100', '營業利益（損失）': '10', '基本每股盈餘（元）': '1'}
        t, _ = normalize.finance(self.c, 'Q01', [row], 'finance1', AT)
        importer.commit(self.c, t, '合成季報')
        row.pop('營業利益（損失）');row['基本每股盈餘（元）'] = '2'
        t, notes = normalize.finance(self.c, 'Q01', [row], 'finance2', LATER)
        self.assertTrue(any(n.startswith('警示：') and 'fin_operating' in n for n in notes))
        rep = importer.commit(self.c, t, '合成季報更正')
        self.assertEqual(rep['isolated'], 0)
        self.assertEqual(self.c.execute("select value from fact where metric='fin_eps' order by known_at desc limit 1").fetchone()[0], 2)

    def test_factset_same_direction_wins_in_both_orders(self):
        for directions in [[('T:2001', 'T:1001'), ('T:1001', 'T:2001')], [('T:1001', 'T:2001'), ('T:2001', 'T:1001')]]:
            a = dict(rows=[dict(t='1001', id='A'), dict(t='2001', id='B')], out=[], edges=[['A', 'B', 'supplies', '', None, [['doc']]]])
            rel = [dict(src=x, dst=y, who='客戶揭露', read_at=DAY) for x, y in directions]
            factset.merge(a, rel, {})
            self.assertEqual(a['edges'][0][7]['x'], 0)

    def test_factset_reverse_only_remains_opposite(self):
        a = dict(rows=[dict(t='1001', id='A'), dict(t='2001', id='B')], out=[], edges=[['A', 'B', 'supplies', '', None, [['doc']]]])
        factset.merge(a, [dict(src='T:2001', dst='T:1001', who='客戶揭露', read_at=DAY)], {})
        self.assertEqual(a['edges'][0][7]['x'], 1)

    def test_bundle_excludes_desk_including_existing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp);web = root / 'web';web.mkdir()
            for name in ('index.html', 'atlas.js', 'desk.html', 'desk.js', 'desk.css'):
                (web / name).write_text('<script src="atlas.js"></script>')
            (root / 'site/data/public').mkdir(parents=True)
            dest = root / '_site';dest.mkdir()
            for name in ('desk.html', 'desk.js', 'desk.css'):(dest / name).write_text('舊版')
            with patch.object(standalone, 'ROOT', root):standalone.bundle(dest)
            for name in ('desk.html', 'desk.js', 'desk.css'):
                self.assertFalse((dest / name).exists())
                self.assertTrue((web / name).exists())


if __name__ == '__main__':
    unittest.main()
