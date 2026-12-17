# Requirements - fixgw

These are the perspectives/user stories considered for this project. They represent demands that must be met as features implemented by this project

## Background

This project is a small but spec-correct FIX (Financial Information eXchange) 4.4 gateway that accepts `NewOrderSingle` messages from a simulated client over TCP, validates them at the byte level, tracks per-session sequence numbers, maintains an order state machine, and emits spec-compliant `ExecutionReport` messages — plus a client simulator, a live monitor CLI, a test suite, CI, Docker, and a requirements doc written as user stories.

**note:** I hope to complement my learning about limit order books using this project because LOB is a matching engine; `fixgw` is the messaging/sessions/OMS layer that feeds it forming a full trading path.

## Personas

- Trader client (sends orders, wants fast, unambiguous acknowledgements and executions (acks/fills))
- Operations monitor (wants live state + rejection reasons)
- Developer/reviewer (wants tests, docks, reproducible setup)

## User stories

1. As a trader client, I want to send a `NewOrderSingle` and receive an `ExecutionReport(ExecType=New)`
2. As a trader client, I want fills reported as `ExecutionReport(ExecType=Trade)` with `LastQty`/`LastPx`/`CumQty`/`LeavesQty`* (fields in an `ExecutionReport` message), so I can track my position.
3. As a risk reviewer, I want a duplicate Client Order Id `ClOrdId` resubmission to be idempotent, so a network retry never creates a second order.
4. As an operator, I want a monitor that prints live order state and the reject reason for any rejection order.
5. As a reviewer, I want malformed messages (bad checksum, bad BodyLength, unknown tag order, truncated stream) rejected deterministically and logged.
6. As a developer, I want a test suite that proves the above, including byte-at-a-time stream delivery.

### Key

| Field | FIX Tag | Meaning |
| -- | -- | -- |
| `LastQty` | Tag 32 | The quantity of shares/contracts bought or sold in this specific fill event (0 if the message is just an ack or cancel)
| `LastPx` | Tag 31 | The exact execution price of this specific fill event |
| `CumQty` | Tag 14 | The total cumulative quantity filled across all filles for this order so far |
| `LeavesQty` | Tag 151 | The remaining open quantity still resting on the order book waiting to be filled (`OrderQty - CumQty`, or 0 if cancelled/filled) |
| `BeginString` | Tag 8 | initial tag |
| `BodyLength` | Tag 9 | the number of bytes after the 9= and before 10= inclusive of SOH that terminates the last body field |
| `CheckSum` | Tag 10 | three digits, zero-padded that is the sum of the ASCII values of every byte from the start of the message through the SOH and immediately preceding 10=, modulo 256 |
