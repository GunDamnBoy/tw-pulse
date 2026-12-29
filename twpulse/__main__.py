"""python3 -m twpulse <指令>"""
import argparse
import sys
from pathlib import Path

from . import atlas, daily, importer, normalize, publish
from .db import ROOT, connect, now


def main():
    a = argparse.ArgumentParser(prog='twpulse', description='TW Pulse 台股資金脈動')
    s = a.add_subparsers(dest='cmd', required=True)
    s.add_parser('daily', help='抓官方開放資料、驗證、發布').add_argument('--public', action='store_true', help='只產生公開版')
    s.add_parser('demo', help='重建合成測試資料')
    s.add_parser('publish', help='不抓資料，只重新發布')
    s.add_parser('standalone', help='輸出可離線開啟的單檔網頁')
    p = s.add_parser('bundle', help='輸出公開版網站資料夾（只含開放資料）')
    p.add_argument('dest')
    p = s.add_parser('serve', help='啟動本機網站與匯入畫面')
    p.add_argument('--port', type=int, default=8787)
    p = s.add_parser('t86', help='匯入上市三大法人日報 CSV')
    p.add_argument('file', nargs='+')
    p.add_argument('--scope', choices=['EX_BLOCK', 'IN_BLOCK'], required=True, help='EX_BLOCK＝18 時不含鉅額；IN_BLOCK＝20 時含鉅額')
    p = s.add_parser('lseg', help='匯入 Refinitiv Workspace 匯出的 xlsx（供應鏈頁或台股預估），只進內部版')
    p.add_argument('file', nargs='+')
    p = s.add_parser('rollback', help='回復一個批次')
    p.add_argument('batch')
    x = a.parse_args()
    if x.cmd == 'daily':
        print('TW Pulse 每日更新', now())
        c = daily.run(profiles=('public',) if x.public else ('internal', 'public'))
        print('退出碼', c, {0: '兩市場到齊', 10: '已發布，暫定', 20: '異常，未發布', 30: '必要來源缺，未發布'}[c])
        return c
    if x.cmd == 'demo':
        from . import synthetic
        r = synthetic.build()
        print('合成快照', r['id'], len(r['frames']), '幀')
    elif x.cmd == 'publish':
        con = connect('official')
        daily.seed(con)
        for p in ('internal', 'public'):
            r = publish.build(con, p)
            publish.write(r, None, atlas.build(con, r))
            print(p, r['id'], r['status'])
    elif x.cmd == 'standalone':
        from .standalone import build, desk
        print('公開版', build('public'))
        if (ROOT / 'data/lseg.sqlite').exists():
            print('內部版（含授權資料，請勿外傳）', build('internal', ROOT / 'TW_Pulse_internal.html'))
        print('研究桌', desk())
    elif x.cmd == 'bundle':
        from .standalone import bundle
        print('公開版已輸出：', bundle(x.dest))
    elif x.cmd == 'serve':
        from .server import serve
        serve(x.port)
    elif x.cmd == 't86':
        con = connect('official')
        for f in x.file:
            raw = Path(f).read_bytes()
            r, notes = import_t86(con, raw, x.scope, Path(f).name)
            print(Path(f).name, notes, '隔離', r['isolated'], '批次', r['batch_id'])
        print('完成後執行：python3 -m twpulse publish')
    elif x.cmd == 'lseg':
        from . import lseg
        con = lseg.connect()
        for f in x.file:
            r = lseg.load(con, f)
            print(Path(f).name, {'vchains': '供應鏈', 'estimates': '台股預估'}[r['kind']], r['hub'], r['exported'], f'{len(r["rows"])} 列', '' if r['new'] else '（已匯入過）')
        print('完成後執行：python3 -m twpulse publish')
    elif x.cmd == 'rollback':
        print('刪除', importer.rollback(connect('official'), x.batch), '列')
    return 0


def import_t86(con, raw, scope, name, dry=False):
    import hashlib
    at = now()
    old = con.execute("SELECT fetched_at FROM document WHERE doc_id=?", ('F01-' + hashlib.sha256(raw).hexdigest()[:12],)).fetchone()
    tables, notes = normalize.t86(con, raw, hashlib.sha256(raw).hexdigest()[:12], old[0] if old else at, scope)
    return (importer.preview(con, tables) if dry else importer.commit(con, tables, f'上市三大法人 {name}')), notes


if __name__ == '__main__':
    sys.exit(main())
