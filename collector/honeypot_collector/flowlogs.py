"""Read AWS flow logs and count connections the sensor tried to start.

Flow logs are written by AWS, outside the sensor, so a hijacked sensor can't
change them. AWS puts small gzip files in an S3 bucket every few minutes.
infra/sensor/main.tf sets the fields each line has.
"""
import gzip
import io
import logging
import os
import time
from datetime import datetime, timedelta, timezone

log = logging.getLogger("flowlogs")

FIELDS = {"end", "srcport", "protocol", "tcp-flags", "action", "flow-direction", "log-status"}
EVERY = int(os.environ.get("CHECK_EVERY", "60"))  # seconds
MAX_FILE = 200 * 1024 * 1024  # after unpacking
FIRST_LOOK = timedelta(days=2)
LONGEST_LOOK = timedelta(days=14)
SYN, SYN_ACK = 2, 18


def count_outbound(lines, listening_ports):
    """Return (allowed, blocked, last time seen, skipped) for one file.

    Replies to visitors also leave the sensor and are marked ACCEPT. They come
    from a listening TCP port and never open with a bare SYN, so a connection
    the sensor starts is counted even if it pretends to come from port 22.
    """
    listening = {str(p) for p in listening_ports}
    lines = iter(lines)
    names = next(lines, "").split()
    if not FIELDS <= set(names):
        raise ValueError("flow log file does not have the expected fields")
    allowed = blocked = skipped = 0
    latest = None
    for line in lines:
        parts = line.split()
        if len(parts) != len(names):
            skipped += 1
            continue
        row = dict(zip(names, parts))
        if row["log-status"] not in ("OK", "NODATA"):
            skipped += 1  # AWS lost records here, so this proves nothing
            continue
        if row["end"].isdigit():
            latest = max(latest or 0, int(row["end"]))
        if row["flow-direction"] != "egress":
            continue
        if row["protocol"] == "6" and row["srcport"] in listening:
            flags = int(row["tcp-flags"]) if row["tcp-flags"].isdigit() else 0
            if flags & SYN_ACK != SYN:
                continue
        if row["action"] == "REJECT":
            blocked += 1
        elif row["action"] == "ACCEPT":
            allowed += 1
    return allowed, blocked, latest and datetime.fromtimestamp(latest, timezone.utc), skipped


def days_to_list(newest, now):
    """Files are sorted into one folder per day. Look one day further back than
    the newest file, because AWS can deliver late."""
    since = max(newest - timedelta(days=1), now - LONGEST_LOOK) if newest else now - FIRST_LOOK
    return [since.date() + timedelta(days=i) for i in range((now.date() - since.date()).days + 1)]


def read_new(conn, s3, bucket, prefix, sensor, ports, now=None):
    """Store counts from files not read before. Returns (files, allowed, blocked)."""
    now = now or datetime.now(timezone.utc)
    newest = conn.execute("SELECT max(written) FROM flow_files").fetchone()[0]
    files = total_allowed = total_blocked = 0
    for day in days_to_list(newest, now):
        pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{prefix}{day:%Y/%m/%d}/")
        for item in (i for page in pages for i in page.get("Contents", [])):
            key = item["Key"]
            if conn.execute("SELECT 1 FROM flow_files WHERE key = %s", (key,)).fetchone():
                continue
            body = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
            with gzip.open(io.BytesIO(body)) as f:
                text = f.read(MAX_FILE + 1)
            if len(text) > MAX_FILE:
                raise ValueError("flow log file is too large")
            allowed, blocked, latest, skipped = count_outbound(text.decode().splitlines(), ports)
            if skipped:
                log.warning("%d flow log lines were missing or unreadable", skipped)
            with conn.transaction():
                conn.execute("INSERT INTO flow_files VALUES (%s, %s)", (key, item["LastModified"]))
                if latest:
                    conn.execute(
                        """INSERT INTO egress VALUES (%s, %s, %s, %s) ON CONFLICT (sensor, ts) DO UPDATE SET
                             allowed = egress.allowed + excluded.allowed,
                             blocked = egress.blocked + excluded.blocked""",
                        (latest, sensor, allowed, blocked),
                    )
            files, total_allowed, total_blocked = files + 1, total_allowed + allowed, total_blocked + blocked
    conn.execute("DELETE FROM flow_files WHERE written < %s", (now - LONGEST_LOOK - timedelta(days=2),))
    return files, total_allowed, total_blocked


def main():
    import boto3
    import psycopg
    from botocore.config import Config

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    env = os.environ
    where = env.get("FLOW_LOGS", "")
    if not where:
        log.warning("FLOW_LOGS is not set, so the dashboard can't confirm containment")
        while True:
            time.sleep(3600)
    if not where.startswith("s3://") or not where.endswith("/"):
        raise SystemExit("FLOW_LOGS must look like s3://bucket/AWSLogs/ACCOUNT/vpcflowlogs/REGION/")
    bucket, _, prefix = where.removeprefix("s3://").partition("/")
    ports = [int(p) for p in env.get("SENSOR_LISTENING_PORTS", "22,23,52022").split(",")]
    s3 = boto3.client("s3", config=Config(connect_timeout=10, read_timeout=30))
    while True:
        try:
            with psycopg.connect(env["DATABASE_URL"], autocommit=True) as conn:
                n, allowed, blocked = read_new(conn, s3, bucket, prefix, env.get("SENSOR_NAME", "sensor-1"), ports)
            log.info("read %d files: %d outbound allowed, %d blocked", n, allowed, blocked)
        except Exception as e:  # keep running; the dashboard shows that evidence is missing
            log.error("flow log check failed: %s: %r", type(e).__name__, str(e)[:200])
        time.sleep(EVERY)


if __name__ == "__main__":
    main()
