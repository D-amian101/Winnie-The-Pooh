"""Turn one untrusted Cowrie log line into a small, safe event, or reject it.

Assume the sensor is compromised: every byte here may be chosen by an attacker.
"""
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address

MAX_LINE = 64 * 1024
MAX_TEXT = 512

# Only these events and fields are stored. Everything else is dropped.
FIELDS = {
    "cowrie.session.connect": ("dst_port",),
    "cowrie.session.closed": ("duration_ms",),
    "cowrie.client.version": ("version",),
    "cowrie.client.kex": ("hassh",),
    "cowrie.login.success": ("username", "password"),
    "cowrie.login.failed": ("username", "password"),
    "cowrie.command.input": ("input",),
    "cowrie.session.file_download": ("url", "shasum"),
    "cowrie.session.file_download.failed": ("url",),
    "cowrie.session.file_upload": ("filename", "shasum"),
    "cowrie.direct-tcpip.request": ("dst_ip", "dst_port"),
}
NUMBERS = {"dst_port", "duration_ms"}
SESSION = re.compile(r"[0-9A-Za-z_-]{1,64}")
SHA256 = re.compile(r"[0-9a-f]{64}")


class Rejected(ValueError):
    pass


def clean_text(value):
    """Shorten, and make control, invisible and direction-changing characters visible."""
    if not isinstance(value, str):
        value = json.dumps(value)
    out = []
    for ch in value[:MAX_TEXT]:
        if unicodedata.category(ch)[0] == "C" or ch in "\u2028\u2029":
            out.append(f"\\u{ord(ch):04x}")
        else:
            out.append(ch)
    return "".join(out) + ("…" if len(value) > MAX_TEXT else "")


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Rejected("not a number")
    if not 0 <= value < 2**53:
        raise Rejected("number out of range")
    return int(value)


def parse(line: bytes, now=None):
    now = now or datetime.now(timezone.utc)
    if len(line) > MAX_LINE:
        raise Rejected("line too long")
    try:
        raw = json.loads(line)
    except (ValueError, RecursionError) as e:
        raise Rejected("not JSON") from e
    if not isinstance(raw, dict):
        raise Rejected("not an object")

    eventid = raw.get("eventid")
    if not isinstance(eventid, str) or eventid not in FIELDS:
        return None  # a real event we do not store
    session = raw.get("session")
    if not isinstance(session, str) or not SESSION.fullmatch(session):
        raise Rejected("bad session")
    try:
        src_ip = str(ip_address(raw["src_ip"])) if isinstance(raw["src_ip"], str) else None
        ts = datetime.fromisoformat(raw["timestamp"])
    except (KeyError, TypeError, ValueError) as e:
        raise Rejected("bad address or time") from e
    if src_ip is None or "%" in src_ip or ts.tzinfo is None:
        raise Rejected("bad address or time")
    try:
        in_range = now - timedelta(days=30) < ts < now + timedelta(minutes=5)
    except OverflowError as e:
        raise Rejected("bad time") from e
    if not in_range:
        raise Rejected("time out of range")

    data = {}
    for name in FIELDS[eventid]:
        value = raw.get(name)
        if value is None:
            continue
        if name in NUMBERS:
            data[name] = _number(value)
        elif name == "shasum":
            if not isinstance(value, str) or not SHA256.fullmatch(value):
                raise Rejected("bad hash")
            data[name] = value
        else:
            data[name] = clean_text(value)

    protocol = raw.get("protocol")
    if eventid == "cowrie.session.connect" and protocol not in ("ssh", "telnet"):
        raise Rejected("bad protocol")
    return {
        "eventid": eventid,
        "session": session,
        "src_ip": src_ip,
        "ts": ts,
        "protocol": protocol,
        "data": data,
    }
