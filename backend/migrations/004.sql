-- Only transient interactive requests that explicitly opt in get leases.
CREATE TABLE subscribers(job INTEGER REFERENCES jobs, token TEXT, PRIMARY KEY(job,token));
CREATE INDEX coverage_active_jobs ON jobs(status,game,priority);
