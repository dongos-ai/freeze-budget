# One bin earlier, and two opposite answers about regret

**The early forecast had lower worst-case regret on all 152 instrument-days when each forecast faced its own three experts. It won just once when both faced the same six.** The inputs, probabilities, realized labels, reserve and set of allowed schedules stayed fixed. The maximizing schedules could change. Only the reference set changed.

[Change the benchmark](../lead.html) · [Timing design](LEAD.md) · [Forecast code](../scripts/lead_fit.py) · [Check 1,824 optimal schedules](../verify_cross.py) · [Price decomposition](../scripts/lead_bridge.py)

This sensitivity uses two Bybit instruments on the same 76 dates, October 1 through December 15, 2026. The clocks and direct paired comparison were [specified locally](LEAD.md) before the new fits. The six-expert comparison and attribution below followed the first results. These dates were already known. The 152 rows share dates and a venue.

## Give the publisher a half second

At the last healthy publication, a forecaster must cover four future half-second intervals. Nine two-second stalls can be selected after seeing the day. A healthy publication must separate successive stalls. Call the first missing slot $i$.

| Input | Ordinary clock | Early clock |
|---|---|---|
| Latest grid observation | $i-1$ | $i-2$ |
| Last known outcome | $i-2$ | $i-3$ |
| Model horizons at that observation | 0–4 | 1–5 |
| Last complete start for the rolling proposal | $i-5$ | $i-6$ |
| Latest start fully settled in the account | $i-5$ | $i-6$ |
| Nominal preparation time | 0 ms | 500 ms |

The two banks predict the same five target slots. Carry repeats the first prediction. Rate uses recent direction frequencies. Ahead predicts each of the four missed intervals separately. Average is the fitted blend. The issued forecast uses the [nine-stall account](TICKET-PROOF.md) with reserve 49. The early clock charges a compatible unsettled predecessor against every possible pending class, as in the [delay proof](LATE-PROOF.md).

This changes the information reaching every component, extending the [account-only test](LATE-RESULTS.md). The nominal preparation time is measured on the exchange grid. We cannot observe network delays, the publication deadline at a subscriber, or whether a live implementation could meet it. Neither clock uses a measured end-to-end service time.

## What the clocks cost

Take half the squared distance between the issued three-class forecast and the one-hot outcome. Average across four missed intervals. Call the early loss minus the ordinary loss at a start $d_i$. The first column below averages $d_i$ across all 3,596 eligible starts and then across dates. The last two columns optimize the mean of $d_i$ on a **common** legal set of nine starts within each date and average those daily extrema. Smaller is better for the early clock.

| Instrument and policy | Mean change | Dates early lower | Mean daily minimum | Mean daily maximum |
|---|---:|---:|---:|---:|
| BTC Average | −0.0017922 | 67/76 | −0.1238932 | +0.1463397 |
| BTC issued | −0.0017952 | 67/76 | −0.1238785 | +0.1462704 |
| ETH Average | +0.0003306 | 13/76 | −0.0706262 | +0.1099688 |
| ETH issued | +0.0003301 | 13/76 | −0.0706007 | +0.1099427 |

On **every date**, one legal schedule favored each clock. The account protected the issued forecast against **its own Average**. The worst realized excess across the entire paired experiment was 99.012 millionths per missed forecast, rounded up, below the 100 limit. The account places no such restriction on the difference between clocks. See [BTC](../results/lead/BTCUSDT/common.csv) and [ETH](../results/lead/ETHUSDT/common.csv) for both schedules on every day.

## How changing the reference reverses a ranking

For forecaster $p$ and comparison set $E$, define $R(p,E)$ as the maximum of the mean of $L_i(p)-L_i(e)$ over a legal nine-start schedule and **one expert** $e$ in $E$. A different schedule can maximize each expert's regret. There is no switching of experts within a schedule. Compute each day's maximum first, then average dates.

| Instrument | Set for the two forecasters | Ordinary regret | Early regret | Early wins |
|---|---|---:|---:|---:|
| BTC | Each clock's own three | 0.261046 | 0.151313 | 76 |
| BTC | Ordinary three for both | 0.261046 | 0.356983 | 0 |
| BTC | Early three for both | 0.174931 | 0.151313 | 73 |
| BTC | All six for both | 0.261087 | 0.356983 | 0 |
| ETH | Each clock's own three | 0.208588 | 0.095479 | 76 |
| ETH | Ordinary three for both | 0.208588 | 0.292629 | 1 |
| ETH | Early three for both | 0.119717 | 0.095479 | 74 |
| ETH | All six for both | 0.208735 | 0.292629 | 1 |

The matched-clock comparison asks how far each rule falls behind the best of its own available experts on the worst schedule. That is useful for assessing a fallback within one information budget. It changes the opponent when the budget changes. The ordinary clock's Carry was the hardest of all six for the **early** forecaster on 76 BTC and 75 ETH dates. It had access to a newer book. The union is a common stress comparator, including alternatives that the early publisher could not use at its cutoff. It cannot establish the causal value of an extra observation. The models, rolling inputs and calibration change as well.

The exception is **ETH on November 8**. Regret against each clock's own alternatives was 0.044919 for ordinary and 0.030170 for early. Against all six, the ordinary forecast's hardest opponent was early Ahead at 0.046605. The early forecast's hardest was ordinary Ahead at 0.039868. The winner survived this change. On that date the early forecast also lost 0.037322 more on one common schedule and 0.042047 less on another. The [explorer](../lead.html) shows the nine starts for every expert, including those that did not maximize regret.

### Could a different shared reference ever produce these gains?

For a fixed comparison set, the change in regret cannot be smaller than the smallest early-minus-ordinary loss difference on a common schedule. The ordinary maximizing schedule and expert are also available to the early maximizer. The same argument in the other direction gives an upper bound. Against different expert sets, the apparent reduction exceeded this limit on **29 BTC and 59 ETH dates**. On ETH the average also fell outside the interval, by 0.04251. The [proof](LEAD-BOUND.md) shows sharpness for unrestricted hindsight comparisons. A common early-only reference can still favor the early forecast. The choice of shared reference matters.

![Changes in regret versus the range attainable with any shared expert set](../results/lead/benchmark.svg)

A [second replay with fully observed warm-up windows](WARMUP.md) preserved all 151 ranking reversals. The ETH count of days with lower mean loss changed from 13 to 12. The 88 violations above refer to the original paired tapes.

## Why average loss moves differently on BTC and ETH

Center forecasts $P$ and one-hot outcomes $Y$ around their within-date means, giving each of the four ages at every start equal weight. Expanding $\mathbb E\|P-Y\|^2/2$ yields a squared mean error, a dispersion term for each variable, and a negative cross term. The outcome dispersion is identical under both clocks and cancels. The remaining changes below are calculated on the **issued probabilities** with integer numerators and exact fractions before display. Units are millionths of half-Brier loss.

| Early minus ordinary | BTC | ETH |
|---|---:|---:|
| Change in $\|\bar P-\bar Y\|^2/2$ | −1,889.04 | −212.02 |
| Change in $\mathbb E\|P-\bar P\|^2/2$ | −1,923.96 | −743.74 |
| Change in $-\mathbb E[(P-\bar P)\cdot(Y-\bar Y)]$ | +2,017.83 | +1,285.84 |
| **Change in mean loss** | **−1,795.17** | **+330.07** |

Both early forecasts varied less. The centered forecast–outcome covariance also fell on both instruments. In BTC the reduction in squared mean error and dispersion outweighed that cost. In ETH it did not. The first missed interval alone contributed an ETH change of +1,417.00 millionths before averaging over ages. The other three changes were −21.85, +29.78 and −104.64. This is an algebraic description of the observed predictions. It separates no individual cause and implies no general benefit from delaying inputs.

## What was checked

* Each instrument used 30 June 2023 training dates and 31 July 2023 calibration dates. Five gradient-boosted classifiers were fit at each clock. Moving to six-slot training windows removed 30 training rows per instrument. The early bank trained on 107,820 BTC and 107,850 ETH examples. The maximum native-versus-scikit-learn difference over July was below $5\times10^{-16}$.
* Both arms drop the original first start and reset the account and rolling fit. Start 0 here is grid slot 122. This leaves 120 prior **grid positions** at the early origin. A valid book may be absent at the opening positions. The grid uses zero before the first update, so the 120-bin price difference and recent frequencies can include an artificial jump at up to three initial starts. June training excludes incomplete windows. The July fit and the two evaluation calendars use the all-start convention. All paired labels, rounded ordinary bases and binary64 ordinary control losses match the corresponding original suffixes. The quantized proposal can change after the reset.
* Three times per instrument-day and clock the generator changed the grid beginning with the first unseen observation. All **912** probes changed the next available target class and preserved every base, proposal and level issued through the cutoff. Both the base and proposal changed at the next decision in all 912 cases. The next interpolation level changed in 704 cases. See [BTC probes](../results/lead/BTCUSDT/probes.csv) and [ETH probes](../results/lead/ETHUSDT/probes.csv). These are constructed checks on historical grids.
* The [independent verifier](../verify_lead.py) recovered the integer probabilities, levels, exact schedule charges and common-schedule differences. With `--exact` it also checked spending and maximality at all **1,093,184** decisions. [A second implementation](../scripts/lead_witness.py) produced all 1,824 expert schedules by solving the scheduling problem in reverse time. The [forward check](../verify_cross.py) verified every schedule, price and maximum. The [exact arithmetic diagnostic](../scripts/lead_bridge.py) recomputes the benchmark comparisons and loss breakdown.

~~~sh
python -B -S verify_lead.py --exact
python -B -S verify_cross.py --json
python -B -S scripts/lead_bridge.py results --json
~~~

The [replay](../lead.sh) regenerates the expert schedules and browser exhibit. With `FULL=1` it also reconstructs both instruments’ raw inputs, fits both clocks and repeats the perturbations. Use the [environment and source instructions](CHECKS.md). The original Ticket test and its deployment criterion stay unchanged.
