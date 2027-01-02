import gzip
import io
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from honeypot_collector.flowlogs import count_outbound, days_to_list, read_new

NAMES = "start end srcaddr dstaddr srcport dstport protocol tcp-flags action flow-direction log-status"
NOW = datetime(2027, 1, 2, 0, 30, tzinfo=timezone.utc)
T = int(NOW.timestamp()) - 600
PORTS = [22, 23, 52022]


def line(srcport, dstport, flags, action, direction="egress", protocol=6, status="OK", end=T):
    return f"{end - 60} {end} 10.20.0.5 192.0.2.7 {srcport} {dstport} {protocol} {flags} {action} {direction} {status}"


@pytest.mark.parametrize("text, allowed, blocked", [
    (line(22, 50111, 18, "ACCEPT"), 0, 0),  # an answer to a visitor
    (line(22, 50111, 19, "ACCEPT"), 0, 0),
    (line(52022, 50111, 0, "ACCEPT"), 0, 0),
    (line(22, 50111, 1, "REJECT"), 0, 0),  # a late answer, after AWS forgot the visitor
    (line(41000, 443, 2, "REJECT"), 0, 1),
    (line(41000, 443, 2, "ACCEPT"), 1, 0),
    (line(41000, 443, "-", "ACCEPT"), 1, 0),
    (line(22, 443, 2, "ACCEPT"), 1, 0),  # started by the sensor, but dressed up as an answer
    (line(22, 443, 3, "ACCEPT"), 1, 0),
    (line(22, 53, 0, "ACCEPT", protocol=17), 1, 0),
    (line(0, 0, 0, "REJECT", protocol=1), 0, 1),
    (line(50111, 22, 2, "ACCEPT", "ingress"), 0, 0),
])
def test_only_connections_the_sensor_starts_count(text, allowed, blocked):
    assert count_outbound([NAMES, text], PORTS)[:2] == (allowed, blocked)


def test_quiet_is_evidence_but_lost_records_are_not():
    quiet = f"{T - 60} {T} - - - - - - - - NODATA"
    lost = f"{T - 60} {T} - - - - - - - - SKIPDATA"
    assert count_outbound([NAMES, quiet], PORTS) == (0, 0, datetime.fromtimestamp(T, timezone.utc), 0)
    assert count_outbound([NAMES, lost, "cut off"], PORTS) == (0, 0, None, 2)
    for bad in ([], ["start end srcaddr"], [line(22, 1, 0, "ACCEPT")]):
        with pytest.raises(ValueError):
            count_outbound(bad, PORTS)


def test_looks_back_far_enough():
    assert [d.day for d in days_to_list(None, NOW)] == [31, 1, 2]
    assert [d.day for d in days_to_list(NOW, NOW)] == [1, 2]
    assert len(days_to_list(NOW - timedelta(days=99), NOW)) == 15


class FakeS3:
    """Just enough of S3. tests/e2e uses the real client."""
    def __init__(self):
        self.files = {}

    def get_paginator(self, _):
        return self

    def paginate(self, Bucket, Prefix):
        keys = [k for k in self.files if k.startswith(Prefix)]
        return [{"Contents": [{"Key": k, "LastModified": NOW}]} for k in keys] or [{}]

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.files[Key])}


def test_reads_each_file_once(urls):
    prefix = "AWSLogs/123456789012/vpcflowlogs/us-east-1/"
    s3 = FakeS3()

    def put(name, *lines):
        s3.files[prefix + name] = gzip.compress("\n".join([NAMES, *lines]).encode())

    with psycopg.connect(urls["collector"], autocommit=True) as c:
        def read():
            return read_new(c, s3, "logs", prefix, "sensor-1", PORTS, NOW)
        assert read() == (0, 0, 0)
        assert c.execute("SELECT count(*) FROM egress").fetchone()[0] == 0  # nothing read, nothing proven
        put("2027/01/01/a.log.gz", line(41000, 443, 2, "REJECT"), line(22, 50111, 18, "ACCEPT"))
        put("2027/01/02/b.log.gz", line(41001, 443, 2, "REJECT"))
        assert read() == (2, 0, 2)
        assert read() == (0, 0, 0)
        put("2027/01/01/late.log.gz", line(41002, 443, 2, "ACCEPT"))  # arrives late, same minute
        assert read() == (1, 1, 0)
        assert c.execute("SELECT allowed, blocked FROM egress").fetchall() == [(1, 2)]
        s3.files[prefix + "2027/01/02/c.log.gz"] = b"broken"
        with pytest.raises(OSError):
            read()
        assert c.execute("SELECT count(*) FROM flow_files").fetchone()[0] == 3  # not marked as read
