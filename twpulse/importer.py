"""匯入：讀檔 → 預覽 → 交易式寫入 → 可回復。

- 同一批檔案不論選取順序、列順序，結果相同（batch_id 由內容決定）。
- 有問題的列進隔離區並保留原欄位，不會默默消失，也不會進計算。
- 因「查無代號」被隔離的列，之後代號補進來會自動重試。
"""
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict

from .contracts import ORDER, SPEC, Bad, clean
from .db import class_of, now


class FileError(ValueError):
    pass


def read_csv(name, raw):
    """單一 CSV → (表名, [(列號, 原始列)], 警告)。結構錯誤整檔拒收。"""
    table = name.rsplit('/', 1)[-1].rsplit('.', 1)[0]
    if table not in SPEC:
        raise FileError(f'{name}：不認得的檔名。可用：' + '、'.join(t + '.csv' for t in ORDER))
    try:
        text = raw.decode('utf-8-sig') if isinstance(raw, bytes) else raw
    except UnicodeDecodeError:
        raise FileError(f'{name}：不是 UTF-8 編碼')
    rd = csv.DictReader(io.StringIO(text, newline=''))
    head = [h.strip() for h in (rd.fieldnames or [])]
    if len(set(head)) != len(head):
        raise FileError(f'{name}：欄位名稱重複')
    rd.fieldnames = head
    spec = SPEC[table]
    need = set(spec['cols']) - set(spec.get('optional', [])) - set(spec.get('default', {}))
    lack = sorted(need - set(head))
    if lack:
        raise FileError(f'{name}：缺少欄位 {"、".join(lack)}。可能是來源改了欄名，整檔停止匯入')
    extra = sorted(set(head) - set(spec['cols']))
    rows = []
    for r in rd:
        if None in r:
            raise FileError(f'{name}：第 {rd.line_num} 列的欄數比標題多')
        rows.append((rd.line_num, r))
    return table, rows, ([f'{name}：忽略未知欄位 {"、".join(extra)}'] if extra else [])


def key(table, r):
    return tuple(r[c] for c in SPEC[table]['pk'])


def _same(a, b):
    return ('' if a is None else str(a)) == ('' if b is None else str(b))


def _lookup(con, table, cache):
    """現有資料的索引，只讀一次。"""
    if table not in cache:
        cols = list(SPEC[table]['cols'])
        cache[table] = {tuple(r[c] for c in SPEC[table]['pk']): {c: r[c] for c in cols}
                        for r in con.execute(f'SELECT {",".join(cols)} FROM {table}')}
        for r in cache[table].values():
            _canon(table, r)
    return cache[table]


def _canon(table, r):
    """資料庫 NUMERIC 讀回來是 int／float，轉回與 clean() 相同的寫法才能比對。"""
    from decimal import Decimal
    from .contracts import plain
    for c, k in SPEC[table]['cols'].items():
        if k.startswith('dec') and r[c] is not None:
            r[c] = plain(Decimal(str(r[c])))
    return r


def plan(con, tables, cache=None):
    """tables: {表名: [(列號, 原始列)]} → 分好類的計畫，不寫入。"""
    cls, cache = class_of(con), {} if cache is None else cache
    good, updates, bad, stat = defaultdict(list), [], [], {}
    refs = {}
    for t in ORDER:
        if t not in tables:
            continue
        spec, have = SPEC[t], _lookup(con, t, cache)
        c, seen = Counter(rows=len(tables[t])), defaultdict(list)
        for line, raw in tables[t]:
            try:
                r = clean(t, raw)
                if t == 'document' and (r['rights'] == 'synthetic') != (cls == 'synthetic'):
                    raise Bad('class', f'權利標記 {r["rights"]} 不能寫入 {cls} 資料庫')
                if 'venue' in r and (r['venue'] == 'SYN') != (cls == 'synthetic'):
                    raise Bad('class', f'市場 {r["venue"]} 不能寫入 {cls} 資料庫')
                seen[key(t, r)].append((line, raw, r))
            except Bad as e:
                bad.append((t, line, e.code, e.detail, raw))
        for k, group in seen.items():
            line, raw, r = group[0]
            if any(g[2] != r for g in group[1:]):
                for ln, rw, _ in group:
                    bad.append((t, ln, 'dup_conflict', '同一鍵值在檔案中出現不同內容', rw))
                continue
            c['duplicate'] += len(group) - 1
            miss = [f'{col}={r[col]}' for col, pt in spec.get('fk', {}).items()
                    if (r[col],) not in _lookup(con, pt, cache) and (r[col],) not in refs.get(pt, ())]
            if miss:
                for ln, rw, _ in group:
                    bad.append((t, ln, 'unknown_ref', '查無代號 ' + '、'.join(miss), rw))
                continue
            old = have.get(k)
            if old is None:
                good[t].append(r)
                refs.setdefault(t, set()).add(k)
                c['new'] += 1
                continue
            diff = [col for col in spec['cols'] if not _same(old[col], r[col])]
            if not diff:
                c['identical'] += 1
            elif all(col in spec.get('mutable', []) or (col in spec.get('closing', []) and old[col] is None) for col in diff):
                updates += [(t, k, col, old[col], r[col]) for col in diff]
                c['updated'] += 1
            else:
                bad.append((t, line, 'conflict', f'資料庫已有不同內容（{"、".join(diff)}）。更正請用新的 known_at', raw))
        days = sorted(r.get('trade_day') or r.get('period_end') or r.get('valid_from') or '' for g in seen.values() for r in [g[0][2]])
        days = [d for d in days if d]
        c['isolated'] = sum(1 for b in bad if b[0] == t)
        stat[t] = dict(c, first=days[0] if days else None, last=days[-1] if days else None)
    return dict(good=good, updates=updates, bad=bad, stat=stat)


def batch_id(tables):
    h = hashlib.sha256()
    for t in ORDER:
        for s in sorted(json.dumps({k: (v or '').strip() if isinstance(v, str) or v is None else str(v) for k, v in raw.items()}, ensure_ascii=False, sort_keys=True)
                        for _, raw in tables.get(t, [])):
            h.update(f'{t}|{s}\n'.encode())
    return 'B' + h.hexdigest()[:14]


def report(p, bid, warnings=()):
    return dict(batch_id=bid, tables=p['stat'], warnings=list(warnings), changes=[dict(table=t, key='/'.join(k), column=c, old=o, new=n) for t, k, c, o, n in p['updates'][:200]],
                isolated=len(p['bad']), reasons=dict(Counter(b[2] for b in p['bad'])),
                samples=[dict(table=t, line=ln, code=c, detail=d) for t, ln, c, d, _ in p['bad'][:50]])


def _write(con, p, bid, at):
    for t in ORDER:
        cols = list(SPEC[t]['cols'])
        if p['good'].get(t):
            con.executemany(f'INSERT INTO {t}({",".join(cols)},batch_id) VALUES({",".join("?" * (len(cols) + 1))})',
                            [[r[c] for c in cols] + [bid] for r in p['good'][t]])
    for t, k, col, old, new in p['updates']:
        con.execute(f'UPDATE {t} SET {col}=? WHERE ' + ' AND '.join(c + '=?' for c in SPEC[t]['pk']), [new, *k])
        con.execute('INSERT INTO change_log(batch_id,tbl,pk,col,old,new,at) VALUES(?,?,?,?,?,?,?)',
                    (bid, t, json.dumps(k, ensure_ascii=False), col, old, new, at))


def preview(con, tables, warnings=()):
    bid = batch_id(tables)
    out = report(plan(con, tables), bid, warnings)
    out['already'] = bool(con.execute("SELECT 1 FROM batch WHERE batch_id=? AND status='committed'", (bid,)).fetchone())
    return out


def commit(con, tables, label, warnings=()):
    bid, at = batch_id(tables), now()
    con.execute('BEGIN IMMEDIATE')
    try:
        if con.execute("SELECT 1 FROM batch WHERE batch_id=? AND status='committed'", (bid,)).fetchone():
            con.execute('ROLLBACK')
            return dict(batch_id=bid, already=True, released=0, tables={}, isolated=0, reasons={}, samples=[], changes=[], warnings=['這批內容已匯入過，沒有重複寫入'])
        p = plan(con, tables)
        rep = report(p, bid, warnings)
        if not (p['good'] or p['updates'] or p['bad']):
            con.execute('ROLLBACK')
            return dict(rep, already=True, released=0)
        con.execute('INSERT OR REPLACE INTO batch VALUES(?,?,?,?,?)', (bid, label, at, 'committed', json.dumps(rep, ensure_ascii=False)))
        _write(con, p, bid, at)
        con.executemany("INSERT INTO quarantine(batch_id,tbl,line,code,detail,raw,status) VALUES(?,?,?,?,?,?,'open')",
                        [(bid, t, ln, c, d, json.dumps(raw, ensure_ascii=False)) for t, ln, c, d, raw in p['bad']])
        rep['released'] = _retry(con, at)
        con.execute('COMMIT')
        rep['already'] = False
        return rep
    except BaseException:
        if con.in_transaction:
            con.execute('ROLLBACK')
        raise


def _retry(con, at):
    """代號補齊後，釋放先前因查無代號被隔離的列。寫回原批次，讓回復仍以原批次為單位。"""
    total = 0
    while True:
        rows = con.execute("SELECT * FROM quarantine WHERE status='open' AND code='unknown_ref' ORDER BY id").fetchall()
        moved = 0
        by = defaultdict(lambda: defaultdict(list))
        for q in rows:
            by[q['batch_id']][q['tbl']].append((q['id'], json.loads(q['raw'])))
        cache = {}
        for bid in sorted(by):
            p = plan(con, by[bid], cache)
            still = {b[1] for b in p['bad']}
            _write(con, p, bid, at)
            for t in p['good']:
                cache.pop(t, None)
            done = [i for t in by[bid] for i, _ in by[bid][t] if i not in still]
            con.executemany("UPDATE quarantine SET status='resolved' WHERE id=?", [(i,) for i in done])
            moved += len(done)
        total += moved
        if not moved:
            return total


def rollback(con, bid):
    con.execute('BEGIN IMMEDIATE')
    try:
        b = con.execute('SELECT status FROM batch WHERE batch_id=?', (bid,)).fetchone()
        if not b or b['status'] != 'committed':
            raise ValueError('找不到可回復的批次')
        for c in con.execute('SELECT * FROM change_log WHERE batch_id=? ORDER BY id DESC', (bid,)).fetchall():
            pk, t = json.loads(c['pk']), c['tbl']
            w = ' AND '.join(x + '=?' for x in SPEC[t]['pk'])
            cur = con.execute(f'SELECT {c["col"]} v FROM {t} WHERE {w}', pk).fetchone()
            if cur and not _same(cur['v'], c['new']):
                raise ValueError(f'{t} {"/".join(pk)} 之後又被其他批次修改，請先回復較新的批次')
            con.execute(f'UPDATE {t} SET {c["col"]}=? WHERE {w}', [c['old'], *pk])
        con.execute('DELETE FROM change_log WHERE batch_id=?', (bid,))
        n = 0
        for t in reversed(ORDER):
            n += con.execute(f'DELETE FROM {t} WHERE batch_id=?', (bid,)).rowcount
        con.execute("UPDATE quarantine SET status='rolled_back' WHERE batch_id=?", (bid,))
        con.execute("UPDATE batch SET status='rolled_back' WHERE batch_id=?", (bid,))
        con.execute('COMMIT')
        return n
    except BaseException as e:
        if con.in_transaction:
            con.execute('ROLLBACK')
        if 'FOREIGN KEY' in str(e):
            raise ValueError('有較新的批次引用了這批資料，請先回復較新的批次') from e
        raise
