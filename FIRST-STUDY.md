# Freeze Budget

**When a price forecast goes stale, what should the subscriber display?**

On 32 held-out BTC dates, a fallback optimized against badly timed stalls reduced worst-case regret **9.3%** versus fitting for average loss. It won on 26 dates with 1% of scheduled updates missing. At 5%, the ranking reversed. This is a controlled stress test on recorded quotes. It does not establish a trading return, real-world outage rate or optimal live policy.

Open [the interactive viewer](index.html) locally to inspect each date and try the outage solver. Run `python demo.py` offline with Python 3.10+ to solve a tiny counterexample and recompute the headline difference from daily results. Use `bash reproduce.sh` after setup for the full two-instrument study.

![Regret differences for three outage budgets and the daily 1% comparison](results/figure.svg)

[Read the report](docs/REPORT.md) · [Optimization proof](docs/METHOD.md) · [CPU deadlines](docs/SERVICE.md) · [Verification](docs/VERIFICATION.md) · [Interview walkthrough](docs/WALKTHROUGH.md)

## What you can check

- [C++20 receipt-clock replay](src/grid.cpp) processes historical quote updates. [Python reference](src/quotes.py) checks real prefixes and tests boundaries, ties and invalid data.
- [C++20 outage scheduler](src/slots.cpp) chooses exactly K separated failures and returns the starts, a price and a matching bound. [Independent verifier](src/slots.py) checks the witness in linear time. Measured paired median speedup **11.37×** against the included cardinality DP on one full-day instance.
- [Policy trainer](src/policy.py) uses this optimizer inside a cutting-plane loop to fit a convex blend over four forecast ages. [The tests](tests/) compare against exhaustive enumeration and check gradients, information timing and score arithmetic.
- [Second-instrument test](results/eth/summary.json) refits on ETH. Training at 5% helped at 5%, but the BTC reversal itself was inconclusive on ETH.
- [Native forecast timing](src/forest.cpp) measures three ways of releasing the same five forecasts. Over 2,072,136 requests per mode, exposing the current forecast first reduced its median availability time from 7.84 to 1.96 µs. An [unexpected reversal](docs/SERVICE.md) shows why giving the model more time need not improve its loss.

## Reproduce

Run `python verify.py` to cross-check the public tables with only the Python standard library. For the complete market replay, the tested environment was Ubuntu 24.04 in WSL2 with Python 3.12.3, GCC 13.3, GNU Make, gzip and uv. From the repository root, with those system tools installed, run

```bash
uv venv --python 3.12 .venv
uv pip sync --python .venv/bin/python requirements.txt
source .venv/bin/activate
make test
bash reproduce.sh
```

No API key. The full study downloads the public monthly samples described in [DATA.md](docs/DATA.md). Allow about 10 GB of free space. Set `FREEZE_CACHE` to reuse an existing input cache, `FREEZE_OUT` to change the rerun output location or `WITH_ETH=0` for BTC alone. Default output is `rerun/`. Source files are verified on their uncompressed bytes. Runtimes vary. Exact deterministic checks are expected on the pinned machine, and arithmetic, library or compiler changes can produce different results elsewhere. Scripts stop on coverage or checksum discrepancies.

By default, the script measures the CPU release experiment on your host. The resulting [deadline curve](results/deadline.svg) will vary. Set `RETIME=0` to reuse the archived service measurements, recompute fixed-stage losses and check the exact decomposition and viewer. The paired solver benchmark always runs.

The [original protocol](docs/PROTOCOL.md) stopped on a missing-data check. The [amended analysis](docs/AMENDMENT.md) keeps that failure visible. Both protocols were frozen locally, with no public preregistration. [AI assistance and ownership](docs/WALKTHROUGH.md#attribution-and-possible-résumé-wording) are documented.
