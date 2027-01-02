import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from honeypot_collector.alerts import DAY, REPEAT, check, get_overview, send, step

LATE = {"level": "warning", "title": "Log pull is late", "detail": "No logs.", "at": "1"}
BREACH = {"level": "critical", "title": "Outbound traffic left the sensor", "detail": "Stop it.", "at": None}


def new_file(at):
    return {"level": "warning", "title": "New file captured", "detail": "1 not seen before.", "at": at}


def page(*alerts):
    return {"alerts": list(alerts), "totals": {"connections": 1234, "sources": 56}, "health": {"status": "contained"}}


class Run:
    def __init__(self):
        self.state, self.now = {}, 1000.0

    def __call__(self, overview, wait=60):
        self.now += wait
        messages, self.state = check(json.loads(json.dumps(self.state)), overview, self.now)
        return [(level, title) for level, title, _ in messages]


def test_breach_is_sent_at_once_and_repeated():
    run = Run()
    assert run(page(BREACH)) == [("critical", BREACH["title"])]
    assert run(page(BREACH)) == []
    assert run(page(BREACH), REPEAT) == [("critical", BREACH["title"])]


def test_short_hiccups_stay_quiet_and_recovery_is_told():
    run = Run()
    assert [run(page(LATE)), run(page(LATE)), run(page())] == [[], [], []]
    assert [run(page(LATE)), run(page(LATE)), run(page(LATE)), run(page(LATE))] == [[], [], [("warning", LATE["title"])], []]
    assert run(page(LATE), REPEAT) == []
    assert run(page()) == [("info", "Back to normal: Log pull is late")]


def test_more_files_are_told_at_most_every_six_hours():
    run = Run()
    run(page(new_file("1")))
    run(page(new_file("1")))
    assert run(page(new_file("1"))) == [("warning", "New file captured")]
    assert run(page(new_file("2"))) == []
    assert run(page(new_file("2")), REPEAT) == [("warning", "New file captured")]
    assert run(page(new_file("2")), REPEAT) == []


def test_silent_dashboard_raises_an_alert_and_keeps_what_it_knew():
    run = Run()
    run(page(BREACH))
    assert [run(None), run(None), run(None)] == [[], [], [("critical", "The dashboard isn't answering")]]
    assert run(page(BREACH)) == [("info", "Back to normal: The dashboard isn't answering")]


def test_daily_report():
    run = Run()
    assert run(page()) == []
    assert run(page(), DAY) == [("info", "Daily honeypot report")]
    assert run(page()) == []


def test_undelivered_alerts_are_tried_again():
    def offline(_):
        raise OSError("no network")
    sent = []
    state = step({}, page(BREACH), 1, offline)
    step(state, page(BREACH), 2, sent.append)
    assert [m[1] for m in sent] == [BREACH["title"]]


def test_talks_to_ntfy():
    got = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append((dict(self.headers), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    send(url, "topic", "tk_test", ("critical", "Title", "Text"))
    server.shutdown()
    server.server_close()
    headers, sent = got[0]
    assert headers["Authorization"] == "Bearer tk_test"
    assert sent == {"topic": "topic", "title": "Title", "message": "Text", "priority": 5, "tags": ["rotating_light"]}
    assert get_overview(url) is None
