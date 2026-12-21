# Changing the weight of a schedule

[Question](FRACTIONAL.md) · [Earlier equal-ticket proof](BREACH-RESULTS.md) · [Witness search](../scripts/fractional_study.py) · [Check every row](../verify_fractional.py)

A uniform marginal probability for each start leaves the joint law of all nine starts unspecified. Even a perfectly balanced lottery with 3,270 tickets may be too coarse. The eight dates under investigation have a minimum over equal-weight tickets and a lower bound that allows arbitrary weights. This note derives the separation and a way to recover an exact feasible law without enumerating all its tickets.

## Six starts show why a lottery can be too coarse

In this small example choose three of six widely separated starts. Each start must appear half the time. A, B and C cost +1 each, while D, E and F cost −1. A positive sum is a breach.

| Construction | Equally likely tickets | Breach probability |
|---|---|---:|
| Six tickets | ABC · ABD · AEF · BEF · CDE · CDF | 2/6 |
| Four tickets | ABC · AEF · BDF · CDE | 1/4 |

Count the costly starts. Their expectation is 1.5. Each safe ticket contains at most one and a breach contains at most three. Therefore $1.5\le 1+2p$, so $p\ge 1/4$. With six tickets the breach count has to be at least two. With arbitrary weights the four-ticket example attains the lower bound. Every start has exactly the same probability in both laws.

## A loss that cannot land exactly on the limit

In the actual study $K=9$, $M=3270$ and a valid row contains nine distinct start indices with successive gaps of at least five. Each retained start must appear with probability $K/M$. Write $b=M\Pr(B)$ where $B$ denotes a breach. A general law can have a noninteger $b$.

Let $\ell_i$ be a recorded binary64 loss difference. Write $x_i=\ell_i-1/10000$. The sum of nine $\ell_i$ is a dyadic rational. It **cannot** equal $9/10000$. If $D$ is the largest reduced denominator among the retained $\ell_i$, every such sum is a multiple of $1/D$. On a safe ticket its signed sum must satisfy

$$
\sum_i x_i\le-\varepsilon,\qquad
\varepsilon=\frac{9}{10000}-\frac{\lfloor 9D/10000\rfloor}{D}>0 .
$$

Compare the earlier prices $y_i=(x_i-8t)_+-(-x_i-t)_+$, with $t$ the submitted nonnegative price parameter for the date. A safe ticket with $h\ge1$ positive prices has total price at most $-\varepsilon-9(h-1)t$. A positive price contributes $x_i-8t$ and any other price is at most $x_i+t$. Raise **only positive** prices by

$$
\delta=\min\{\varepsilon,\varepsilon/9+8t\}.
$$

This gives $h\delta\le\varepsilon+9(h-1)t$ at both endpoints $h=1$ and $h=9$, hence throughout. No safe ticket has positive lifted price. Now cap each lifted price at an arbitrary $s>0$ to get $w_i$. Capping can only decrease the sum. Let $A(s)$ be the greatest sum of $w_i$ over any legal ticket. For a positive total across the support,

$$
\frac{K}{M}\sum_i w_i=\mathbb E\sum_{i\ \mathrm{on\ ticket}}w_i
\ \le\ \Pr(B)A(s),\qquad b\ge \frac{K\sum_i w_i}{A(s)} .
$$

**Strictness and size are different.** A positive lattice margin can be far below one displayed decimal place. The checker compares fractions. The lift proves that the old fractional endpoint was unreachable when this bound is strictly larger. It does not prove that the new lower bound can be attained.

### Maximization at fixed t

The [price search](../scripts/strict_price.py) sorts the lifted prices. One need only consider the first 73 starts for the maximum ticket value. Eight fixed neighbors exclude at most $8\times 9=72$ candidate positions in total. Replace any start ranked below 73 by a compatible one in this prefix. The capped price cannot decrease. Iterate until the entire ticket lies inside the prefix.

Between adjacent positive prices, the total across the support is affine in $s$. Each ticket price has the form $u+vs$ with $0\le v\le9$ the number capped. An interval scheduling recurrence keeps only the best intercept at each slope, size and prefix length in chronological order. The maximum is the upper envelope of at most ten lines. On every segment with positive numerator the denominator is positive and their ratio is monotone or constant. Checking endpoints and line intersections suffices. This optimizes the cap at the stated $t$ within this family of bounds. The separate verifier takes the submitted cap and recomputes the exact maximum over all retained starts without using the 73-start shortcut.

## A smaller optimization problem

There is no need to search explicitly over both safe and breaching rows. Assign mass $\lambda_T\ge0$ to some legal safe tickets in units of $1/M$. Let $L=\sum_T\lambda_T$, and $c_i=\sum_{T\ni i}\lambda_T$. Require $c_i\le K$ for every start. For every window $W$ of five consecutive indices intersected with the support, also require

$$
L-\sum_{i\in W}c_i\le M-K|W|.
$$

These conditions are necessary. The missing mass $z_i=K-c_i$ must appear on the remaining $M-L$ units of tickets. A window can contribute at most one start per ticket. They are also sufficient.

In chronological order give start $i$ a half-open interval of length $z_i$. Together they cover $[0,K(M-L))$. When $L<M$, sweep $u$ over $[0,M-L)$ and choose the labels containing $u+j(M-L)$ for $0\le j<K$. Each conflicting window occupies an interval of length at most $M-L$, so two selected starts can never conflict. Integrating over offsets gives exactly the desired mass at each start. When $L=M$ nothing remains to pack.

Consequently maximizing $L$ over all such safe columns is an exact reformulation of the minimum breach problem. Every lottery supplies eligible safe columns. Conversely the completion above has at most $M-L$ units of breaches. If extra safe rows remained at an optimum they would increase $L$. This is an equivalence. It does not say that a partial search has found the maximum.

### Finite certificates

Use integer multiplicities with a common scale $d$. The total mass in integer ticks is $Md$ and a start needs $Kd$ appearances. For any supplied partial packing with total integer weight $L_0$ and start counts $c_i^0$, the smallest feasible scale above a proposed minimum is obtained by enforcing

$$
Kd\ge c_i^0,\qquad (M-K|W|)d\ge L_0-\sum_{i\in W}c_i^0 .
$$

When the window coefficient is zero, the right side must also be zero. With the scale fixed, the [offset code](../scripts/offsets.py) visits only breaks at interval endpoints modulo the residual period. Even an enormous rational denominator requires at most $M$ distinct residual tickets.

In the search, first reserve fractional occurrences of a few expensive starts for the residual block. Give each remaining high-price occurrence one row and eight low-cost companions. When a companion at the cutoff is only partly used, split the middle group into two layers, one including it and one excluding it. Trade subsets between pairs of rows to reduce the difference in total loss while maintaining spacing. For signed totals $a>b$ and a net transfer $v$, the new difference is $a-b-2v$. An absolute reduction strictly decreases the sum of squares. That local improvement cannot certify that every breach is avoidable. The [generator](../scripts/fractional_study.py) rejects an invalid middle layer or a failed trade search, then checks all completed schedules, including the formerly unclassified residuals. The [verifier](../verify_fractional.py) independently scores the published sorted rows against the eight exact tapes.

## Why an exchange needs more than a single swap

Hold the two expensive starts fixed. Lay out all 18 occurrences on a line. Two occurrences less than five positions apart cannot both go on the same schedule. A legal allocation gives a two-coloring of that conflict graph. Each connected component can keep its colors or flip them together. Components containing an expensive anchor have a fixed orientation. A chain of conflicts may force **all eight** companions to move together. One-at-a-time improvements can therefore miss a legal solution.

At most 16 components remain free. Split them in two groups and enumerate no more than 256 subsets per group. Keep the count change and signed loss transfer of each subset. Matching opposite count changes and searching for a combined transfer nearest half the old loss difference finds the best absolute difference for this pair. The [component proof](COMPONENT-TRADE.md) handles repeated IDs and tied costs. [Tests](../tests/test_component_trade.py) compare with all 12,870 allocations of the sixteen non-anchor occurrences.

The initial [companion assignment](../scripts/companion_trades.py) uses the cheapest remaining companions first. Rank a schedule by its signed cost after padding its open places with the least helpful member of the original companion pool. Divide by one plus its number of open places. The extra place damps the effect of the final few assignments. Give the next companion to the highest-ranked compatible schedule, repairing spacing if the last places conflict.

Start the search with the highest remaining positive total and the most negative available donors. An unsuitable pair can become useful after other exchanges. A second bounded search starts from the original assignment and alternates sorted and shuffled pairings. It sometimes pairs two schedules on the same side of zero to make a later exchange possible. The shuffle is for deterministic search diversification. The probabilities of the lottery come only from its final integer multiplicities.

## What changes with a third ticket?

For a synthetic example give three schedules seven common, widely spaced companions of cost zero. Each also has one fixed anchor and one movable companion.

| Ticket | Anchor | Companion | Total | Companion after rotation | New total |
|---|---:|---:|---:|---:|---:|
| A | 6 | −9 | −3 | −6 | 0 |
| B | 0 | −6 | −6 | 0 | 0 |
| C | 9 | 0 | 9 | −9 | 0 |

No partner can clear C while keeping both totals nonpositive. Three schedules together can. This integer example permits equality. For the measured tapes a ticket cannot land exactly at zero.

The [three-row search](../scripts/triple_trade.py) keeps the three anchors in place and pools the other 24 occurrences. Start with the most expensive anchor. Split the sorted pool in two. Enumerate spaced subsets of each half with their counts, sums and occurrence masks. If the total of the three tickets is $S$ and the proposed cap per ticket is $c$, any admissible first row costs between $S-2c$ and $c$. Join subsets whose counts add to eight and whose combined cost with the anchor lies in this interval. Reject any cross-boundary conflict or conflict with the anchor.

The remaining two rows must take nine starts apiece. Three occurrences in a span of fewer than five positions make this impossible. Otherwise no conflict can skip a vertex in sorted order. The components are paths with two alternating colorings. Discard any orientation moving a fixed anchor. Meet the remaining choices in two halves, matching counts to nine and looking for a sum in $[R-c,c]$, where $R$ is the two-row cost. This finds a feasible allocation if one exists for this first row. Occurrences of a repeated ID with the same cost are interchangeable.

Exhausting every possible first row gives an exact three-ticket feasibility check. The production search limits the number of completions and the number of donor pairs tried. After the pair searches it takes the largest positive balance and samples pairs from all remaining negative rows with a fixed local seed. Any accepted triple removes at least one positive balance. Only a fully checked nonpositive set of rows is used for the safe block. The [small-instance tests](../tests/test_triple_trade.py) compare against enumeration and include the three-ticket rotation.

The [target fractions](fractional_targets.csv) document inputs to the reconstruction. They were chosen during exploratory search. Meeting a target is certified by the resulting rows. A failure to meet a more ambitious target says nothing about the true optimum.
