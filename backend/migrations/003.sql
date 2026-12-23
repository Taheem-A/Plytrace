CREATE TABLE enrollment(game INTEGER PRIMARY KEY REFERENCES games, revision TEXT NOT NULL,
 state TEXT NOT NULL, frozen TEXT, requested INTEGER REFERENCES jobs, problem TEXT, changed REAL NOT NULL);
INSERT INTO enrollment(game,revision,state,requested,changed)
 SELECT id,revision,case when active is not null then 'scheduled' when rated is null then 'manual' else 'historical' end, active,imported FROM games WHERE side IS NOT NULL;
CREATE INDEX enroll_work ON enrollment(state,changed,game);
CREATE TABLE catchup(owner TEXT, url TEXT, PRIMARY KEY(owner,url));
CREATE TABLE frontier(owner TEXT PRIMARY KEY, latest TEXT);
CREATE TABLE phases(job INTEGER REFERENCES jobs, ply INTEGER, name TEXT, history TEXT, data TEXT, PRIMARY KEY(job,ply,name));
CREATE TABLE dispatch(owner TEXT PRIMARY KEY, turns INTEGER DEFAULT 0);
ALTER TABLE jobs ADD COLUMN stop_reason TEXT;
ALTER TABLE jobs ADD COLUMN delivered INTEGER DEFAULT 0;
ALTER TABLE jobs ADD COLUMN generation INTEGER DEFAULT 0;
CREATE INDEX game_owner_work ON games(owner,active,rated);
CREATE INDEX review_versions ON jobs(game,revision,kind,status);
CREATE INDEX history_provenance ON results(history,job);
