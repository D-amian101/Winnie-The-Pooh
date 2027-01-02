-- Captured values are hostile input. The collector cleans them before they get here.
CREATE TABLE ingest_state (
  sensor        text PRIMARY KEY,
  file_id       text NOT NULL DEFAULT '',
  file_offset   bigint NOT NULL DEFAULT 0,
  last_pull     timestamptz,
  rejected      bigint NOT NULL DEFAULT 0,
  disk_used_pct smallint,
  uptime_s      bigint
);

CREATE TABLE sessions (
  sensor   text NOT NULL,
  session  text NOT NULL,
  src_ip   inet NOT NULL,
  country  text CHECK (country ~ '^[A-Z]{2}$'),  -- of the address, not the attacker
  protocol text NOT NULL CHECK (protocol IN ('ssh', 'telnet')),
  started  timestamptz NOT NULL,
  ended    timestamptz,
  PRIMARY KEY (sensor, session)
);
CREATE INDEX sessions_started ON sessions (started);

CREATE TABLE events (
  id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  sensor  text NOT NULL,
  session text NOT NULL,
  ts      timestamptz NOT NULL,
  eventid text NOT NULL,
  data    jsonb NOT NULL,
  FOREIGN KEY (sensor, session) REFERENCES sessions ON DELETE CASCADE
);
CREATE INDEX events_ts ON events (ts, eventid);
CREATE INDEX events_session ON events (sensor, session, id);

-- First sighting of each captured file. Kept after raw events expire.
CREATE TABLE files_seen (
  shasum     text PRIMARY KEY,
  first_seen timestamptz NOT NULL
);

-- Filled from AWS flow logs. Empty means "not connected", never "safe".
CREATE TABLE egress (
  ts      timestamptz NOT NULL,
  sensor  text NOT NULL,
  allowed integer NOT NULL,
  blocked integer NOT NULL,
  PRIMARY KEY (sensor, ts)
);

-- Flow log files already counted, so none is counted twice.
CREATE TABLE flow_files (
  key     text PRIMARY KEY,
  written timestamptz NOT NULL
);
