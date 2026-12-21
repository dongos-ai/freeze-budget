# The same outage probabilities can hide twice the overrun

[Inspect one start](../dependence.html) · [Post hoc plan](DEPENDENCE.md) · [Daily estimates](../results/dependence/daily.csv) · [One-date certificate](../scripts/joint_certificate.py) · [All forward endpoints](LOWER-RESULTS.md)

**Every start has exactly the same probability in the two lotteries.** The nine stalls still cost the same in expectation. Changing which starts occur together doubles the average overrun on the forward Tilted panel. Breaches become less frequent on all 76 dates.

![On all 76 dates at the cap, separating Tilted starts by loss raises expected overrun and lowers the chance of breaching the limit.](../results/dependence/figure.svg)

## The question changes after the expectation is protected

The [earlier guarantee](TILT-METHOD.md) bounds the mean loss increase over Average. Let $D$ be that increase per missed forecast on a particular nine-stall schedule. Use a tolerance $b=0.0001$. The **overrun** is $\max(0,D-b)$. Customers whose losses fell do not offset customers whose losses exceeded the limit. The expectation includes zeroes and can be positive even when $\mathbb E[D]<b$.

On 8 November 2026, keep the same 3,270 starts as the [1.10 stress example](../tilt.html). Give every retained start probability 9/3,270 and the rest zero. In each of three constructions, draw a ticket uniformly from 0 through 3,269. The viewer numbers these tickets 1 through 3,270. Each specifies nine starts and a refresh between stalls. Each retained start appears on exactly nine tickets.

| How the starts are grouped | Mean increase | Expected overrun | Tickets over the limit | Breach probability |
|---|---:|---:|---:|---:|
| Offset the largest losses | 98.295862 | **16.251810** | 99 | 3.03% |
| Chronological | 98.295862 | 19.060034 | 324 | 9.91% |
| Separate above and below the limit | 98.295862 | **23.372229** | 243 | 7.43% |

Losses are millionths of half-Brier. The overrun endpoints are **sharp for this tape and these prescribed marginals**, even allowing arbitrary random distributions over valid schedules. The breach probabilities describe three witnesses. They are not optimized. A mixture of the extreme laws attains any overrun between the endpoints.

Try start 3, occurrence 1 in the [viewer](../dependence.html). The three schedules have costs 61.83, 108.76 and 175.79. The selected start is identical. Its eight companions differ. The chronological witness lists each original offset three times to make the ticket counts comparable.

## An upper bound and a matching distribution

Write $y_i=d_i-b$ for a start's signed excess over the limit, $K=9$, and $M$ for the number retained. For any schedule $A$,

$$
\left(\sum_{i\in A}y_i\right)_+\le \sum_{i\in A}(y_i)_+
\quad\Longrightarrow\quad
L=\mathbb E[(D-b)_+]\le \frac{1}{M}\sum_i(y_i)_+ .
$$

Equality holds whenever no chosen schedule mixes strictly positive and strictly negative entries. Split the starts by sign, assigning zeros to the nonpositive group. Select a group in proportion to its size. Draw from within it by the [chronological systematic rule](DEPENDENCE.md#two-joint-distributions). Each start still appears with probability $K/M$. When the groups are large enough and spread out, every resulting schedule respects the five-position separation. The implementation checks them all.

This upper bound is also sharp under the **one-sided 1.10 cap** if the retained set contains the 3,270 highest $d_i$ and the split construction succeeds. For any other legal law, the same inequality bounds its overrun by a linear average of $(y_i)_+$. Those values increase monotonically with $d_i$, so the retained set maximizes that upper bound. The lower bound below requires the individual marginals to stay fixed.

## A lower bound with an exact certificate

The constructive lower bound is an additional exploratory calculation on the designated midpoint. A schedule can use below-limit costs to offset costly starts, but it has only eight other places. Let $H$ contain the $h$ largest positive starts. Let $F$ be the event that a schedule includes at least one of them. Let $y^-_{(j)}$ be the negative entries sorted from most negative upward, padded with zeros.

1. Dropping the positive part on $F$ and ignoring schedules outside $F$ can only lower the objective.
2. Every start in $H$ contributes all its mass $K/M$ on $F$. Other positive contributions may be ignored.
3. For every schedule hitting $H$, the number of companion starts outside $H$ is at most $(K-1)|A\cap H|$. Their expected count on $F$ is therefore at most $(K-1)hK/M$. No single negative start can contribute more than $K/M$ of probability. Fill that capacity with the most negative values first.

After dividing by $K$, this gives

$$
L\ge\frac1M\left(\sum_{i\in H}y_i+\sum_{j=1}^{(K-1)h}y^-_{(j)}\right).
$$

Compare every $h$ with zero and the signed average. For the midpoint the strongest of these bounds uses **11 large starts and 88 companions**. Place one large start in each of eleven rows. Sort the 88 by time and deal them cyclically into the rows. Each row still exceeds the limit. For each of the remaining 232 positive starts, take the eight most favorable unused starts compatible with the choices already made, one at a time. Each of those rows falls below the limit. Give each row nine tickets. Use the chronological construction on the 1,083 leftover starts.

Greedy assignment can fail on other tapes. Here the executable checks membership, spacing, multiplicities and equality to the lower bound. It converts the stored binary64 values and the exact decimal threshold to integers with a common denominator. Both equalities hold **without a tolerance**. The certificate relies on the archived loss vector. It requires no optimizer and makes no claim about exact real-valued prices.

## What repeated across dates?

Each row averages equally over dates. Equal inclusion uses all 3,597 starts. Capped uses the 3,270 most costly starts for the named policy. The table compares the chronological rule with the maximizing split **within** each row. A capped comparison between policies can involve different support sets.

| Dates | Policy | Inclusion | Mean increase | Overrun by time | Maximum overrun | Breach by time | Breach under split |
|---|---|---|---:|---:|---:|---:|---:|
| 76 forward | Guarded | Equal | 3.46 | 514.75 | 1,052.65 | 39.45% | 22.43% |
| 76 forward | Guarded | Capped | 819.47 | 823.44 | 1,157.91 | 59.94% | 24.67% |
| 76 forward | Tilted | Equal | 17.28 | 20.71 | 61.69 | 21.22% | 14.62% |
| **76 forward** | **Tilted** | **Capped** | **98.67** | **33.80** | **67.86** | **35.59%** | **16.08%** |
| 119 earlier | Guarded | Equal | −57.36 | 419.66 | 892.94 | 38.55% | 17.36% |
| 119 earlier | Guarded | Capped | 670.28 | 680.48 | 982.24 | 58.61% | 19.09% |
| 119 earlier | Tilted | Equal | 27.63 | 15.97 | 42.90 | 19.21% | 10.93% |
| 119 earlier | Tilted | Capped | 98.82 | 25.87 | 47.18 | 32.99% | 12.02% |

The split law was feasible in **780 of 780** comparisons and strictly increased overrun in all 780. It attains the upper bound in each case. The midpoint example above supplies a matching lower construction. A [subsequent certificate search](LOWER-RESULTS.md) established sharp lower endpoints on all 76 forward Tilted dates at 1.10×. The calculations use the same historical data as the original stress study. The earlier panel still missed its [coverage requirement](PLACEMENT-RESULTS.md#the-one-day-coverage-miss). These are mathematical stress distributions chosen after observing losses. No subscriber outage data were used.

## Check it offline

~~~sh
python -S scripts/joint_certificate.py
python -S verify_dependence.py
~~~

The first command checks all 9,810 midpoint tickets with integer arithmetic. The second independently recovers daily metrics and the strict inequality using [the deposited tapes](../results/placement/). Both daily implementations compare the binary64 inputs with the exact decimal limit using integers. The final CSV ratios are rounded. Their comparison allows an absolute tolerance of 10⁻¹⁴. Run [the Linux replay](CHECKS.md) to regenerate the outputs, with the full option for reconstruction from quote archives. No portfolio return or profit is being estimated.
