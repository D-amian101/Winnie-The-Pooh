import logging
import os
import time

import psycopg

from .geo import Countries
from .pull import pull
from .store import delete_old, get_position, save_chunk

log = logging.getLogger("collector")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    env = os.environ
    sensor = env.get("SENSOR_NAME", "sensor-1")
    days = int(env.get("RETENTION_DAYS", "90"))
    max_bytes = int(env.get("MAX_DATABASE_GB", "10")) * 1024**3
    next_cleanup = 0.0
    country = Countries(env.get("COUNTRY_FILE", "/geo/server-country.mmdb"))
    while True:
        began = time.monotonic()
        try:
            country.refresh()
            with psycopg.connect(env["DATABASE_URL"], autocommit=True) as conn:
                size = conn.execute("SELECT pg_database_size(current_database())").fetchone()[0]
                if size > max_bytes:  # a hijacked sensor must not fill this disk too
                    raise RuntimeError("database is over MAX_DATABASE_GB, not storing more")
                while True:
                    file_id, offset = get_position(conn, sensor)
                    header, body = pull(
                        env["SENSOR_HOST"], int(env["SENSOR_PORT"]), env["SENSOR_USER"],
                        env["SENSOR_KEY"], env["SENSOR_KNOWN_HOSTS"], file_id, offset,
                    )
                    stored, rejected = save_chunk(conn, sensor, header, body, country=country)
                    log.info("stored %d events, rejected %d lines", stored, rejected)
                    if not body or time.monotonic() - began > 45:
                        break
                if began >= next_cleanup:
                    delete_old(conn, days)
                    next_cleanup = began + 86400
        except Exception as e:  # keep running; the dashboard shows the missed pull
            log.error("pull failed: %s: %r", type(e).__name__, str(e)[:200])
        time.sleep(max(5, 60 - (time.monotonic() - began)))


if __name__ == "__main__":
    main()
