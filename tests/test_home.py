import json
import re
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from twpulse import home, standalone

ROOT = Path(__file__).resolve().parents[1]


def atlas(changes=(3, -2, 0), turnover=(600, 300, 100)):
    """合成的小市場。測試不可讀每日資料，否則行情一變就會擋住更新。"""
    rows = [dict(id=f'TW-{i}', t=str(1000 + i), n=f'公司{i}', i=i % 3, p='新竹市東區', lo=121.0, la=24.8, a=turnover[i % 3] / 10, c=changes[i % 3], m=500.0) for i in range(30)]
    inds = [dict(id=f'IND{i:02}', n=n, c=changes[i], a=turnover[i], up=1, dn=1, k=10, y=1.0) for i, n in enumerate(('半導體', '電子零組件', '航運'))]
    out = [dict(id='US-A', n='甲客戶<b>', k='美國'), dict(id='GOV-1', n='台電', k='政府與國營')]
    edges = [['TW-0', 'US-A', 'supplies', '', None, [['D', '', '']]], ['TW-1', 'US-A', 'supplies', '', None, []], ['TW-2', 'GOV-1', 'supplies', '', None, [['D', '', '']]]]
    return dict(day='2026-12-30', as_of='2026-12-30T22:06:16Z', revenue_period='2026-11-30', rows=rows, inds=inds, out=out, edges=edges, lost=1, health={},
                facts=[dict(tag='產業兩端', ind='IND00', text='半導體最強，但2026 年'), dict(tag='公司', id='TW-3', text='文字')])


def render(A):
    H = home.summarize(A)
    html = (ROOT / 'web/index.html').read_text(encoding='utf-8')
    for k, v in home.fields(A, H).items():
        html = html.replace('{{' + k + '}}', str(v))
    return H, html


class Home(unittest.TestCase):
    def test_every_placeholder_is_filled(self):
        _, html = render(atlas())
        self.assertNotIn('{{', html)
        self.assertIn('六十元在半導體。', html)
        self.assertIn('但 2026 年', html)
        self.assertIn('台北時間 2026-12-31 06:06', html)

    def test_numbers(self):
        for n, text in ((5, '五'), (10, '十'), (15, '十五'), (20, '二十'), (35, '三十五'), (99, '九十九'), (100, '一百')):
            self.assertEqual(home.cn(n), text)
        self.assertEqual([home.signed(v) for v in (None, 0.04, -0.04, 1.25, -7.76)], ['—', '0.0%', '0.0%', '＋1.3%', '−7.8%'])

    def test_gateway_index_gets_the_hero(self):
        A = atlas()
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'index.json'
            home.hero(p, A, home.summarize(A))
            self.assertFalse(p.exists())
            p.write_text(json.dumps(dict(updated='x', days=[dict(date='2026-12-30')])), encoding='utf-8')
            home.hero(p, A, home.summarize(A))
            I = json.loads(p.read_text(encoding='utf-8'))
        self.assertEqual((I['updated'], len(I['days']), I['hero']['date']), ('x', 1, '2026-12-30'))
        self.assertEqual(I['hero']['headline'], '每一百元成交，六十元在半導體。')
        self.assertEqual((I['hero']['up'], I['hero']['dn'], I['hero']['flat']), (10, 10, 10))

    def test_breadth_titles(self):
        self.assertEqual([home.breadth(u, 100 - u) for u in (90, 60, 50, 40, 10)], ['大多數公司上漲。', '漲的比跌的多。', '漲跌家數相當。', '跌的比漲的多。', '大多數公司下跌。'])
        self.assertEqual(home.breadth(0, 0), '漲跌家數相當。')

    def test_one_sided_markets(self):
        for changes, title in (((9.9, 5, 1), '所有產業都上漲，'), ((-9.9, -5, -1), '所有產業都下跌，'), ((0, 0, 0), '所有產業')):
            H, html = render(atlas(changes))
            self.assertIn(title, html)
            for wide in (True, False):
                svg = home.swarm(H, wide)
                box = [float(v) for v in re.search(r'viewBox="0 0 (\d+) (\d+)"', svg).groups()]
                dots = [tuple(map(float, v)) for v in re.findall(r'cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"', svg)]
                self.assertEqual(len(dots), 3)
                for i, (x, y, r) in enumerate(dots):
                    self.assertTrue(all((x - a) ** 2 + (y - b) ** 2 >= (r + q) ** 2 for a, b, q in dots[:i]), '圓重疊')
                    self.assertTrue(-1 <= x - r and x + r <= box[0] + 1 and -1 <= y - r and y + r <= box[1] + 1, (changes, wide, x, y, r))

    def test_only_sourced_relations_and_escaping(self):
        A = atlas()
        H, html = render(A)
        self.assertEqual([(c['id'], sorted(v)) for c, v in H['customers']], [('US-A', ['TW-0'])])
        self.assertEqual([c['id'] for c, _ in H['public']], ['GOV-1'])
        self.assertNotIn('甲客戶<b>', html)
        self.assertEqual(home.export(A, H)['customers'][0]['l'], [0])

    def test_missing_market_is_not_rendered(self):
        A = atlas()
        for r in A['rows']:
            r['a'] = None
        self.assertIsNone(home.summarize(A))
        B = deepcopy(atlas())
        B['edges'] = []
        self.assertIn('供應鏈資料尚未到齊。', render(B)[1])

    def test_bundle_builds_home_and_keeps_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / 'site/data/public/official'
            data.mkdir(parents=True)
            (data / 'atlas.json').write_text(json.dumps(atlas(), ensure_ascii=False), encoding='utf-8')
            (root / 'web').symlink_to(ROOT / 'web')
            with patch.object(standalone, 'ROOT', root):
                dest = standalone.bundle(root / '_site')
            self.assertNotIn('{{', (dest / 'index.html').read_text(encoding='utf-8'))
            self.assertIn('window.TWP_PUBLIC=1', (dest / 'map.html').read_text(encoding='utf-8'))
            self.assertIn('function dataWarnings', (dest / 'quality.js').read_text(encoding='utf-8'))
            self.assertEqual(len(json.loads((dest / 'home.json').read_text(encoding='utf-8'))['rows']), 30)


if __name__ == '__main__':
    unittest.main()
