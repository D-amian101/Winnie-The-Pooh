import http.client
import pathlib
import runpy
import socket
import subprocess
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

CHECK = pathlib.Path(__file__).parents[2] / "sensor/host/check-outbound"


@pytest.mark.parametrize("open_ports, code, got_out", [((), 0, 0), ((443,), 1, 1), ((80, 22), 1, 2)])
def test_sensor_notices_any_way_out(monkeypatch, capsys, open_ports, code, got_out):
    """The network is replaced, so this test never connects to anything."""
    def connect(address, timeout):
        if address[1] in open_ports:
            return nullcontext()
        raise TimeoutError

    def no(*_, **__):
        raise OSError
    monkeypatch.setattr(socket, "create_connection", connect)
    monkeypatch.setattr(socket, "socket", no)
    monkeypatch.setattr(http.client, "HTTPConnection", no)
    monkeypatch.setattr(subprocess, "run", lambda *_, **__: SimpleNamespace(returncode=1))
    with pytest.raises(SystemExit) as e:
        runpy.run_path(str(CHECK))
    assert int(e.value.code) == code
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 7 and sum(line.startswith("GOT OUT") for line in lines) == got_out
