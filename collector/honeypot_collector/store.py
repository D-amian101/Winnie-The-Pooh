"""Save one pulled chunk. Events and the read position commit together, so a
crash can neither lose events nor store them twice."""
from psycopg.types.json import Jsonb

from .clean import Rejected, parse


def get_position(conn, sensor):
    row = conn.execute(
        "SELECT file_id, file_offset FROM ingest_state WHERE sensor = %s", (sensor,)
    ).fetchone()
    return row or ("", 0)


def save_chunk(conn, sensor, header, body, now=None, country=lambda ip: None):
    stored = rejected = 0
    with conn.transaction():
        for line in body.splitlines():
            if not line.strip():
                continue
            try:
                ev = parse(line, now)
            except Rejected:
                rejected += 1
                continue
            if ev is None:
                continue
            stored += _save_event(conn, sensor, ev, country)
        conn.execute(
            """INSERT INTO ingest_state
                 (sensor, file_id, file_offset, last_pull, rejected, disk_used_pct, uptime_s)
               VALUES (%s, %s, %s, now(), %s, %s, %s)
               ON CONFLICT (sensor) DO UPDATE SET
                 file_id = excluded.file_id, file_offset = excluded.file_offset,
                 last_pull = excluded.last_pull,
                 rejected = ingest_state.rejected + excluded.rejected,
                 disk_used_pct = excluded.disk_used_pct, uptime_s = excluded.uptime_s""",
            (sensor, header["file_id"], header["next"], rejected,
             header["disk_used_pct"], header["uptime_s"]),
        )
    return stored, rejected


def _save_event(conn, sensor, ev, country):
    if ev["eventid"] == "cowrie.session.connect":
        conn.execute(
            """INSERT INTO sessions (sensor, session, src_ip, country, protocol, started)
               VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
            (sensor, ev["session"], ev["src_ip"], country(ev["src_ip"]), ev["protocol"], ev["ts"]),
        )
    known = conn.execute(
        "SELECT 1 FROM sessions WHERE sensor = %s AND session = %s", (sensor, ev["session"])
    ).fetchone()
    if not known:
        return 0  # we never saw it start, so its service is unknown
    if ev["eventid"] == "cowrie.session.closed":
        conn.execute(
            "UPDATE sessions SET ended = %s WHERE sensor = %s AND session = %s",
            (ev["ts"], sensor, ev["session"]),
        )
    conn.execute(
        "INSERT INTO events (sensor, session, ts, eventid, data) VALUES (%s, %s, %s, %s, %s)",
        (sensor, ev["session"], ev["ts"], ev["eventid"], Jsonb(ev["data"])),
    )
    if ev["data"].get("shasum"):
        conn.execute(
            "INSERT INTO files_seen VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (ev["data"]["shasum"], ev["ts"]),
        )
    return 1


def delete_old(conn, days):
    with conn.transaction():
        conn.execute("DELETE FROM sessions WHERE started < now() - make_interval(days => %s)", (days,))
        conn.execute("DELETE FROM egress WHERE ts < now() - make_interval(days => %s)", (days,))
