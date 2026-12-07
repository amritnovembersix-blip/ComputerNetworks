"""Shared by hosts and routers: the UDP socket, sending only to neighbors,
link loss and delay, and logging."""
import os
import random
import socket
import threading
import time

import packet

REASONS = {"hop-limit": "hop limit ran out", "no-route": "no route to that address",
           "not-neighbor": "not a neighbor", "loss": "lost on purpose (simulated loss)",
           "bad-packet": "not a valid packet", "forced": "dropped on purpose (one-time test drop)"}


class Node:
    def __init__(self, name, cfg, run="r0"):
        self.name, self.run = name, run
        ports = {n: info["port"] for n, info in cfg["nodes"].items()}
        self.port_to_name = {p: n for n, p in ports.items()}
        self.neighbors = {nb: ("127.0.0.1", ports[nb]) for nb in cfg["nodes"][name]["neighbors"]}
        self.links = {l["to"]: l for l in cfg.get("links", []) if l["from"] == name}
        # One-time test drops: {"type": "DATA", "id": 5} in a link's "drop_once" list
        # drops the first matching packet on that link, then never again.
        self.forced = {(l["to"], d["type"], d["id"]) for l in self.links.values()
                       for d in l.get("drop_once", [])}
        self.rng = random.Random(f"{cfg.get('seed', 0)}-{name}-{run}")
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", ports[name]))
        os.makedirs("logs", exist_ok=True)
        self.logfile = open(f"logs/{run}_{name}.log", "a")
        self.lock = threading.Lock()
        print(f"{name} is up on port {ports[name]}", flush=True)

    def log(self, event, pkt, other="-", reason=""):
        p = pkt or {}
        line = (f"{time.time():.3f} run={self.run} dev={self.name} event={event} "
                f"id={p.get('id', '-')} type={p.get('type', '-')} src={p.get('src', '-')} "
                f"dst={p.get('dst', '-')} peer={other} hop={p.get('hop', '-')} {reason}")
        what = f"{p.get('type')} #{p.get('id')} ({p.get('src')} -> {p.get('dst')})" if p else "a packet"
        words = {"send": f"sent {what} to {other}",
                 "forward": f"passed {what} on to {other}, hops left {p.get('hop')}",
                 "receive": f"got {what} from {other}",
                 "timeout": f"TIMEOUT: no reply to #{p.get('id')}",
                 "retransmit": f"RESEND {what} to {other}",
                 "deliver": f"DELIVERED {what} to the application",
                 "duplicate": f"DUPLICATE {what}, not delivered again, ACK sent again",
                 "fail": f"FAILED: gave up on #{p.get('id')} after {reason}",
                 "drop": f"DROPPED {what}: {REASONS.get(reason, reason)}"}
        with self.lock:
            print(f"  {self.name} {words[event]}", flush=True)
            self.logfile.write(line.strip() + "\n")
            self.logfile.flush()

    def send(self, pkt, next_hop, event=None):
        if next_hop not in self.neighbors:
            return self.log("drop", pkt, next_hop, "not-neighbor")
        link = self.links.get(next_hop, {})
        key = (next_hop, pkt["type"], pkt["id"])
        if key in self.forced:
            self.forced.discard(key)
            return self.log("drop", pkt, next_hop, "forced")
        if self.rng.random() < link.get("loss", 0):
            return self.log("drop", pkt, next_hop, "loss")
        data, addr = packet.encode(pkt), self.neighbors[next_hop]
        delay = link.get("delay_ms", 0) / 1000
        if delay:
            threading.Timer(delay, self.sock.sendto, (data, addr)).start()  # doesn't block
        else:
            self.sock.sendto(data, addr)
        self.log(event or ("send" if pkt["src"] == self.name else "forward"), pkt, next_hop)

    def receive(self, timeout=None):
        """Return the next valid packet from a neighbor, or None after `timeout` seconds."""
        end = None if timeout is None else time.monotonic() + timeout
        while True:
            if end is not None:
                if time.monotonic() >= end:
                    return None
                self.sock.settimeout(end - time.monotonic())
            try:
                data, addr = self.sock.recvfrom(4096)
            except socket.timeout:
                return None
            except ConnectionResetError:   # Windows quirk, safe to ignore
                continue
            sender = self.port_to_name.get(addr[1], f"port {addr[1]}")
            try:
                pkt = packet.decode(data)
            except packet.BadPacket:
                self.log("drop", None, sender, "bad-packet")
                continue
            if sender not in self.neighbors:
                self.log("drop", pkt, sender, "not-neighbor")
                continue
            self.log("receive", pkt, sender)
            return pkt
