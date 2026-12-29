"""發布前最後一關：看要上線的檔案本身，不看程式說了什麼。"""
import json, sys
from pathlib import Path

d = Path(sys.argv[1]); bad = []
A = json.loads((d / 'data/public/official/atlas.json').read_text(encoding='utf-8'))
I = json.loads((d / 'data/public/index.json').read_text(encoding='utf-8'))
R = A['rows']; px = sum(r['px'] is not None for r in R)
for ok, why in ((len(R) > 1800, f'公司只有 {len(R)} 家'), (px > len(R) * .85, f'有股價的只有 {px} 家'), (len(A['edges']) > 100, '供應鏈關係變少'), (sum(r['g'] is not None for r in R) > 1500, '營收年增率缺太多'),
                (I['days'][0]['date'] == A['day'], '索引與地圖日期不同'), (A['day'] == max(x['date'] for x in I['days']), f'日期倒退到 {A["day"]}'), (not any(k in A for k in ('est', 'lseg')), '含授權資料'),
                (all((d / f).is_file() for f in ('index.html', 'atlas.js', 'atlas.css', 'geo.json', 'relief.webp', 'vendor/d3-hierarchy.min.js')), '缺網頁檔'),
                (not any(k in p.read_text(encoding='utf-8', errors='ignore') for p in d.rglob('*.json') for k in ('internal_only', 'internal_draft', 'tide-tw')), '含內部資料')):
    if not ok: bad.append(why)
print('；'.join(bad) or f'檢查通過：{A["day"]}，{len(R)} 家公司，{px} 家有股價，法人歷史 {A.get("hist", {}).get("have", 0)} 天')
sys.exit(bool(bad))
