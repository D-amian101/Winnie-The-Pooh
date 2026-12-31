"""Fetch new log lines. The collector always connects to the sensor, never the reverse."""
import json
import re
import subprocess

MAX_REPLY = 9 * 1024 * 1024  # the sensor sends at most 8 MB of log plus a header


def parse_reply(reply: bytes, offset: int, file_id: str):
    head, sep, body = reply.partition(b"\n")
    if not sep or len(head) > 1024:
        raise ValueError("bad header")
    h = json.loads(head)
    if not isinstance(h, dict) or not re.fullmatch(r"[0-9a-f]{32}|", str(h.get("file_id"))):
        raise ValueError("bad header")
    for key, top in (("next", 2**53), ("disk_used_pct", 100), ("uptime_s", 2**40)):
        if type(h.get(key)) is not int or not 0 <= h[key] <= top:
            raise ValueError("bad header")
    start = offset if h["file_id"] == file_id else 0
    if h["next"] != start + len(body) or (body and not body.endswith(b"\n")):
        raise ValueError("header does not match body")
    return h, body


def pull(host, port, user, key, known_hosts, file_id, offset):
    cmd = [
        "ssh", "-F", "none", "-T", "-p", str(port), "-i", key,
        "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
        "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={known_hosts}",
        "-o", "ForwardAgent=no", "-o", "ForwardX11=no", "-o", "ClearAllForwardings=yes",
        "-o", "PermitLocalCommand=no", "-o", "ConnectTimeout=10",
        "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3",
        f"{user}@{host}", f"{file_id or 'new'} {offset}",
    ]
    # `timeout` also bounds a sensor that sends very slowly on purpose.
    proc = subprocess.Popen(["timeout", "50", *cmd], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    with proc:
        reply = proc.stdout.read(MAX_REPLY + 1)
        if len(reply) > MAX_REPLY:
            proc.kill()
            raise ValueError("reply too large")
    if proc.returncode:
        raise ConnectionError(f"ssh exited with {proc.returncode}")
    return parse_reply(reply, offset, file_id)
