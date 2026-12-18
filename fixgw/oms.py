from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Callable, Optional


class OrdStatus(Enum):
    NEW = "0"
    PARTIALLY_FILLED = "1"
    FILLED = "2"
    REJECTED = "8"


class ExecType(Enum):
    NEW = "0"
    TRADE = "F"
    REJECTED = "8"


@dataclass
class Order:
    clordid: str
    symbol: str
    side: str
    qty: float
    price: float
    order_id: str = field(
        default_factory=lambda: f"OID-{uuid.uuid4().hex[:8]}"
        )
    cum_qty: float = 0.0
    leaves_qty: float = 0.0
    status: OrdStatus = OrdStatus.NEW
    reject_reason: Optional[str] = None
    last_report: Optional[dict] = None

    def __post_init__(self) -> None:
        self.leaves_qty = self.qty - self.cum_qty


EventLogger = Callable[[dict], None]


class OMS:
    def __init__(
        self,
        valid_symbols: Optional[set[str]] = None,
        event_log_path: Optional[str] = None,
    ) -> None:
        self.valid_symbols = valid_symbols or {"AAPL", "MSFT", "GOOG"}
        self.orders: dict[str, Order] = {}
        self.order_by_id: dict[str, Order] = {}
        self._event_file = None
        if event_log_path:
            Path(event_log_path).parent.mkdir(parents=True, exist_ok=True)
            self._event_file = open(event_log_path, "a", encoding="utf-8")

    def handle_new_order(
            self,
            clordid: str,
            symbol: str,
            side: str,
            qty: float,
            price: float,
    ) -> list[dict]:

        if clordid in self.orders:
            existing = self.orders[clordid]
            if existing.last_report is not None:
                return [dict(existing.last_report)]
            # fallback to emit fresh report, but this should not happen
            return [self._make_exec_report(existing, ExecType.NEW, existing.status, 0, 0)]

        reason = self._validate(symbol, side, qty, price)
        if reason:
            order = Order(
                clordid=clordid, symbol=symbol, side=side, qty=qty,
                price=price, status=OrdStatus.REJECTED, reject_reason=reason,
            )
            self.orders[clordid] = order
            self.order_by_id[order.order_id] = order
            return [self._make_exec_report(order, ExecType.REJECTED, OrdStatus.REJECTED, 0, 0)]

        order = Order(clordid=clordid, symbol=symbol, side=side, qty=qty, price=price)
        self.orders[clordid] = order
        self.order_by_id[order.clordid] = order
        reports = [self._make_exec_report(order, ExecType.NEW, OrdStatus.NEW, 0, 0)]

        if qty >= 10:
            half = qty / 2.0
            order.cum_qty += half
            order.leaves_qty = order.qty - order.cum_qty
            order.status = OrdStatus.PARTIALLY_FILLED
            reports.append(
                self._make_exec_report(
                    order, ExecType.TRADE, OrdStatus.PARTIALLY_FILLED, half, price
                )
            )
        if order.leaves_qty > 0:
            remaining = order.leaves_qty
            order.cum_qty += remaining
            order.leaves_qty = 0.0
            order.status = OrdStatus.FILLED
            reports.append(
                self._make_exec_report(
                    order, ExecType.TRADE, OrdStatus.FILLED, remaining, price
                )
            )
        return reports

    def snapshot(self) -> list[dict]:
        return [self._order_dict(o) for o in self.orders.values()]

    def _validate(self, symbol: str, side: str, qty: float, price: float) -> Optional[str]:
        if symbol not in self.valid_symbols:
            return f"Unknown symbol {symbol}"
        if side not in ("1", "2"):
            return f"Invalid side: {side}"
        if qty <= 0:
            return f"Invalid qty: {qty}"
        if price <= 0:
            return f"Invalid price: {price}"
        return None

    def _make_exec_report(
            self,
            order: Order,
            exec_type: ExecType,
            ord_status: OrdStatus,
            last_qty: float,
            last_px: float,
    ) -> dict:
        report = {
            "35": "8",
            "37": order.order_id,
            "11": order.clordid,
            "17": f"EX-{uuid.uuid4().hex[:12]}",
            "150": exec_type.value,
            "39": ord_status.value,
            "55": order.symbol,
            "54": order.side,
            "38": order.qty,
            "44": order.price,
            "32": last_qty,
            "31": last_px,
            "151": order.leaves_qty,
            "14": order.cum_qty,
        }

        if order.reject_reason:
            report["58"] = order.reject_reason
        order.last_report = dict(report)
        self._log(
            {
                "timestamp": datetime.now(timezone.utc)
                .isoformat().replace("+00:00", "Z"),
                "clordid": order.clordid,
                "order_id": order.order_id,
                "symbol": order.symbol,
                "status": ord_status.name,
                "exec_type": exec_type.name,
                "last_qty": last_qty,
                "last_px": last_px,
                "cum_qty": order.cum_qty,
                "leaves_qty": order.leaves_qty,
                "reject_reason": order.reject_reason or "",
            }
        )
        return report

    def _order_dict(self, o: Order) -> dict:
        return {
            "clordid": o.clordid,
            "order_id": o.order_id,
            "symbol": o.symbol,
            "side": o.side,
            "qty": o.qty,
            "price": o.price,
            "cum_qty": o.cum_qty,
            "leaves_qty": o.leaves_qty,
            "status": o.status,
            "rejection_reason": o.reject_reason
        }

    def _log(self, event: dict) -> None:
        if self._event_file is not None:
            self._event_file.write(json.dumps(event) + "\n")
            self._event_file.flush()
