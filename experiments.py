"""Repeated experiments for the final report (handout section 6.2 and Track B).

    python experiments.py            # both experiments, about 3 minutes
    python experiments.py baseline   # core baseline only
    python experiments.py trackb     # best-effort vs stop-and-wait only

Every condition is run 3 times with its own recorded seed. The configs used are
written to configs/exp/, raw per-run rows to results/exp/*.csv, raw logs
and per-run files to results/exp/raw/, and the
summary tables (mean and standard deviation) to results/exp/*_summary.csv.
Failed runs are kept in the tables, never thrown away.

Baseline (core): 20 PROBEs per run on the upper path, injected loss and delay on
the RA-RB link pair (both directions), response timeout 1.0 s, 50 ms between probes.
Conditions: delay 10 ms or 40 ms each way x loss 0% or 5% each way.

Track B: 100 DATA messages per run, H1 -> H2 on the upper path, 20 ms delay each
way on RA-RB, loss 0% or 5% each way on RA-RB. Both senders wait at least 5 ms
between sends (max 200 messages/s). Stop-and-wait: timeout 0.5 s, retry limit 8.
Best-effort: messages are counted at H2 up to a fixed 2 s observation timeout
after the last send.
"""
import copy
import csv
import glob
import json
import os
import shutil
import statistics
import subprocess
import sys
import time

import run_network

PY = sys.executable
REPS = 3
SEEDS = [101, 202, 303]
OUT = "results/exp"
PROBES, PROBE_TIMEOUT = 20, 1.0
MESSAGES, SAW_TIMEOUT, SAW_RETRIES, OBSERVE = 100, 0.5, 8, 2.0


def make_config(name, loss, delay_ms, seed):
    cfg = copy.deepcopy(json.load(open("configs/upper.json")))
    cfg["description"] = (f"Experiment config: upper path, {loss:.0%} loss and {delay_ms} ms "
                          f"delay each way on the RA-RB link pair, seed {seed}.")
    cfg["seed"] = seed
    cfg["links"] = [{"from": "RA", "to": "RB", "loss": loss, "delay_ms": delay_ms},
                    {"from": "RB", "to": "RA", "loss": loss, "delay_ms": delay_ms}]
    os.makedirs("configs/exp", exist_ok=True)
    path = f"configs/exp/{name}.json"
    with open(path, "w") as f:
        json.dump(cfg, f, indent=2)
    return path


def clean(run):
    for old in glob.glob(f"logs/{run}_*.log") + glob.glob(f"results/{run}_*"):
        os.remove(old)


def loss_drops(run):
    """Number of packets dropped by injected random loss, from the routers' logs."""
    lines = [l for p in glob.glob(f"logs/{run}_*.log") for l in open(p)]
    return sum("event=drop" in l and l.rstrip().endswith(" loss") for l in lines)


def archive(run):
    """Keep this run's raw logs and result files in results/exp/raw/ for the repository."""
    os.makedirs(f"{OUT}/raw", exist_ok=True)
    for path in glob.glob(f"logs/{run}_*.log") + glob.glob(f"results/{run}_*"):
        shutil.copy(path, f"{OUT}/raw/")


def write(name, rows):
    os.makedirs(OUT, exist_ok=True)
    with open(f"{OUT}/{name}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def summarize(name, rows, keys, metrics):
    out = []
    for cond in dict.fromkeys(tuple(r[k] for k in keys) for r in rows):
        group = [r for r in rows if tuple(r[k] for k in keys) == cond]
        line = dict(zip(keys, cond))
        line["runs"] = len(group)
        for m in metrics:
            vals = [float(r[m]) for r in group if r[m] not in ("", None)]
            line[f"{m}_mean"] = round(statistics.mean(vals), 4) if vals else ""
            line[f"{m}_sd"] = round(statistics.stdev(vals), 4) if len(vals) > 1 else ""
            line[f"{m}_min"] = round(min(vals), 4) if vals else ""
            line[f"{m}_max"] = round(max(vals), 4) if vals else ""
        out.append(line)
    write(f"{name}_summary", out)
    return out


def baseline():
    rows = []
    for delay in (10, 40):
        for loss in (0.0, 0.05):
            for rep, seed in enumerate(SEEDS, 1):
                run = f"base_d{delay}_l{int(loss * 100)}_r{rep}"
                cfg = make_config(run, loss, delay, seed)
                clean(run)
                procs = run_network.start(cfg, run, ["H2"], quiet=True)
                subprocess.run([PY, "host.py", "H1", cfg, "--probe", "H2", "--run", run,
                                "--count", str(PROBES), "--timeout", str(PROBE_TIMEOUT)],
                               stdout=subprocess.DEVNULL)
                run_network.stop(procs)
                with open(f"results/{run}_H1_to_H2.csv") as f:
                    probes = list(csv.DictReader(f))
                archive(run)
                rtts = [float(p["rtt_ms"]) for p in probes if p["ok"] == "True"]
                rows.append({"delay_ms": delay, "loss": loss, "rep": rep, "seed": seed, "run": run,
                             "probes": len(probes), "answered": len(rtts),
                             "success_ratio": round(len(rtts) / len(probes), 4),
                             "timeouts": len(probes) - len(rtts),
                             "rtt_mean_ms": round(statistics.mean(rtts), 3) if rtts else "",
                             "rtt_min_ms": min(rtts) if rtts else "",
                             "rtt_max_ms": max(rtts) if rtts else "",
                             "injected_loss_drops": loss_drops(run)})
                print(f"baseline {run}: {len(rtts)}/{len(probes)} answered, "
                      f"RTT mean {rows[-1]['rtt_mean_ms']} ms", flush=True)
    write("baseline", rows)
    return summarize("baseline", rows, ["delay_ms", "loss"],
                     ["success_ratio", "timeouts", "rtt_mean_ms"])


def trackb():
    rows = []
    for loss in (0.0, 0.05):
        for mode in ("best", "saw"):
            for rep, seed in enumerate(SEEDS, 1):
                run = f"tb_{mode}_l{int(loss * 100)}_r{rep}"
                cfg = make_config(run, loss, 20, seed)
                clean(run)
                procs = run_network.start(cfg, run, ["H2"], quiet=True)
                cmd = [PY, "host.py", "H1", cfg, "--send", "H2", "--mode", mode, "--run", run,
                       "--count", str(MESSAGES)]
                if mode == "saw":
                    cmd += ["--timeout", str(SAW_TIMEOUT), "--retries", str(SAW_RETRIES)]
                subprocess.run(cmd, stdout=subprocess.DEVNULL)
                time.sleep(OBSERVE)          # fixed observation timeout, same for both modes
                run_network.stop(procs)
                with open(f"results/{run}_H1_to_H2_send.json") as f:
                    s = json.load(f)
                delivered = []
                path = f"results/{run}_H2_delivered.csv"
                if os.path.exists(path):
                    with open(path) as f:
                        delivered = [line.strip().split(",") for line in f if line.strip()]
                archive(run)
                ids = [int(d[1]) for d in delivered]
                last = max(float(d[2]) for d in delivered) if delivered else None
                rows.append({
                    "mode": mode, "loss": loss, "rep": rep, "seed": seed, "run": run,
                    "messages": MESSAGES, "unique_delivered": len(set(ids)),
                    "delivered_ratio": round(len(set(ids)) / MESSAGES, 4),
                    "complete_in_order": ids == list(range(1, MESSAGES + 1)),
                    "transmissions": s["transmissions"], "retransmissions": s["retransmissions"],
                    "time_to_last_delivery_s": round(last - s["start_monotonic"], 3) if last else "",
                    "status": s["status"], "injected_loss_drops": loss_drops(run)})
                r = rows[-1]
                print(f"trackb {run}: {r['unique_delivered']}/{MESSAGES} delivered, "
                      f"{r['retransmissions']} resends, {r['time_to_last_delivery_s']} s", flush=True)
    write("trackb", rows)
    return summarize("trackb", rows, ["mode", "loss"],
                     ["delivered_ratio", "retransmissions", "time_to_last_delivery_s"])


if __name__ == "__main__":
    which = sys.argv[1:] or ["baseline", "trackb"]
    if "baseline" in which:
        baseline()
    if "trackb" in which:
        trackb()
