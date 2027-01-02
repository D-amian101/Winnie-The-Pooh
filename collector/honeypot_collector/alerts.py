"""Send the dashboard's alerts to a phone through ntfy.

Asks the dashboard's own API, so the phone and the page can't disagree. Messages
hold only fixed sentences, counts and times. Captured text and addresses stay home.
"""
import json
import logging
import os
import time
import urllib.request
from pathlib import Path

log = logging.getLogger("alerts")

EVERY = int(os.environ.get("CHECK_EVERY", "60"))  # seconds
CONFIRM = 3  # checks in a row before a warning is sent, so a short hiccup stays quiet
REPEAT = 6 * 3600
DAY = 86400
API_DOWN = {"level": "critical", "title": "The dashboard isn't answering",
            "detail": "The honeypot can't be checked. Look at the monitoring server.", "at": None}
# Conditions that end by themselves. The phone hears about that too.
RECOVERS = {API_DOWN["title"], "Log pull is late", "Containment can't be confirmed"}


def check(state, overview, now):
    """Return (messages to send, new state). A message is (level, title, text)."""
    active = [API_DOWN] if overview is None else overview["alerts"]
    before = state.get("active", {})
    after, messages = {}, []
    for a in active:
        title, at = a["title"], a.get("at")
        known = before.get(title, {"seen": 0, "sent": None, "at": None})
        seen = known["seen"] + 1
        entry = {"seen": seen, "sent": known["sent"], "at": known["at"]}
        # A breach is never held back. It is also repeated until someone deals with it.
        urgent = a["level"] == "critical" and a is not API_DOWN
        if known["sent"] is None:
            due = urgent or seen >= CONFIRM
        else:
            news = a["level"] == "critical" or (at != known["at"] and title not in RECOVERS)
            due = news and now - known["sent"] >= REPEAT
        if due:
            messages.append((a["level"], title, a["detail"]))
            entry |= {"sent": now, "at": at}
        after[title] = entry
    for title, known in before.items():
        if title in after:
            continue
        if overview is None:  # can't tell, so remember it
            after[title] = known
        elif title in RECOVERS and known["sent"]:
            messages.append(("info", f"Back to normal: {title}", "This problem has cleared."))
    last = state.get("summary", now)
    if overview is not None and now - last >= DAY:
        t, health = overview["totals"], overview["health"]
        words = {"contained": "Contained", "breach": "NOT contained"}.get(health["status"], "Containment not confirmed")
        messages.append(("info", "Daily honeypot report",
                         f"{words}. {t['connections']:,} connections from {t['sources']:,} addresses in 24 hours. "
                         f"If this report stops coming, check the monitoring server."))
        last = now
    return messages, {"active": after, "summary": last}


def send(url, topic, token, message):
    level, title, text = message
    body = {"topic": topic, "title": title, "message": text,
            "priority": {"critical": 5, "warning": 4}.get(level, 2),
            "tags": [{"critical": "rotating_light", "warning": "warning"}.get(level, "honey_pot")]}
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), headers), timeout=15):
        pass


def get_overview(url):
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            return json.load(r)
    except (OSError, ValueError) as e:
        log.error("dashboard API: %s", type(e).__name__)
        return None


def step(state, overview, now, deliver):
    """One round. If a message can't be delivered, the old state is kept so it is tried again."""
    messages, new = check(state, overview, now)
    try:
        for m in messages:
            deliver(m)
            log.info("sent: %s", m[1])
    except OSError as e:  # never log the address, because it holds the secret topic
        log.error("could not send an alert: %s", type(e).__name__)
        return state
    return new


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    env = os.environ
    url, topic, token = env.get("NTFY_URL") or "https://ntfy.sh", env.get("NTFY_TOPIC", ""), env.get("NTFY_TOKEN", "")
    api = env.get("API_URL", "http://api:8000/api/overview")
    if not topic:
        log.warning("NTFY_TOPIC is not set, so no phone alerts will be sent")
        while True:
            time.sleep(3600)
    file = Path(env.get("STATE_FILE", "/state/alerts.json"))
    try:
        state = json.loads(file.read_text())
    except (OSError, ValueError):
        state = {}
        try:
            send(url, topic, token, ("info", "Phone alerts are on", "You will hear about problems with the honeypot here."))
        except OSError as e:
            log.error("could not send the first message: %s", type(e).__name__)
    while True:
        state = step(state, get_overview(api), time.time(), lambda m: send(url, topic, token, m))
        new = file.with_suffix(".new")
        new.write_text(json.dumps(state))
        new.replace(file)
        time.sleep(EVERY)


if __name__ == "__main__":
    main()
