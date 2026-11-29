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

**Test it:** `python tests/core_tests.py`

Logs go to `logs/`, probe results to `results/`.
