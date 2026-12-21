# An exact limit with a delayed settlement feed

[Experiment](LATE.md) · [Original derivation](TICKET-PROOF.md) · [C++20](../src/late.cpp) · [Independent recurrence](../scripts/late_bound.py) · [Enumeration](../tests/test_late.py)

Consider the first offer for which the usual ledger is missing a class. At start 5, start 0 can appear on the same schedule. It covers classes 0 through 3. With an extra slot of delay only classes 0 through 2 have arrived. Booking the fourth loss at its **worst possible class** is safe. Keeping that charge permanently can be needlessly expensive. When the class arrives at start 6, reprice start 0 on its actual four outcomes. At start 6 it is start 1 that still needs the worst case for its last class.

### Reproduce the settlement fault

From the repository root, run the four cases in [the publisher example](../examples/late_settlement.cpp).

~~~sh
make build/late_example
./build/late_example
~~~

The only change is how the account treats the fourth class. The wrong value arrives with a plausible slot index. No input check can tell that it is provisional. The other paths use its correct class, delay settlement or mark it permanently unavailable. The program independently scores the only legal nine-start schedule against the final labels in integer arithmetic. A zero exit status requires the bad path to break the 99-millionth accounting cap and all three valid paths to hold it.

## What must be known

Use one account per session. In addition to the original delay, choose $D$ from zero through four before the first forecast. At start $i$ accept exactly the class for $i-2-D$, whenever this index is nonnegative. An explicit $-1$ means this observation will **never** be used. The account can still publish. If the callback for a scheduled label is absent, the native API leaves the state unchanged and asks for a retry. An unsettled guess must never be booked as final. The ledger needs no outcome when $i-2-D<0$.

This contract describes what is visible to the accounting algorithm. It does not ensure that a trading system can construct its forecasts by that time, that later revisions are impossible, or that received labels are correct.

## Update one row and compare at most four candidates

Use the integer charges, padding $f$ and nine-start cap $C$ from the [original calculation](TICKET-PROOF.md). At decision $i$ write $x_{i,t}$ for the charge of a previously issued start $t$ maximized over all outcomes still possible at $i$. Use each published class where available and its worst alternative at every unknown age. On any legal set of starts, those worst labels can be chosen simultaneously because the four-age target windows are disjoint.

Let $j=i-5-D$. All starts through $j$ have received every disclosure they will ever receive. Call their final worst-compatible charges $x_t$. Some may still contain permanent unknowns. For the best sum of adjusted charges among **at most** $h$ starts through $j$, use

$$
F(j,h)=\max\{F(j-1,h),\ F(j-5,h-1)+x_j-f\}.
$$

Set $F(j,0)=0$ and $F(j,h)=0$ for $j<0$. The starts that could accompany $i$ and might still change price are

$$
P_i=\{t:\max(0,j+1)\le t\le i-5\}.
$$

There are at most $D$ such starts. No two can appear together because the required separation is five. Even for the first pending start, the preceding compatible prefix is already final. The exact maximum padded predecessor charge is therefore

$$
G_i=8f+\max\left(\{F(j,8)\}\cup
\{x_{i,t}-f+F(t-5,7):t\in P_i\}\right).
$$

This maximum compares omitting all pending starts with taking exactly one. Adding the new worst charge $W_i(u)$ uses disjoint labels, so the largest valid level again satisfies $G_i+W_i(u)\le C$ and either takes the full proposal or fails at the next level. Further disclosures can only decrease the worst cost of an already issued schedule. The proof that level zero remains feasible is unchanged.

A five-row ring holds every needed $F$. Up to nine past starts supply forecasts in the settlement and pending steps. The work and state do not grow with session length. This argument uses the delay bound. For instance, if six consecutive pending starts were allowed, the first and last could both enter. Taking only the single most expensive one could undercharge the schedule.

## What was checked

The second implementation stores maxima for **exactly** zero through eight predecessors. It rebuilds the pending portion from scratch with the currently visible labels before each decision. It validates both neighboring levels against integer squared distances. The small tests enumerate all spaced predecessor sets and every completion within their independent windows. A separate comparison on price tapes checks the exact regret and excess schedules using the final classes, including classes the algorithm never saw.

The blind calculation is a useful limit. All previous starts are at their worst possible outcomes for the entire session. At reserve 99 the individual limit leaves no opportunity to earn capacity from earlier settlements, so changing the settlement schedule alone cannot change any decision. At lower reserves the feasible set for **fixed earlier levels** expands with information. The realized sequence of levels can move either way because early choices also change the future budget.
