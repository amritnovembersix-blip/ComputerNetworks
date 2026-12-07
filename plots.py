"""Draw the report figures from results/exp/*.csv (run experiments.py first).

    python plots.py        -> figures/baseline.png, figures/trackb.png
"""
import csv
import os
import statistics

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, ORANGE = "#257de0", "#f47230"          # categorical slots 1 and 2
INK, INK2, GRID = "#1f1f1f", "#5f5f5f", "#e6e6e6"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.titlesize": 10, "axes.titleweight": "bold"})


def rows(name):
    with open(f"results/exp/{name}.csv") as f:
        return list(csv.DictReader(f))


def stat(group, key):
    vals = [float(r[key]) for r in group if r[key] != ""]
    return statistics.mean(vals), min(vals), max(vals)


def bars(ax, groups, series, colors, labels, key, fmt, scale=1.0):
    """Grouped bars: mean, with a min-max range whisker over the 3 runs."""
    width = 0.36
    for s, (name, color, label) in enumerate(zip(series, colors, labels)):
        for g, group in enumerate(groups):
            mean, lo, hi = (v * scale for v in stat(group[name], key))
            x = g + (s - 0.5) * (width + 0.03)
            ax.bar(x, mean, width, color=color, label=label if g == 0 else None, zorder=2)
            ax.errorbar(x, mean, yerr=[[mean - lo], [hi - mean]], color=INK, capsize=3,
                        lw=1, zorder=3)
            ax.text(x, hi, fmt.format(mean), ha="center", va="bottom", fontsize=8, color=INK,
                    zorder=4)
    ax.grid(axis="y", color=GRID, zorder=0)


def baseline():
    data = rows("baseline")
    groups = [{loss: [r for r in data if r["delay_ms"] == d and r["loss"] == loss]
               for loss in ("0.0", "0.05")} for d in ("10", "40")]
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.8))
    bars(a, groups, ["0.0", "0.05"], [BLUE, ORANGE], ["0% loss", "5% loss"], "rtt_mean_ms",
         "{:.1f}")
    a.set_title("Round-trip time (successful probes)")
    a.set_ylabel("RTT (ms)")
    bars(b, groups, ["0.0", "0.05"], [BLUE, ORANGE], ["0% loss", "5% loss"], "success_ratio",
         "{:.0f}%", 100)
    b.set_title("Probes answered")
    b.set_ylabel("Answered (%)")
    b.set_ylim(0, 115)
    for ax in (a, b):
        ax.set_xticks([0, 1], ["10 ms delay\neach way", "40 ms delay\neach way"])
    fig.legend(*a.get_legend_handles_labels(), frameon=False, loc="upper center", ncol=2)
    fig.suptitle("Core baseline: 20 probes per run, 3 runs per condition (bar = mean, "
                 "whisker = min-max)", fontsize=8, color=INK2, y=0.02, va="bottom")
    fig.tight_layout(rect=(0, 0.05, 1, 0.92))
    fig.savefig("figures/baseline.png", dpi=200)


def trackb():
    data = rows("trackb")
    groups = [{m: [r for r in data if r["mode"] == m and r["loss"] == loss]
               for m in ("best", "saw")} for loss in ("0.0", "0.05")]
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.8))
    labels = ["Best-effort", "Stop-and-wait"]
    bars(a, groups, ["best", "saw"], [BLUE, ORANGE], labels, "delivered_ratio", "{:.0f}%", 100)
    a.set_title("Unique messages delivered")
    a.set_ylabel("Delivered (%)")
    a.set_ylim(0, 115)
    bars(b, groups, ["best", "saw"], [BLUE, ORANGE], labels, "time_to_last_delivery_s",
         "{:.2f} s")
    b.set_title("Time to last delivery")
    b.set_ylabel("Seconds")
    for ax in (a, b):
        ax.set_xticks([0, 1], ["0% loss", "5% loss"])
    fig.legend(*a.get_legend_handles_labels(), frameon=False, loc="upper center", ncol=2)
    fig.suptitle("Track B: 100 messages per run over RA-RB (20 ms each way), 3 runs per "
                 "condition (bar = mean, whisker = min-max)", fontsize=8, color=INK2, y=0.02,
                 va="bottom")
    fig.tight_layout(rect=(0, 0.05, 1, 0.92))
    fig.savefig("figures/trackb.png", dpi=200)


if __name__ == "__main__":
    os.makedirs("figures", exist_ok=True)
    baseline()
    trackb()
    print("wrote figures/baseline.png and figures/trackb.png")
