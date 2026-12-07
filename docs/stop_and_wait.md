# Track B: stop-and-wait reliable transfer

Code: `send_stop_and_wait`, `wait_for_ack` and `serve` in `host.py`.
Tests: `python tests/trackb_tests.py`. Experiments: `python experiments.py trackb`.

## Packets used

Every packet is one JSON object (at most 1,200 bytes) with the fields
`src, dst, hop, type, id, run, payload` (see `packet.py`).

| Type | Sent by | `id` | `payload` |
|------|---------|------|-----------|
| `DATA` | sender (H1) | sequence number 1..N | `"message i"` |
| `ACK`  | receiver (H2) | the sequence number being acknowledged | empty |

The `run` field is the run identifier. The receiver keeps separate state for
each run, so messages and ACKs from different runs can never be confused, even
when they share sequence numbers.

## Sender states

```
            +---------------------------------------------+
            v                                             |
  SEND(i) --send DATA i--> WAIT_ACK(i) --ACK i arrives--> i = i + 1 --(i > N)--> DONE
                              |   ^
          timeout, tries < R  |   |  resend DATA i (logged "retransmit")
                              +---+
                              |
          timeout, tries == R +----------------------------------------------> FAILED
```

- **At most one message is outstanding.** Message i+1 is sent only after ACK i arrives.
- **Timeout:** `--timeout`, 0.5 s in the experiments. The measured unloaded RTT on the
  test path is about 45 ms, so 0.5 s is roughly ten times the RTT.
- **Retry limit:** `--retries R`, default 8. After R resends of the same message with
  no ACK, the sender logs `event=fail`, prints `FAILED`, saves its summary and exits with
  code 1. The worst-case wait is therefore bounded at (R + 1) x timeout = 4.5 s per message.
- **Stale ACKs:** an ACK for an older message, such as a late copy, is ignored while
  waiting for ACK i.
- **Pacing:** the sender waits at least 5 ms between messages, giving a documented maximum
  of 200 messages/s. Best-effort uses the same limit.

## Receiver states (one per run id)

```
  WAITING --DATA i, not seen before--> DELIVER i once, send ACK i --> WAITING
     |
     +--DATA i, already delivered----> DUPLICATE: send ACK i again, do NOT deliver
     |
     +--(with --count N) message N delivered--> LINGER for L seconds,
                                                 still re-ACKing duplicates --> STOP
```

- **Exactly once:** every new message is delivered once. Each delivery is logged
  (`event=deliver`) and appended to `results/<run>_H2_delivered.csv`.
- **Duplicates are ACKed again.** This is how a lost ACK is repaired: the sender times
  out, resends, and the receiver answers the resend.
- **In order:** the sender only sends message i+1 after receiving ACK i, and the receiver
  only sends ACK i after it has delivered i. So a new message can never overtake an older
  one, and the delivery order is always 1, 2, ..., N. The tests check this against the
  delivery file.
- **Bounded linger:** `--linger L`, default 5 s, starts when the last of the N messages is
  delivered. During the linger the receiver still re-ACKs a resent final message, which is
  needed when the final ACK is lost. After L seconds it stops. To be fully safe, L should
  be at least the sender's (R + 1) x timeout = 4.5 s, and 5 s meets that. Without
  `--count`, for example in the demo and the experiments, the receiver runs until the
  network is stopped.

## Deterministic fault injection

A link entry in a config can list one-time drops:

```json
{"from": "RB", "to": "RA", "loss": 0, "delay_ms": 0,
 "drop_once": [{"type": "ACK", "id": 20}]}
```

The first matching packet on that directed link is dropped and logged with the reason
`forced`. Later copies pass. These drops are separate from the seeded random `loss`, so
the deterministic tests and the random experiments are kept apart.

| Config | What it does |
|--------|--------------|
| `configs/trackb_drop_data.json` | RA drops DATA #5 toward RB once |
| `configs/trackb_drop_ack.json` | RB drops ACK #20 (the final message's ACK) toward RA once |
| `configs/trackb_unreachable.json` | RA-RB at 100% loss both ways, so H2 is unreachable |
