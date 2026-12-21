# A low breach rate can hide much bigger misses

[Try the two objectives](../frequency.html) · [Design](BREACH.md) · [Every date](../results/breach/daily.csv) · [All tickets](../results/breach/tickets.csv.gz) · [Check the certificates](../verify_breach.py)

On November 8, concentrating the unavoidable losses into as few schedules as possible reduced the number of breaches from **99 to 18** out of 3,270 compared with one minimum-overrun construction. The average size of a breach rose **6.57×**. In both cases the same starts had the same probabilities. Every schedule missed the same number of forecasts.

This was one construction with the fewest breaches. A [later optimization](FRONTIER-RESULTS.md) holds the 18-breach limit and lowers expected overrun by 5.85%. Even then, severity on a breach is 3,321.46 millionths per miss, over six times the value with 99 breaches.

![The two lotteries on November 8. The rare-breach example has 18 breaches averaging 3,527.84 millionths above the limit. The other has 99 averaging 536.80.](../results/breach/figure.svg)

The mean loss increase over Average on this tape was 98.295862 millionths of half-Brier per miss. Subtract the 100 limit and count only positive amounts. Averaging those amounts **over all tickets**, including zeros, gives expected overrun. Averaging **over breaches only** gives conditional severity. The first equals breach probability times the second whenever a breach is possible.

| November 8 lottery | Breaches | Probability | Expected overrun | Conditional severity |
|---|---:|---:|---:|---:|
| [Chronological](DEPENDENCE-RESULTS.md) | 324 | 9.91% | 19.06 | 192.37 |
| [Minimum expected overrun](LOWER-RESULTS.md) | 99 | 3.03% | 16.25 | 536.80 |
| [Minimum breach probability](../scripts/breach_study.py) | 18 | 0.55% | 19.42 | 3,527.84 |

The last two columns are millionths. Chronological sampling gives a reference point. Each of the other lotteries optimizes one objective. Another minimizer may have different severity or frequency. The viewer mixes those two examples. A [later optimization](FRONTIER-RESULTS.md) finds the true frontier on 20 dates, including this one. The original line is retained as a feasible comparison.

## Two starts prove the answer on November 8

A legal ticket has $K=9$ start indices. Adjacent starts must be at least five indices apart. The support contains the same $M=3270$ highest loss increases under Tilted at 1.10× as in the [overrun study](LOWER.md). For each retained start, the inclusion probability is $K/M$.

For each start, force it into a ticket and find the cheapest legal combination of eight companions. On November 8 **eleven** starts exceed the limit even with their best possible companions. In particular **2805 and 2807** are too close to occur together. Their two events are disjoint and either guarantees a breach. Every distribution therefore has breach probability at least $2K/M=18/3270$. The submitted lottery attains exactly 18. The argument also covers unequal ticket weights.

## All 76 dates

Use each date's own retained starts and choose a separate distribution on each date. All supports and prices depend on the observed tape. The dates have equal weight.

| Ticket construction | Breach probability | Expected overrun | Mean overrun given a breach |
|---|---:|---:|---:|
| Chronological systematic sampling | 35.592709% | 33.803528 | 94.973181 |
| Minimum-overrun witness | 14.521970% | 3.493891 | 24.059343 |
| Minimum count with 3,270 equal tickets | 0.322308% | 7.115937 | 2,207.805934 |

In a [subsequent study of fractional ticket weights](FRACTIONAL-RESULTS.md), a larger lottery improved the breach probability on every one of the eight dates left open below. The original bounds here retain the information available before that search.

The three rates correspond to 88,455, 36,090 and 801 breaches among 248,520 tickets per construction. The last column pools breached tickets, weighting a date by its number of breaches. Chronological sampling breaches on every date. Both optimized lotteries avoid breaches entirely on seven dates, where conditional severity is undefined. On 50 dates the minimum-count witness has fewer breaches and more expected overrun than the minimum-overrun witness. On the other 26 both totals coincide.

**With 3,270 equiprobable tickets per date, all 76 minima are proved.** Allowing an arbitrary distribution, 68 minima are proved and the equal-date mean minimum lies between **0.320790% and 0.322309%** (rounded outwards). On the other eight dates the original intervals were as follows. A lower endpoint is a bound, not necessarily achievable.

| Date in 2026 | Lower bound × 3,270, rounded down | Attained × 3,270 |
|---|---:|---:|
| Oct 2 | 7.6278 | 8 |
| Oct 4 | 21.8776 | 22 |
| Oct 6 | 9.5485 | 10 |
| Oct 8 | 9.2848 | 10 |
| Oct 27 | 10.9293 | 11 |
| Oct 29 | 14.2863 | 15 |
| Oct 31 | 12.4008 | 13 |
| Nov 28 | 19.2721 | 20 |

## Certificates

Let $x_i$ be the recorded binary64 loss increase at start $i$ minus the exact decimal limit $1/10000$. The event $B$ is a ticket with strictly positive signed sum. Write $b=M\Pr(B)$. With $M$ equiprobable tickets, $b$ is an integer. General distributions allow fractional $b$.

**Forced starts.** Let $U$ contain every start for which even the cheapest legal ticket has positive signed sum. The expected number of forced starts is $K|U|/M$. There can be at most $K$ on a breach and none otherwise. If $w$ is the largest number of forced starts in any five consecutive positions, at most one of those $w$ can occur together. Hence

$$
b\ \ge\ \max(|U|, Kw).
$$

The search first tests easy cases by the eight smallest costs or a legal greedy completion. If necessary it solves a forced-start interval problem. The checker constructs its own forward and backward tables, combining the cheapest $j$ starts before the anchor and $8-j$ after it.

**Price capacity.** Fix any $t\ge0$ and set

$$
y_i=(x_i-8t)_+-(-x_i-t)_+,\qquad V=\sum_i y_i .
$$

A ticket with no $x_i>8t$ has nonpositive price. If it has $h\ge1$ such starts, its price is at most its signed sum minus $9(h-1)t$. Thus a nonbreaching ticket always has nonpositive price. With $z_i=M\Pr(i\text{ included and }B)$,

$$
K V \ \le\ \sum_i z_i y_i,\qquad
0\le z_i\le \min(K,b),\qquad \sum_i z_i=Kb.
$$

For $V>0$ write the prices in descending order. Put $P_j=\sum_{i=1}^j y_i$.

- Since each $z_i\le b$, the right side is at most $bP_K$. This gives $b\ge K V/P_K$.
- Since each $z_i\le K$, put full mass on the largest prices before the smaller ones. If $P_{j-1}<V\le P_j$ at the first crossing, at least $j-1+(V-P_{j-1})/y_j$ units of capacity are needed. Equivalently bound $V$ by $s b+\sum_i(y_i-s)_+$ at $s=y_j$.

The search tests zero and nonnegative breakpoints $-x_i$ and $x_i/8$. Only the submitted price must be valid. The checker uses exact fractions and both inequalities. It takes the larger of the price and forced bounds. Rounding **up** is justified only for the equal-ticket problem.

## What changed during the search?

The first search matched the forced-start bound on 68 dates. It found nine breaches on October 2 and twelve on October 27. After deriving the price bound, two refinements reached eight and eleven respectively. On October 2 the same nine high-cost starts spend eight copies each in the high-cost block. Their ninth copies must fit on safe tickets. On October 27 the construction gives the remaining positive-price starts separate rows with low-cost companions. It revisits failed swaps after other rows have traded. All builds check the actual tickets. The protocol permits exploratory refinements on these dates.

Run **python -S verify_breach.py** from the repository root. The checker rebuilds both archives' totals and tests 497,040 schedules against the corresponding tape without a solver or third-party packages. The [full replay](CHECKS.md) regenerates the forecasts, both lotteries, displays and estimates.

## Related work

[Padmanabhan et al.](https://arxiv.org/abs/2109.01591) bound tail probabilities for combinatorial optima with random objective coefficients of known marginals. Here the objective coefficients are fixed, the schedule itself is random, and the constraints include both start exclusions and exact marginal frequencies. The concrete contribution is a set of checkable bounds and matching lotteries for this specific scheduling problem. No priority is claimed for bounding risk under unknown dependence.

These probabilities describe hypothetical timing laws selected with hindsight. They cannot be used as measured outage rates. The earlier deployment criteria were unchanged.
