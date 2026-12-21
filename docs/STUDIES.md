# Further studies in forecast reliability

[Main experiment](../README.md) · [Paper](../paper/manuscript.pdf) · [Reproduce](CHECKS.md) · [Related work](RELATED.md)

The publisher wants to recover more of the performance of an uninterrupted feed. The difficulty is deciding whether to limit the expected damage, the chance of a bad outcome or the damage in every allowed outage. These goals produce different answers on the same data.

| If you have time for one follow-up | Start here | What to inspect |
|---|---|---|
| Quantitative research | [Outage placement](PLACEMENT-RESULTS.md) | Why a majority of daily wins can coexist with a loss under every common distribution. |
| Discrete optimization | [Frequency and severity](FRONTIER-RESULTS.md) | How to certify an entire curve by checking both ends of each linear segment. |
| Systems | [A late outcome](LATE-RESULTS.md) | What an extra 500 ms of label delay does to the account. |
| Numerical computing | [Midpoint ties](MIDPOINT-RESULTS.md) | How one binary32 feature changes a path even when the observed class stays fixed. |

The HTML files are standalone. Open them locally after cloning or extracting the repository. Each check below uses archived evidence. Source reconstruction has [separate requirements](CHECKS.md#linux-setup-and-reconstruction).

## Recreate the opening chart

The [chart script](../figures/gen_fig_clocks.py) takes the maximum over the allowed experts for each day and clock, comparing the two integer numerators before rounding. It prints the counts and the date on which the ranking held. The independent [schedule checker](../verify_cross.py) also verifies the underlying prices against the forecasts.

~~~sh
python -B -S figures/gen_fig_clocks.py
python -B -S verify_cross.py
~~~

Plotting is optional. The supplied PNG and vector PDF were generated with Python 3.12, Matplotlib 3.10.3 and NumPy 2.2.6. With those packages in an isolated environment, use `python figures/gen_fig_clocks.py --render` to regenerate both.

## Reproduce the benchmark bound

The bars in the figure below are deterministic limits for **any shared comparison set**. R49 denotes the account with a reserve of 49 millionths. Each point is Early’s worst regret minus Ordinary’s, averaged across dates, except the bottom row which isolates one session.

![Daily benchmark differences and attainable limits](../results/lead/benchmark.svg)

~~~sh
python -B -S scripts/lead_envelope.py results --json
~~~

[Derivation](LEAD-BOUND.md) · [Regret by comparator](LEAD-RESULTS.md) · [Timing protocol](LEAD.md) · [Warm-up sensitivity](WARMUP.md)

## Does a safe expectation imply a safe outage?

An earlier fallback, Guarded, met that limit under equal inclusion. Raising the probability ceiling by 1% let the worst distribution exceed the limit **on 72 of 76 dates**. Some starts could disappear entirely. Tilted protected the mean at a 10% increase. [Place the stalls](../tilt.html) and [compare dates](../dependence.html#calendar).

For [November 8](../tilt.html#example), use Tilted at 1.10× and leave the shift at zero. The selected nine stalls cost 108.76 millionths of half-Brier more per miss than Average. The worst allowed **expectation** is 98.30. Move the slider through 1,090 equally likely schedules and inspect the exact starts. Every retained start occurs three times.

Then [follow start 3](../dependence.html#inspect) through three different schedules. Give every start exactly the same probability as before. The mean stays at 98.30. Yet the **expected overrun above the 100 limit** can range from 16.25 to 23.37 millionths. The [integer certificate](../scripts/joint_certificate.py) proves both endpoints. For Tilted at the 1.10× ceiling, grouping expensive stalls together raised the 76-date mean overrun from 33.80 to 67.86 millionths. Mean breach probability fell from 35.59% to 16.08%. The [matching certificates](LOWER-RESULTS.md) prove a sharp range for every date. The expected increase is below 100 on all 76, yet some overrun is unavoidable on 69. Holding each date’s own inclusion probabilities fixed, the equal-date mean overrun ranges from **3.49** to **67.86**. These are [constructed stress distributions](DEPENDENCE-RESULTS.md) on measured losses.

**What if the objective is to breach less often?** On the same November 8 tape, [compare two lotteries](../frequency.html). One had 99 breaches and the other 18. The second had 6.57× higher mean severity when breached. Two starts alone prove that fewer than 18 is impossible. [Exact checks](BREACH-RESULTS.md) establish every date’s minimum for 3,270 equally likely tickets. [Allow unequal weights](../frequency.html#weights) while preserving every start's inclusion probability. The [first search](FRACTIONAL-RESULTS.md) improved eight dates. The [October 4 proof](SHARP-FOUR.md) closes one using 742 distinct schedules. The shortest optimal equal-weight list would need 17,263,842,613,801,690,800 entries. [Reweighting the remaining seven](REWEIGHT-RESULTS.md) puts the 76-date mean minimum between **0.320790123992% and 0.320790123994%**. This is numerical precision on fixed inputs. For unrestricted weights, 69 daily minima are proved exact.

**Does a larger table always help?** On October 31 the optimum is 25 breaches in 6,540 equally likely rows. Require 9,810 and the rate rises from 0.3823% to 0.3874%. [Change the table size](../resolution.html) across 32 multiples of 3,270. The [integer proof](RESOLUTION-RESULTS.md) and the [independent checker](../verify_resolution.py) establish **all 2,432 minima** across 76 dates. The rate rose on 110 of 2,356 successive increases. A larger cap always allows the old table.

**Will those reversals disappear?** All 13 rises and 18 falls of the mean must [recur at arbitrarily large widths](WIDTH-LIMIT.md), even though the optimum at any width $q$ is within $1/q$ of the unrestricted rate. [Add rows to an optimal table](../resolution.html#beyond) of more than 17 quintillion entries on October 4. The [resizer](../scripts/resize_lottery.py) keeps the start probabilities exact at any positive width. The [checker](../verify_resolution.py) reports when the resulting breach count is only an upper bound.

**Can we do better at the same breach rate?** Yes. At 18 breaches on November 8, a new lottery reduces expected overrun from 19.42 to **18.28**. At 58.5 expected breaches per 3,270 draws, directly mixing the original endpoints gives 17.84. The optimum is **17.26**. The [interactive curves](../frequency.html#frontier) cover every breach budget on 20 dates selected by an explicit rule. For each of 1,133 segments, two schedule distributions attain the same [mathematical bound](FRONTIER-PROOF.md) at both ends. The [results](FRONTIER-RESULTS.md) distinguish these continuous optima from fixed ticket counts.

## Earlier tests

Average fits a blend for ordinary predictive loss. Envelope optimizes regret against the best single fallback expert in hindsight. Guarded limits the uniform excess over Average as labels arrive. Tilted protects the mean against a family of nonuniform outage probabilities. These policy tests used distinct calendar windows. The later sensitivity checks reuse the same tapes.

| Held-out sample | Nine-stall regret saved vs Average | Why the rule failed |
|---|---:|---|
| [Binance and Bybit](VENUE-REPORT.md), 213 paired dates, Aug 2023–Mar 2024 | Envelope · 13.35% | Uniform loss and one-stall damage exceeded their limits |
| [Bybit](../venues.html), 365 dates, Apr 2024–Mar 2025 | Envelope · 12.55% | Uniform loss exceeded its limit. A trailing rate also beat both blends on this measure |
| [Bybit](RESERVE-RESULTS.md), 365 dates, Oct 2025–Sep 2026 | Guarded · 2.49% | The 45-stall damage interval extended beyond the limit |
| [Bybit](TILT-RESULTS.md), 76 dates, Oct 1–Dec 15, 2026 | Tilted · 0.000967 absolute | The regret reduction fell short of 0.005. A separate April–August 2025 check retained only 119 of the required 120 dates |

Guarded passed all 1,312,905 uniform prefix checks. Its mean regret saving was 0.006340 with a 95% calendar-block interval of [0.005063, 0.007808]. Its worst damage compares with the fresh forecast that went missing, a different benchmark. At 45 stalls the upper confidence bound was 0.000513 against a 0.0005 limit. The estimated timing saving of 0.0000415 bp per affected obligation had an interval spanning zero. The historical quote simulations do not establish trading profit.

## How much can a rounding error change?

Six direction labels across 1,483 venue-days changed when equal decimal midpoints were represented in integer units. Separately, on October 14 the labels stayed fixed but a feature moved from a tiny positive value to zero, changing two tree decisions. The [replay](MIDPOINT-RESULTS.md) kept the same deployment verdict and the same 3,270 retained starts. The two tapes nonetheless admit [no common minimum-overrun lottery](COMMON-RESULTS.md). [Inspect the compromise](../common.html). The penalty is about 5.74 × 10⁻¹⁰ per miss.

## More implementation details

- [Streaming C++20 account](../src/reserve.hpp) · [Fault handling and benchmark](RESERVE-API.md). The 384-byte Guarded state took 411 ns at the median and 621 ns at p99 on the recorded host. These measurements exclude forecasting and delivery. Tilted has a [separate kernel](../src/tilt.cpp).
- [Scheduler](../src/slots.cpp) · [Independent network flow](FLOW.md). Both solutions agreed on 72 market cases. Additional placement caps changed 22 of 24 nine-stall optima.
- [Delayed-outcome proof](RESERVE-METHOD.md) · [Portable checker](../verify_reserve.py). Check why one more step is unaffordable when forecasts overlap.
- [First study on Deribit BTC and ETH](../FIRST-STUDY.md) · [Original viewer](../index.html) · [Technical walkthrough](DEFENSE.md) · [How this relates to earlier work](RELATED.md)

## Does the answer depend on the outage model?

Under a symmetric ±1% band, Tilted costs less than Guarded for every allowed common distribution on 68 of 76 dates. Yet Tilted costs **more on average** for every single distribution held fixed across those 76 dates. Four large losses explain the reversal. The [same-outage comparison](PLACEMENT-RESULTS.md) separates common and policy-specific distributions and repeats the original stress using only yesterday's losses to choose today's weights. A separate [opening sensitivity](PLACEMENT-RESULTS.md#the-one-day-coverage-miss) adds 27 earlier sessions. The original transfer decision remains a failure.

![Most dates favor Tilted, yet the attainable interval for a fixed common law favors Guarded on average.](../results/placement/figure.svg)
