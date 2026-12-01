"""Host. Answer probes and data:  python host.py H2 configs/upper.json
Send 20 probes to H2:            python host.py H1 configs/upper.json --probe H2 --count 20
Send 20 messages to H2:          python host.py H1 configs/upper.json --send H2 --mode saw
                                 (--mode best for best-effort)"""
import argparse
import csv
import os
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


def send_best_effort(node, dst, count):
    """Send every message once. No waiting for ACKs, no resending."""
    start = time.monotonic()
    for i in range(1, count + 1):
        node.send(packet.make(node.name, dst, "DATA", i, f"message {i}", node.run), node.router)
        time.sleep(0.005)  # at most 200 messages a second
    print(f"\n{node.name} -> {dst} best-effort: sent {count} messages once each, "
          f"{time.monotonic() - start:.2f} s. Check {dst}'s count for how many arrived.")


def send_stop_and_wait(node, dst, count, timeout):
    """Send one message, wait for its ACK, resend if the ACK doesn't come in time."""
    start, resends = time.monotonic(), 0
    for i in range(1, count + 1):
        pkt = packet.make(node.name, dst, "DATA", i, f"message {i}", node.run)
        while True:
            node.send(pkt, node.router)
            if wait_for_ack(node, i, timeout):
                break
            node.log("timeout", pkt)
            resends += 1
    print(f"\n{node.name} -> {dst} stop-and-wait: {count}/{count} messages ACKed, "
          f"{resends} resends, {time.monotonic() - start:.2f} s")


def wait_for_ack(node, i, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        reply = node.receive(end - time.monotonic())
        if reply is not None and reply["type"] == "ACK" and reply["id"] == i:
            return True
    return False


def serve(node):
    """Answer probes with echoes, and data with ACKs. Count each message only once."""
    delivered = {}
    while True:
        pkt = node.receive()
        if pkt["dst"] != node.name:
            continue
        if pkt["type"] == "PROBE":
            echo(node, pkt)
        elif pkt["type"] == "DATA":
            node.send(packet.make(node.name, pkt["src"], "ACK", pkt["id"], "", pkt["run"]), node.router)
            got = delivered.setdefault(pkt["run"], set())
            if pkt["id"] in got:
                print(f"  {node.name} already had #{pkt['id']} (a resend), not counted again")
            else:
                got.add(pkt["id"])
                print(f"  {node.name} has {len(got)} different messages so far (run {pkt['run']})")


ap = argparse.ArgumentParser()
ap.add_argument("name")
ap.add_argument("config")
ap.add_argument("--run", default="r0")
ap.add_argument("--probe", metavar="DST")
ap.add_argument("--send", metavar="DST")
ap.add_argument("--mode", choices=["saw", "best"], default="saw")
ap.add_argument("--count", type=int, default=20)
ap.add_argument("--timeout", type=float, default=2.0)
args = ap.parse_args()

cfg = config.load(args.config)
node = Node(args.name, cfg, args.run)
node.router = cfg["nodes"][args.name]["neighbors"][0]
if args.probe:
    probe(node, args.probe, args.count, args.timeout)
elif args.send and args.mode == "best":
    send_best_effort(node, args.send, args.count)
elif args.send:
    send_stop_and_wait(node, args.send, args.count, args.timeout)
else:
    serve(node)
