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

**Demo wizard:** `python demo.py` runs every demo in one terminal, one Enter at a time.

**Test it:** `python tests/core_tests.py`

Logs go to `logs/`, probe results to `results/`.
