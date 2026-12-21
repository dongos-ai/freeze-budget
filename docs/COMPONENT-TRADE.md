# Rebalancing two schedules exactly

The [fractional lottery search](FRACTIONAL-PROOF.md) sometimes has one schedule above the loss limit and another with room to spare. Fix the first start of each schedule as its anchor. The [exchange routine](../scripts/component_trade.py) minimizes the absolute difference in signed loss between these two schedules over every feasible reassignment of their sixteen remaining starts. It preserves each start’s total number of appearances.

## When all eight companions must move

Each schedule has nine starts. Two starts in the same schedule must be at least five positions apart. Consider this constructed pair in integer loss units.

| Schedule | Anchor and cost | Other starts | Cost each | Initial total | After exchange |
|---|---|---|---:|---:|---:|
| A | 100 at +18 | 0, 5, 10, 15, 20, 25, 30, 35 | −1 | +10 | −6 |
| B | 110 at +6 | 1, 6, 11, 16, 21, 26, 31, 36 | −3 | −18 | −2 |

In time order the companions alternate between A and B. Consecutive gaps are one or four. Every neighboring pair must go to opposite schedules, so changing one assignment forces all sixteen to change. Exchanging fewer than eight companions in each direction cannot repair this example.

## Why the search is exact

Tag each occurrence separately, even when both schedules contain the same start. Sort the eighteen occurrences by time and cut wherever the gap is at least five. Across cuts there are no conflicts. Within each block, adjacent occurrences must have opposite assignments. The input assignment is legal, so a block has just two possible orientations, its original one and its reversal of A and B. Both preserve all internal spacing constraints. A block containing an anchor must keep its original orientation.

For each free block let $d$ be its count in A minus its count in B and $v$ its signed loss in A minus its signed loss in B. Flipping a set of blocks preserves both schedule sizes precisely when $\sum d=0$. If the initial difference is $D$, the new difference is

$$
D'=D-2\sum v.
$$

Split the free blocks into two halves. There are at most sixteen free blocks and hence at most 256 subsets in each half. Group the right subsets by count difference and sort each group by doubled loss transfer. For each left subset with totals $(d_L,v_L)$, look in group $-d_L$ for the nearest doubled transfer to $D-2v_L$. A predecessor and successor suffice. All possible assignments have been covered, including those in which two unequal block sizes offset one another. Every reachable difference has the same parity as $D$, so reaching zero or one in absolute value proves optimality immediately.

The routine returns a move only for a strict reduction. The sum of the two costs stays fixed, so reducing $|D|$ also reduces the sum of their squares. If the pair has nonpositive combined cost, this search finds two safe schedules whenever such a fixed-anchor split exists. It gives no certificate for moves involving other schedules or for the [global breach minimum](FRACTIONAL.md).

Run `python -S -m unittest discover -s tests -p test_component_trade.py` from the repository root. The [tests](../tests/test_component_trade.py) compare the result with all $\binom{16}{8}=12{,}870$ assignments on small examples, including shared IDs, pinned blocks and large integer costs.
