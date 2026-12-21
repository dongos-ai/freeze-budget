# A loss limit for every legal nine-start schedule

[Design](TICKET.md) · [Streaming calculation](../src/ticket.cpp) · [Independent checker](../scripts/ticket_bound.py) · [Small exhaustive tests](../tests/test_ticket_bound.py)

For any nine starts at least five indices apart, the mean excess half-Brier loss per missed forecast over the original Average is below **0.0001**. This includes schedules chosen after all losses are known. The guarantee holds for every outcome sequence under the information and rounding conditions below. It needs no law for how outages occur.

## Exact debit at one start

Use half-Brier loss $\ell(p,c)=\|p-e_c\|^2/2$. At each start average over four predictions for four distinct target slots. Let $Q=10^7$, $M=16384$, $D=QM$ and $S=8D^2$. In one age the rounded baseline and proposal are integer vectors $a,b$ of sum $Q$. At level $u\in\{0,\ldots,M\}$ the two forecasts are $Ma/D$ and $(Ma+uv)/D$, where $v=b-a$.

For each age use its own vectors and label $c$ to compute the charge

$$
u^2\|v\|^2 + 2Mu(a^\top v-Qv_c).
$$

Write $X_i(u)$ for the sum of the four charges. Expanding squared distances shows that $X_i(u)/S$ is the four-age average loss increase over the **rounded** baseline. Charges can be negative. Write $W_i(u)$ for the maximum over labels. At each age choose a class minimizing $v_c$. The four choices are jointly attainable when the unknown labels are unrestricted. The resulting linear coefficient is nonnegative since $a^\top v-Q\min_c v_c=\sum_c a_c(v_c-\min v)$. Hence $W_i$ is nondecreasing and $W_i(0)=0$.

## Why one comparison covers all schedules

One millionth in charge units is $P=S/10^6$, an integer. Fix $f=rP$ for an integer reserve $0\le r\le99$, and $C=891P$. Require for each legal set $A$ of $1\le k\le9$ starts

$$
\sum_{j\in A}X_j+(9-k)f\le C .
$$

Here $X_j$ uses the level already issued. The publisher evaluates **every** potential start from the healthy source. When choosing for $i$, it knows labels through $i-2$. Every compatible predecessor satisfies $j\le i-5$, so its last label $j+3$ is known. No earlier start still awaiting a label can share a ticket with $i$.

Define the settled amount over legal predecessor sets, including the empty set,

$$
G_i=\max_{\substack{H\subseteq\{0,\ldots,i-5\}\\ H\ {\rm legal},\ |H|\le8}}
\left(\sum_{j\in H}X_j+(8-|H|)f\right).
$$

For $i<5$ only the empty set participates. Every new schedule is exactly one such $H$ plus $i$. Its largest possible padded charge, maximized over both sets and completions of the unseen labels, is **exactly** $G_i+W_i(u)$. A maximizing set and the four worst labels can be combined. Earlier schedules remain protected by induction because further observations only restrict their possible completions.

Level zero always fits. A nonempty $H$ contributes at most $C-f$ by its previous guarantee, and $8f\le C-f$ for the empty set. Thus the largest valid level is certified by

$$
G_i+W_i(u)\le C,\qquad
u=M\quad\text{or}\quad G_i+W_i(u+1)>C .
$$

This maximum is local to the current inputs and earlier choices. Spending less now may help a future forecast. At $r=99$, the empty set attains $C-f=792P$ at every start, so the test reduces to a separate 99-millionth cap per start. At $r=0$ a singleton can spend all 891 millionths. Only the nine-start average has the same 99-millionth limit across all reserves.

## Two ways to recover the settled amount

The checker stores $T(p,h)$, the best realized sum for **exactly** $h$ legal starts in $[0,p)$. It keeps $T(p,0)=0$ and omits impossible cardinalities. Either omit the last index or include it, giving for $1\le h\le8$

$$
T(p,h)=\max\{T(p-1,h),\ X_{p-1}+T(\max(0,p-5),h-1)\}.
$$

Use $p=\max(0,i-4)$, then maximize $T(p,h)+(8-h)f$. The streaming code instead maximizes the adjusted sums $\sum(X_j-f)$ over **at most** each allowed cardinality and adds $8f$. The two expressions coincide. The recurrence needs only the previous prefix and the one five positions back, so a five-entry ring suffices. The checker returns integer pairs $(G_i,G_i+W_i)$ and requires all $n+3$ labels for a complete trace. It cannot authenticate the supplied forecasts or establish that a caller built them causally.

## What the publisher has to enforce

Both the native and Python interfaces default to reserve 49. Advance one account in order from the start of the session. At starts 0 and 1 no class is due. At $i\ge 2$ supply the **final** class for slot $i-2$ before publication. This is a causal ordering assumption. The feed timestamp alone cannot establish that settlement met the deadline. A rejected update leaves the streaming state unchanged for retry. Starting a fresh account forgets prior spending.

The [adversarial test](../tests/test_ticket_adversarial.py) exhibits both failures with 41 starts. There is one legal nine-stall schedule, beginning at 0, 5, 10 and continuing through 40. Predict a certain class zero. At starts 0 and 5 only, the proposal sends 14, 6, 0 and 42 thousandths of probability to class one over the four ages. The actual labels are all zero. Each full movement costs $(14^2+6^2+42^2)/4=499$ millionths. A single erroneous class one at slot 3 makes the first move look profitable at the instant the second is chosen. Alternatively, a reset before start 5 removes the first debit. Either failure can admit both full moves and produce $998/9\approx110.89$ millionths on the final labels. With the correct history the second movement is reduced.

If settlement may be late, specify the [delayed account](LATE.md) before the session. An unconfirmed label must stay unknown. The guarantee for one uninterrupted account gives no guarantee for an arbitrary mixture of policies.

## Returning to unrounded Average

The [quantizer](../src/reserve.py) checks at most $1.0001/Q$ change per coordinate after clipping negative input roundoff of at most $10^{-12}$. Allowing for binary64 evaluation, each coordinate moves by less than $1.001\times10^{-7}$. Along this segment each component of the loss gradient $p-e_c$ has magnitude below $1+10^{-10}$ under the input simplex tolerance. The change in each baseline loss is therefore below $3.01\times10^{-7}$. Averaging 36 forecasts gives

$$
\text{mean excess over original Average}
< 99\times10^{-6}+3.01\times10^{-7}<10^{-4}.
$$

This compares the exact rational forecasts issued by the policy against the original baseline. The bound concerns one session and the specified spacing, duration and publication delay. It guarantees neither improvement over Average nor smaller regret, trading gains or optimal future allocations.
