"""Run the handout's core acceptance scenarios (section 6.1) and print PASS/FAIL.

    python tests/core_tests.py

Each scenario starts the routers (and an echo-server host when needed),
sends probes, then checks the log files in logs/ for the expected events.
Runs take about half a minute. Every scenario uses its own run id, so its
logs are in logs/<run>_<node>.log.
"""
import glob
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
import run_network  # noqa: E402

PY = sys.executable
results = []


def probe(host, cfg, dst, run, count=20, timeout=1.0):
    out = subprocess.run([PY, "host.py", host, cfg, "--probe", dst, "--run", run,
                          "--count", str(count), "--timeout", str(timeout)],
                         capture_output=True, text=True).stdout
    return out


def logs(run):
    text = ""
    for path in sorted(glob.glob(f"logs/{run}_*.log")):
        with open(path) as f:
            text += f.read()
    return text


def check(name, ok, detail=""):
    results.append((name, ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


def scenario(cfg, run, serve):
    for old in glob.glob(f"logs/{run}_*.log"):
        os.remove(old)
    return run_network.start(cfg, run, serve, quiet=True)


# 1. Multihop: 20 probes each way on the upper path, traced through every router
procs = scenario("configs/upper.json", "t1", ["H2"])
out = probe("H1", "configs/upper.json", "H2", "t1")
run_network.stop(procs)
check("1a multihop H1->H2, 20/20 answered", "20/20 probes answered" in out, out.strip().splitlines()[-2])
text = logs("t1")
trace = all(f"dev={r} event=forward id=1 type=PROBE" in text for r in ("RA", "RB", "RD"))
check("1b probe 1 traced through RA, RB, RD", trace)
procs = scenario("configs/upper.json", "t1b", ["H1"])
out = probe("H2", "configs/upper.json", "H1", "t1b")
run_network.stop(procs)
check("1c multihop H2->H1, 20/20 answered", "20/20 probes answered" in out)

# 2. Configurable paths: lower path goes through RC, never RB
procs = scenario("configs/lower.json", "t2", ["H2"])
out = probe("H1", "configs/lower.json", "H2", "t2", count=5)
run_network.stop(procs)
text = logs("t2")
check("2 lower path uses RC and not RB",
      "5/5 probes answered" in out and "dev=RC event=forward" in text and "dev=RB event=forward" not in text)

# 3. Hop limit: a forwarding loop is ended by the hop limit
procs = scenario("configs/loop.json", "t3", ["H2"])
out = probe("H1", "configs/loop.json", "H2", "t3", count=1)
run_network.stop(procs)
check("3 loop discarded by hop limit", "hop-limit" in logs("t3") and "1 timeouts" in out)

# 4. Error handling: unknown destination, bad packet, missing response
procs = scenario("configs/upper.json", "t4", [])          # no echo server on purpose
out_unknown = probe("H1", "configs/upper.json", "H9", "t4", count=1)
import socket  # noqa: E402
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.sendto(b"this is not a packet", ("127.0.0.1", 10011))
time.sleep(0.3)
out_missing = probe("H1", "configs/upper.json", "H2", "t4", count=1)
alive = all(p.poll() is None for p in procs)
run_network.stop(procs)
text = logs("t4")
check("4a unknown destination dropped and logged", "no-route" in text and "1 timeouts" in out_unknown)
check("4b bad packet logged, router keeps running", "bad-packet" in text and alive)
check("4c missing response ends in a timeout", "1 timeouts" in out_missing and "event=timeout" in text)

# 5. Loss and delay: 5% loss + 20 ms each way on RA-RB (seed 42)
procs = scenario("configs/upper_loss5.json", "t5", ["H2"])
out = probe("H1", "configs/upper_loss5.json", "H2", "t5", count=40, timeout=0.5)
run_network.stop(procs)
text = logs("t5")
line = [l for l in out.splitlines() if "probes answered" in l][0]
rtt = float(line.split("RTT mean ")[1].split(" ms")[0])   # 20 ms each way -> at least 40 ms
check("5 injected loss and delay show up in logs and RTT",
      "loss" in text and "timeouts" in line and 40 <= rtt < 100, line)

print(f"\n{sum(ok for _, ok in results)}/{len(results)} checks passed")
