CREATE TABLE settings(id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL);
CREATE TABLE cache(url TEXT PRIMARY KEY, etag TEXT, modified TEXT, checked REAL, next REAL, error TEXT, payload TEXT);
CREATE TABLE snapshots(owner TEXT, kind TEXT, at REAL, data TEXT, PRIMARY KEY(owner,kind,at));
CREATE TABLE games(
 id INTEGER PRIMARY KEY, owner TEXT NOT NULL, source TEXT, identity TEXT, fingerprint TEXT NOT NULL, revision TEXT NOT NULL,
 imported REAL, date TEXT, ended REAL, white TEXT, black TEXT, wr INTEGER, br INTEGER, side TEXT, opponent TEXT,
 result TEXT, outcome TEXT, reason TEXT, pool TEXT, control TEXT, rated INTEGER, opening TEXT, variant TEXT,
 raw TEXT NOT NULL, headers TEXT, start TEXT, plies TEXT, total INTEGER, notes TEXT DEFAULT '',reviewed INTEGER DEFAULT 0, active INTEGER,
 UNIQUE(owner, source), UNIQUE(owner,identity)
);
CREATE INDEX game_dates ON games(owner,pool,rated,date);
CREATE INDEX fingerprints ON games(owner,fingerprint);
CREATE TABLE imports(id INTEGER PRIMARY KEY, game INTEGER REFERENCES games, at REAL, raw TEXT, metadata TEXT);
CREATE TABLE skipped(owner TEXT, ref TEXT, at REAL, reason TEXT, PRIMARY KEY(owner,ref));
CREATE TABLE jobs(id INTEGER PRIMARY KEY, game INTEGER NOT NULL REFERENCES games, revision TEXT, config TEXT, key TEXT UNIQUE, kind TEXT, target INTEGER, answer TEXT, priority INTEGER, status TEXT, done INTEGER DEFAULT 0,total INTEGER, elapsed REAL DEFAULT 0, created REAL, error TEXT, failures INTEGER DEFAULT 0);
CREATE INDEX pending ON jobs(status,priority DESC,id);
CREATE TABLE results(job INTEGER REFERENCES jobs, ply INTEGER, history TEXT, data TEXT, PRIMARY KEY(job,ply));
CREATE TABLE puzzles(id INTEGER PRIMARY KEY, owner TEXT, history TEXT, goal TEXT, job INTEGER REFERENCES jobs, ply INTEGER, due REAL, stage INTEGER DEFAULT 0, impact REAL, UNIQUE(owner,history,goal));
CREATE INDEX schedule ON puzzles(owner,due);
CREATE TABLE attempts(id INTEGER PRIMARY KEY,puzzle INTEGER REFERENCES puzzles, at REAL, revealed INTEGER, answer TEXT, accepted INTEGER, evidence TEXT);
