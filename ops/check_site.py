"""發布前最後一關：看要上線的檔案本身，不看程式說了什麼。"""
import json, sys
from statistics import median
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from twpulse.metrics import revenue_periods


def revenue_errors(a, snap):
    bad = []
    if a.get('mid') is None:
        bad.append('全市場營收年增率中位數缺值')
    covered = sum(i.get('y') is not None for i in a['inds'])
    if 2 * covered < len(a['inds']):
        bad.append(f'只有 {covered}／{len(a["inds"])} 個產業有營收年增率中位數，少於一半')
    issuers = {s[3] for s in snap['sec']}
    period, latest, count = revenue_periods(snap['revenue'], issuers, snap['trade_day'])
    if (a.get('latest_revenue_period'), a.get('latest_revenue_reported'), a.get('revenue_total')) != (latest, count, len(issuers)):
        bad.append('最新營收月份或公告進度與快照不同')
    for r in a['rows']:
        history = snap['revenue'].get(r['id'], {})
        own = max((p for p, v in history.items()
                   if p[:7] <= snap['trade_day'][:7] and v.get('v') is not None), default=None)
        if r.get('revenue_period') != own:
            bad.append(f"{r['t']} 營收月份與快照不同")
        comparison = history.get(period, {}).get('yoy')
        if r.get('comparison_yoy') != (round(comparison, 1) if comparison is not None else None):
            bad.append(f"{r['t']} 比較月年增率與快照不同")
    for index, group in [(None, a)] + list(enumerate(a['inds'])):
        ids = issuers if index is None else {s[3] for s in snap['sec'] if s[5] == group['id']}
        data = [snap['revenue'].get(i, {}).get(period, {}) for i in ids]
        reported = [v for v in data if v.get('v') is not None]
        values = [v['yoy'] for v in reported if v.get('yoy') is not None]
        expected = round(median(values), 1) if values else None
        actual = (group.get('revenue_period'), group.get('revenue_reported'), group.get('revenue_comparable'),
                  group['mid' if index is None else 'y'])
        if actual != (period, len(reported), len(values), expected):
            bad.append(f"{group.get('n', '全市場')} 營收比較月份、家數或中位數不一致")
    return bad


def main(path):
    d = Path(path); bad = []
    A = json.loads((d / 'data/public/official/atlas.json').read_text(encoding='utf-8'))
    I = json.loads((d / 'data/public/index.json').read_text(encoding='utf-8'))
    S = json.loads((d / 'data/public/official' / (A['id'] + '.json')).read_text(encoding='utf-8'))
    bad += revenue_errors(A, S)
    R = A['rows']; px = sum(r['px'] is not None for r in R)
    for ok, why in ((len(R) > 1800, f'公司只有 {len(R)} 家'), (px > len(R) * .85, f'有股價的只有 {px} 家'), (len(A['edges']) > 100, '供應鏈關係變少'), (sum(r['g'] is not None for r in R) > 1500, '營收年增率缺太多'),
                    (I['days'][0]['date'] == A['day'], '索引與地圖日期不同'), (A['day'] == max(x['date'] for x in I['days']), f'日期倒退到 {A["day"]}'), (not any(k in A for k in ('est', 'lseg')), '含授權資料'),
                    (all((d / f).is_file() for f in ('index.html', 'home.css', 'home.js', 'home.json', 'quality.js', 'studio.js', 'height.png', 'fallback.jpg', 'vendor/three.min.js', 'map.html', 'atlas.js', 'atlas.css', 'geo.json', 'relief.webp', 'vendor/d3-hierarchy.min.js')), '缺網頁檔'),
                    ('{{' not in (d / 'index.html').read_text(encoding='utf-8') and A['day'] in (d / 'index.html').read_text(encoding='utf-8'), '首頁沒有套用當日資料'),
                    (not any((d / f).exists() for f in ('desk.html', 'desk.js', 'desk.css')), '含僅供本機使用的研究桌'),
                    (not any(k in p.read_text(encoding='utf-8', errors='ignore') for p in d.rglob('*.json') for k in ('internal_only', 'internal_draft', 'tide-tw')), '含內部資料')):
        if not ok: bad.append(why)
    print('；'.join(bad) or f'檢查通過：{A["day"]}，{len(R)} 家公司，{px} 家有股價，法人歷史 {A.get("hist", {}).get("have", 0)} 天')
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
