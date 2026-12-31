"""把網站與快照合成一個可離線開啟的 HTML；或打包成可公開部署的資料夾。"""
import base64
import json
import shutil
from pathlib import Path

from . import home
from .db import ROOT


def _snap(profile, cls):
    d = ROOT / 'site/data' / profile / cls
    p = d / 'latest.json'
    return json.loads((d / json.loads(p.read_text())['file']).read_text(encoding='utf-8')) if p.exists() else None


def _js(v):
    return json.dumps(v, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c').replace('\u2028', '').replace('\u2029', '')


def desk(profile='internal', out=None):
    """研究桌：表格、匯入、逐日明細。"""
    w = ROOT / 'web'
    data = {c: _snap(profile if c == 'official' else 'internal', c) for c in ('official', 'synthetic')}
    h = (w / 'desk.html').read_text(encoding='utf-8')
    h = h.replace('<link rel="stylesheet" href="desk.css">', '<style>\n' + (w / 'desk.css').read_text(encoding='utf-8') + '</style>')
    h = h.replace('<script src="desk.js"></script>', '<script>window.TWP_DATA=' + _js(data) + '</script>\n<script>\n' + (w / 'desk.js').read_text(encoding='utf-8') + '</script>')
    p = Path(out or ROOT / 'TW_Pulse_desk.html')
    p.write_text(h, encoding='utf-8')
    return p


def build(profile='internal', out=None):
    """資金地圖單檔版。"""
    w = ROOT / 'web'
    atlas = json.loads((ROOT / 'site/data' / profile / 'official/atlas.json').read_text(encoding='utf-8'))
    s = _snap('internal', 'synthetic')
    rot = s and dict(names={t['id']: t['name'] for t in s['themes']}, frames=[[f['day'], {k: v['totalG'] for k, v in f['t'].items()}] for f in s['frames']])
    img = 'data:image/webp;base64,' + base64.b64encode((w / 'relief.webp').read_bytes()).decode()
    h = (w / 'map.html').read_text(encoding='utf-8')
    h = h.replace('<link rel="stylesheet" href="atlas.css">', '<style>\n' + (w / 'atlas.css').read_text(encoding='utf-8') + '</style>')
    h = h.replace('<script src="vendor/d3-hierarchy.min.js"></script>', '<script>' + (w / 'vendor/d3-hierarchy.min.js').read_text(encoding='utf-8') + '</script>')
    h = h.replace('<script src="atlas.js"></script>', f'<script>window.TWP_ATLAS={_js(atlas)};window.TWP_GEO={(w / "geo.json").read_text()};window.TWP_ROT={_js(rot)};window.TWP_RELIEF="{img}"</script>\n<script>\n' + (w / 'atlas.js').read_text(encoding='utf-8') + '</script>')
    p = Path(out or ROOT / 'TW_Pulse_map.html')
    p.write_text(h, encoding='utf-8')
    return p


def bundle(dest):
    """公開版資料夾：只含 public 快照，不含內部資料、合成資料與匯入功能。"""
    dest = Path(dest)
    (dest / 'data').mkdir(parents=True, exist_ok=True)
    local_only = ('desk.html', 'desk.js', 'desk.css')
    shutil.copytree(ROOT / 'web', dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns(*local_only))
    for name in local_only:
        (dest / name).unlink(missing_ok=True)  # 重用舊輸出目錄時也不能殘留研究桌。
    shutil.copytree(ROOT / 'site/data/public', dest / 'data/public', dirs_exist_ok=True)
    p = dest / 'map.html'                                # 公開站只找公開資料，不去試內部路徑
    if p.exists():
        p.write_text(p.read_text(encoding='utf-8').replace('<script src="atlas.js">', '<script>window.TWP_PUBLIC=1</script>\n<script src="atlas.js">'), encoding='utf-8')
    home.write(dest)
    return dest
