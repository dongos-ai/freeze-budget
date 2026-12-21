# Raising the cap on outage probabilities by 1% can break a loss budget

The original safeguard kept its promise under uniform start weights on **76 of 76** new Bybit dates. Raising each start's maximum inclusion probability by just 1% let a worst-case distribution exceed the loss limit on **72 dates**. At 10% it exceeded the limit on every date. The new rule met that stronger constraint and lost most of the earlier regret advantage.

[Explore a legal schedule](../tilt.html) · [Frozen design](TILT.md) · [Why the bound is sharp](TILT-METHOD.md) · [Native solver](../src/tilt.cpp) · [Raw results](../results/tilt/)

Two exploratory extensions [apply the same outages to both policies](PLACEMENT-RESULTS.md) and [vary which starts happen together at fixed marginals](DEPENDENCE-RESULTS.md). Both keep the decisions in this report unchanged.

**Do not deploy.** The forward gain missed the prespecified threshold. The transfer window missed the minimum coverage by one date. The second window is descriptive only. Neither set of simulated outage distributions tells us how frequently an actual publisher will lose messages.

![Excess versus placement cap and the price of guarding the stressed mean](../results/tilt/figure.svg)

## Which quantity changed?

Fix the quote tape and the number of two-second stalls at nine. Only their placement can change. Each stall begins at one of 3,597 eligible starts. At multiplier 1.10, an individual start may be included with probability at most 1.10 × 9/3,597. This is a relative increase in the ceiling. The number of missed forecasts stays constant.

The cap is one-sided. At the 1.01 sensitivity setting, the maximizing distribution puts 3,561 starts at the cap, gives one start 39/101 of that probability and gives 35 starts zero weight. A symmetric restriction around the uniform probability would be a different experiment. **1.10** was the prespecified protection test.

**Guarded** protects the uniform mean from [the previous study](RESERVE-RESULTS.md). **Tilted** limits the worst supported mean, caps credit earned from very favorable outcomes and enumerates shared unresolved prices. Each account receives 99 millionths of half-Brier per start on its integer grid. The deployment check allows 100 millionths against the original unrounded baseline, Average. Positive excess means worse predictions. A change in score is unrelated to a rate of return.

### New forward window, 1 October through 15 December 2026

All 76 requested half-hours qualified. The table reports means over sessions in **millionths of half-Brier per missed decision**. Each session and policy gets its own worst distribution. The threshold is 100. The breach columns count individual dates above that threshold.

| Maximum relative inclusion | Guarded | Breaches | Tilted | Breaches |
|---:|---:|---:|---:|---:|
| 1.00 | 3.46 | 0 | 17.28 | 0 |
| 1.01 | 213.36 | 72 | 42.24 | 0 |
| 1.05 | 570.32 | 76 | 77.28 | 0 |
| **1.10** | **819.47** | **76** | **98.67** | **0** |
| 1.25 | 1,239.51 | 76 | 131.45 | 76 |
| 2.00 | 2,201.72 | 76 | 201.83 | 76 |
| Worst single legal schedule | 31,692.94 | — | 3,292.04 | — |

The last row drops the marginal constraint entirely. Even the new policy is vulnerable to sufficiently concentrated outages. The largest actual prefix risk for Tilted under the 1.10 restriction was 99.0053 millionths or less across the 273,372 forward prefixes. At 1.25 its final daily risk breached on every date. The guarantee ends at its stated radius.

### A second construction at 1.01×

Run `python -S scripts/check_one_percent.py` for an [independent construction](../scripts/check_one_percent.py) on the two deposited midpoints. Each uses 119,900 equally probable offsets. In each distribution 3,561 starts appear 303 times, one appears 117 times and 35 never appear. Prices reproduce the corresponding four daily entries exactly after conversion to binary64. On November 8 the Guarded and Tilted means were 124.63 and 89.46 millionths, respectively. Each policy has its own maximizing law. The checker uses intervals of offsets selecting the same schedule and accounts for every offset. This verifies attainability on those examples. It does not estimate the frequency of incidents.

### A concrete schedule can still be worse

Open [the middle date](../tilt.html) at offset 0. On 8 November 2026 the nine zero-based starts are 3, 393, 796, 1,230, 1,641, 2,028, 2,410, 2,800 and 3,171. Under Tilted this particular placement costs **108.76** millionths extra. The worst allowed expectation is **98.30**. The individual placement and the expectation are different objects. Averaging over all 1,090 equal-probability offsets attains the latter. Every retained start occurs three times. The 327 most favorable starts occur zero times.

## The price of the stronger promise

| Forward method | Mean fraction of proposal | Nine-stall regret | Mean excess at 1.10 in millionths |
|---|---:|---:|---:|
| Average | 0% | .261270 | 0 |
| Unconstrained proposal | 100% | .229204 | 13,077.39 |
| Constant quarter | 25% | .233210 | 2,410.40 |
| Guarded | 24.03% | .255626 | 819.47 |
| Tilted with separate labels | 12.25% | .260232 | 98.58 |
| **Tilted with shared labels** | **12.31%** | **.260302** | **98.67** |

Against Average, Tilted saved .000967 [.000688, .001366] in nine-stall regret. The lower endpoint is well below the .005 materiality criterion. The savings were positive on 75 dates, with a median of .000673. The largest improvement was .006900 on 17 October. The only loss was .00000714 on 2 October. Removing any one calendar month left a mean between .000714 and .001145. Seven- and 28-day block intervals also miss the bar.

Against Guarded, Tilted **added** .004676 [.002983, .006359] in regret and reduced the 1.10 worst mean by .000721 [.000492, .000957]. It changes both the permitted start weights and the treatment of large favorable outcomes. This contrast cannot assign a causal share to either component. Sharing labels beats separate liabilities for a fixed history in the sense of weakly relaxing the current constraint. Their histories diverge. Sharing increased the average fraction by .000592 but lowered it on 20 dates.

Tilted minus Average damage at 1, 9 and 45 stalls was −.000298, −.000312 and −.000243. The corresponding 95% upper endpoints were −.000134, −.000205 and −.000199. Each leaves room under the +.0005 damage ceiling. The regret test still fails.

## Transfer window missed its coverage target

The reserved April–August 2025 gap required 120 of 153 dates. **119 qualified.** The [exclusion ledger](../results/tilt/exclusions.csv) shows that 32 sessions had an opening snapshot before midnight, ten by 1 ms, 21 by 2 ms and one by 3 ms. The rule requires the first event on the requested date. On 18 June a 39.2-second gap left 3,460 valid decisions. On 21 August the opening snapshot came 8,057,027 ms after midnight. The scoring session had already ended. No dates were shifted or added.

Of the 119 retained dates, Guarded breached on 113 at 1.01 and 119 at 1.10. Tilted breached on none at 1.10. The mean regret reduction was .000557 on this subset. Even counting every excluded day as a nonbreach leaves at least 119/153 observed Guarded breaches at 1.10. That arithmetic cannot recover the missing outcomes or restore the planned transfer claim.

## Independent checks

- [Daily scores](../results/tilt/tilt_days.csv) and [paired contrasts](../results/tilt/tilt.json) use the same calendar resampling scheme as the venue study, 10,000 paired draws with 14-day circular blocks. Intervals are descriptive and pointwise. The sampling hour and asset are fixed.
- The original stress solver maximizes values rounded to the nearest ten-millionth, then reports raw means on the resulting schedules. A raw extremum can be understated by at most 0.0000001, and a contrast can differ by at most 0.0000002. The new integer tail check does not rely on that optimization.
- The full run used a second implementation with direct distances and arbitrary-precision integers to check both safeguards at 19 cuts on the first, middle and last accepted dates of both windows. The [portable verifier](../verify_tilt.py) can recompute the 19 exact shared cuts per deposited midpoint and all 3,597 realized clipped prefix bounds on each supplied tape. It checks the remaining tables for consistency. Only the full replay reconstructs source quotes and the other cases.

From the repository root use `python -S verify_tilt.py` with no dependencies, or [the Linux environment](CHECKS.md) and `bash tilt.sh` to recompute intervals. With the same environment, `FULL=1 bash tilt.sh` rebuilds the training data and both panels from public archives. No live orders, queue positions or fill probability are involved.
