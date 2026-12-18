# fixgw — A FIX 4.4 Order Gateway

A small but spec-correct FIX 4.4 gateway that accepts `NewOrderSingle` messages from a
simulated trader client over TCP, validates them at the byte level, tracks per-session
sequence numbers, maintains an order state machine, and emits spec-compliant
`ExecutionReport` messages — with a client simulator, an operator monitor, a test suite,
CI, and a non-root Docker image.

The goal is not throughput. The goal is protocol correctness and full-cycle ownership:
requirements → design → implementation → tests → deployment → documentation.

---

## Demo

Server (terminal 1):

    $ python -m fixgw.server
    2026-12-17 10:00:00 INFO FIX gateway listening on 127.0.0.1:9876

Client (terminal 2):

    $ python -m fixgw.client_sim examples/orders.json
    [logon] ack.get(35)='A' ack.get(98)='0'

    >>> O-001 AAPL side=1 qty=100.0 px=150.0
    <<< ExecType=0 Status=0 Leaves=100.0 Cum=0.0 LastQty=0.0 LastPx=0.0 Reason=''
    <<< ExecType=F Status=1 Leaves=50.0 Cum=50.0 LastQty=50.0 LastPx=150.0 Reason=''
    <<< ExecType=F Status=2 Leaves=0.0 Cum=100.0 LastQty=50.0 LastPx=150.0 Reason=''

    >>> O-002 MSFT side=2 qty=50.0 px=300.0
    <<< ExecType=0 Status=0 Leaves=50.0 Cum=0.0 LastQty=0.0 LastPx=0.0 Reason=''
    <<< ExecType=F Status=1 Leaves=25.0 Cum=25.0 LastQty=25.0 LastPx=300.0 Reason=''
    <<< ExecType=F Status=2 Leaves=0.0 Cum=50.0 LastQty=25.0 LastPx=300.0 Reason=''

    >>> O-003 GOOG side=1 qty=25.0 px=2800.0
    <<< ExecType=0 Status=0 Leaves=25.0 Cum=0.0 LastQty=0.0 LastPx=0.0 Reason=''
    <<< ExecType=F Status=1 Leaves=12.5 Cum=12.5 LastQty=12.5 LastPx=2800.0 Reason=''
    <<< ExecType=F Status=2 Leaves=0.0 Cum=25.0 LastQty=12.5 LastPx=2800.0 Reason=''

    >>> O-004 UNKNOWN side=1 qty=10.0 px=100.0
    <<< ExecType=8 Status=8 Leaves=10.0 Cum=0.0 LastQty=0.0 LastPx=0.0 Reason='Unknown symbol: UNKNOWN'

    >>> O-005 AAPL side=1 qty=-5.0 px=150.0
    <<< ExecType=8 Status=8 Leaves=-5.0 Cum=0.0 LastQty=0.0 LastPx=0.0 Reason='Invalid qty: -5.0'

    >>> O-001 AAPL side=1 qty=100.0 px=150.0
    <<< ExecType=F Status=2 Leaves=0.0 Cum=100.0 LastQty=50.0 LastPx=150.0 Reason=''

    (duplicate ClOrdID O-001 re-emits the last known ExecutionReport; no second OrderID is created)

Operator monitor (terminal 3, after mounting the event log — see Docker below):

    $ python -m fixgw.monitor run/events.jsonl
    10:00:04 | AAPL   | NEW              | cum=    0.00 | leaves=  100.00 |
    10:00:04 | AAPL   | PARTIALLY_FILLED | cum=   50.00 | leaves=   50.00 |
    10:00:04 | AAPL   | FILLED           | cum=  100.00 | leaves=    0.00 |
    10:00:04 | UNKNOWN| REJECTED         | cum=    0.00 | leaves=   10.00 | Unknown symbol: UNKNOWN

> The transcript above is the expected shape of the output. Run the commands locally
> and paste your actual output here before publishing the repo.

---

## Requirements

User stories, personas, and acceptance criteria live in
[`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md). In short:

1. Send a `NewOrderSingle` → receive an `ExecutionReport(ExecType=New)` ack.
2. Fills are reported as `ExecutionReport(ExecType=Trade)` with `LastQty` / `LastPx` /
   `CumQty` / `LeavesQty`.
3. A duplicate `ClOrdID` is idempotent — retries never create a second order.
4. An operator monitor shows live order state and rejection reasons.
5. Malformed messages (bad checksum, bad `BodyLength`, truncated stream, unknown field
   order) are rejected deterministically and logged.
6. The test suite proves all of the above, including byte-at-a-time stream delivery.

---

## Architecture

```
                    ┌─────────────────────────────────────────────┐
                    │                  fixgw.server               │
  SimClient ──TCP──▶│  ┌──────────┐   ┌──────────────┐            │
  (client_sim.py)   │  │  Framer  │──▶│   Session    │            │
                    │  │ (bytes → │   │ (MsgSeqNum,  │            │
                    │  │ messages)│   │  dispatch)   │            │
                    │  └──────────┘   └──────┬───────┘            │
                    │                        │                    │
                    │                        ▼                    │
                    │                 ┌──────────────┐            │
                    │                 │     OMS      │            │
                    │                 │ (validate,   │            │
                    │                 │  idempotency,│            │
                    │                 │  fill sim)   │            │
                    │                 └──────┬───────┘            │
                    │                        │                    │
                    │                        ▼                    │
                    │              run/events.jsonl               │
                    └─────────────────────────────────────────────┘
                                                 │
                                                 ▼
                                        monitor.py (tails JSONL)
```

Four layers, each with one reason to change:

| Layer | File | Responsibility |
|---|---|---|
| Codec | `fixgw/codec.py` | Byte format: tag=value, `BodyLength`, `CheckSum` |
| Framer | `fixgw/framer.py` | TCP byte stream → complete messages |
| Session | `fixgw/session.py` | Per-connection `MsgSeqNum`, message dispatch |
| OMS | `fixgw/oms.py` | Order validation, idempotency, deterministic fill simulation |

`server.py` wires the four together. `client_sim.py` is the trader client.
`monitor.py` is the operator view.

---

## Quickstart

### Local

```bash
# Install in editable mode with dev dependencies
pip install -e ".[dev]"

# Run the tests
pytest -q

# Terminal 1 — start the server
mkdir -p run
python -m fixgw.server

# Terminal 2 — drive it with the simulated trader
python -m fixgw.client_sim examples/orders.json

# Terminal 3 — watch the event log
python -m fixgw.monitor run/events.jsonl
```

### Docker

```bash
docker build -t fixgw .
mkdir -p run
docker run --rm -p 9876:9876 -v "$(pwd)/run:/app/run" fixgw
```

In a second terminal:

```bash
python -m fixgw.client_sim examples/orders.json
```

The bind mount makes the container's `/app/run/events.jsonl` appear on the host as
`./run/events.jsonl`, so `python -m fixgw.monitor run/events.jsonl` works on the host
too. The image runs as a non-root user (`appuser`) and exposes only port 9876.

---

## Protocol details

A FIX message is a sequence of `tag=value` fields separated by the SOH byte (`0x01`).
Three fields are special:

- **`8=` BeginString** — always first (`FIX.4.4`).
- **`9=` BodyLength** — the number of bytes **after** the `9=...<SOH>` field and
  **before** `10=...`. It includes header fields `35, 49, 56, 34, 52` and the SOH that
  terminates the last body field.
- **`10=` CheckSum** — three zero-padded digits. Sum of the ASCII values of every byte
  from the start of the message through the SOH immediately preceding `10=`, modulo 256.

### Hand-verified test vector

Using `<SOH>` = `\x01`:

```
8=FIX.4.4<SOH>9=5<SOH>35=0<SOH>10=163<SOH>
```

Arithmetic (this is the anchor test in `tests/test_codec.py::test_hand_verified_heartbeat`):

| Field | Bytes | ASCII sum | Cumulative |
|---|---|---|---|
| `8=FIX.4.4<SOH>` | 10 | 544 + 1 | 545 |
| `9=5<SOH>` | 4 | 170 + 1 | 716 |
| `35=0<SOH>` | 5 | 213 + 1 | 930 |
| `930 mod 256` | | | **163** |

`BodyLength = 5` because `35=0<SOH>` is 5 bytes.

### Supported messages

| MsgType | Name | Direction |
|---|---|---|
| `A` | Logon | Client → Server, Server → Client |
| `0` | Heartbeat | Client → Server |
| `5` | Logout | Client → Server, Server → Client |
| `D` | NewOrderSingle | Client → Server |
| `8` | ExecutionReport | Server → Client |
| `3` | Reject | Server → Client |

### ExecutionReport tags

`37` OrderID, `11` ClOrdID, `17` ExecID, `150` ExecType, `39` OrdStatus, `55` Symbol,
`54` Side, `38` OrderQty, `44` Price, `32` LastQty, `31` LastPx, `151` LeavesQty,
`14` CumQty, `58` Text (on rejects).

### Order state machine

```
            ┌─────────┐
   accept   │   NEW   │
  ────────▶ │  (39=0) │
            └────┬────┘
                 │ fill
        ┌────────┴────────┐
        ▼                 ▼
  ┌───────────┐     ┌──────────┐
  │ PARTIALLY │────▶│  FILLED  │
  │  FILLED   │     │  (39=2)  │
  │  (39=1)   │     └──────────┘
  └───────────┘
        │
        │  reject (validation failure)
        ▼
  ┌──────────┐
  │ REJECTED │
  │  (39=8)  │
  └──────────┘
```

Invariants enforced by `oms.py`:
- `cum_qty + leaves_qty == qty` at all times.
- No transition out of `FILLED` or `REJECTED`.
- `ExecType` matches `OrdStatus` transitions.

---

## Project structure

```
fixgw/
├── README.md
├── docs/
│   ├── REQUIREMENTS.md
│   └── ARCHITECTURE.md
├── fixgw/
│   ├── __init__.py
│   ├── codec.py        # tag=value encode/decode, checksum, BodyLength
│   ├── framer.py       # TCP stream → complete FIX messages
│   ├── session.py      # MsgSeqNum, message dispatch
│   ├── oms.py          # order state machine, idempotency, fill sim
│   ├── server.py       # threaded TCP server
│   ├── client_sim.py   # simulated trader
│   └── monitor.py      # operator view (tails JSONL)
├── tests/
│   ├── test_codec.py
│   ├── test_framer.py
│   ├── test_oms.py
│   └── test_integration.py
├── examples/
│   └── orders.json
├── .github/workflows/ci.yml
├── Dockerfile
└── pyproject.toml
```

---

## Design tradeoffs

**One thread per connection, not asyncio.**
At the scale of a demo client this is simpler and easier to reason about. The OMS is
guarded by a single lock in the current build (in practice the fill simulation is
deterministic and the connection loop is serialized by Python's GIL). For 10k concurrent
sessions I would move to `asyncio` with an explicit OMS lock or a single-writer queue.
I chose correctness and clarity over throughput at this scale.

**Sequence gap handling: disconnect, not ResendRequest.**
When an inbound `MsgSeqNum` skips ahead, the session raises `SessionError` and the server
drops the connection. Full FIX behavior would be to send a `ResendRequest (35=2)` and
replay from a message store. I deliberately left that out for the one-day scope and
documented it below. The tradeoff is honest: the protocol is correct for in-order
delivery and fails loudly on gaps, which is safer than silently accepting a gap.

**Deterministic fill simulation.**
The "market" is a fixed function: orders with `qty >= 10` fill in two halves at the
limit price; smaller orders fill in one shot. This makes tests reproducible without
building a matching engine. MicroLOB (see resume) is the real matching engine; `fixgw`
is the messaging and order-management layer that would feed it.

**Monitor via JSONL tail, not a second protocol.**
The server writes one JSON object per state transition to `run/events.jsonl`. The
monitor tails the file. This avoids building a read-only admin protocol for a demo, at
the cost of not being a network API. A production system would expose a metrics
endpoint or an admin FIX session; the JSONL file is a legitimate dev-time tradeoff.

**No regex for field parsing.**
FIX values can contain `=` (e.g., tag `58` Text = `"a=b"`). The parser splits on SOH
and then splits each token on the **first** `=` only. `tests/test_codec.py::test_value_containing_equals`
proves it.

---

## Testing

```bash
pytest -q
```

Coverage by file:

- `tests/test_codec.py` — hand-verified heartbeat vector, round-trip, bad checksum,
  bad `BodyLength`, value containing `=`, truncated trailer, missing `8=`, unsupported
  `BeginString`, refusing to let callers set `8/9/10` manually.
- `tests/test_framer.py` — **byte-at-a-time delivery** (the single most important
  framing test), two messages in one `feed`, split across three chunks, garbage prefix,
  partial message leaves buffer intact.
- `tests/test_oms.py` — accept + full fill for small orders, accept + partial then full
  fill for large orders, idempotent duplicate `ClOrdID`, reject unknown symbol, reject
  bad side, reject non-positive qty, reject non-positive price.
- `tests/test_integration.py` — end-to-end single order, end-to-end duplicate
  idempotency, end-to-end reject-then-accept, using a real TCP socket on an ephemeral
  port.

The byte-at-a-time test is the one to highlight in an interview: it proves the framer
does not assume one `recv` equals one message, which is the classic TCP bug.

CI (`.github/workflows/ci.yml`) runs `pytest -q` on every push and pull request.

---

## AI-assisted development log

Per the job description's expectation of thoughtful AI use with accountable ownership:

**Where AI helped:**
- Drafting dataclass boilerplate for `FixMessage`, `Order`.
- Generating the first draft of unit tests from the user stories.
- Suggesting the `Framer._try_extract` structure (find `8=`, parse `9=`, compute total,
  slice, repeat).
- This readme (compiled from my typed notes)

**My rule:** AI drafts, I own correctness. Every diff is reviewed against the FIX 4.4.

---

## Limitations & next steps

**Not implemented (deliberately, for one-day scope):**
- `ResendRequest (35=2)` / `SequenceReset (35=4)` — sequence gaps disconnect instead
  of replaying.
- TLS / `SSL` transport.
- `OrderCancelRequest (35=F)` and `OrderCancelReplaceRequest (35=G)`.
- Multiple symbols with market data; the fill simulator is a single deterministic rule.
- Session-level `Reject (35=3)` reasons beyond free-text `58`.
- Persistence of orders across restarts (in-memory only; events go to JSONL).

**Next steps if extended:**
1. Message store + `ResendRequest` for gap recovery.
2. `OrderCancelRequest` and cancel/replace with state transitions.
3. Wire `fixgw` to `MicroLOB` as the matching engine, so `ExecutionReport` fills come
   from real price-time priority matching.
4. Latency histograms (p50/p99) on order-in to report-out.
5. FIX 5.0 SP2 with `ApplVerID` and repeating groups.
6. `asyncio` server with an explicit OMS lock for higher connection counts.

---

## What I learned

- **BodyLength is the classic FIX bug.** It excludes `8=` and `9=` and the `10=` trailer,
  and includes the terminating SOH of the body. The hand-verified vector (`10=163`) is
  the only way I trust the implementation.
- **TCP framing is the second classic bug.** A `recv` can return half a message, three
  messages, or one byte. The byte-at-a-time test is non-negotiable.
- **Idempotency is a protocol feature, not an afterthought.** Keying on `ClOrdID` and
  re-emitting the last known `ExecutionReport` is what makes client retries safe.
- **State machines need invariants, not just transitions.** `cum_qty + leaves_qty == qty`
  is checked in `Order.__post_init__` and after every fill; no transition out of
  terminal states.
- **AI tools accelerate drafting but not correctness.** The checksum slice and the
  regex parser were both AI mistakes caught by the hand vector and a targeted test.

---
