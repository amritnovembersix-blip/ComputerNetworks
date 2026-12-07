# Mini Internet (Group 4: Amrit Kalash, Atticus Young, Tori Willis)

Python 3, standard library only.

**Network:** H1 - RA - (RB or RC) - RD - H2, all on localhost UDP. The layout is in `configs/` (`upper.json` goes through RB, `lower.json` through RC).

**Run it**

Terminal 1 (routers + H2 answering):
```
python run_network.py configs/upper.json --serve H2
```
Terminal 2 (H1 sends 20 probes):
```
python host.py H1 configs/upper.json --probe H2 --count 20
```

**Stop-and-wait vs best-effort** (Terminal 1 as above, with a config like `configs/upper_loss5.json`):
```
python host.py H1 configs/upper_loss5.json --send H2 --mode best --count 40 --run best5
python host.py H1 configs/upper_loss5.json --send H2 --mode saw --count 40 --timeout 0.5 --run saw5
```
H2's terminal shows how many different messages arrived for each run.

**Stop-and-wait with a receiver that stops on its own** (H2 receives 20 messages, then lingers 5 s for resends):
```
python run_network.py configs/upper.json                      # routers only
python host.py H2 configs/upper.json --count 20 --linger 5    # receiver
python host.py H1 configs/upper.json --send H2 --mode saw --count 20 --timeout 0.5 --retries 8
```
With `--retries 8` an unreachable destination ends in `FAILED` after 8 resends instead of waiting forever. Sender and receiver states are documented in `docs/stop_and_wait.md`.

**Demo wizard:** `python demo.py` runs every demo in one terminal, one Enter at a time.

**Test it:**
```
python tests/core_tests.py      # core acceptance scenarios (9 checks)
python tests/trackb_tests.py    # Track B: no loss, dropped DATA, dropped final ACK, unreachable (5 checks)
```

**Experiments and figures** (about 3 minutes; Python 3.10+, plus matplotlib for plots only):
```
python experiments.py           # 3 runs x 4 baseline conditions, 3 runs x 4 Track B conditions
pip install matplotlib
python plots.py                 # figures/baseline.png, figures/trackb.png
```
The configs used are saved in `configs/exp/`, per-run rows in `results/exp/baseline.csv` and `results/exp/trackb.csv`, and mean/SD/min/max in `results/exp/*_summary.csv`.

Logs go to `logs/`, probe results to `results/`.
