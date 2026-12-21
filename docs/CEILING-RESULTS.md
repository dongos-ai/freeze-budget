# Even perfect foresight cannot rescue this forecast family

[Study scope](CEILING.md) · [Online experiment](TICKET-RESULTS.md) · [Inspect a date](../ticket.html#ceiling) · [ETH certificates](../results/ceiling/ETHUSDT/daily.csv) · [BTC certificates](../results/ceiling/BTCUSDT/daily.csv)

**No choice of interpolation level reaches the target on any of the 152 recorded sessions.** With the original endpoints and safety budget, the most optimistic upper bound for a single date is 0.003832 on ETH and 0.003707 on BTC. The design required the lower endpoint of an equal-date mean saving to exceed 0.005. Even the best day falls short. Finer interpolation, better timing and retuning a nonnegative reserve cannot bridge that gap here.

This is a **post-study** conclusion. It is conditional on the observed forecasts and outcomes, one shared interpolation level per four-age bundle and the original robust constraint on each start. A new forecast direction or a different loss budget would be a different problem. A rule controlling only a particular distribution of outages need not satisfy the per-start constraint used here.

## Why a single adversarial schedule is enough

Let $R(p)=\max_{e,A} \frac19\sum_{i\in A}(L_i(p)-L_i(e))$ for three fixed experts $e$ and all legal schedules $A$ of nine starts. Here $L_i$ already averages four missed forecasts. For each possible start, compute any lower bound $m_i$ on loss under every allowed choice. Take just **one** legal schedule and just **one** expert. Then

$$
R(\mathrm{Average})-R(p)
\le R(\mathrm{Average})-\frac19\sum_{i\in A}(m_i-L_i(e)).
$$

The short checker optimizes Average independently. On the right it needs to check only the supplied expert and the nine claimed start losses per method, no matter how the other 3,588 choices are made. Even a suboptimal schedule would certify impossibility if this upper bound were below 0.005. The full checker also proves optimality of the schedules on the supplied lower loss vectors.

## The grid oracle actually attains its lower loss vector

Use the [integer loss identity](TICKET-PROOF.md) with $M=16\,384$, $Q=10^7$, $S=8(QM)^2$, $P=S/10^6$. For level $u$ the realized four-age loss has numerator $f_i(u)=a_i u^2+b_i u+c_i$ over $S$. The largest excess over the **rounded** baseline, in numerator units, is $W_i(u)=a_i u^2+w_i u$. Both $a_i$ and $w_i$ are nonnegative.

1. **Necessary.** The padded inequality with one start requires $W_i(u)\le(891-8r)P$ at issue time. Its feasible levels are an initial segment from zero to an integer $m$. Solve the quadratic with an integer square root. Clamp the nearest integer to the realized vertex to this segment, breaking ties down. For identical endpoints choose zero.
2. **Simultaneously feasible on this realized path.** Zero always meets the cap. The oracle choice at every start therefore has realized excess at most zero against the rounded base. For any compatible predecessor set with $k\le8$ starts, its total realized excess plus $(8-k)rP$ is at most $8rP$. The empty set attains that amount. Hence each singleton cap is available in full when its turn arrives. The labels of compatible predecessors have settled by then. As a cross-check, the verifier reconstructs every predecessor maximum and checks equality with the empty-set value.
3. **Sharp in hindsight.** Minimizing every coordinate weakly decreases every schedule's regret against every expert. The resulting grid minimum for fixed $r$ is exact. An equivalent thought experiment hardcodes this one tape's levels and clips them to the actual remaining cap on any other history. It reproduces this tape without violating safety elsewhere. Finding the hardcoded sequence used future outcomes. No online selection claim follows.

With $r=0$ the necessary cap is largest. The resulting lower losses also apply to any rule with nonnegative padding satisfying the same one-start constraints. Choices for earlier starts, randomization or extra restrictions cannot improve on the oracle.

## What if the grid is too coarse?

At $r=0$ the true continuous cap is no larger than $\min(M,m+1)$. Minimize $f_i$ on that enlarged real interval and round its minimum numerator **down**. This gives a valid, slightly optimistic lower loss. It need not be attainable. The independent checker recovers each quadratic by evaluating three squared distances and taking finite differences. It checks the grid cap by evaluating the worst outcomes at the adjacent levels. All arithmetic through the schedule comparison uses integers and exact ratios, including the original binary64 control losses.

## Results in millionths of half-Brier loss saved per miss

Each row covers 76 dates in 2026. The three reserve rows give exact hindsight optima displayed after rounding. Real upper gives the bound on real-valued choices at zero reserve. Columns labeled by block length show the same 10,000 circular calendar draws as the [original design](TICKET.md). The lower endpoint for any qualifying selector is bounded by the corresponding endpoint here since every draw uses nonnegative weights on the same dates.

| Asset | Reserve | Min | Mean | Max | Best date | 7 days | 14 days | 28 days |
|---|---|---:|---:|---:|---|---:|---:|---:|
| ETH | 0 | 0.0008 | 2 109.867 | 3 824.243 | 10-09 | [1 951.439, 2 243.413] | [1 980.858, 2 230.426] | [2 010.105, 2 218.098] |
| ETH | 49 | 0.0008 | 1 204.819 | 2 155.149 | 10-09 | [1 112.598, 1 284.929] | [1 127.527, 1 281.390] | [1 144.301, 1 275.543] |
| ETH | 99 | 0.0008 | 244.981 | 441.041 | 10-07 | [224.506, 264.289] | [226.770, 264.383] | [232.027, 261.909] |
| ETH | Real upper | 0.0008 | 2 115.289 | 3 831.037 | 10-09 | [1 956.494, 2 248.882] | [1 985.966, 2 235.431] | [2 015.132, 2 223.824] |
| BTC | 0 | 280.5980 | 2 208.138 | 3 698.105 | 10-17 | [1 994.370, 2 426.994] | [1 962.365, 2 462.169] | [1 969.200, 2 483.714] |
| BTC | 49 | 156.8128 | 1 249.014 | 2 134.768 | 10-17 | [1 126.018, 1 374.167] | [1 107.944, 1 394.397] | [1 110.947, 1 407.265] |
| BTC | 99 | 31.0714 | 247.274 | 428.997 | 10-17 | [222.196, 272.809] | [218.565, 276.659] | [219.341, 279.215] |
| BTC | Real upper | 281.7059 | 2 215.758 | 3 706.496 | 10-17 | [2 001.911, 2 434.434] | [1 970.016, 2 469.780] | [1 977.282, 2 491.015] |

The primary online rule at reserve 49 saved 124.398 millionths on ETH. The corresponding hindsight oracle saved 1,204.819. There is room to improve within the family, just too little to meet 5,000. The calendar intervals describe these dates. The deterministic per-date bound is sufficient for the negative result.

## Reproduce

~~~sh
python -B -S verify_ceiling.py
python -B -S verify_ceiling.py --exact --json
bash ticket.sh
~~~

The first command verifies the short bound for every session. The second rechecks all 1,640,232 cap and level pairs, the relaxed continuous prices, the three original online paths against their oracle costs, the worst schedules, expert choices and intervals. The [replay](../ticket.sh) regenerates the levels and schedules from the [integer solver](../scripts/ceiling_study.py). Use the [source instructions](CHECKS.md) for the full reconstruction. Files named `levels.u16.gz` store little-endian uint16 (cap, choice) pairs in date, start and reserve order, with reserves 0, 49, 99. The last column in each CSV lists zero-based starts and the expert index uses the original control-column order.
