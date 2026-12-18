from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fixgw.codec import FixMessage
from fixgw.oms import OMS


class SessionError(Exception):
    pass


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H:%M:%S.%f")[:-3]


class Session:
    def __init__(
            self,
            sender_comp_id: str,
            target_comp_id: str,
            oms: OMS,
            expected_inbound_seq: int = 1,
            ) -> None:
        self.sender_comp_id = sender_comp_id
        self.target_comp_id = target_comp_id
        self.oms = oms
        self.expected_inbound_seq = expected_inbound_seq
        self.next_outbound_seq = 1
        self.logged_on = False

    def handle(self, msg: FixMessage) -> list[FixMessage]:
        try:
            seq = int(msg.get(34, "0"))
        except ValueError:
            raise SessionError("Invalid MsgSeqNum (34)")

        if seq != self.expected_inbound_seq:
            raise SessionError(
                f"Sequence gap: expected {self.expected_inbound_seq}, got {seq}"
            )
        self.expected_inbound_seq += 1

        msg_type = msg.get(35)
        if msg_type == "A":
            self.logged_on = True
            return [self._make_message("A", {"98": "0", "108": "30"})]
        if msg_type == "0":
            return []
        if msg_type == "5":
            self.logged_on = False
            return [self._make_message("5")]
        if msg_type == "D":
            if not self.logged_on:
                return [self._make_message("3", {"58": "Not logged on"})]

            try:
                clordid = msg.get(11)
                symbol = msg.get(55)
                side = msg.get(54)
                qty = float(msg.get(38, "0"))
                price = float(msg.get(44, "0"))
            except (TypeError, ValueError):
                return [self._make_message("3", {"58": "Malformed NewOrderSingle"})]

            if not clordid or not symbol or not side:
                return [self._make_message("3", {"58": "Missing required fields"})]
            reports = self.oms.handle_new_order(clordid, symbol, side, qty, price)

            out: list[FixMessage] = []
            for r in reports:
                body = {k: v for k, v in r.items() if k != "35"}
                out.append(self._make_message(r.get("35", "8"), body))
            return out
        
        return [self._make_message("3", {"58": f"Unsupported MsgType: {msg_type}"})]

    def _make_message(self, msg_type: str, body: Optional[dict] = None) -> FixMessage:
        msg = FixMessage()
        msg.set(35, msg_type)
        msg.set(49, self.sender_comp_id)
        msg.set(56, self.target_comp_id)
        msg.set(34, str(self.next_outbound_seq))
        msg.set(52, _utc_timestamp())
        self.next_outbound_seq += 1
        if body:
            for tag, value in body.items():
                msg.set(int(tag), str(value))
        return msg
