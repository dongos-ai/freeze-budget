# A proof for every breach budget between two schedules

[Design](FRONTIER.md) · [Results](FRONTIER-RESULTS.md) · [Move the budget](../frequency.html#frontier) · [Verify the bounds](../verify_frontier.py) · [Build a lottery](../scripts/frontier_ticket.py)

Consider one historical half hour. For each retained start $i$, let $x_i$ be its average increase in half-Brier loss over Average minus the threshold $1/10000$. Use the stored binary64 increase and the exact decimal threshold. A legal ticket $A$ contains $K=9$ starts separated by at least five positions. Each of the $M=3270$ retained starts must appear with probability $K/M$. No other start may appear. Write

$$
D(A)=\frac1K\sum_{i\in A}x_i,\quad B=\{D>0\},\quad
V(q)=\min_{M\Pr(B)\le q}\mathbb E[D_+] .
$$

The budget $q$ caps the expected number of breaches in $M$ draws and may be fractional. A feasible lottery may have $M\Pr(B)<q$. The decision variable is a probability distribution over whole tickets.

## Only count the starts paid for by breaches

Let $F$ be the set of starts that force a breach even with the cheapest legal companions, and $f=|F|$. The [verifier](../verify_breach.py) computes these values using minimum-cost tables on both sides of every candidate start. For the event $B$ put

$$
z_i=\frac{M}{K}\Pr(i\in A,\ B).
$$

Thus $0\le z_i\le1$ and $z_i=1$ on $F$. Counting all $K$ positions gives $\sum_i z_i=M\Pr(B)\le q$. For any five consecutive indices $W$, a ticket can hit at most one. Therefore $\sum_{i\in W}z_i\le q/K$. In particular $q$ must be at least $\max(f,K\max_W|F\cap W|)$. On the selected dates the first submitted knot attains this bound.

Only a breach contributes to the desired mean. Consequently
$$
M\mathbb E[D_+]=\sum_i x_i z_i.
$$
A very negative start can offset a forced start on a breach, but cannot be used more often than its own probability. Reducing the budget leaves fewer places for those offsets. Nearby starts may compete for the same places.

## An affine lower bound

Pick any nonnegative price $\lambda$ for the total and a nonnegative price $p_W$ for each local window. A nonforced start’s negative contribution is covered by those prices and a residual

$$
e_i=\left(-x_i-\lambda-\sum_{W\ni i}p_W\right)_+ ,
\qquad -x_i\le\lambda+\sum_{W\ni i}p_W+e_i .
$$

Multiply this inequality by $z_i$ and sum outside $F$. The total mass there is at most $q-f$, the mass in any given window is at most $q/K-|W\cap F|$, and $z_i\le1$. Hence for every feasible budget,

$$
M V(q) \ \ge\ \sum_{i\in F}x_i
-\lambda(q-f)
-\sum_W p_W(q/K-|W\cap F|)
-\sum_{i\notin F}e_i .
$$

The right side is a line. It can be checked directly even if the optimizer that found the prices is unavailable. If lotteries at two different caps attain that line at their own caps, mix them in the proportions that give an intermediate cap. Both the breach probability and the expected overrun are linear in the mixing probability. Every intermediate value attains the same line. Minima over a continuum follow from finitely many certificates.

**Why the last price works forever.** Keep only the event that a ticket contains a forced start. All these tickets breach and their probability is at most $Kf/M$ by the union bound. This smaller event still gives $z_i=1$ for every forced start. Its contribution satisfies the same inequalities at $q=Kf$. Any discarded tickets add nonnegative overrun. Evaluating the final line at $Kf$ therefore gives a lower bound for all looser budgets. The last lottery stays feasible too.

## How to find prices without searching all tickets

The [constructor](../scripts/frontier_prices.py) uses the necessary conditions on $z$ as a relaxation. It seeks the greatest offset from negative-cost, nonforced starts. For each of these starts let $u_i=Kz_i$. The constraints are

$$
0\le u_i\le K,\qquad
\sum_i u_i\le K(q-f),\qquad
\sum_{i\in W}u_i\le q-K|F\cap W|.
$$

The sum in each window now contains only the eligible negative-cost starts. All other nonforced terms were dropped because they cannot help this maximization. Such a relaxation can give a valid price even when the resulting vector cannot be scheduled. No claim of attainability relies on it alone.

**Integer pivots.** Put the columns in chronological order. Each constraint has a consecutive run of ones. To see why every square minor is zero or one in absolute value, select any square submatrix. Its rows still have consecutive ones. Difference its columns, keeping the first and replacing each later column by itself minus its predecessor. This preserves the determinant. Each row has at most one $+1$ and at most one $-1$. Expand along any row with at most one nonzero entry and continue. If every row has two entries, the row sums vanish and the matrix is singular. Adding identity columns for the slacks preserves the property by expansion. A change of basis replaces one column. Its pivot is the ratio of the two basis determinants, so every positive pivot is one.

**Moving the cap.** Start from the slack basis, which is feasible at the smallest budget in the cohort. Keep each basic variable as $a+bq$ and clear its column from the other rows with integer arithmetic. The objective coefficients use integer ticks from the exact losses. To optimize just to the right of a breakpoint, compare the current value first and the slope second. Resolve remaining ties by the smallest variable index. The optimal basis stays feasible until some decreasing basic value next reaches zero. The objective's reduced costs do not depend on the right-hand side. The same prices therefore apply up to that point. Start again at the new rational cap. Identical slopes are merged.

Most windows are irrelevant. Keep a prefix of the least expensive starts and allow an extra unlimited variable at the best excluded cost. Charge it for total capacity only. This relaxes the full problem. If the extra variable is used, enlarge the prefix and restart. If unused, the solution applies to the full system, and the total price bounds the value of every omitted start. The independent checker evaluates every retained ID regardless of this shortcut. At $q\ge45$ even a window of five fully used starts fits. Beyond that value, sort the negative costs and take the cheapest available mass first.

## How to obtain actual lotteries

The [schedule builder](../scripts/frontier_study.py) keeps all signs and multiplicities exact. At each endpoint extend the relaxed vector by setting $u_i=K$ for forced starts and $u_i=0$ for omitted starts. To fill exactly $q$ units of breaching tickets, the builder requires $\sum_i u_i=Kq$. The relaxation alone gives only an upper bound. Scale every incidence and the budget by a common denominator $d$ and check that the counts sum to $Kdq$ before packing.

1. **Breaching tickets.** Each start gets an interval of length $du_i$ in chronological order. Sample at each integer offset and its eight translations by the period $dq$. A five-position window has total length at most one period. The nine selected starts therefore respect the separation rule. If a ticket has no forced start, exchange a companion for a forced start on a ticket containing at least two. Check spacing in both rows and stop on failure. Every repaired row contains a forced start. This search is a way of finding certificates. It need not work for all inputs.
2. **Shared safe tickets.** Set aside the starts that appear on any of the breaching tickets and at least 45 additional nonpositive starts. The [safe packing routine](../scripts/lower_certificates.py) groups the remaining starts into tickets of nonpositive cost. It gives each such start exactly nine appearances. Multiply these ticket weights by $d$. Using the same safe block throughout a date reduces the size of the proof.
3. **Completion.** Fill the remaining appearances, all on nonpositive starts, to reach $9d$ for each retained ID. The padding ensures at least $45d$ residual tickets, enough to accommodate every five-position window. Use [systematic offsets](../scripts/offsets.py) again with the residual period. The verifier checks this capacity and every residual count, so there is no need to store these last rows individually.

The [archive verifier](../verify_frontier.py) also checks that consecutive slopes increase strictly, using exact ratios of changes in overrun to changes in budget. An extra example on a straight line would certify its value but would add no bend.

An explicit mixture for any rational budget between endpoints can be reconstructed from the two adjacent certificates. The [exporter](../scripts/frontier_ticket.py) reconstructs all the rows, verifies the marginal frequencies and rescales to positive integer multiplicities. The argument for irrational mixing probabilities uses the same two finite supports.

## Limits

The capacity constraints are necessary for a low overrun, not a complete description of the admissible distributions. A high start outside $F$ might be safe only with rare companions. A proposed optimizer could leave too few of them outside the breach block. This is why both sides of each claimed equality are checked. The selection rule used already observed endpoints. Success on this cohort does not establish that the relaxation works on the other dates, on another instrument or at another loss threshold.
