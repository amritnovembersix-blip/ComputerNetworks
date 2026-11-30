"""Host. Answer probes:   python host.py H2 configs/upper.json
Send 20 probes to H2:     python host.py H1 configs/upper.json --probe H2 --count 20"""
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


ap = argparse.ArgumentParser()
ap.add_argument("name")
ap.add_argument("config")
ap.add_argument("--run", default="r0")
ap.add_argument("--probe", metavar="DST")
ap.add_argument("--count", type=int, default=20)
ap.add_argument("--timeout", type=float, default=2.0)
args = ap.parse_args()

cfg = config.load(args.config)
node = Node(args.name, cfg, args.run)
node.router = cfg["nodes"][args.name]["neighbors"][0]
if args.probe:
    probe(node, args.probe, args.count, args.timeout)
else:
    while True:
        pkt = node.receive()
        if pkt["type"] == "PROBE" and pkt["dst"] == node.name:
            echo(node, pkt)
