-- TW Pulse 第一階段。沿用交接版 schema，新增：批次、隔離、到檔、變更紀錄、公司行動、權利閘門。
-- 日期 YYYY-MM-DD；時間 UTC 固定寬度 ISO 8601；區間起日含、迄日不含；金額一律新台幣元；股數一律股。
PRAGMA foreign_keys=ON;
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE batch(
 batch_id TEXT PRIMARY KEY, label TEXT NOT NULL, committed_at TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN('committed','rolled_back')), report TEXT NOT NULL);
CREATE TABLE quarantine(
 id INTEGER PRIMARY KEY, batch_id TEXT NOT NULL, tbl TEXT NOT NULL, line INTEGER,
 code TEXT NOT NULL, detail TEXT NOT NULL, raw TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN('open','resolved','rolled_back')));
CREATE TABLE change_log(
 id INTEGER PRIMARY KEY, batch_id TEXT NOT NULL, tbl TEXT NOT NULL, pk TEXT NOT NULL,
 col TEXT NOT NULL, old TEXT, new TEXT, at TEXT NOT NULL);
CREATE TABLE document(
 doc_id TEXT PRIMARY KEY, source_key TEXT NOT NULL, uri TEXT NOT NULL,
 published_at TEXT, fetched_at TEXT NOT NULL, revision TEXT NOT NULL,
 rights TEXT NOT NULL CHECK(rights IN('open_gov','public_cite','internal_only','internal_draft','synthetic')),
 batch_id TEXT NOT NULL, UNIQUE(source_key,uri,revision));
CREATE TABLE issuer(issuer_id TEXT PRIMARY KEY, name TEXT NOT NULL, jurisdiction TEXT, tax_id TEXT, batch_id TEXT NOT NULL);
CREATE TABLE security(
 sid TEXT PRIMARY KEY, issuer_id TEXT NOT NULL REFERENCES issuer, venue TEXT NOT NULL,
 ticker TEXT NOT NULL, kind TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT, batch_id TEXT NOT NULL,
 UNIQUE(venue,ticker,start_date), CHECK(end_date IS NULL OR start_date<end_date));
CREATE TABLE session(venue TEXT NOT NULL,trade_day TEXT NOT NULL,open_flag INTEGER NOT NULL CHECK(open_flag IN(0,1)),
 batch_id TEXT NOT NULL,PRIMARY KEY(venue,trade_day));
CREATE TABLE theme(theme_id TEXT PRIMARY KEY,name TEXT NOT NULL,definition TEXT NOT NULL,owner TEXT NOT NULL,
 layer TEXT NOT NULL CHECK(layer IN('industry','research')),batch_id TEXT NOT NULL);
CREATE TABLE membership(
 theme_id TEXT NOT NULL REFERENCES theme,sid TEXT NOT NULL REFERENCES security,
 valid_from TEXT NOT NULL, valid_to TEXT, known_at TEXT NOT NULL, superseded_at TEXT,
 weight NUMERIC NOT NULL CHECK(weight>0 AND weight<=1), doc_id TEXT NOT NULL REFERENCES document, batch_id TEXT NOT NULL,
 PRIMARY KEY(theme_id,sid,valid_from,known_at), CHECK(valid_to IS NULL OR valid_to>valid_from));
CREATE TABLE quote(
 sid TEXT NOT NULL REFERENCES security,trade_day TEXT NOT NULL,close_twd NUMERIC,change_twd NUMERIC,turnover_twd INTEGER,
 status TEXT NOT NULL CHECK(status IN('traded','no_trade','halted','missing')),
 known_at TEXT NOT NULL,doc_id TEXT NOT NULL REFERENCES document,batch_id TEXT NOT NULL,
 PRIMARY KEY(sid,trade_day,known_at),CHECK(close_twd>0 OR close_twd IS NULL));
CREATE TABLE flow(
 sid TEXT NOT NULL REFERENCES security,trade_day TEXT NOT NULL,scope TEXT NOT NULL,
 foreign_ex_dealer INTEGER,trust INTEGER,dealer_own INTEGER,dealer_hedge INTEGER,dealer_total INTEGER,
 official_net INTEGER NOT NULL,known_at TEXT NOT NULL,doc_id TEXT NOT NULL REFERENCES document,batch_id TEXT NOT NULL,
 PRIMARY KEY(sid,trade_day,scope,known_at));
-- 到檔紀錄。沒有它就分不出「法人沒交易」與「檔案沒到」。
CREATE TABLE arrival(
 source_key TEXT NOT NULL,venue TEXT NOT NULL,trade_day TEXT NOT NULL,dataset TEXT NOT NULL CHECK(dataset IN('quote','flow')),
 scope TEXT NOT NULL,row_count INTEGER NOT NULL,complete INTEGER NOT NULL CHECK(complete IN(0,1)),
 known_at TEXT NOT NULL,doc_id TEXT NOT NULL REFERENCES document,batch_id TEXT NOT NULL,
 PRIMARY KEY(source_key,venue,trade_day,dataset,scope,known_at));
CREATE TABLE corporate_action(
 sid TEXT NOT NULL REFERENCES security,ex_date TEXT NOT NULL,share_factor NUMERIC NOT NULL CHECK(share_factor>0),
 kind TEXT NOT NULL,known_at TEXT NOT NULL,doc_id TEXT NOT NULL REFERENCES document,batch_id TEXT NOT NULL,
 PRIMARY KEY(sid,ex_date,known_at));
CREATE TABLE fact(
 issuer_id TEXT NOT NULL REFERENCES issuer,period_start TEXT NOT NULL,period_end TEXT NOT NULL,
 metric TEXT NOT NULL,scope TEXT NOT NULL,value NUMERIC,unit TEXT NOT NULL,
 known_at TEXT NOT NULL,doc_id TEXT NOT NULL REFERENCES document,batch_id TEXT NOT NULL,
 PRIMARY KEY(issuer_id,period_start,period_end,metric,scope,known_at));
CREATE TABLE relationship(
 rel_id TEXT PRIMARY KEY,src TEXT NOT NULL REFERENCES issuer,dst TEXT NOT NULL REFERENCES issuer,
 kind TEXT NOT NULL CHECK(kind IN('supplies','manufactures','adopts','platform','plan')),product TEXT,sku TEXT,
 valid_from TEXT,valid_to TEXT,status TEXT NOT NULL CHECK(status IN('disclosed','planned','withdrawn')),
 reviewed_at TEXT NOT NULL,known_at TEXT NOT NULL,superseded_at TEXT,batch_id TEXT NOT NULL,CHECK(src<>dst));
CREATE TABLE evidence(
 rel_id TEXT NOT NULL REFERENCES relationship,doc_id TEXT NOT NULL REFERENCES document,
 locator TEXT NOT NULL,claim TEXT NOT NULL,limitation TEXT NOT NULL,reviewer TEXT NOT NULL,batch_id TEXT NOT NULL,
 PRIMARY KEY(rel_id,doc_id,locator));
CREATE TABLE facility(site_id TEXT PRIMARY KEY,issuer_id TEXT NOT NULL REFERENCES issuer,
 city TEXT NOT NULL,site_name TEXT NOT NULL,site_kind TEXT NOT NULL,doc_id TEXT NOT NULL REFERENCES document,
 known_at TEXT NOT NULL,valid_from TEXT,valid_to TEXT,batch_id TEXT NOT NULL);
CREATE TABLE snapshot(
 snapshot_id TEXT PRIMARY KEY,as_of TEXT NOT NULL,trade_day TEXT NOT NULL,scope TEXT NOT NULL,
 valuation TEXT NOT NULL,taxonomy_version TEXT NOT NULL,formula_version TEXT NOT NULL,
 coverage REAL NOT NULL CHECK(coverage BETWEEN 0 AND 1),status TEXT NOT NULL,manifest TEXT NOT NULL);
CREATE INDEX exposure_by_company ON membership(sid,valid_from,known_at);
CREATE INDEX quote_day ON quote(trade_day,known_at);
CREATE INDEX flow_day ON flow(trade_day,known_at);
CREATE INDEX reverse_edges ON relationship(dst,known_at);
CREATE INDEX forward_edges ON relationship(src,known_at);
