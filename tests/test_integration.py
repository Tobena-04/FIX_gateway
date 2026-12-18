import socket
import threading
import time

from fixgw.client_sim import SimClient
from fixgw.server import FixServer


def _start_server():
    server = FixServer(port=0)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server


def test_end_to_single_order():
    server = _start_server()

    try:
        client = SimClient(port=server.port)
        ack = client.logon()
        assert ack.get(35) == "A"
        assert ack.get(98) == "0"

        client.new_order("01", "AAPL", "1", 100.0, 150.0)
        reports = client.recv_messages(timeout=1.0)
        statuses = [r.get(39) for r in reports]
        assert statuses == ["0", "1", "2"]

        client.logout()
        client.close()
    finally:
        server.stop()


def test_end_to_end_duplicate_indempotency():
    server = _start_server()

    try:
        client = SimClient(port=server.port)
        client.logon()

        client.new_order("DUP-1", "AAPL", "1", 100.0, 150.0)
        first = client.recv_messages(timeout=1.0)
        assert [r.get(39) for r in first] == ["0", "1", "2"]

        client.new_order("DUP-1", "AAPL", "1", 100.0, 150.0)
        second = client.recv_messages(timeout=1.0)
        assert len(second) == 1
        assert second[0].get(37) == first[0].get(37)

        client.logout()
        client.close()
    finally:
        server.stop()


def test_end_to_end_reject_then_accept():
    server = _start_server()

    try:
        client = SimClient(port=server.port)
        client.logon()

        client.new_order("R-1", "UNKNOWN", "1", 10.0, 100.0)
        reject = client.recv_messages(timeout=1.0)
        assert len(reject) == 1
        assert reject[0].get(39) == "8"
        assert "Unknown symbol" in reject[0].get(58, "")

        client.new_order("A-1", "AAPL", "1", 100.0, 150.0)
        ok = client.recv_messages(timeout=1.0)
        assert [r.get(39) for r in ok] == ["0", "1", "2"]

        client.logout()
        client.close()
    finally:
        server.stop()
