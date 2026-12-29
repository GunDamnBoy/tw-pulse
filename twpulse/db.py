"""資料庫開啟與資料類別鎖。正式資料與合成資料各用一個檔案，不共用。"""
import datetime as dt
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLASSES = ('official', 'synthetic')


def now():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def path_of(cls, data=None):
    return Path(data or ROOT / 'data') / f'{cls}.sqlite'


def connect(cls, path=None):
    if cls not in CLASSES:
        raise ValueError(f'未知的資料類別 {cls}')
    p = path or path_of(cls)
    if p != ':memory:':
        Path(p).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p), isolation_level=None, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='meta'").fetchone():
        con.executescript((Path(__file__).parent / 'schema.sql').read_text(encoding='utf-8'))
        con.execute("INSERT INTO meta VALUES('dataset_class',?)", (cls,))
    got = class_of(con)
    if got != cls:
        raise RuntimeError(f'{p} 是 {got} 資料庫，不能當成 {cls} 使用')
    return con


def class_of(con):
    return con.execute("SELECT value FROM meta WHERE key='dataset_class'").fetchone()[0]
