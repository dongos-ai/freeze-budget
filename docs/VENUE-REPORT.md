# A fallback can win the stress test and still cost more

**Reject broad deployment of the envelope.** With exactly 1% of updates missing, this fallback cut worst-case regret relative to the average-loss blend by **13.35%** on 213 paired Binance and Bybit dates and **12.55%** on 365 later Bybit dates. It exceeded the allowed loss under uniformly placed stalls in both periods. A simpler fallback, the trailing class rate, had the lowest uniform loss in the later period.

The [local protocol](VENUES.md) and [fit digests](VENUES.sha256) fix the decision rules before test scoring. They provide a content check, with no independent timestamp or public registration. [Summary and all intervals](../results/venues/summary.json) · [Paired dates](../results/venues/joint_dates.csv) · [Later dates](../results/venues/forward_dates.csv) · [Independent solver](FLOW.md)

## What the subscriber knows

Every 500 ms the service predicts whether the BTCUSDT perpetual midpoint will fall, stay flat or rise during the next 500 ms. A healthy packet contains that prediction and four forecasts for subsequent half-seconds. During a two-second stall, the subscriber blends three distributions using nonnegative weights that sum to one at each age. **Carry** repeats the last current forecast, **rate** uses smoothed 60-second class frequencies cached at the last refresh, and **ahead** uses the matching horizon from the packet. Feature updates continue upstream.

Score a forecast by half-Brier loss $\frac12\|p-e_y\|^2$. Let $L_S(w)$ average that loss over the missed decisions on schedule $S$. For exactly $k$ four-slot stalls with starts at least five slots apart, compute two separate maxima for each session.

$$
R_k(w)=\max_S\left[L_S(w)-\min_{j\in\{\mathrm{carry,rate,ahead}\}}L_S(j)\right],
\qquad
D_k(w)=\max_S\left[L_S(w)-L_S(\mathrm{fresh})\right].
$$

Regret uses **one expert for the whole schedule**. Damage compares with the current boosted forecast the subscriber would have received. Each policy and metric gets its own hindsight schedule. Uniform loss $U$ averages over all 3,597 possible single starts. The budgets of 1, 9 and 45 stalls miss 4, 36 and 180 of 3,600 decisions.

**Average** minimizes calibration mean $U$. **Guard** minimizes mean $R_9$. **Envelope** minimizes the largest ratio of mean regret to Average's mean regret across the three budgets. It limits the increase over Average to 0.0005 for each mean $D_k$ and 0.0001 for mean $U$. The [cutting-plane fit](../src/envelope.py) bounded the calibration objective numerically within [0.881102, 0.881881] on [Binance](../results/venues/binance-fit.json) and [0.927461, 0.928272] on [Bybit](../results/venues/bybit-fit.json). Both solutions used over 98% of the 45-stall damage allowance. These bounds concern July calibration only.

## Data and time boundaries

The [reader](../src/books.py) uses the last record strictly before each edge, in file order, under the running maximum of Binance event time or Bybit update time. Bybit snapshots replace the book and deltas must have consecutive IDs. Exchange clocks provide no local arrival time. Each UTC session begins with a warmup, scores 00:01:01.000 through 00:31:00.500, and ends the final label at 00:31:01.000. Sessions require 98% valid decisions with 60 seconds of history, a valid label endpoint and quotes no more than 30 seconds old. All slots in accepted sessions count.

| Period | Use | Coverage |
|---|---|---|
| [June 2023](../results/venues/coverage_train.csv) | Fit five boosted classifiers and an imbalance logit separately per venue | 30 dates each, 107,901 Binance and 107,850 Bybit five-label windows |
| [July 2023](../results/venues/coverage_fit.csv) | Fit the three blends, then freeze | 31 dates each |
| [Aug 2023 – Mar 2024](../results/venues/coverage_joint.csv) | Pair by UTC date, weight venues equally within date | 213 of 244 dates, minimum 200 |
| [Apr 2024 – Mar 2025](../results/venues/coverage_forward.csv) | Test unchanged Bybit models | 365 of 365 dates, minimum 300 |

Binance had one missing archive and 30 sessions with at most one update before close, including 18 consecutive exclusions in February 2024. The [joint raw table](../results/venues/daily_joint.csv) retains Bybit-only rows. Pairing excludes them. The two test panels contain **2,847,600 decisions**. Both sample the same half-hour near midnight. Missing dates may be selective, venues share BTC shocks, and some dates overlap the [Deribit study](REPORT.md).

## The decision gates

The primary contrast is Average minus Envelope regret at nine stalls. The lower 95% bound must exceed 0.005 in both panels, with a positive mean on both venues. **All four conditions passed.** Other regret comparisons are descriptive.

| Panel | Average | Envelope | Gain per miss | 95% interval |
|---|---:|---:|---:|---:|
| Paired | .217091 | .188107 | +.028984 | [.024938, .033064] |
| [Binance](../results/venues/binance_dates.csv) | .247116 | .212692 | +.034425 | [.030440, .038276] |
| [Bybit](../results/venues/bybit_dates.csv) | .187065 | .163522 | +.023543 | [.018826, .028302] |
| Later Bybit | .290399 | .253962 | +.036437 | [.033568, .039174] |

The [calendar bootstrap](../scripts/venue_stats.py) draws 10,000 circular moving-block samples with seed 917030. It resamples paired daily differences in 14-day blocks across the scheduled calendar, gives missing dates zero weight, and divides by the sampled count of retained dates. Intervals are pointwise percentiles. Requiring the preceding packet and all four missed decisions to pass the validity screen gives gains of .028985 and .036478.

| Nine-stall sensitivity | Paired | Later Bybit |
|---|---:|---:|
| Positive / negative dates, median | 209 / 4, +.031126 | 352 / 13, +.040496 |
| Worst date | −.010201 on 2024-03-06 | −.035141 on 2024-11-29 |
| Best date | +.053123 on 2024-03-02 | +.057858 on 2024-07-07 |
| Range dropping one date | [.028870, .029169] | [.036378, .036634] |
| Range dropping one month | [.027216, .031126] | [.035659, .037092] |
| 7-day block interval | [.025858, .032184] | [.034104, .038666] |
| 28-day block interval | [.024183, .033980] | [.032953, .039801] |

**Deployment requires every upper bound below or equal to its allowance.** Here the sign reverses to Envelope minus Average. Positive means more loss. Bold cells fail.

| Metric | Allowance | Paired mean [95% interval] | Later mean [95% interval] |
|---|---:|---:|---:|
| Damage, 1 stall | .0005 | **+.000743 [−.000295, +.001641]** | −.004623 [−.005964, −.003235] |
| Damage, 9 | .0005 | −.001714 [−.002788, −.000774] | −.008241 [−.009190, −.007359] |
| Damage, 45 | .0005 | −.002039 [−.003253, −.000960] | −.008580 [−.009559, −.007652] |
| Uniform loss | .0001 | **+.000451 [+.000199, +.000751]** | **+.002296 [+.001870, +.002762]** |

The paired one-stall result combines +.002598 on Binance and −.001113 on Bybit. Its interval includes zero, so the failure reflects insufficient assurance. Both uniform intervals lie entirely above the cap.

## The strongest alternatives

| Policy | Paired regret at 1 / 9 / 45 | Later regret at 1 / 9 / 45 | Uniform loss, paired / later |
|---|---:|---:|---:|
| Average | .3313 / .2171 / .1194 | .3992 / .2904 / .1754 | .13425 / .17323 |
| Guard | .2605 / .1745 / .1080 | .3351 / .2555 / .1849 | .13559 / .17791 |
| Envelope | .2870 / .1881 / .1062 | .3466 / .2540 / .1674 | .13470 / .17552 |
| Other venue's envelope weights | .2842 / .1874 / .1066 | .3809 / .2795 / .1823 | .13465 / .17661 |
| Carry | .7881 / .5950 / .3996 | .8530 / .7458 / .6270 | .15430 / .23156 |
| Rate | .5018 / .3364 / .1925 | .6461 / .4773 / .2959 | .13568 / .17021 |
| Ahead | .3689 / .2383 / .1345 | .4943 / .3610 / .2326 | .13622 / .18124 |

**Guard wins the paired nine-stall comparison.** Guard minus Envelope regret is −.013612 [−.019010, −.007813], then +.001538 [−.003342, +.006875] later. At 45 stalls on later Bybit, Guard loses to Average by .009532 [.002432, .017105]. Guard also raises uniform loss by .001338 and .004684. The evidence for sensitivity to the training budget is strongest in the later period.

The underlying forecast weakened. On [paired dates](../results/venues/fresh_joint.csv), fresh boosted, rate and logit losses were .127480, .134991 and .142162. On [later dates](../results/venues/fresh_forward.csv) they were .193285, .169319 and .193037. A fallback can look good against a deteriorating fresh reference. The rate is the first baseline to revisit before changing the blend.

## Measured delivery and replayed losses

The [earlier CPU benchmark](SERVICE.md) timed the release of individual forecasts within a thread. Here the [native service](../src/channel.cpp) starts with ready features, computes five probability vectors, sends them together over a local Unix packet socket and timestamps arrival on another thread. The deadline starts at scheduled release, so queueing counts. The harness checks received predictions against the local scorer. On July data the scorer agreed with scikit-learn within $4.45\times10^{-16}$. Timings exclude market ingestion, feature construction and fallback evaluation. Replay assumes the subscriber also caches the rate at refresh. The timed packet carries only the ID and five forecasts.

At the [500 ms cadence](../results/venues/wall.json), **zero of 256 requests per venue** missed a 20 ms deadline without intervention. Arrival p99 was 2.196 ms on Binance inputs and 0.355 ms on Bybit inputs. One injected two-second pause per run caused four misses each. This short run establishes the mechanism only. No observed rate of real outages follows from it.

The [accelerated runs](../results/venues/channel.json) used 111,600 requests per venue per mode. Late counts include skipped packets. The last columns show Average minus Envelope loss across **all** held-out slots in millionths of half-Brier after replaying the masks.

| Mode, period / deadline | Late, Binance / Bybit | Misses beyond age four, Binance / Bybit | Paired gain | Later gain |
|---|---:|---:|---:|---:|
| Paced, 250 / 200 µs | 1,027 / 870 | 1 / 9 | +0.46 | −0.29 |
| Burst, 25 / 20 µs | 108,667 / 97,673 | 102,631 / 70,579 | −47.15 | −293.04 |
| Paced with 1 ms pauses | 2,222 / 2,125 | 238 / 212 | −4.14 | −20.47 |
| Same pauses, skip expired work | 1,970 / 1,970 | 9 / 8 | −4.86 | −19.66 |

Each pause mode injected 279 pauses per venue. Skipping expired work cut the longest run from 19 and 63 misses to five each. [Replay](../scripts/venue_score.py) matches the July trace by venue and day of month, discards late packets and uses the cached rate after four misses. This fixes the masks independently of future prices and does not reproduce their possible dependence on market activity. Both unforced paced intervals span zero. Under the other three masks, Average wins in both panels. Rate beats both blends on all four later replays.

Archive gaps measure a different process. Across accepted paired Binance sessions, 138 gaps exceeded two seconds, with a maximum of 7.477 seconds. The longest Bybit gaps were 0.702 seconds paired and 0.599 seconds later. Silence cannot distinguish an unchanged quote from a failed update path.

## What the forecast changes in basis points

The [timing diagnostic](../src/obligations.py) draws 64 shared schedules per session, each with one four-slot stall in each of nine 400-slot blocks. The date seeds placement. A buy waits 500 ms if down probability exceeds up probability. A sell waits on the opposite signal. Ties act immediately. Average both obligations, marking buys at the ask and sells at the bid relative to the decision midpoint. Both alternatives must display at least 0.001 BTC on each side. All 1,822,464 sampled slots passed at 100 ms, including repeated draws.

| Average minus Envelope cost in bp | Paired | Later Bybit |
|---|---:|---:|
| 0 ms latency, per affected obligation | +.000601 | +.000807 |
| 100 ms, 2 bp fee and .1 bp extra crossing cost per leg | +.000486 [.000332, .000663] | +.000694 [.000290, .001053] |
| 500 ms, per affected obligation | +.000473 | +.000601 |
| 100 ms, scaled to all decisions at 1% misses | +.00000486 | +.00000694 |

**Both timing gains miss the 0.01 bp threshold** despite positive lower bounds. Compared with acting immediately, Envelope saved .01293 and .01564 bp per affected obligation, but Average already saved .01244 and .01495. Both always trade one leg, so changing the fee has little effect on their difference.

A separate directional test enters only when the absolute up-minus-down probability reaches .10 and crosses the spread again 500 ms later. Envelope trades on 24.47% and 32.88% of trials versus 20.00% and 25.76% for Average. Including zero for abstentions, Envelope's simulated returns are +.0070 and +.0152 bp before fees and extra slippage. At the main costs it loses **1.0208 and 1.3660 bp per trial**, versus losses of .8337 and 1.0692 for Average. Even at a 1 bp fee and .1 bp slippage, Envelope loses .5314 and .7083 bp. Raising the fee to 5 bp deepens the losses to 2.4890 and 3.3390 bp.

These are counterfactual displayed quotes. Queue position, partial fills, impact and actual fee tiers remain unknown. The result supports a narrower claim about resilience to deliberately bad publication schedules. Neither the timed replay nor the economic check supports switching the live fallback.
