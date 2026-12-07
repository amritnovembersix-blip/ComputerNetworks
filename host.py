"""Host. Answer probes and data:  python host.py H2 configs/upper.json
Send 20 probes to H2:            python host.py H1 configs/upper.json --probe H2 --count 20
Send 20 messages to H2:          python host.py H1 configs/upper.json --send H2 --mode saw
                                 (--mode best for best-effort; --retries, --timeout)
Receive 20 messages, then linger:  python host.py H2 configs/upper.json --count 20 --linger 5"""
import argparse
import csv
import json
import os
import sys
import time

import config
import packet
from node import Node


def echo(node, pkt):
    node.send(packet.make(node.name, pkt["src"], "ECHO", pkt["id"], pkt["payload"], pkt["run"]), node.router)


def probe(node, dst, count, timeout):
    rows = []
    for i in range(1, count + 1):
        pkt = packet.make(node.name, dst, "PROBE", i, f"probe {i}", node.run)
        start = time.monotonic()
        node.send(pkt, node.router)
        rtt = None
        while rtt is None:
            reply = node.receive(timeout - (time.monotonic() - start))
            if reply is None:
                node.log("timeout", pkt)
                break
            if reply["type"] == "PROBE":
                echo(node, reply)          # still answer others while waiting
            elif reply["type"] == "ECHO" and reply["id"] == i:
                rtt = round((time.monotonic() - start) * 1000, 3)
        rows.append({"id": i, "ok": rtt is not None, "rtt_ms": rtt})
        time.sleep(0.05)

    rtts = [r["rtt_ms"] for r in rows if r["ok"]]
    summary = f"\n{node.name} -> {dst}: {len(rtts)}/{count} probes answered, {count - len(rtts)} timeouts"
    if rtts:
        summary += f", RTT mean {sum(rtts) / len(rtts):.2f} ms, min {min(rtts):.2f}, max {max(rtts):.2f}"
    print(summary)
    os.makedirs("results", exist_ok=True)
    with open(f"results/{node.run}_{node.name}_to_{dst}.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, ["id", "ok", "rtt_ms"])
        writer.writeheader()
        writer.writerows(rows)


GAP = 0.005   # documented maximum sending rate for both senders: 200 messages/s


def save_summary(node, dst, summary, start):
    summary["start_monotonic"] = round(start, 4)
    os.makedirs("results", exist_ok=True)
    with open(f"results/{node.run}_{node.name}_to_{dst}_send.json", "w") as f:
        json.dump(summary, f, indent=2)


def send_best_effort(node, dst, count):
    """Send every message once. No waiting for ACKs, no resending."""
    start = time.monotonic()
    for i in range(1, count + 1):
        node.send(packet.make(node.name, dst, "DATA", i, f"message {i}", node.run), node.router)
        time.sleep(GAP)
    elapsed = time.monotonic() - start
    print(f"\n{node.name} -> {dst} best-effort: sent {count} messages once each, "
          f"{elapsed:.2f} s. Check {dst}'s count for how many arrived.")
    save_summary(node, dst, {"mode": "best", "count": count, "transmissions": count,
                             "retransmissions": 0, "send_time_s": round(elapsed, 4),
                             "status": "SENT"}, start)
    return True


def send_stop_and_wait(node, dst, count, timeout, retries):
    """Stop-and-wait sender. States: SEND(i) -> WAIT_ACK(i) -> on ACK i: i+1, on
    timeout: resend i (at most `retries` resends of one message) -> FAILED."""
    start, resends = time.monotonic(), 0
    for i in range(1, count + 1):
        pkt = packet.make(node.name, dst, "DATA", i, f"message {i}", node.run)
        tries = 0
        while True:
            node.send(pkt, node.router, "send" if tries == 0 else "retransmit")
            if wait_for_ack(node, i, timeout):
                break
            node.log("timeout", pkt)
            if tries == retries:
                elapsed = time.monotonic() - start
                node.log("fail", pkt, reason=f"{retries} resends")
                print(f"\n{node.name} -> {dst} stop-and-wait: FAILED on message #{i} after "
                      f"{retries} resends ({elapsed:.2f} s). {i - 1}/{count} messages ACKed.")
                save_summary(node, dst, {"mode": "saw", "count": count, "acked": i - 1,
                                         "transmissions": i - 1 + resends + 1,
                                         "retransmissions": resends,
                                         "elapsed_s": round(elapsed, 4), "status": "FAILED"}, start)
                return False
            tries += 1
            resends += 1
        time.sleep(GAP)
    elapsed = time.monotonic() - start
    print(f"\n{node.name} -> {dst} stop-and-wait: {count}/{count} messages ACKed, "
          f"{resends} resends, {elapsed:.2f} s")
    save_summary(node, dst, {"mode": "saw", "count": count, "acked": count,
                             "transmissions": count + resends, "retransmissions": resends,
                             "elapsed_s": round(elapsed, 4), "status": "DONE"}, start)
    return True


def wait_for_ack(node, i, timeout):
    """Wait up to `timeout` s for ACK i. Late ACKs for older messages are ignored."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        reply = node.receive(end - time.monotonic())
        if reply is not None and reply["type"] == "ACK" and reply["id"] == i:
            return True
    return False


def serve(node, count=None, linger=5.0):
    """Answer probes with echoes and data with ACKs.
    Receiver states (per run id): WAITING for the next new message -> DELIVER it once and
    ACK it; a message it already has is a DUPLICATE: ACK it again but don't deliver it.
    With --count N the receiver LINGERs for `linger` seconds after message N is delivered
    (re-ACKing a resent final message), then exits. Without --count it runs until stopped."""
    seen, done_at = {}, None
    os.makedirs("results", exist_ok=True)
    while True:
        wait = None if done_at is None else done_at + linger - time.monotonic()
        if wait is not None and wait <= 0:
            print(f"\n{node.name}: linger of {linger} s over, receiver stops.")
            return
        pkt = node.receive(wait)
        if pkt is None or pkt["dst"] != node.name:
            continue
        if pkt["type"] == "PROBE":
            echo(node, pkt)
        elif pkt["type"] == "DATA":
            node.send(packet.make(node.name, pkt["src"], "ACK", pkt["id"], "", pkt["run"]), node.router)
            got = seen.setdefault(pkt["run"], [])
            if pkt["id"] in got:
                node.log("duplicate", pkt)
                continue
            got.append(pkt["id"])
            node.log("deliver", pkt)
            with open(f"results/{pkt['run']}_{node.name}_delivered.csv", "a") as f:
                f.write(f"{len(got)},{pkt['id']},{time.monotonic():.4f}\n")
            print(f"  {node.name} has {len(got)} different messages so far (run {pkt['run']})")
            if count and len(got) == count and done_at is None:
                done_at = time.monotonic()
                print(f"  {node.name} has all {count} messages, lingering {linger} s for resends")


ap = argparse.ArgumentParser()
ap.add_argument("name")
ap.add_argument("config")
ap.add_argument("--run", default="r0")
ap.add_argument("--probe", metavar="DST")
ap.add_argument("--send", metavar="DST")
ap.add_argument("--mode", choices=["saw", "best"], default="saw")
ap.add_argument("--count", type=int, default=20)
ap.add_argument("--timeout", type=float, default=2.0)
ap.add_argument("--retries", type=int, default=8, help="stop-and-wait: resends per message before FAILED")
ap.add_argument("--linger", type=float, default=5.0, help="receiver: seconds to stay after the last message")
args = ap.parse_args()

cfg = config.load(args.config)
node = Node(args.name, cfg, args.run)
node.router = cfg["nodes"][args.name]["neighbors"][0]
if args.probe:
    probe(node, args.probe, args.count, args.timeout)
elif args.send and args.mode == "best":
    send_best_effort(node, args.send, args.count)
elif args.send:
    sys.exit(0 if send_stop_and_wait(node, args.send, args.count, args.timeout, args.retries) else 1)
else:
    count_given = any(a.startswith("--count") for a in sys.argv)
    serve(node, args.count if count_given else None, args.linger)
