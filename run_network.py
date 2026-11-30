"""Start all routers (and optional echo hosts):
    python run_network.py configs/upper.json --serve H2      (Ctrl+C stops it)"""
import argparse
import subprocess
import sys
import time

import config


def start(cfg_path, run="r0", serve=(), quiet=False):
    nodes = config.load(cfg_path)["nodes"]
    out = subprocess.DEVNULL if quiet else None
    cmds = [["router.py", n, cfg_path, run] for n, info in nodes.items() if info["kind"] == "router"]
    cmds += [["host.py", h, cfg_path, "--run", run] for h in serve]
    procs = [subprocess.Popen([sys.executable] + c, stdout=out) for c in cmds]
    time.sleep(0.5)   # let every process open its socket
    return procs


def stop(procs):
    for p in procs:
        p.terminate()
        p.wait()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--run", default="r0")
    ap.add_argument("--serve", nargs="*", default=[])
    args = ap.parse_args()
    procs = start(args.config, args.run, args.serve)
    print("network running, Ctrl+C to stop")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop(procs)
