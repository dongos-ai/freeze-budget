# Checking the outage optimizer with network flow

**Both solvers returned the same integer objective in 72 of 72 market cases.** The flow formulation also handled a constraint outside the C++ interface. Limiting starts to two per five-minute bucket lowered the optimum in 22 of 24 cases. [Measurements](../results/venues/flow.csv) · [Study](VENUE-REPORT.md)

## A three-position example

Take scores of 4, 7 and 4. Choose exactly two starts whose indices differ by at least two. Taking the largest score first makes the count impossible. The endpoints give 8. To prove the upper bound, let $x_i$ indicate a start and add these inequalities.

$$
3(x_0+x_1) + 3(x_1+x_2) + (x_0+x_1+x_2)
\le 3 + 3 + 2 = 8.
$$

The left side equals the objective. The multipliers 3, 3 and 1 are a flow certificate. The same construction works with thousands of candidate starts, ineligible positions and negative scores.

## From intervals to arcs

For $n$ integer scores $w_i$, define $P_i=\sum_{j<i}x_j$. Fix $P_0=0$ by translation. Each arc $(a,b,d)$ imposes $P_b-P_a\le d$. Let $u_i$ be the eligibility bit and $g$ the minimum distance between starts.

| Requirement | Arcs |
|---|---|
| Exactly $k$ starts | $(0,n,k)$ and $(n,0,-k)$ |
| $0\le x_i\le u_i$ | $(i,i+1,u_i)$ and $(i+1,i,0)$ |
| At most one in every window of width $r=\min(g,n)$ | $(i,i+r,1)$ for $0\le i\le n-r$ |
| At most $d$ starts in a chosen interval $[a,b)$ | $(a,b,d)$ |

For $r=1$ the eligibility bound already suffices. With integer bounds, every vertex of the anchored feasible region is integral. At a vertex the tight arcs must connect every node to the anchor, since a disconnected component could shift slightly in either direction. Along a tight path all potential differences are integers, so the increments are binary.

Write $B$ for the node-by-arc incidence matrix with $-1$ at the tail and $+1$ at the head. Collecting coefficients gives

$$
\sum_i w_i(P_{i+1}-P_i)=c^\top P,\qquad
c=(-w_0,\ w_0-w_1,\ \ldots,\ w_{n-2}-w_{n-1},\ w_{n-1}).
$$

The dual minimizes $d^\top y$ subject to $By=c$ and $y\ge0$. For any feasible schedule and flow,

$$
c^\top P=y^\top B^\top P\le y^\top d.
$$

**Equality proves optimality.** In the example, send three units on each of $0\to2$ and $1\to3$, and one on $0\to3$. Net inflows are $(-4,-3,3,4)$, exactly the demand. This argument needs neither a cardinality price nor the C++ recurrence.

## What the implementation verifies

[transport](../src/flow.py) solves the sparse transshipment LP with HiGHS dual simplex. It reads the equality marginals as potentials, rounds their increments to recover starts and rounds the arc flows. The solver uses floating point. A separate check rebuilds the prefix counts and demands with Python integers, verifies eligibility, count, spacing, caps, nonnegative flows and balance, and requires both objectives to equal the claimed value. A failed check aborts the run. An unbounded flow LP signals incompatible schedule constraints. Only successful schedules carry this equality certificate.

The [C++ method](../src/slots.cpp) instead subtracts a per-start price and solves a recurrence. Its [Python check](../src/slots.py) recomputes the relaxed upper bound and compares it to the feasible score. [The pricing proof](METHOD.md) explains why equal spacing permits this search. Either solver may select a different optimum on a tie. Both certify the rounded problem. Rounding scores to units of $10^{-7}$ can change the selected schedule's mean by at most $10^{-7}$ relative to the unrounded optimum.

## What was timed

The [comparison](../scripts/flow_check.py) takes 12 evenly spaced positions in the sorted paired-date list, including both endpoints, on both venues. Each tape has 3,597 candidate starts. For each venue and date it fixes the expert that maximizes the envelope's regret at nine stalls, then reuses that signed score vector for all three counts. This isolates placement. At one and 45 stalls the maximizing expert could change in the full study.

| Required starts | Cases | C++ path, median ms | Flow path, median ms |
|---:|---:|---:|---:|
| 1 | 24 | 0.826 | 42.678 |
| 9 | 24 | 0.815 | 41.521 |
| 45 | 24 | 1.024 | 63.866 |

Each path ran once per case in randomized order. Times include the Python call and one certificate check per solver. Flow also builds the graph and sparse matrix. Feature extraction, forecast inference, the extra capped solve and the final repeat verification fall outside the timer. These wall times describe this run only. The CSV stores objectives and times. Regenerating full witnesses requires the score inputs.

The additional nine-start test partitions the timeline into five buckets of 600 start indices and one of 597. Each admits at most two starts. A stall may cross a bucket boundary. On Bybit on 10 March 2024 the optimum fell from 18,277,967 to 16,076,872 integer units. Dividing the difference by $9\times10^7$ gives **0.02446 less excess half-Brier per missed decision** against that fixed expert. This sensitivity shows how much the feasible placement set can matter.

[Small-instance tests](../tests/test_venues.py) enumerate feasible choices across 160 generated cases with signed scores, forbidden starts, optional interval caps and infeasible counts. They also exercise extreme ties and corrupt returned values, flows and starts. These checks address scheduler correctness. Forecast quality, quote reconstruction and the plausibility of a failure process require separate evidence.
