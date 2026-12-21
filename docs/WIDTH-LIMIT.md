# Why the reversals continue at arbitrarily large widths

**Post-study consequence of the [finite-width results](RESOLUTION-RESULTS.md).** The 76-date mean has infinitely many strict local minima. Yet at every exact width $q$ the best breach probability is within $1/q$ of its unrestricted minimum. Both statements follow from the certificates and the structure of the tickets.

## Fix one date

Keep the 3,270 retained starts, their recorded costs and the breach rule fixed. A ticket names nine starts separated by at least five slots. It breaches if their mean excess over Average exceeds $1/10000$. Each retained start must appear with probability $9/3270$.

Let $b_*$ be the minimum of $3270\Pr(\text{breach})$ over arbitrary ticket probabilities. At integer width $q\ge1$, let $F(q)$ be the minimum breach **count** among $3270q$ equally likely tickets, allowing repetitions. The optimal rate is $F(q)/(3270q)$. Set $F(0)=0$ for joins.

## A finite width always attains the minimum

Write $M=3270$. Form a matrix $A$ with one row per start and one column per legal ticket. A one marks a start in that ticket. The constraints on ticket probabilities $\pi$ are

$$
A\pi=(9/M)\mathbf 1,\qquad \pi\ge 0.
$$

Every column contains nine ones, so summing the equations gives $\sum_j\pi_j=1$. The width-one table proves feasibility. There are finitely many tickets and each has a fixed breach indicator. The linear objective therefore attains its minimum at a vertex of this bounded polytope.

The $s$ columns with positive weight at that vertex are independent. Otherwise a small perturbation in either direction along a dependence would preserve feasibility, contradicting extremality. In particular $s\le M$. Select $s$ rows giving an invertible square submatrix $B$ on these columns. Each column has Euclidean norm at most three, so Hadamard's inequality gives

$$
1\le d=|\det B|\le 3^s\le 3^M.
$$

Solving the selected equations by Cramer's rule makes every $Md\pi_j$ an integer. These multiplicities give a table at width $d$ with exactly $db_*$ breaches. This is an existence bound. The smallest attaining width may be much smaller.

## A rate bound at every width

An exact table at width $d$ might be impractically large. Instead start with **any** feasible law $\pi$ on $s$ distinct tickets. At the requested width $q$, keep $\lfloor Mq\pi_j\rfloor$ copies of each ticket. Write $f_j$ for the discarded fractional part. The number of rows still needed is the integer $R=\sum_j f_j\le s-1$.

Each start needs an integer number of further appearances, namely $9q$ minus the number kept. These deficits are $Af$ and sum to $9R$. Within any five consecutive slots they sum to at most $R$, since each ticket contributing to $f$ uses at most one start there.

If $R>0$, write out the missing start IDs in increasing order with repetitions, indexing from zero. For each $u=0,\ldots,R-1$, make a ticket from positions $u,u+R,\ldots,u+8R$. Every position is used once. Two starts closer than five slots would lie in a consecutive block of at most $R$ positions, so they cannot occur on the same ticket. This is the [offset construction](../scripts/offsets.py). When $R=0$ the floors already give the table.

The fractional remainder and its replacement each contribute between zero and $R$ breaches. Thus the absolute change in probability is at most $R/(Mq)$. Applying this to an optimal vertex gives

$$
0\le \frac{F(q)}{Mq}-\frac{b_*}{M}
\le \frac{M-1}{Mq}<\frac1q.
$$

The [resizer](../scripts/resize_lottery.py) takes a rational law encoded by integer weights and returns the new weights and $R$. The input can have more than $M$ distinct tickets, so use its own $R$ or $s-1$ in the numerator. The same bound holds for the change in the mean of any ticket penalty in $[0,1]$. It measures error relative to the supplied law. Interpreting a breach-rate difference as a gap to the unrestricted minimum requires independent proof that the input is optimal.

## An exact recurrence on the verified widths

Let $d$ be any width attaining the unrestricted minimum. Joining its table to an optimal width-$q$ table preserves the inclusion counts. Integrality supplies the other inequality.

$$
\lceil(q+d)b_*\rceil\le F(q+d)\le F(q)+db_*.
$$

For $1\le r\le32$, the study attained $F(r)=\lceil rL\rceil$ using a proved lower bound $L\le b_*$. Since $F(r)\ge\lceil rb_*\rceil$, both ceilings agree. This also holds at $r=0$ by convention. Repeating the join gives, for every integer $n\ge0$,

$$
F(nd+r)=ndb_*+F(r)=\lceil(nd+r)b_*\rceil.
$$

In general the integer gap $F(q)-\lceil qb_*\rceil$ is nonnegative and cannot increase on stepping from $q$ to $q+d$, since the ceiling increases by exactly $db_*$. It eventually stabilizes along each residue. Thus the gap is eventually periodic. Whether it vanishes at every width remains open.

## An explicit infinite sequence

On [October 4](SHARP-FOUR.md), the certificate gives

$$
b_*=m/d,\qquad m=115502051653061281,\qquad d=5279462573028040
$$

in lowest terms, with a matching width-$d$ table. For every $n\ge1$, width $nd$ attains the unrestricted rate with $nm$ breaches. Neither neighbor can attain it since $d$ divides neither $nd-1$ nor $nd+1$. In particular, $F(nd+1)=nm+22$. The exact rise in breach probability on adding one unit of width is

$$
\frac{22-b_*}{3270(nd+1)}>0.
$$

## One width across all dates

The determinant bound gives one universal choice $D=\operatorname{lcm}(1,\ldots,3^{3270})$. Every date has an attaining width dividing $D$. A smaller bound on the **least** common attaining width $D_{\min}$ follows from this panel. The original tables attain the unrestricted minimum on 68 dates. October 4 has the explicit width $d_{\rm Oct4}=5279462573028040$ above. Multiply it by one attaining width for each of the other seven dates to obtain

$$
d_{\rm Oct4}\le D_{\min}\le d_{\rm Oct4}\,3^{7\cdot3270}.
$$

The lower bound holds because every attaining width on October 4 is divisible by $d_{\rm Oct4}$. The exact common minimum width and seven unrestricted prices remain unknown.

At every positive multiple $nD$, each date attains its own minimum. At either neighboring width October 4 pays strictly more, while no other date can improve on its minimum. Thus each $nD$ is a strict local minimum of the equal-date mean. The same argument applies separately to all eight dates whose [certified bounds](REWEIGHT-RESULTS.md) exclude integers.

In fact, let $P(q)$ denote the equal-date mean and $P_*$ the mean of the unrestricted minima. Averaging the recurrence above with $D$ in place of $d$ gives, for $1\le r\le32$,

$$
P(nD+r)-P_*=\frac{r}{nD+r}\bigl(P(r)-P_*\bigr).
$$

The factor is positive and increases with $r$ for $n>0$. Hence if $P(r+1)>P(r)$ for $1\le r<32$, then $P(nD+r+1)>P(nD+r)$ for every $n\ge1$. The size of each such rise tends to zero as $n$ grows.

With a **maximum** width, the old table stays available. Once the cap reaches $D_{\min}$, the best mean stays at the unrestricted minimum.

## All 31 changes recur

The [finite study](RESOLUTION-RESULTS.md) found 13 increases and 18 decreases in the 76-date mean. The recurrence proves all 31 return in the same positions after **any** width $t>0$ attaining the common minimum. This concerns the 32 widths immediately following $t$. It does not assert that the whole curve is periodic.

Let $H$ be the sum of the 76 unrestricted $b_*$ values. Let $C_r$ be the total optimized breach count across the dates at width $r$. Adding the proved lower bounds and using the width-32 assignments gives

$$
797 < \textstyle\sum_i L_i \le H\le C_{32}/32 = 25516/32 < 798.
$$

Set $\Delta=C_{r+1}-C_r$. Comparing fractions by cross multiplication, the sign of the change in mean at $t+r\to t+r+1$ is the sign of

$$
(r\Delta-C_r) + t(\Delta-H).
$$

The first term gives the observed direction. At each of the 13 rises the count increases by **at least 798**. At each of the 18 falls it increases by **at most 797**. The second term always has the same sign as the first. This argument uses only integer counts and the displayed bounds. It does not need the seven missing optima.

Repeat the calculation one date at a time using its lower price and its best achieved count per width. All **110** strict rises and **116** strict falls remain. The **2,108** comparisons from 68 dates with an exact width-one solution stay tied. The other **22** ties turn into strict rises since the tied rate exceeds the unrestricted optimum. For example, on October 4 the original widths 1 and 2 have 22 and 44 breaches. After adding an optimal table the first rate is closer to the minimum. The second has twice the excess count spread over a denominator less than twice as large.

| Direction in the 31 steps | Rises | Falls | Ties |
|---|---:|---:|---:|
| Panel mean, before or after adding a common optimal width | 13 | 18 | 0 |
| Daily comparisons before | 110 | 116 | 2,130 |
| Daily comparisons after | 132 | 116 | 2,108 |

[The check](../scripts/width_limit.py) refuses to infer a sign when the bounds do not suffice. Every comparison in this panel has a certified direction. These are mathematical consequences on known tapes. They are not additional observations.

## Generate a table without expanding it

[Change the number of copies](../resolution.html#beyond) and try the same widths offline. For the October 4 tape the [verifier](../verify_resolution.py) checks the shortest exact table, then builds legal schedules of the requested size. Specify a fresh CSV path to keep their multiplicities. Keep all counts as integers, including when parsing the [saved summary](../results/resolution/extended.json).

~~~sh
python -B -S verify_resolution.py --october-four 5279462573028040
python -B -S verify_resolution.py --october-four 5279462573028041 --write joined.csv
python -B -S verify_resolution.py --october-four 1000000007 --write rounded.csv
~~~

| Width | Distinct schedules in construction | Breaches | Integer lower bound |
|---:|---:|---:|---:|
| 5,279,462,573,028,040 | 742 | 115,502,051,653,061,281 | 115,502,051,653,061,281 |
| 5,279,462,573,028,041 | 790 | 115,502,051,653,061,303 | 115,502,051,653,061,303 |
| 1,000,000,007 | 1,027 | 21,877,615,609 | 21,877,615,546 |

For $q=nd+r$ with $0\le r\le32$, the checker joins $n$ copies of the optimum to a verified width-$r$ table, omitting the latter at zero. Otherwise it floors and repacks. The third example uses the latter path. Moving 285 residual rows leaves the count **63 above the lower bound**. This is a feasible upper bound. We do not know whether a better table hits the lower bound at this width. The number of distinct schedules is a property of each construction, without a claim of minimal support.

One can simulate a uniform draw by sampling an exact integer in $[0,3270q)$ and locating its interval in the cumulative multiplicities. A floating-point draw need not give each row exactly the same probability at these sizes.
