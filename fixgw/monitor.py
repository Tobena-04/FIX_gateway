from __future__ import annotations

import json
import sys
import time
from datetime import datetime


def tail(path: str):
    with open(path, encoding="utf-8") as f:
        f.seek(0, 2)

        while True:
            line = f.readline()
            if not line:
                time.sleep(0.1)
                continue

            yield line


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "run/events.jsonl"

    print(f"monitoring {path} (Ctrl-C to quit)")

    for line in tail(path):
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue

        ts = ev.get("timestamp", "")
        try:
            ts = datetime.fromisoformat(ts.replace("Z", "+00:00")).strftime("%H:%M:%S")
        except ValueError:
            pass
        print(
            f"{ts} | {ev.get('symbol', ''):6} | {ev.get('status', ''):16} | "
            f"cum={ev.get('cum_qty', 0):>8.2f} | leaves={ev.get('leaves_qty', 0):>8.2f} | "
            f"{ev.get('reject_reason', '')}"
        )


if __name__ == "__main__":
    main()
