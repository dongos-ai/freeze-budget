# Exact overrun bounds on all forward tapes

[Design record](LOWER.md) · [Daily bounds](../results/lower/daily.csv) · [Actual tickets](../results/lower/tickets.csv.gz) · [Dual prices](../results/lower/duals.json) · [Independent verifier](../verify_lower.py)

**On each of 76 dates a legal lottery attained the exact minimum overrun.** Equal weighting across the 76 dates gives the following conditional means in millionths of half-Brier loss per missed forecast.

| Grouping of the same starts | Expected overrun |
|---|---:|
| Smallest allowed | 3.493891 |
| Chronological systematic sampling | 33.803528 |
| Largest allowed | 67.855092 |

Each endpoint uses a separate schedule distribution for each date. All three have the same equal-date mean increase of **98.67** millionths. The expected increase is below the 100 limit on **every individual date**. Even so, the minimum overrun is strictly positive on **69 of 76 dates**. A customer can face unavoidable downside within a day, even before averaging across days. The first and last rows are extremal for **expected overrun**. A schedule counts zero below the limit. Above it, a schedule counts the amount over the limit. Minimizing the number of breaches would be another problem.

![Attainable intervals for all 76 dates with chronological placement marked](../results/lower/figure.svg)

The [interactive calendar](../dependence.html#calendar) puts the example in context. November 8 has the narrowest interval, 16.25–23.37. The next date has the widest, 0.82–165.89. These examples were identified after calculating the endpoints.

## What is being optimized?

Take one day's 3,597 possible stall starts. As in the [earlier experiment](DEPENDENCE-RESULTS.md), keep the 3,270 highest loss increases under Tilted at the one-sided 1.10× cap. The support can change across days. Set $M=3270$, $K=9$. Each retained start must have probability $K/M$ of inclusion. Every schedule has exactly $K$ starts with gaps of at least five indices.

Let $x_i$ be a retained start’s mean excess over Average minus the exact threshold $1/10000$. Write $S(A)=\sum_{i\in A}x_i$. The target is $\mathbb E[S(A)_+]/K$ over **all** distributions with these marginal probabilities, including distributions with unequal or irrational weights. For a certificate it suffices to find one concrete distribution attaining a universal bound.

The [upper bound](DEPENDENCE-RESULTS.md#an-upper-bound-and-a-matching-distribution) is $\sum_i (x_i)_+/M$. The split by sign attains it. For the lower endpoint the analysis uses three levels of proof. All use the exact stored binary64 values. No tolerance is used to claim equality.

## 1. Count the available companion slots

Choose the $h$ starts with largest positive values. On a ticket containing $q\ge 1$ of them, there are $K-q\le(K-1)q$ other starts. The expected number of these other starts over the event is at most $(K-1)hK/M$. Each start can fill at most $K/M$ of that expectation. In the most favorable relaxation their contributions use up to $8h$ of the most negative values. Hence

$$
M\,\mathbb E[S(A)_+]/K
\ge \sum_{i\in H_h} x_i+\sum_{j=1}^{8h}\min(0,x_{(j)}),
$$

where the order statistics are ascending and missing negative values contribute zero. Take the maximum over $h$, zero and the total signed sum. On 8 November this needs 11 starts and 88 companions. The [walkthrough](../dependence.html#inspect) has a different, simpler optimal construction on that date. Optimal schedules need not be unique.

## 2. A particular start has to appear

Some favorable companions cannot share a ticket. For the largest start $a$, let $C_a$ be the smallest signed ticket sum among legal tickets containing $a$. Every distribution must place $a$ with probability $K/M$. The target is therefore at least $(C_a)_+/M$.

Remove starts closer than five slots to $a$. Pick exactly eight more by interval dynamic programming. The [constructor](../scripts/lower_certificates.py) stores predecessor choices. The [checker](../verify_lower.py) stores only improvements in prefix cost at each cardinality. On October 19 two cheap starts were only one index apart. On November 6 the separation was three indices. The forced-start calculation raised the respective bounds from 0.093052 to 0.093931 and from 0.108039 to 0.108919 millionths.

## 3. Price individual starts

On October 29 even the best eight ordinary companions could not make the elementary construction work for both weak high starts. Let $y_i$ be a price for each retained start. If every legal ticket obeys

$$
\sum_{i\in A} y_i\le S(A)_+,
$$

taking expectations immediately proves a lower bound of $\sum_i y_i/M$. A proposed price vector has to work even on the tickets the constructor never uses.

The checker partitions the starts into the highest $h$ values, denoted by $H$, and their possible companions. For positive constants $t,p$, define a bonus $b_i=y_i-x_i+8t$ for $i\in H$ and a discount $d_j=t+x_j-y_j$ otherwise. Require $y_j\le0$ and $d_j\ge0$ on the companions, and $\sum_{i\in H}(b_i)_+\le9t$. These are sufficient conditions for two cases.

- **No high starts.** Every price in the ticket is nonpositive.
- **At least two high starts.** If $q=|A\cap H|\ge2$, subtract $S(A)$ from the ticket price. The result is $\sum_{i\in A\cap H}b_i-\sum_{j\in A\setminus H}d_j-9(q-1)t\le0$.

With exactly **one high start** $i$, the difference is $b_i-\sum_j d_j$. It suffices that $b_i\le0$ or that the companion discounts cover the bonus. Mark each companion with $d_j\ge p$. Any remaining potential violation uses at most $\lceil b_i/p\rceil-1$ marked starts. For each positive bonus the checker computes the *largest* total companion price among the remaining legal rows. It removes the forced start and its neighbors and uses a second interval dynamic program with state equal to prefix length, count and number marked. The optimum plus $y_i$ must be nonpositive, or the row must be impossible.

This proves the inequality for every possible schedule without listing all combinations. On October 29 the 169 high starts included two with positive bonuses. Exchanging two companions and pricing the conflicts sharpened the lower bound from 7.491784247 to 7.491787387 millionths. The difference is tiny in magnitude. It matters because the original bound could never have a matching ticket law. The dual values are in descending loss order, with earlier start first at ties. The stored integer scale gives the denominator. Only feasibility matters to the checker. It never needs to reproduce the search that proposed those prices.

## What the search achieved

The first implementation matched the elementary lower bound on 58 of 76 dates. Balancing companion costs and repairing clashes closed 15 of the remaining gaps. The forced-start refinement closed two. One date required a new dual certificate. The constructive search uses balanced rows, swaps and deterministic ticket repetition. It can fail on other inputs. The proof of optimality is agreement between the bound and a valid lottery.

Run `python -S verify_lower.py` to check 248,520 tickets and 2,236,680 individual placements without NumPy, a compiler, a solver or network access. For every date the checker rebuilds the support, confirms each start occurs exactly nine times, enforces size and spacing, and sums the realized positive parts. Each ticket has probability $1/M$. Equality means the integer sum of those parts equals $K$ times the integer bound numerator. The [complete replay](CHECKS.md) regenerates the tickets.

This is a constructive result on specified cost vectors. It is exploratory, uses values already observed and makes no frequency estimate for service incidents. The policy tests and the failed earlier coverage criterion remain unchanged.

## Relation to earlier work

Uncertain dependence at fixed marginals has a substantial literature. [Bartl et al.](https://arxiv.org/abs/1709.00641) study transport duality under marginal and dependence constraints. Here the day supplies a finite list of prices, and the allowed support consists of legal nine-stall schedules. The deliverable is the matching schedules and a checkable bound for this particular support and objective. There is no claim of priority for duality or general optimality of the construction algorithm.
