"""Router: python router.py RA configs/upper.json
Hop-limit rule: drop if hop <= 1, otherwise subtract 1 and forward."""
import sys

import config
from node import Node

name, cfg_path = sys.argv[1], sys.argv[2]
run = sys.argv[3] if len(sys.argv) > 3 else "r0"
cfg = config.load(cfg_path)
routes = cfg["nodes"][name]["routes"]
node = Node(name, cfg, run)

while True:
    pkt = node.receive()
    if pkt["hop"] <= 1:
        node.log("drop", pkt, reason="hop-limit")
    elif pkt["dst"] not in routes:
        node.log("drop", pkt, reason="no-route")
    else:
        pkt["hop"] -= 1
        node.send(pkt, routes[pkt["dst"]])
