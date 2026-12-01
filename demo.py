"""Demo wizard: runs each demo in one terminal, one step at a time.

    py demo.py        (or: python demo.py)

Pick a demo by number, or "a" to run them all in order. Each demo starts the
routers (and H2), runs H1's command, then stops the network again.
"""
import subprocess
import sys
import time

import run_network

DEMOS = [
    ("Upper path", "configs/upper.json",
     "H1 sends 20 probes to H2 through RA, RB, RD.",
     [["--probe", "H2", "--count", "20"]]),
    ("Lower path", "configs/lower.json",
     "Same probes, but the config sends them through RC instead of RB.",
     [["--probe", "H2", "--count", "5"]]),
    ("Loop and hop limit", "configs/loop.json",
     "RA and RB send H2's packets back and forth. The hop limit ends the loop.",
     [["--probe", "H2", "--count", "1"]]),
    ("5% loss", "configs/upper_loss5.json",
     "5% loss and 20 ms delay on the RA-RB link. Watch for drops and timeouts.",
     [["--probe", "H2", "--count", "20"]]),
    ("Best-effort vs stop-and-wait", "configs/upper_loss5.json",
     "40 messages each over the 5% loss link. Watch H2's count for each run.",
     [["--send", "H2", "--mode", "best", "--count", "40", "--run", "best5"],
      ["--send", "H2", "--mode", "saw", "--count", "40", "--timeout", "0.5", "--run", "saw5"]]),
]


def pause(msg="Press Enter to continue..."):
    input(f"\n{msg}")


def run_demo(number):
    title, cfg, about, commands = DEMOS[number - 1]
    print(f"\n{'=' * 60}\nDemo {number}: {title}\n{about}\nConfig: {cfg}\n{'=' * 60}")
    pause("Press Enter to start the network...")
    procs = run_network.start(cfg, f"demo{number}", ["H2"])
    try:
        for args in commands:
            line = " ".join(["host.py", "H1", cfg] + args)
            pause(f"Press Enter to run: {line}")
            subprocess.run([sys.executable, "host.py", "H1", cfg] + args)
            time.sleep(1)  # let the last messages print
    finally:
        run_network.stop(procs)
        time.sleep(0.5)  # free the ports before the next demo
    print(f"\nDemo {number} done, network stopped.")


def main():
    while True:
        print("\nDemos:")
        for i, (title, *_) in enumerate(DEMOS, 1):
            print(f"  {i}. {title}")
        choice = input("Pick a number, a for all, q to quit: ").strip().lower()
        if choice == "q":
            break
        if choice == "a":
            for i in range(1, len(DEMOS) + 1):
                run_demo(i)
        elif choice.isdigit() and 1 <= int(choice) <= len(DEMOS):
            run_demo(int(choice))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
