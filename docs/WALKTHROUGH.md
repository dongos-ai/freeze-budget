# Two-minute walkthrough

**0:00–0:25** Run `python demo.py`. Two outages of identical length can have very different costs. A greedy scheduler takes the large central value and blocks two smaller values that sum to more. Ask the reviewer to find the best compatible pair, then show the certificate.

**0:25–0:55** Show the [timeline](METHOD.md). A service sends probabilities for the next price move and for several later horizons. Four consecutive updates are missing. The client can carry, use the recent event rates, or choose the older prediction for the right horizon. The client only knows how long it has been waiting.

**0:55–1:30** Open [the figure](../results/figure.svg). First explain the difference between regret against a fixed fallback and raw error. At 1% the robust blend reduces worst regret on 26 of 32 dates. At 5% the ranking reverses. Show the failed September sample in [quality.csv](../results/quality.csv).

**1:30–2:00** Open [the solver](../src/slots.cpp) and [the checker](../src/slots.py). A feasible schedule is a lower bound and an unconstrained price calculation gives an upper bound. Agreement is stronger evidence than two programs producing similar numbers. State that this is an offline stress test with simulated publication stalls.

## Questions to defend

1. Why does alternating the union of two schedules prove concavity? Give a counterexample for variable-length intervals.
2. Why does a single fixed comparator commute with the maximum over placements? How would a comparator switching at each outage change the objective?
3. Why use the collector's clock? Which kinds of latency does that choice conceal?
4. Why can minimizing regret worsen the worst raw loss? Point to the measured example. What does the pressure trigger tell you that the oracle cannot?
5. Which computations account for the benchmark speedup? Which memory allocation and language boundary costs remain? Would you use the same algorithm for K=1?

## Independent exercise

On paper, derive a counterexample to the concavity argument when a schedule may choose outages of different lengths. Then implement your own small exhaustive oracle without reading the included enumeration test. Compare it against the fixed-duration solver on at least 100 random tapes. Keep your first failing case.

## Attribution and possible résumé wording

Codex generated the implementation, tests, experiment designs, analysis and documentation, and ran the experiments locally. The owner requested the projects. No independent owner implementation, external review, publication or deployment is claimed.

Use only after reproducing and understanding the work. Suggested wording for an AI-assisted project:

> Reproduced and analyzed an AI-assisted C++/Python study of stale market forecasts on 32 held-out BTC dates. The exact outage scheduler ran 11.4× faster than cardinality DP at the paired median and exposed a reversal between 1% and 5% missed-update stress.

Before using that line, personally rerun the study, follow the LP bounds and timing harness, explain the quality amendment, and be able to reproduce a witness and distinguish regret from return.
