from __future__ import annotations

import json
import socket
import sys
from datetime import datetime, timezone

from fixgw.codec import FixMessage, decode, encode
from fixgw.framer import Framer


class SimClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 9876) -> None:
        self.sock = socket.create_connection((host, port))
        self.framer = Framer()
        self.next_outbound_seq = 1

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def _timestamp(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y%m%d-%H:%M:%S.%f")[:-3]

    def make(self, msg_type: str, body: dict | None = None) -> FixMessage:
        msg = FixMessage()
        msg.set(35, msg_type)
        msg.set(49, "CLIENT")
        msg.set(56, "SERVER")
        msg.set(34, str(self.next_outbound_seq))
        self.next_outbound_seq += 1
        msg.set(52, self._timestamp())
        if body:
            for tag, value in body.items():
                msg.set(int(tag), str(value))
        return msg

    def send(self, msg: FixMessage) -> None:
        self.sock.sendall(encode(msg))

    def recv_messages(self, timeout: float = 0.5) -> list[FixMessage]:
        self.sock.settimeout(timeout)

        result: list[FixMessage] = []
        try:
            while True:
                try:
                    data = self.sock.recv(4096)
                except socket.timeout:
                    break

                if not data:
                    break
                for raw in self.framer.feed(data):
                    result.append(decode(raw))
        finally:
            self.sock.settimeout(None)
        return result

    def logon(self) -> FixMessage:
        self.send(self.make("A", {"98": "0", "108": "30"}))
        msgs = self.recv_messages(timeout=2.0)

        if not msgs:
            raise ConnectionError("No logon response")
        return msgs[0]

    def logout(self) -> None:
        self.send(self.make("5"))

    def new_order(
            self, clordid: str, symbol: str, side: str, qty: float, price: float
    ) -> None:
        self.send(
            self.make(
                "D",
                {"11": clordid, "55": symbol, "54": side, "38": qty, "44": price},
            )
        )


def main() -> None:
    orders_file = sys.argv[1] if len(sys.argv) > 1 else "examples/orders.json"

    with open(orders_file, encoding="utf-8") as f:
        orders = json.load(f)

    client = SimClient()
    ack = client.logon()
    print(f"[logon] {ack.get(35)=} {ack.get(98)=}")

    for order in orders:
        print(
            f"\n>>>{order['clordid']} {order['symbol']} "
            f"side={order['side']} qty={order['qty']} px={order['price']}"
        )

        client.new_order(**order)
        reports = client.recv_messages(timeout=0.4)
        for r in reports:
            print(
                f"<<< ExecType={r.get(150)} Status={r.get(39)} "
                f"Leaves={r.get(151)} Cum={r.get(14)} "
                f"LastQty={r.get(32)} LastPx={r.get(31)} "
                f"Reason={r.get(58, '')!r}"
            )

        if not reports:
            print("<<< (no response - server may have rejected silently)")

    client.logout()
    client.close()


if __name__ == "__main__":
    main()
