# Freeze Budget

**Which forecast wins when a market feed stalls?**

Two forecasters predict the bid–ask midpoint direction over four half-second intervals. **Early** stops reading the order book 500 ms before **Ordinary**.

Against each clock’s own three alternatives, Early had lower worst-case regret on **152 of 152** instrument-days. Against the same six alternatives, Early won **once**. Changing only the benchmark reversed 151 rankings.

[Paper](paper/manuscript.pdf) · [Paired experiment](docs/LEAD-RESULTS.md) · [C++20 implementation](src/ticket.hpp) · [Reproduction guide](docs/CHECKS.md)

![Winner on each of 76 Bybit dates for BTC and ETH. Early wins 152 comparisons against separate benchmarks, 147 against the early three, and one against either the ordinary three or all six.](figures/clocks.png)

*BTCUSDT and ETHUSDT share the same 76 dates, October 1 through December 15, 2026. ETH on November 8 is the lone Early win against all six.* [Chart code](figures/gen_fig_clocks.py) · [Vector figure](figures/clocks.pdf)

## Reproduce the reversal

Run from the repository root with Python 3.10+. The check works offline with the standard library.

~~~sh
python -B -S verify_cross.py
~~~

The [Python checker](verify_cross.py) recalculates losses and solves for the worst outage schedule using integer arithmetic. It verifies **912 schedules per instrument**. Compare the `own` and `union` rows.

| Benchmark | BTC early wins | ETH early wins |
|---|---:|---:|
| `own` · each clock’s three | 76 | 76 |
| `early` · Early’s three for both | 73 | 74 |
| `ordinary` · Ordinary’s three for both | 0 | 1 |
| `union` · all six for both | 0 | 1 |

**Try one day.** After cloning, open [lead.html](lead.html) locally and select ETH on October 29. Switch from each clock’s own experts to the same six. Early’s regret minus Ordinary’s jumps from **−0.26109** to **+0.10637**. Inspect the nine outages beneath the plot.

## What changed the winner?

In each half hour, nine simulated two-second outages hide 36 predictions. A healthy update must separate consecutive outages. Loss is half the squared distance between the three probabilities (up, flat, down) and the one-hot outcome.

Choose a legal schedule and **one competitor for all 36 misses** to maximize the forecast’s mean excess loss. That maximum is worst-case regret. Each clock supplies three competitors. One repeats a prediction, one uses recent direction frequencies and one predicts each horizon separately.

On October 29, even the most favorable legal schedule gave Early an ETH loss advantage of just **0.08335**. How could its regret advantage reach **0.26109**?

> With a shared benchmark, take the schedule and competitor that maximize Ordinary’s regret. Early can use that same pair. Subtracting the two excess losses on that schedule cancels the competitor, giving a lower bound. Swap the clocks for the upper bound.

The [bound](docs/LEAD-BOUND.md) rules out the apparent gain under **any shared benchmark** on 29 BTC dates and 59 ETH dates. The six-expert comparison was a follow-up on known dates. Some experts saw a newer book, so the reversal cannot establish what 500 ms would be worth live.

## Bounding loss before the outcomes arrive

The publisher keeps receiving updates while the subscriber is stalled. The [Ticket algorithm](src/ticket.cpp) moves from a fitted blend called **Average** toward a rolling proposal, limiting extra loss to 0.0001 per miss on average across any nine legal outages.

- **State.** A five-slot ring tracks the maximum reserve-adjusted excess loss over rounded Average for up to eight compatible earlier outages. At each decision, the algorithm reserves enough for the worst possible unseen labels. [Invariant and proof](docs/TICKET-PROOF.md) · [Delayed labels](docs/LATE-PROOF.md)
- **Cost.** The 1,280-byte account took **110 ns median and 131 ns p99** per update on a Ryzen 7 9800X3D under WSL2. The [benchmark](scripts/bench_ticket.cpp) times the account with inputs ready. Forecasting and transport are outside the timer. [Raw measurements](results/ticket/stream.json)

**Decision — keep Average.** In the [separate ETH test](docs/TICKET-RESULTS.md), Ticket with reserve 49 improved regret on 74 of 76 dates. Its mean gain of 0.0001244 had a paired 95% seven-day block interval of [0.0001134, 0.0001354]. The lower endpoint had to exceed 0.005. A [hindsight bound](docs/CEILING-RESULTS.md) shows why tuning alone cannot reach that target under the stronger per-start constraint with fixed endpoints.

The 33 offline checks cover **1,093,184** paired decisions and the [warm-up replay](docs/WARMUP.md), which retained all 151 reversals.

~~~sh
python -B -S verify_all.py --exact --jobs 4
~~~

For the [native tests](tests/test_ticket_native.cpp), use Linux, Make, GCC or Clang with C++20 and 128-bit integers, and `python` on your path. `make test-ticket` checks 64,746 decisions across six instrument-days at three reserve settings. [Setup and raw-data reconstruction](docs/CHECKS.md)

## Other results worth checking

| Question | Where to look |
|---|---|
| Can losses get worse while breaches get rarer? | [Hold every outage probability fixed](docs/DEPENDENCE-RESULTS.md) and [change which outages occur together](docs/BREACH-RESULTS.md). |
| Does a larger table of equally likely schedules help? | [2,432 exact optima](docs/RESOLUTION-RESULTS.md), [reversals at arbitrarily large widths](docs/WIDTH-LIMIT.md) and [seven open cases with unrestricted weights](docs/REWEIGHT-RESULTS.md). |
| Can a rounding error change a policy with identical labels? | [Trace two tree decisions](docs/MIDPOINT-RESULTS.md) and [price the compromise](docs/COMMON-RESULTS.md). |

[Study guide](docs/STUDIES.md) · [Prior work](docs/RELATED.md) · [Technical questions](docs/DEFENSE.md) · [Independent implementation challenge](review/README.md)

## Evidence and authorship

The [data inventory](docs/DATA.md) separates the early Deribit study from the Binance and Bybit work. You can replay the results from forecasts, direction labels and schedules. Fourteen selected bid–ask pairs let you check the [rounding failures](docs/MIDPOINT-RESULTS.md) by hand. Raw feeds stay outside the repository. The outages are constructed stress tests on historical quotes. No trading returns or live latency advantage are established.

Codex generated the implementation, experiments and analysis at the owner’s request. Design records are local. There is no independent registration timestamp or external peer review. The owner exercise remains open.
