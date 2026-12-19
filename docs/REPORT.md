# The cost of missing the same 1%

## Result

For a service that publishes a probability forecast every half second, we simulated exactly 432 two-second publication stalls per day. That is 1,728 misses per 24-hour grid. The primary measure is the largest average excess loss **per missed forecast** against whichever of three fixed fallbacks is best on the same schedule. The scheduler is allowed hindsight. Smaller values mean less exposure to bad placement.

On the 32 qualifying BTC dates, a blend fitted to this criterion reduced worst regret from **0.151954 to 0.137808**, a **9.3%** relative reduction. The paired difference was 0.014145, with a three-month moving-block 95% interval of [0.009376, 0.019081]. Under randomized placement the robust blend's mean loss was 0.000120 lower, interval [−0.000183, −0.000060] for robust minus average. Both amended decision thresholds passed. A mean advantage of this size on 1% of decisions amounts to only about 0.0000012 over all scheduled forecasts.

![Regret reduction by budget and date](../results/figure.svg)

## Experiment

The [protocol](PROTOCOL.md) preceded test acquisition. [One day failed](AMENDMENT.md) before test scoring. We retained it for a sensitivity check and ran the amended main comparison on 32 separate first-of-month dates from January 2024 to August 2026. Each day counts once. The 64,010,237 quote updates on those dates are inputs, not independent observations.

Fresh half-Brier losses were 0.086093 for the logistic imbalance model, 0.070941 for recent class rates and 0.066603 for the boosted model. The five-model bundle is more expensive than simply caching a probability vector. Our model assumes it is computed in advance. We did not measure a production inference deadline. For forecast details and a proof of the outage optimizer see [METHOD.md](METHOD.md).

| Fallback | Worst regret ↓ | Random loss ↓ | Pressure loss ↓ | Worst raw increase vs fresh ↓ |
|---|---:|---:|---:|---:|
| Hold the last score | .524408 | .078372 | .128040 | .502768 |
| Trailing class rates | .269491 | .071391 | .095379 | .356580 |
| Horizon-matched model | .166113 | .071718 | .098180 | .316589 |
| Equal weights | .147441 | .071175 | .096743 | .322462 |
| Average-loss fit | .151954 | .071156 | .096178 | .317815 |
| Robust fit | .137808 | .071035 | .096070 | .321826 |

The last column optimizes a different objective. **If raw worst-case damage is what matters, the robust blend lost to the average fit.** The horizon-matched action had the smallest observed value there. Under the causal pressure trigger, the difference between blends was inconclusive [−0.000328, +0.000100]. A realistic service needs evidence on its own outage process before choosing.

## What could overturn the result?

- **Timing and quantity.** At 43 stalls per day the average-minus-robust gap was +0.05096. At 2,160 it was −0.00362 [−0.00554, −0.00163]. More misses force the optimizer to spread the budget over less extreme periods. The rates beyond 1% are exploratory.
- **One counterexample.** On June 1, 2024 the robust policy's worst regret was .05483 versus .04099 for the average fit. Both worst schedules favored the trailing rate as comparator. The robust policy did worse on six dates in total. Leaving one date out anywhere kept the mean reduction between .01352 and .01505.
- **Same schedules.** Imposing the average policy's worst schedule on both reduced robust loss by .02529 on average. This favors the robust fit by construction because only its rival is targeted. The primary result instead uses each policy's own worst schedule.
- **Gaps and dependence.** Retaining September 2026 produced a difference of .01399. Restricting candidate windows to good coverage yielded .01411. Block lengths of one and six months both left the lower interval above .005. Monthly sampling misses most trading days. These intervals describe sensitivity within the sample and cannot establish performance on other exchanges or live outages.
- **Easy baseline.** The robust fit reduced regret by .00963 [.00688, .01172] versus the equal blend. This is secondary. The study cannot establish universal optimality, and the full service cost is unknown.

## Second instrument

After seeing the BTC reversal we [froze an ETH test](REPLICATION.md) and refit all models on that instrument. At a simulated 5% miss rate, training the robust policy for 5% instead of 1% improved worst regret on 28 of 32 held-out dates. The mean improvement was 0.003576 [0.002594, 0.004480], clearing the preset 0.001 lower-bound threshold.

However, the BTC reversal versus the average-loss blend did **not** clearly recur. At 5% the ETH blend trained for 1% had a mean advantage of 0.00103 [−0.00110, +0.00307] over average-loss training. And the study could not distinguish the two robust blends at 1%. This supports testing your budget assumptions, not a universal rule that one must match the training rate. ETH shares BTC's exchange and calendar. [Paired comparisons](../results/eth/summary.json) · [Daily ETH losses](../results/eth/daily.csv)

## Engineering evidence

The slow cardinality recurrence visits 74,595,600 candidate states at K=432. The priced DP and trace use 4,316,875 on the measured instance. The main savings come from removing hundreds of passes through the same cost vector. Both implementations are compiled C++20 with the same flags, called through the same Python interface. The priced solver also recovers indices. Every tested objective matched. The independent Python checker verified the selected comparator's bound for every policy/day in the BTC study.

| Kernel on 172,675 candidate starts | Median | p99 | Jobs/s | Principal DP storage |
|---|---:|---:|---:|---:|
| Cardinality DP | 47.95 ms | 65.95 ms | 20.1 | 2,762,816 bytes |
| Priced DP with path | 4.17 ms | 8.12 ms | 221.7 | 2,762,896 bytes |

The [benchmark](../scripts/bench.py) repeats the same January 2025 task in 121 randomized pairs on a Ryzen 7 9800X3D under WSL2. Paired median speed ratio 11.37× [11.13, 11.50] by resampling pairs. [Raw timings](../results/timings.csv) include Python binding and validation. Parsing, training, network I/O and independent verification are outside the timed region. The whole benchmark process reached about 244 MiB RSS including input preparation, shared by both kernels. p99 here uses a small number of repeats on one machine. This does not estimate live message latency.

## Separating model time from outage placement

In a [follow-up on CPU forecast availability](SERVICE.md), exposing the current prediction before the four later horizons cut its median availability from 7.84 to 1.96 µs on the sampled workload. Under a simulated 5 µs deadline, the fraction served by the complete current forecast rose from 19.53% to 96.39%. The clock starts at a ready feature vector. A separate provisional prediction policy revealed a different failure mode. The 25-iteration model beat its 75-iteration endpoint on all twelve 2025 dates, despite a calibration sample that favored the longer model. This is exploratory and does not amend the market study.

[Daily comparisons](../results/daily.csv) · [Timing and software](../results/machine.json) · [Primary statistics](../results/summary.json) · [Gap sensitivity](../results/including_gap.json) · [Input provenance](DATA.md)
