# Can unequal weights beat the best equal lottery?

[Design](FRACTIONAL.md) · [Price proof](FRACTIONAL-PROOF.md) · [Reassign a pair](COMPONENT-TRADE.md) · [Interactive example](../frequency.html#weights) · [Tickets](../results/fractional/tickets.csv.gz)

**Yes, on all eight dates left open by the equal-ticket proof.** Each of the other 68 dates already has a lower bound attained by its equal-weight construction. On the eight, the new laws prove strict separation. This first search left eight intervals. The [October 4 proof](SHARP-FOUR.md) later closed one. [Further reweighting](REWEIGHT-RESULTS.md) narrowed the other seven. All figures below refer to the first search.

For each of 76 observed Bybit sessions take the 3,270 most expensive eligible starts for Tilted, breaking ties by index. Every legal schedule contains nine starts at least five positions apart. Each retained start has probability 9/3,270. The mean is fixed. A breach occurs when the cost per miss exceeds 100 millionths of half-Brier loss above Average. The dates, price tapes and support have all been seen before. These constructed probability laws make no prediction of outage frequencies.

## How small is the remaining gap?

Allow a different law each date. Give all 76 dates equal probability. The mean minimum is now in **[0.32079012%, 0.32079772%]**. The earlier interval at the same precision was [0.32079012%, 0.32230807%]. Both intervals round outwards. Using the exact endpoints gives a drop in width of about **99.50%**, to 0.000007592 percentage points. This gap is optimization uncertainty on fixed inputs. It does not measure uncertainty about future markets.

Most of the improvement comes from the attained schedules. The [price argument](FRACTIONAL-PROOF.md) also rules out all eight old lower endpoints because a sum of recorded binary fractions cannot equal the decimal cutoff. In units of one ticket out of 3,270 the lifts range from about 3.3 × 10⁻¹⁶ to 5.2 × 10⁻¹⁵. These are of mathematical interest only. Even an exact optimum here would be conditional on the recorded precision and loss definition.

![The weighted witnesses and residual gaps on all eight dates](../results/fractional/figure.svg)

Write $b=3270\Pr(\text{breach})$. The second column is the smallest possible number of breaches in an equal-weight lottery of that many tickets. The third gives a lower bound on $b$ for any law, rounded down. The fraction gives the attained $b$ with variable weights. Divide by 3,270 for a probability. Overrun and severity use millionths of half-Brier per missed forecast. Overrun counts safe tickets as zero. Severity averages over breaches alone.

| 2026 date | Equal | Lower | Attained | Approx. | Overrun | Severity | Distinct rows |
|---|---:|---:|---:|---:|---:|---:|---:|
| 10-02 | 8 | 7.627821 | 351/46 | 7.630435 | 3.29 | 1,410.90 | 9,805 |
| 10-04 | 22 | 21.877615 | 547/25 | 21.880000 | 18.61 | 2,782.03 | 893 |
| 10-06 | 10 | 9.548572 | 191/20 | 9.550000 | 4.50 | 1,539.35 | 4,409 |
| 10-08 | 10 | 9.284826 | 65/7 | 9.285714 | 4.61 | 1,622.79 | 1,739 |
| 10-27 | 11 | 10.929376 | 317/29 | 10.931034 | 5.69 | 1,703.02 | 5,325 |
| 10-29 | 15 | 14.286357 | 443/31 | 14.290323 | 8.56 | 1,958.14 | 4,725 |
| 10-31 | 13 | 12.400869 | 397/32 | 12.406250 | 4.85 | 1,277.07 | 6,017 |
| 11-28 | 20 | 19.272177 | 212/11 | 19.272727 | 8.16 | 1,384.56 | 2,162 |

For example, on **October 8**, assigning each ticket equal probability requires at least 10 breaches in 3,270 draws through the complete list. The new law has 65 breaches in a list seven times as long. Seven repetitions of the old optimum would have 70. Every start still appears exactly 63 times in either expanded list. The mean overrun *when a breach does occur* rises from 1,602.44 to 1,622.79 millionths. These two severity measurements concern the chosen witnesses. Another optimizer could have different severity.

## Why the witnesses settle a comparison

Give a ticket a nonnegative integer weight and put the total weight at $3270n$. Requiring $9n$ occurrences of every start fixes the marginals. The [generator](../scripts/fractional_study.py) tries fractional values of $b$, trades sets between rows to construct the safe part, then [completes the residual mass](../scripts/offsets.py). It measures the final number of breaches from the completed schedules. The proof that an upper endpoint is attainable depends only on those schedules and their exact multiplicities.

The equal-weight restriction has a second interpretation. In the bipartite graph of equal tickets and starts, every vertex has degree nine. Extract a perfect matching, remove it and repeat. This rearranges the starts **within each ticket** into nine columns, each a permutation of the retained IDs. General weights permit arbitrary joint laws with nine uniform marginal distributions by randomly permuting each ticket. See the [matching argument and precedents](RELATED.md). The [round-trip program](../scripts/permutation_gap.py) reconstructs every original row from the columns on these eight dates.

## Which searches missed?

An exchange of two tickets can fail even when three tickets can be repartitioned safely. For October 4, the pair search failed at 547/25 and 372/17, and also at the more demanding 897/41. More sweeps did not resolve the problem. On October 6 and November 28 it missed 191/20 and 212/11. Adding a bounded [three-ticket reassignment](FRACTIONAL-PROOF.md#what-changes-with-a-third-ticket) let the generator reach 547/25, 191/20 and 212/11. A failed search gives no lower bound. The [published targets](fractional_targets.csv) reproduce the final constructions. Both target selection and algorithm development used these dates.

The archive needs 35,075 distinct rows summed over the eight dates. [Exact daily fractions](../results/fractional/daily.csv) and the [compressed tickets](../results/fractional/tickets.csv.gz) are sufficient to check the upper endpoints against the original [loss tapes](../results/placement/tilt.npz).

## Check from the repository root

~~~sh
python -S verify_breach.py
python -S verify_fractional.py
python -S scripts/permutation_gap.py
~~~

Use `python -S scripts/permutation_gap.py --date 2026-10-02 --write columns.csv` to extract one array to a new file. Row order is ticket order. Column order has no chronological meaning. The first two checks reconstruct the exact price and probability inequalities and score both archives. The last command checks the combinatorial representation. The [full replay](CHECKS.md) also rebuilds the market inputs and witnesses.
