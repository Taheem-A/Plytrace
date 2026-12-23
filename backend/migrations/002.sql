CREATE INDEX attempts_per_puzzle ON attempts(puzzle, id DESC);
CREATE INDEX sync_history ON snapshots(owner,kind,at DESC);
CREATE INDEX jobs_per_game ON jobs(game,kind,target);
CREATE INDEX recent_games ON games(owner,date DESC,ended DESC,id DESC);
