"""Track B (stop-and-wait) acceptance tests from handout section 4.2. Prints PASS/FAIL.

    python tests/trackb_tests.py

1. No loss: 20 messages delivered once each, in order 1..20.
2. One data message dropped on purpose (DATA #5 on RA->RB): resent once, delivered once.
3. The final message's ACK dropped on purpose (ACK #20 on RB->RA): the sender resends #20,
   the lingering receiver sees a duplicate, ACKs it again, and both sides finish.
4. Unreachable destination (RA-RB link at 100% loss): the sender reports FAILED after its
   retry limit, in bounded time, instead of waiting forever.
Takes about 30 seconds.
"""
import glob
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
import run_network  # noqa: E402

PY = sys.executable
N, TIMEOUT, RETRIES, LINGER = 20, 0.5, 8, 3.0
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""), flush=True)


def clean(run):
    for old in glob.glob(f"logs/{run}_*.log") + glob.glob(f"results/{run}_*"):
        os.remove(old)


def transfer(cfg, run, receiver=True):
    """Start routers (+ H2 receiving N messages, then lingering), run the H1 sender."""
    clean(run)
    procs = run_network.start(cfg, run, [], quiet=True)
    rx = None
    if receiver:
        rx = subprocess.Popen([PY, "host.py", "H2", cfg, "--run", run, "--count", str(N),
                               "--linger", str(LINGER)], stdout=subprocess.DEVNULL)
        time.sleep(0.3)
    t0 = time.monotonic()
    tx = subprocess.run([PY, "host.py", "H1", cfg, "--send", "H2", "--mode", "saw", "--run", run,
                         "--count", str(N), "--timeout", str(TIMEOUT), "--retries", str(RETRIES)],
                        capture_output=True, text=True)
    wall = time.monotonic() - t0
    rx_exit = None
    if rx:
        try:
            rx_exit = rx.wait(timeout=LINGER + 5)     # the receiver must stop on its own
        except subprocess.TimeoutExpired:
            rx.kill()
    run_network.stop(procs)
    with open(f"results/{run}_H1_to_H2_send.json") as f:
        summary = json.load(f)
    delivered = []
    path = f"results/{run}_H2_delivered.csv"
    if os.path.exists(path):
        with open(path) as f:
            delivered = [int(line.split(",")[1]) for line in f if line.strip()]
    text = "".join(open(p).read() for p in sorted(glob.glob(f"logs/{run}_*.log")))
    return tx.returncode, summary, delivered, text, wall, rx_exit


# 1. No loss
code, s, d, text, _, rx_exit = transfer("configs/upper.json", "b1")
check("1 no loss: 20/20 delivered once, in order, no resends",
      code == 0 and d == list(range(1, N + 1)) and s["retransmissions"] == 0,
      f"delivered {len(d)}, resends {s['retransmissions']}")
check("1b receiver stops by itself after its linger", rx_exit == 0)

# 2. One data message dropped
code, s, d, text, _, _ = transfer("configs/trackb_drop_data.json", "b2")
check("2 dropped DATA #5 is resent and delivered once",
      code == 0 and d == list(range(1, N + 1)) and s["retransmissions"] == 1
      and "event=drop id=5 type=DATA" in text and "forced" in text
      and "event=retransmit id=5 type=DATA" in text,
      f"delivered {len(d)}, resends {s['retransmissions']}")

# 3. Final ACK dropped
code, s, d, text, _, rx_exit = transfer("configs/trackb_drop_ack.json", "b3")
check("3 dropped final ACK #20: sender resends #20, receiver re-ACKs the duplicate, both finish",
      code == 0 and s["status"] == "DONE" and d == list(range(1, N + 1))
      and s["retransmissions"] == 1 and "event=drop id=20 type=ACK" in text
      and "dev=H2 event=duplicate id=20" in text and rx_exit == 0,
      f"delivered {len(d)}, resends {s['retransmissions']}, receiver exit {rx_exit}")

# 4. Unreachable destination
code, s, d, text, wall, _ = transfer("configs/trackb_unreachable.json", "b4", receiver=False)
limit = TIMEOUT * (RETRIES + 1) + 2
check("4 unreachable destination: FAILED after the retry limit, in bounded time",
      code == 1 and s["status"] == "FAILED" and s["retransmissions"] == RETRIES
      and "event=fail" in text and wall < limit,
      f"{RETRIES} resends, gave up after {wall:.1f} s (limit {limit:.1f} s)")

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
