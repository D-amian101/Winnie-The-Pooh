"""Read-only API. It has no route that writes, and its database login cannot write."""
import builtins
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

Range = Literal["24h", "7d"]
Service = Literal["all", "ssh", "telnet"]
PULL_LATE = timedelta(minutes=5)

pool = ConnectionPool(
    os.environ["DATABASE_URL"], min_size=1, max_size=4, open=False, kwargs={"row_factory": dict_row}
)


@asynccontextmanager
async def lifespan(_app):
    pool.open()
    yield
    pool.close()


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update({
        "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
        "connect-src 'self'; img-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
    })
    return response


def defang(text):
    """Break links so nothing turns them into something clickable."""
    if text is None:
        return None
    text = re.sub(r"(?i)\bh(tt)(ps?)://", r"hxx\2://", text)
    return re.sub(r"(?i)\bftp://", "fxp://", text)


# What a session is known for, most serious first.
OUTCOME = """CASE
  WHEN bool_or(e.eventid = 'cowrie.session.file_upload') THEN 'Uploaded a file'
  WHEN bool_or(e.eventid LIKE 'cowrie.session.file_download%%') THEN 'Tried a download'
  WHEN bool_or(e.eventid = 'cowrie.command.input' AND e.data->>'input' LIKE '%%authorized_keys%%') THEN 'Touched SSH keys'
  WHEN bool_or(e.eventid = 'cowrie.direct-tcpip.request') THEN 'Tried to tunnel traffic'
  WHEN bool_or(e.eventid = 'cowrie.command.input') THEN 'Ran commands'
  WHEN bool_or(e.eventid = 'cowrie.login.success') THEN 'Logged in only'
  WHEN bool_or(e.eventid = 'cowrie.login.failed') THEN 'Login refused'
  ELSE 'Connected only' END"""


def window(range_: Range):
    step = timedelta(hours=1) if range_ == "24h" else timedelta(days=1)
    count = 24 if range_ == "24h" else 7
    end = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return end - step * count, end, step, count


@app.get("/api/overview")
def overview(range: Range = "24h", service: Service = "all"):
    start, end, step, count = window(range)
    p = {"start": start, "end": end, "step": step, "svc": service}
    in_view = "s.started >= %(start)s AND s.started < %(end)s AND (%(svc)s = 'all' OR s.protocol = %(svc)s)"
    joined = f"FROM sessions s JOIN events e USING (sensor, session) WHERE {in_view}"
    with pool.connection() as c:
        def q(sql):
            return c.execute(sql, p).fetchall()

        rows = q(f"""SELECT date_bin(%(step)s, s.started, %(start)s) AS t, s.protocol, count(*) AS n
                     FROM sessions s WHERE {in_view} GROUP BY 1, 2""")
        totals = q(f"SELECT count(*) AS connections, count(DISTINCT src_ip) AS sources FROM sessions s WHERE {in_view}")[0]
        totals |= q(f"""SELECT count(*) FILTER (WHERE e.eventid = 'cowrie.login.success') AS logins,
                          count(DISTINCT (e.sensor, e.session)) FILTER (WHERE e.eventid = 'cowrie.command.input') AS command_sessions,
                          count(DISTINCT e.data->>'shasum') AS files {joined}""")[0]
        logins = q(f"""SELECT coalesce(e.data->>'username', '') || ' / ' || coalesce(e.data->>'password', '') AS name, count(*) AS n
                       {joined} AND e.eventid IN ('cowrie.login.success', 'cowrie.login.failed')
                       GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 5""")
        commands = q(f"""SELECT e.data->>'input' AS name, count(*) AS n {joined}
                         AND e.eventid = 'cowrie.command.input' GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 5""")
        countries = q(f"""SELECT s.country AS code, count(*) AS n, count(DISTINCT s.src_ip) AS sources
                          FROM sessions s WHERE {in_view} GROUP BY 1 ORDER BY 2 DESC, 1""")
        outcomes = q(f"""SELECT name, count(*) AS n FROM (SELECT {OUTCOME} AS name {joined}
                         GROUP BY s.sensor, s.session) x GROUP BY 1 ORDER BY 2 DESC, 1""")
        state = q("SELECT sensor, last_pull, rejected, disk_used_pct, uptime_s FROM ingest_state ORDER BY last_pull LIMIT 1")
        egress = q("""SELECT count(*) AS n, coalesce(sum(allowed), 0) AS allowed_ever,
                        coalesce(sum(blocked) FILTER (WHERE ts > now() - interval '24 hours'), 0) AS blocked_24h,
                        max(ts) AS latest FROM egress""")[0]
        new_files = q("""SELECT count(*) AS n, max(first_seen) AS latest FROM files_seen
                         WHERE first_seen >= %(start)s AND first_seen < %(end)s""")[0]
    by = {(r["t"], r["protocol"]): r["n"] for r in rows}
    buckets = [
        {"t": start + step * i, "ssh": by.get((start + step * i, "ssh"), 0),
         "telnet": by.get((start + step * i, "telnet"), 0)}
        for i in builtins.range(count)
    ]
    for r in commands + logins:
        r["name"] = defang(r["name"])
    health = containment(state[0] if state else None, egress)
    return {
        "range": range, "service": service, "buckets": buckets, "totals": totals,
        "logins": logins, "commands": commands, "outcomes": outcomes, "countries": countries,
        "health": health, "alerts": alerts(health, buckets, new_files, range),
    }


def containment(state, egress):
    """Say "contained" only with fresh evidence from outside the sensor."""
    now = datetime.now(timezone.utc)
    pull_ok = bool(state and state["last_pull"] and now - state["last_pull"] < PULL_LATE)
    fresh = bool(egress["n"]) and now - egress["latest"] < timedelta(minutes=30)
    if egress["allowed_ever"]:
        status = "breach"
    elif fresh and pull_ok:
        status = "contained"
    else:
        status = "unknown"
    return {
        "status": status, "pull_ok": pull_ok, "egress_connected": bool(egress["n"]), "egress_fresh": fresh,
        "outbound_allowed": egress["allowed_ever"], "outbound_blocked_24h": egress["blocked_24h"],
        "last_pull": state and state["last_pull"], "rejected": state["rejected"] if state else 0,
        "disk_used_pct": state and state["disk_used_pct"], "uptime_s": state and state["uptime_s"],
    }


def alerts(health, buckets, new_files, range_):
    out = []
    if health["status"] == "breach":
        out.append({"level": "critical", "title": "Outbound traffic left the sensor",
                    "detail": "Stop the sensor in the AWS console now, then follow the shutdown runbook.", "at": None})
    if not health["pull_ok"]:
        out.append({"level": "warning", "title": "Log pull is late",
                    "detail": "No logs have been copied from the sensor in the last 5 minutes.", "at": health["last_pull"]})
    if not health["egress_fresh"]:
        out.append({"level": "warning", "title": "Containment can't be confirmed",
                    "detail": "There is no recent flow log data from AWS.", "at": None})
    if (health["disk_used_pct"] or 0) >= 70:
        out.append({"level": "warning", "title": "Log disk is filling up",
                    "detail": f"{health['disk_used_pct']}% used on the sensor.", "at": None})
    if (health["uptime_s"] or 0) > 7 * 86400:
        out.append({"level": "warning", "title": "Sensor rebuild is overdue",
                    "detail": f"It has been running for {health['uptime_s'] // 86400} days.", "at": None})
    if new_files["n"]:
        out.append({"level": "warning", "title": "New file captured",
                    "detail": f"{new_files['n']} not seen before. Left on the sensor and not run.", "at": new_files["latest"]})
    if range_ == "24h":
        counts = [b["ssh"] + b["telnet"] for b in buckets]
        usual = sorted(counts)[len(counts) // 2]
        top_bucket = max(buckets, key=lambda b: b["ssh"] + b["telnet"])
        peak = max(counts)
        if peak >= 100 and peak > 2 * usual:
            out.append({"level": "warning", "title": "Spike in connections",
                        "detail": f"{peak:,} in one hour. The median hour is {usual:,}.", "at": top_bucket["t"]})
    return out


@app.get("/api/sessions")
def sessions(service: Service = "all"):
    with pool.connection() as c:
        rows = c.execute(
            f"""WITH latest AS (
                  SELECT * FROM sessions WHERE %(svc)s = 'all' OR protocol = %(svc)s
                  ORDER BY started DESC LIMIT 50)
                SELECT s.sensor, s.session, host(s.src_ip) AS src_ip, s.country, s.protocol, s.started, s.ended,
                  {OUTCOME} AS outcome,
                  (array_agg(coalesce(e.data->>'username', '') || ' / ' || coalesce(e.data->>'password', '')
                     ORDER BY e.id DESC) FILTER (WHERE e.eventid LIKE 'cowrie.login.%%'))[1] AS login
                FROM latest s LEFT JOIN events e USING (sensor, session)
                GROUP BY s.sensor, s.session, s.src_ip, s.country, s.protocol, s.started, s.ended
                ORDER BY s.started DESC""",
            {"svc": service},
        ).fetchall()
    for r in rows:
        r["login"] = defang(r["login"])
    return rows


@app.get("/api/sessions/{sensor}/{session}")
def transcript(sensor: str, session: str):
    with pool.connection() as c:
        rows = c.execute(
            "SELECT ts, eventid, data FROM events WHERE sensor = %s AND session = %s ORDER BY id LIMIT 500",
            (sensor, session),
        ).fetchall()
    if not rows:
        raise HTTPException(404)
    return [{"ts": r["ts"], "text": defang(describe(r["eventid"], r["data"]))} for r in rows]


def describe(eventid, d):
    def g(key):
        return str(d.get(key, "?"))

    return {
        "cowrie.session.connect": lambda: "[connected]",
        "cowrie.session.closed": lambda: "[disconnected]",
        "cowrie.client.version": lambda: f"[client] {g('version')}",
        "cowrie.client.kex": lambda: f"[client fingerprint] {g('hassh')}",
        "cowrie.login.success": lambda: f"[login accepted] {g('username')} / {g('password')}",
        "cowrie.login.failed": lambda: f"[login refused] {g('username')} / {g('password')}",
        "cowrie.command.input": lambda: f"$ {g('input')}",
        "cowrie.session.file_download": lambda: f"[download] {g('url')} sha256 {g('shasum')}",
        "cowrie.session.file_download.failed": lambda: f"[download failed] {g('url')}",
        "cowrie.session.file_upload": lambda: f"[upload] {g('filename')} sha256 {g('shasum')}",
        "cowrie.direct-tcpip.request": lambda: f"[tunnel asked for] {g('dst_ip')}:{g('dst_port')}",
    }.get(eventid, lambda: f"[{eventid}]")()


web = Path(os.environ.get("WEB_DIR", "web"))
if web.is_dir():
    app.mount("/", StaticFiles(directory=web, html=True))
