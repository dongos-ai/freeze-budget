# A bigger table can force more breaches

[Choose a width](../resolution.html) · [Original design](RESOLUTION.md) · [Integer counts](../results/resolution/report.json) · [Compressed tables](../results/resolution/tables.json.gz) · [Verify and export](../verify_resolution.py)

**Every one of the 2,432 finite optima is certified.** Among 76 dates and 31 successive increases in table width, the best breach probability rose 110 times, fell 116 times and stayed constant 2,130 times. The equal-date mean rose on 13 of 31 steps. A larger *maximum* table size never hurts. Requiring exactly that many equally likely rows can hurt.

## How three choices lose to two

On October 31, 2026, choose one of 3,270 rows and then one of two versions of it, both uniformly and independently. The best assignment has **25 breaches in 6,540 draws** through the complete table. Give each row three versions and the minimum is **38 in 9,810**. The rate rises from 0.3823% to 0.3874%. With four versions it falls to 50 in 13,080, exactly the two-version rate.

This is a property of constructed schedules on known losses. Each entry names nine two-second feed outages during a half hour. A healthy 500 ms publication must separate successive stalls. Price the 36 missed predictions by Tilted's increase in half-Brier loss over Average. A breach means their mean increase **strictly exceeds 0.0001**. Equality would be safe. Use the exact stored binary64 values and the exact decimal limit from the [original experiment](BREACH-RESULTS.md).

On each date keep the 3,270 highest-cost starts, breaking ties by earliest index. For width $q$, put exactly $9q$ copies of each start across $3270q$ rows. Every start therefore has inclusion probability $9/3270$. Uniformity is required across the whole table. Randomly choosing among $q$ separately valid original lotteries could never improve on the best original rate.

## A price and a construction meet

Write $b=3270\Pr(\mathrm{breach})$. Take a proved lower bound $L$ on $b$ for **any** lottery with these inclusion probabilities. In an equally weighted table at width $q$, the number of breaches is an integer, so it must reach

$$
C(q)=\lceil qL\rceil.
$$

For the October 31 example $L$ is about 12.40087. Twice this is just over 24.8. Three times is just over 37.2. Rounding requires at least 25 and 38 breaches. The second table comes from joining widths one and two. The minimum rises because a table with 37 breaches would violate the lower price.

The [original bounds](../verify_breach.py) already match feasible schedules without rounding on 68 dates. Repeat each original table $q$ times. Use [strict fractional prices](FRACTIONAL-PROOF.md) on the other eight, with the [stronger October 4 certificate](SHARP-FOUR.md). On those dates test every width from 1 to 32. Each reported table attains the corresponding ceiling. The open intervals for seven **unrestricted** minima remain [unchanged](REWEIGHT-RESULTS.md).

![Excess breaches per million draws above a common lower bound. Exact widths produce reversals. A maximum width produces a descending staircase.](../results/resolution/figure.svg)

## Why 34 new tables suffice

Suppose all smaller widths on one date attain their integer bounds. If $i<q$ has $C(i)/i\le C(q)/q$, then

$$
C(q)-C(i)\ \ge\ (q-i)\,C(q)/q\ \ge\ (q-i)L.
$$

The left side is an integer, hence at least $C(q-i)$. In the opposite direction $C(i)+C(q-i)\ge C(q)$ by rounding up. Equality follows. Concatenate the tables of widths $i$ and $q-i$. Their inclusion counts and breach counts add exactly.

Conversely, any concatenation of smaller complete tables has a rate equal to a weighted average of their rates. It cannot set a strict new low. So **exactly the strict record widths** require a new assignment if the available operation is joining earlier tables from the same date. The result says nothing about the fewest distinct schedules or how hard it is to find an assignment.

Starting from the 76 original tables, 34 new assignments handle the strict records on the eight dates. Concatenation covers the other 214 widths on those dates. The other 68 dates require only repetition. A count of distinct schedules inside a table is different from the length of its expanded list.

| Date in 2026 | New widths requiring direct assignments | Best width ≤ 32, smallest in a tie | Breaches at that width |
|---|---|---:|---:|
| 10-02 | 3, 11, 19, 27 | 27 | 206 |
| 10-04 | 9, 17, 25 | 25 | 547 |
| 10-06 | 3, 5, 7, 9, 20 | 20 | 191 |
| 10-08 | 2, 3, 7 | 7 | 65 |
| 10-27 | 15, 29 | 29 | 317 |
| 10-29 | 2, 3, 10, 17, 24, 31 | 31 | 443 |
| 10-31 | 2, 7, 12, 17, 22, 27, 32 | 32 | 397 |
| 11-28 | 2, 3, 7, 11 | 11 | 212 |

## Fixed width or maximum width?

Each probability below weights those same 76 dates equally. The second column counts actual breaches across the full calendar of equally sized tables. Rates are shown in percent. Each extra fair bit doubles the width, so a table at the previous power of two can always be repeated. Intermediate increases lack this property.

| Exact width | Breaches | Exact-width mean | Best common width ≤ q | Best common mean | Separate widths ≤ q per date |
|---:|---:|---:|---:|---:|---:|
| 1 | 801 | 0.32230806% | 1 | 0.32230806% | 0.32230806% |
| 2 | 1,598 | 0.32150330% | 2 | 0.32150330% | 0.32150330% |
| 3 | 2,394 | 0.32110092% | 3 | 0.32110092% | 0.32103385% |
| 4 | 3,194 | 0.32130211% | 3 | 0.32110092% | 0.32103385% |
| 7 | 5,584 | 0.32098595% | 7 | 0.32098595% | 0.32092847% |
| 8 | 6,384 | 0.32110092% | 7 | 0.32098595% | 0.32092847% |
| 16 | 12,760 | 0.32089973% | 14 | 0.32089973% | 0.32081492% |
| 17 | 13,555 | 0.32084055% | 17 | 0.32084055% | 0.32080795% |
| 27 | 21,528 | 0.32083266% | 27 | 0.32083266% | 0.32079932% |
| 28 | 22,327 | 0.32085661% | 27 | 0.32083266% | 0.32079932% |
| 32 | 25,516 | 0.32084943% | 27 | 0.32083266% | 0.32079739% |

The best common width is **27**, or 88,290 rows per date. It beats width 32 by about **0.168 breaches per million draws**. This difference matters for exact implementation. It offers no estimate of real feed reliability or trading value. The width family uses 3,270 times an integer. Uniform sizes divisible by 1,090 but not by 3,270 can also meet the integer inclusion condition. They are outside this comparison.

## How the verifier earns the result

1. Recover the retained starts and integer loss signs from [the stored tape](../results/placement/tilt.npz). Recheck the earlier price bounds, including the exhaustive October 4 check.
2. [Check](../scripts/resolution_check.py) the width-one table and every [direct construction](../scripts/resolution_table.py). For each distinct schedule, check nine ordered IDs, spacing, inclusion in the support and positive integer weight. Count appearances of every retained start and reprice each breach with integer sums.
3. Validate each join in ascending width order. Only already certified widths may be combined. Verify that the counts reach the lower bound, compute every rate as a fraction and check the strict records against the list of direct constructions.
4. To export a single table, propagate the requested multiplicities backwards through the joins. Verify the final counts again. The output is a weighted CSV. Expanding the first column recovers the uniform list.

~~~sh
python -B -S verify_resolution.py
python -B -S verify_resolution.py --date 2026-10-31 --q 3 --write october31-q3.csv
bash resolution.sh
~~~

The first two commands use the Python standard library. Choose a new path for the export. The Bash driver also rebuilds the assignments, the compressed certificates, the chart and the interactive page from the archive. Set `WORKERS=3` for parallel date construction. The [proposal](../scripts/resolution_study.py) tries two-way joins before calling the [earlier companion algorithm](FRACTIONAL-PROOF.md). For fewer than nine breaches per original 3,270 draws, the auxiliary assignment can use a larger denominator. The builder rescales the safe rows, checks divisibility and fills the remaining appearances by [ordered offsets](../scripts/offsets.py). All proposed tables succeeded in this particular search. There is no theorem that every cost vector admits its rounded lower bound.

## What follows at larger widths?

[The width limit proof](WIDTH-LIMIT.md) establishes that all 13 rises and 18 falls of the panel mean recur at arbitrarily large widths. The best probability at every width $q$ is nonetheless within $1/q$ of its unrestricted minimum. [Append a short table](../resolution.html#beyond) to a lottery with more than 17 quintillion equally likely rows. The verifier can also construct a feasible lottery at any other positive width on October 4 and reports when the count is above its proven floor.
