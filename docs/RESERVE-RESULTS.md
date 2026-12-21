# A daily loss budget that survives distribution shift

**Decision. Keep the protection mechanism as a research result. Reject deployment.** On a new year of Bybit quotes, the guarded forecast reduced nine-stall worst-case regret by 2.49% and stayed within its uniform-loss budget at every prefix. The test for absolute damage missed its limit at 45 stalls. Estimated execution savings were too small and uncertain to justify the added complexity.

[Explore the account](../reserve.html) · [Local design](RESERVE.md) · [Derivation](RESERVE-METHOD.md) · [All 4,380 policy-days](../results/reserve/reserve_days.csv) · [Summary and intervals](../results/reserve/reserve.json)

## What changed

In the [two-venue study](VENUE-REPORT.md) a fixed blend called Envelope controlled loss in the calibration month and exceeded the allowed average loss in both test periods. The question here is whether a deterministic constraint can survive a new period without giving up all the benefit on bad schedules.

The publisher constructs a proposal for all four future half-second slots. It mixes toward a recent class frequency. At each age, it first limits regret against the best expert for each possible class, then caps each class's loss. Later steps can undo the regret ceiling. A final integer calculation selects the largest affordable fraction of that proposal. Until an outcome is known, forecasts that point to the **same target slot must share its eventual outcome**. Charging separate worst cases can overstate this liability. The accounting requires a healthy publisher that observes delayed labels even when the subscriber misses messages.

The account constrains the running average **over every possible single start** from the beginning of a session. It gives no guarantee about a particular client's nonrandom outages. The separate worst-schedule tests address this distinction.

## New data and test

The June and July 2023 forecast bank and blend weights were reused. Development included the earlier panels and a ten-day September 2025 pilot. The follow-up calendar, metrics, algorithm and cutoffs were frozen locally before scoring the new year. There is no external registration. Bybit's BTCUSDT depth-200 archive supplied **365 of 365 dates**, 1 October 2025 through 30 September 2026. Each session contributes 3,600 decisions in the same half-hour near midnight UTC. There are 3,597 complete four-slot starts per day.

Regret is loss minus the loss of the best of three fixed experts on the selected schedule. Damage instead subtracts the loss of fresh forecasts. Each maximum chooses its own schedule. All scores use half-Brier per missed decision, with one live refresh required between stalls. The intervals use 10,000 circular resamples in 14-day blocks. Adjacent dates, overlapping starts and policies evaluated on the same tape are dependent. The estimates describe these dates under this resampling scheme.

| Test | Mean difference | 95% interval | Interpretation |
|---|---:|---:|---|
| Regret saved at 1 stall | +.006263 | [.004776, .007962] | Secondary |
| Regret saved at 9 stalls | **+.006340** | **[.005063, .007808]** | Lower limit exceeds .005 |
| Regret saved at 45 stalls | +.001911 | [.001269, .002630] | Secondary |
| Additional damage at 1 stall | −.000669 | [−.001106, −.000168] | Pass |
| Additional damage at 9 stalls | −.000262 | [−.000665, +.000320] | Pass |
| Additional damage at 45 stalls | +.000123 | [−.000204, **+.000513**] | Upper limit exceeds .0005 |
| Additional uniform loss | +.00000347 | [−.00006493, +.00005814] | Slightly worse mean |

![Guarded fallback performance and prefix accounting](../results/reserve/figure.svg)

The nine-stall regret fell from .2541815 to .2478412. Guarded won on **348 dates** and lost on 17. The median saving was .001950, much smaller than the mean. The worst day was 13 September 2026 (−.015317), the best 21 November 2025 (+.078464). Deleting any one calendar month left a mean between .005721 and .006652. The lower endpoints at 7 and 28 days were .005117 and .005052. The primary test passes narrowly. None of these tests proves a stable effect across other hours, exchanges or market regimes.

## What the budget bought

The largest observed extra mean loss at any of **1,312,905 prefixes** was **.0000990082**, below .0001. The maximum end-of-day excess was .0000990003. The algorithm spends 99 millionths per start against a quantized reference. The remaining margin covers rounding against the original forecast. [The proof](RESERVE-METHOD.md) gives a deterministic bound under the specified information delay. The archive comparison uses the unrounded reference.

The mean chosen fraction of the proposal was 24.21%. The algorithm took the full proposal 217,062 times. A constant 25% fraction scored better on regret and exceeded the prefix limit on 361 dates. The guarded policy's tiny mean increase in uniform loss also hides an important pattern. It had higher uniform loss on 338 dates, with a median excess of .00009887. The account limits exposure but does not optimize regret over every feasible policy.

| Policy | Uniform loss | Nine-stall regret | Nine-stall damage |
|---|---:|---:|---:|
| Average | .165163 | .254182 | .427637 |
| Earlier Guard | .170362 | .244842 | .412474 |
| Previous Envelope | .167781 | .231524 | .417845 |
| Trailing rate | .159907 | .420271 | .518964 |
| Trailing fit | **.159632** | .370149 | .490292 |
| Pointwise minimax | .180104 | **.225753** | .402919 |
| Unguarded proposal | .172580 | .230604 | .413805 |
| Constant 25% | .166217 | .227329 | .421651 |
| Guarded, separate liabilities | .165164 | .247782 | .427291 |
| Guarded, omit second cap | .165124 | .244510 | .430686 |
| Guarded, use Envelope | .165260 | .251652 | .426952 |
| **Guarded, shared liabilities** | **.165167** | **.247841** | **.427374** |

The separate-liability version averaged 24.05% of the proposal. The mean change in fraction from sharing was +.00161 [−.00261, +.00513]. Sharing weakly lowers the charge **for a fixed history**. Different spending decisions change future balances. The observed benefit in fraction is uncertain and nine-stall regret was slightly worse. Removing the second cap improved both uniform loss and regret on this panel but raised nine-stall damage. That ablation was a diagnostic and cannot replace the frozen rule after observing the outcome.

## Would it pay?

Using the same matched, hypothetical obligations and 100 ms delay as the [execution analysis](VENUE-REPORT.md), estimated savings versus Average were **.0000415 basis points per affected obligation** [−.000319, +.000502]. The simulated round trip lost .9515 bp against .9011 bp for Average, including abstentions. Both are negative. A quote and its displayed size cannot establish queue priority, fill probability, market impact or live execution. These data give no basis to trade.

## Inspect a claim

The [daily file](../results/reserve/reserve_days.csv) includes the observed maximum prefix excess for all policies. The [three paths](../results/reserve/reserve_paths.csv) show every step on the first, middle and last qualifying dates. For each path the [offline verifier](../verify_reserve.py) checks the chosen fraction against direct integer distances, then tries the next higher level wherever available. It uses the supplied derived endpoints and labels. Rebuilding them from quote data requires the full replay.

The original study additionally checked all four account variants on 12 evenly spaced dates. A subsequent [full check](../scripts/certify_reserve.py) recomputes the primary policy's affordability and local maximality for every date, independently of the C++ search. These are implementation checks on the same outcomes. They do not add new held-out observations.
