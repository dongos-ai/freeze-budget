# Freeze Budget

**Can changing the benchmark reverse a forecast ranking?** Move the input cutoff half a second earlier. On BTC and ETH, the early clock won **152 out of 152** comparisons of worst-case regret against each clock’s own three alternatives. Against the same six alternatives it won **one**. Both comparisons use the same saved forecasts.

[Read the paper](paper/manuscript.pdf) · [Switch benchmarks](lead.html) · [Trace one decision](ticket.html) · [Inspect the C++20 account](src/ticket.hpp) · [Reproduce offline](docs/CHECKS.md)

A feed publishes probabilities of an up, flat or down midpoint every 500 ms. A consumer loses nine two-second stretches of a half hour. A healthy refresh must separate stalls. A fallback supplies four forecasts per outage. Measure half-Brier loss on the 36 missed predictions. The stress test chooses the nine starts **after** seeing losses. The publisher has to commit each bundle before its four outcomes arrive.

## Change only the comparison

Open [the offline explorer](lead.html), choose **ETH**, October 29, 2026, and switch from **Each clock’s own** to **Same six**. The difference in regret (early minus ordinary) goes from **−0.26109** to **+0.10637**. Inspect the nine starts beneath the chart. On November 8 the early clock wins both ways.

![Changes in regret for the two instruments. A shared benchmark forces the result to lie between the extremes of the paired loss differences.](results/lead/benchmark.svg)

**A quick falsification test.** Regret maximizes the forecast’s excess loss over one expert on one legal schedule. With a shared set of experts, evaluate Early on Ordinary’s maximizing schedule and expert. That gives a lower bound on Early’s maximum. Subtract Ordinary’s maximum to cancel the expert’s loss on that schedule. Swap the roles for the upper bound.

$$
\min_S (L_{\rm early}-L_{\rm ordinary})(S)
\le R_{\rm early}(E)-R_{\rm ordinary}(E)
\le \max_S (L_{\rm early}-L_{\rm ordinary})(S).
$$

On that October date, even the most favorable schedule improves loss by only 0.08335. **No shared expert set** can produce the first number. The same [inequality](docs/LEAD-BOUND.md) rules out the apparent gain on 29 of 76 BTC dates and 59 of 76 ETH dates.

The choice of shared benchmark matters too. Use [only the early three for both](docs/LEAD-RESULTS.md) and Early wins **147 of 152** times. The six-expert union also includes forecasts based on later observations.

The clocks and paired losses were [specified locally](docs/LEAD.md). The benchmark check came later, on already known Bybit dates. The clocks had different information and separately fitted models. The early bank had 500 ms of nominal preparation time and lower average loss on 67 BTC dates and 13 ETH dates. Every day admitted schedules favoring each side. A [complete warm-up replay](docs/WARMUP.md) retained all 151 ranking reversals. ETH mean-loss wins fell to 12. This experiment isolates neither the effect of latency nor the value of a live fill.

## What can be guaranteed online?

The [streaming account](src/ticket.hpp) moves from a fitted blend called Average toward a rolling proposal. The publisher keeps receiving updates while the consumer stalls. With final labels through step $i-2$, choose the largest affordable one of 16,385 levels for bundle $i$. Every legal nine-stall schedule must cost at most **0.0001** more than Average per miss, averaged over the 36 predictions. One four-prediction bundle can spend almost five times that much per miss. A [delayed version](docs/LATE-PROOF.md) carries the unresolved predecessor through the decision.

- **Decision. Keep Average.** On 76 newly acquired Bybit ETH sessions sharing the BTC dates, the [primary rule](docs/TICKET-RESULTS.md) improved regret on 74. Its mean gain was 0.0001244 [0.0001134, 0.0001354]. The lower endpoint had to exceed 0.005. An independent cap on each start beat the primary on 73 dates.
- **Why tuning cannot rescue it.** For each of 152 BTC and ETH sessions, one expert and nine starts certify an upper bound on the attainable improvement. Even the largest is below 0.003832. This [post-study bound](docs/CEILING-RESULTS.md) gives the selector foresight and continuous interpolation, retaining the same endpoints, one level per four-forecast bundle and the padded per-start constraint. The latter is stronger than the limit for nine stalls alone.
- **Implementation.** A [1,280-byte C++20 account](scripts/bench_ticket.cpp) updated in a median 110 ns, p99 131 ns on a Ryzen 7 9800X3D under WSL2. The [timing receipt](results/ticket/stream.json) includes the clock and excludes forecasting and transport. The [paired replay](docs/LEAD-RESULTS.md) checks 1,093,184 actions, 1,824 optimal schedules for specific experts and 912 constructed future-input perturbations. None changed an already issued output.

## Verify a claim

Use Python 3.10+ from this directory. The first command checks all 1,824 schedules. The second runs the full offline audit, including every Ticket, delayed-settlement and original paired Lead decision, plus all hindsight caps and choices. Both use only the standard library.

~~~sh
python -B -S verify_cross.py
python -B -S verify_all.py --exact
~~~

See [setup and replay](docs/CHECKS.md) for C++ tests, source digests, data requirements and every individual command. With the Linux environment ready, `FULL=1 bash lead.sh` rebuilds both banks from raw prefixes. For a [small counterexample](review/README.md) run `python -S review/challenge.py`.

## Another way to get a misleading result

What if only the expected loss is constrained? An earlier fallback, Guarded, met that limit under equal inclusion. Raising the probability ceiling by 1% let the worst distribution exceed the limit **on 72 of 76 dates**. Some starts could disappear entirely. Tilted protected the mean at a 10% increase. [Place the stalls](tilt.html) and [compare dates](dependence.html#calendar).

For [November 8](tilt.html#example), use Tilted at 1.10× and leave the shift at zero. The selected nine stalls cost 108.76 millionths of half-Brier more per miss than Average. The worst allowed **expectation** is 98.30. Move the slider through 1,090 equally likely schedules and inspect the exact starts. Every retained start occurs three times.

Then [follow start 3](dependence.html#inspect) through three different schedules. Give every start exactly the same probability as before. The mean stays at 98.30. Yet the **expected overrun above the 100 limit** can range from 16.25 to 23.37 millionths. The [integer certificate](scripts/joint_certificate.py) proves both endpoints. For Tilted at the 1.10× ceiling, grouping expensive stalls together raised the 76-date mean overrun from 33.80 to 67.86 millionths. Mean breach probability fell from 35.59% to 16.08%. The [matching certificates](docs/LOWER-RESULTS.md) prove a sharp range for every date. The expected increase is below 100 on all 76, yet some overrun is unavoidable on 69. Holding each date’s own inclusion probabilities fixed, the equal-date mean overrun ranges from **3.49** to **67.86**. These are [constructed stress distributions](docs/DEPENDENCE-RESULTS.md) on measured losses.

**What if the objective is to breach less often?** On the same November 8 tape, [compare two lotteries](frequency.html). One had 99 breaches and the other 18. The second had 6.57× higher mean severity when breached. Two starts alone prove that fewer than 18 is impossible. [Exact checks](docs/BREACH-RESULTS.md) establish every date’s minimum for 3,270 equally likely tickets. [Allow unequal weights](frequency.html#weights) while preserving every start's inclusion probability. The [first search](docs/FRACTIONAL-RESULTS.md) improved eight dates. The [October 4 proof](docs/SHARP-FOUR.md) closes one using 742 distinct schedules. The shortest optimal equal-weight list would need 17,263,842,613,801,690,800 entries. [Reweighting the remaining seven](docs/REWEIGHT-RESULTS.md) puts the 76-date mean minimum between **0.320790123992% and 0.320790123994%**. This is numerical precision on fixed inputs. For unrestricted weights, 69 daily minima are proved exact.

**Does a larger table always help?** On October 31 the optimum is 25 breaches in 6,540 equally likely rows. Require 9,810 and the rate rises from 0.3823% to 0.3874%. [Change the table size](resolution.html) across 32 multiples of 3,270. The [integer proof](docs/RESOLUTION-RESULTS.md) and the [independent checker](verify_resolution.py) establish **all 2,432 minima** across 76 dates. The rate rose on 110 of 2,356 successive increases. A larger cap always allows the old table.

**Will those reversals disappear?** All 13 rises and 18 falls of the mean must [recur at arbitrarily large widths](docs/WIDTH-LIMIT.md), even though the optimum at any width $q$ is within $1/q$ of the unrestricted rate. [Add rows to an optimal table](resolution.html#beyond) of more than 17 quintillion entries on October 4. The [resizer](scripts/resize_lottery.py) keeps the start probabilities exact at any positive width. The [checker](verify_resolution.py) reports when the resulting breach count is only an upper bound.

**Can we do better at the same breach rate?** Yes. At 18 breaches on November 8, a new lottery reduces expected overrun from 19.42 to **18.28**. At 58.5 expected breaches per 3,270 draws, directly mixing the original endpoints gives 17.84. The optimum is **17.26**. The [interactive curves](frequency.html#frontier) cover every breach budget on 20 dates selected by an explicit rule. For each of 1,133 segments, two schedule distributions attain the same [mathematical bound](docs/FRONTIER-PROOF.md) at both ends. The [results](docs/FRONTIER-RESULTS.md) distinguish these continuous optima from fixed ticket counts.

## Earlier tests

Average fits a blend for ordinary predictive loss. Envelope optimizes regret against the best single fallback expert in hindsight. Guarded limits the uniform excess over Average as labels arrive. Tilted protects the mean against a family of nonuniform outage probabilities. These policy tests used distinct calendar windows. The later sensitivity checks reuse the same tapes.

| Held-out sample | Nine-stall regret saved vs Average | Why the rule failed |
|---|---:|---|
| [Binance and Bybit](docs/VENUE-REPORT.md), 213 paired dates, Aug 2023–Mar 2024 | Envelope · 13.35% | Uniform loss and one-stall damage exceeded their limits |
| [Bybit](venues.html), 365 dates, Apr 2024–Mar 2025 | Envelope · 12.55% | Uniform loss exceeded its limit. A trailing rate also beat both blends on this measure |
| [Bybit](docs/RESERVE-RESULTS.md), 365 dates, Oct 2025–Sep 2026 | Guarded · 2.49% | The 45-stall damage interval extended beyond the limit |
| [Bybit](docs/TILT-RESULTS.md), 76 dates, Oct 1–Dec 15, 2026 | Tilted · 0.000967 absolute | The regret reduction fell short of 0.005. A separate April–August 2025 check retained only 119 of the required 120 dates |

Guarded passed all 1,312,905 uniform prefix checks. Its mean regret saving was 0.006340 with a 95% calendar-block interval of [0.005063, 0.007808]. Its worst damage compares with the fresh forecast that went missing, a different benchmark. At 45 stalls the upper confidence bound was 0.000513 against a 0.0005 limit. The estimated timing saving of 0.0000415 bp per affected obligation had an interval spanning zero. The historical quote simulations do not establish trading profit.

## How much can a rounding error change?

Six direction labels across 1,483 venue-days changed when equal decimal midpoints were represented in integer units. Separately, on October 14 the labels stayed fixed but a feature moved from a tiny positive value to zero, changing two tree decisions. The [replay](docs/MIDPOINT-RESULTS.md) kept the same deployment verdict and the same 3,270 retained starts. The two tapes nonetheless admit [no common minimum-overrun lottery](docs/COMMON-RESULTS.md). [Inspect the compromise](common.html). The penalty is about 5.74 × 10⁻¹⁰ per miss.

## More implementation details

- [Streaming C++20 account](src/reserve.hpp) · [Fault handling and benchmark](docs/RESERVE-API.md). The 384-byte Guarded state took 411 ns at the median and 621 ns at p99 on the recorded host. These measurements exclude forecasting and delivery. Tilted has a [separate kernel](src/tilt.cpp).
- [Scheduler](src/slots.cpp) · [Independent network flow](docs/FLOW.md). Both solutions agreed on 72 market cases. Additional placement caps changed 22 of 24 nine-stall optima.
- [Delayed-outcome proof](docs/RESERVE-METHOD.md) · [Portable checker](verify_reserve.py). Check why one more step is unaffordable when forecasts overlap.
- [First study on Deribit BTC and ETH](FIRST-STUDY.md) · [Original viewer](index.html) · [Technical walkthrough](docs/DEFENSE.md) · [How this relates to earlier work](docs/RELATED.md)

## Does the answer depend on the outage model?

Under a symmetric ±1% band, Tilted costs less than Guarded for every allowed common distribution on 68 of 76 dates. Yet Tilted costs **more on average** for every single distribution held fixed across those 76 dates. Four large losses explain the reversal. The [same-outage comparison](docs/PLACEMENT-RESULTS.md) separates common and policy-specific distributions and repeats the original stress using only yesterday's losses to choose today's weights. A separate [opening sensitivity](docs/PLACEMENT-RESULTS.md#the-one-day-coverage-miss) adds 27 earlier sessions. The original transfer decision remains a failure.

![Most dates favor Tilted, yet the attainable interval for a fixed common law favors Guarded on average.](results/placement/figure.svg)

Codex generated the implementation, experiments and analysis at the owner’s request. Designs were frozen locally. The [owner exercise](review/owner.py) is intentionally open. No external review or live trading is claimed.
