# How much does 10% uncertainty about outage timing cost?

[Local protocol](TILT.md) · [C++ kernel](../src/tilt.cpp) · [Distribution constructor](../src/tilt.py) · [Delayed forecast construction](RESERVE-METHOD.md)

The first safeguard pays for changes in the average over all hypothetical starts. Suppose each possible start can be up to **10% more likely** to be missed than under equal marginal inclusion. A small shift is enough to delete the most favorable 327 starts out of 3,597. The resulting average over the remaining 3,270 is a sharp, attainable worst case, even with exactly nine non-overlapping stalls and a required refresh between them.

The construction combines two established ideas, the tail-risk representation of [Rockafellar and Uryasev](https://sites.math.washington.edu/~rtr/papers/rtr187-CVaR2.pdf) and [unequal-probability systematic sampling](https://www.insee.fr/en/statistiques/fichier/3635545/imet131-n-chapitre-10.pdf#page=12). The project connects those objects to spacing-constrained outage schedules and an integer rule for protecting a delayed forecast stream.

## From schedules to marginal risk

Fix a tape and a causal forecast stream that does not change in response to subscriber failures. At each of $N$ possible starts let $d_i$ be the four-slot mean excess loss versus Average. A schedule contains $K$ starts separated by at least five positions. For a possibly price-dependent law over such schedules, the expected per-miss excess is

$$
\mathbb E\left[\frac1K\sum_{i\in A} d_i\right]=\sum_i w_i d_i,\qquad w_i=\Pr(i\in A)/K.
$$

Let $\gamma\ge1$ cap the marginal likelihood ratio, so that $0\le w_i\le\gamma/N$ and $\sum_i w_i=1$. Fill the capacity of the highest losses first. Any mass at a lower loss while a higher one has slack can move uphill. This is the usual upper-tail mean, with a fractional boundary item. At $\gamma=11/10$, write $10N=11u+v$, $0\le v<11$. With descending order statistics the maximum is

$$
\rho_N(d)=\frac{11\sum_{i=1}^u d_{(i)}+v d_{(u+1)}}{10N}.
$$

This relaxation ignores spacing. It always supplies an upper bound. For a full session, even at twice the uniform inclusion rate, $5K\gamma/N<1$. Under that condition the value is **exact**.

### Turning the maximizing weights into legal outage schedules

Let $p_i=K w_i$ and $c_j=\sum_{i\le j}p_i$, with $c_0=0$ and starts indexed from 1 here. Assign start $j$ to the half-open interval $[c_{j-1},c_j)$. Draw one $U$ uniformly in $[0,1)$. Select the intervals containing $U,U+1,\ldots,U+K-1$. Each interval has length at most one and is hit with probability exactly $p_i$. Any five consecutive intervals have total length at most one. Two points spaced by one cannot both lie in such a half-open interval, even at a tie. This gives exactly $K$ legally separated starts.

This construction is systematic probability-proportional-to-size sampling in time order. The special feature here is the spacing certificate. For the rational cap, multiply by the common denominator and divide all masses and the denominator by their joint gcd. Every integer offset below the reduced denominator is equally likely. The code enumerates that finite distribution, verifies every separation and counts every inclusion. At 3,597 starts, nine stalls and multiplier 1.10 there are **1,090** offsets. Each of the 3,270 selected starts appears three times. The maximizing law is a stress witness, not an empirical estimate of how a production system loses updates.

## What makes the online constraint feasible?

A favorable outlier can drop out of a later tail as the order statistics change. Whole-history nonpositive mean alone is insufficient. Introduce a lower floor on the credit assigned to large improvements. Take $b=0.000099$ and $z_i=\max(d_i,-10b)$, using the rounded baseline. Require $\rho_N(z)\le b$ at every prefix. Actual losses are scored without the floor.

**Lemma.** Appending a zero to any feasible prefix preserves feasibility. For a finite list, the tail formula also equals

$$
\min_\tau\left\{\tau+\frac{\gamma}{N}\sum_i(z_i-\tau)_+\right\}.
$$

For any $\tau$ the expression upper-bounds the capped weighted sum. Equality follows by placing $\tau$ at the boundary order statistic. At a feasible minimum choose $-10b\le\tau\le b$ because all values are at least $-10b$ and the objective is at least $\tau$. For that same threshold, appending zero gives the weighted average of the old objective and $\tau+\gamma(0-\tau)_+$. For $\tau\ge0$ the latter is at most $b$. For $\tau<0$ it is $-\tau/10\le b$. This proves the lemma. Level zero exactly reproduces the rounded baseline and bootstraps an empty account.

At live start $i$ (zero-based), labels through $i-2$ are known. Earlier accepted levels were required to pass for every possible completion of the outstanding labels. Observing the next required label restricts those completions. A zero level is still feasible for every remaining one. By induction the account cannot run out of valid actions. Unobserved labels are never replaced by guesses. The guarantee requires the publisher to keep the observation stream alive and on time.

**Why limit favorable credit?** Take nine excesses of 0.00012 and one of −0.003. The worst capped average is 0.0000888 at length ten. Appending zero makes it 0.000108 at length eleven because the largest credit falls out entirely. An account that appeared solvent can breach its limit while taking no new risk. Clipping rules out this example.

## Computing the highest affordable level

Use the original integer grid and [excess-loss numerator](RESERVE-METHOD.md). One unit is $1/S$, with $S=8(10^7\cdot16384)^2$. All four ages of one start share one level. Given a possible completion, its extra loss is convex quadratic in that level. Taking the maximum with the credit floor, then the worst weighted mean, then a maximum over completions preserves convexity. The feasible integer levels form a prefix from zero. Bisection followed by checking the chosen level and its successor gives a local optimum.

There are up to four prior incomplete starts. Their labels involve at most four common unknown targets $i-1,\ldots,i+2$. Enumerate their $3^4=81$ joint assignments. Only the current start uses $i+3$, so maximize that term directly. The separate variant maximizes each outstanding age independently, allowing contradictory predictions of the same target to face different outcomes.

For one assignment, sort the $N-1$ prior charges. Let $T_u$ be the sum of the largest $u$ and $y_j$ their descending order statistics. The numerator after appending a proposed charge $x$ is the maximum of the available expressions below.

| Capacity given to the new item | Numerator | When available |
|---|---|---|
| Zero | $11T_u+v y_{u+1}$ | $u<N-1$ or $v=0$ with the last term omitted |
| Full | $11T_u-(11-v)y_u+11x$ | $u>0$ |
| Fractional | $11T_u+v x$ | $v>0$ |

These are the three possible roles of the new item in the sorted formula. A settled history with $p$ incomplete starts needs only its top $u-p$ sum, the weakest item in that sum when present and at most the next $p+1$ values. The rest cannot affect the boundary. Since $p\le4$, $u\ge p$. The ordered history grows in logarithmic time per settlement. Each search has a fixed maximum number of completions and levels. This implementation uses linear history storage.

### What the guarantee actually covers

The weighted bound concerns the clipped charges against a baseline on a $10^7$ grid. After clipping tiny roundoff, the quantizer permits up to 1.0001 ticks of displacement per coordinate. The [baseline rounding argument](RESERVE-METHOD.md#returning-to-the-original-baseline) bounds the change in three-class half-Brier by $3.01\times10^{-7}$, including the input tolerance. A weighted mean with nonnegative weights summing to one preserves this bound. Thus the exact rational forecasts have expected excess below **0.000099301**, within the 0.0001 budget for every supported law. An individual outage can still cost more. The cap is a stress assumption. The fitted proposal can still lose in regret, damage, trading costs or processing time.
