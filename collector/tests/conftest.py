import os
import pathlib
import sys

import psycopg
import pytest

ROOT = pathlib.Path(__file__).parents[2]
sys.path[:0] = [str(ROOT / "collector"), str(ROOT / "dashboard/api")]
ADMIN = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1/postgres")


@pytest.fixture
def urls():
    """A fresh database with the real schema and the real, limited roles."""
    with psycopg.connect(ADMIN, autocommit=True) as c:
        c.execute("DROP DATABASE IF EXISTS honeypot_test WITH (FORCE)")
        c.execute("DROP ROLE IF EXISTS collector")
        c.execute("DROP ROLE IF EXISTS dashboard")
        c.execute("CREATE DATABASE honeypot_test")
    def url(**kw):
        return psycopg.conninfo.make_conninfo(ADMIN, dbname="honeypot_test", **kw)
    roles = (ROOT / "db/roles.sql").read_text().replace(":'cpw'", "'test'").replace(":'dpw'", "'test'")
    with psycopg.connect(url(), autocommit=True) as c:
        c.execute((ROOT / "db/schema.sql").read_text())
        c.execute(roles)
    return {"collector": url(user="collector", password="test"), "dashboard": url(user="dashboard", password="test")}
