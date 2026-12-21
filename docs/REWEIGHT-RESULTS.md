# Almost closing the breach interval on seven dates

[Change the lottery](../frequency.html#updates) · [Design](REWEIGHT.md) · [Rounding and completion proof](REWEIGHT-PROOF.md) · [Weighted schedules](../results/fractional/reweighted.json.gz) · [Verifier](../verify_reweight.py)

A lottery can keep every stall start equally likely and change how often a loss limit is exceeded. How close can a **constructed** lottery get to the smallest possible breach probability? The minimum is now known exactly on **69 of 76 dates**. All seven remaining upper bounds fell, with each still strictly above its lower bound.

Each ticket has nine stall starts at least five indices apart. Each of the 3,270 retained starts must be present with probability $9/3270$. The retained set contains the highest Tilted loss increases over Average for the date, breaking ties by index. A breach means the ticket average exceeds 100 millionths of half-Brier per missed forecast. The support and the lottery use the entire day's realized costs. These are stress tests on recorded losses. We have no observations of actual stall frequencies.

## What moved

Optimize separately for each date, then weight dates equally. Divide the following endpoints by 100 for probabilities. The intervals are rounded outwards.

| Search | Dates solved exactly | Mean minimum, in percent |
|---|---:|---:|
| [First unequal weights](FRACTIONAL-RESULTS.md) | 68 | [0.320790123936, 0.320797715840] |
| [Add the October 4 proof](SHARP-FOUR.md) | 69 | [0.320790123992, 0.320796756317] |
| Reweight and add tickets on seven dates | 69 | **[0.320790123992, 0.320790123994]** |

The last step removed **99.999976% of the remaining interval width** using the unrounded fractions. The actual change in the attainable mean was only 0.00000663 percentage points. This is a computational result conditional on specific stored numbers. Those extra decimals provide no extra information about markets.

Measure a date in units of $b=3270\Pr(\text{breach})$. The lower bound comes from the earlier [price proof](FRACTIONAL-PROOF.md). Both upper bounds come from legal lotteries. Endpoints round outwards, percentages to nearest. The last column counts distinct schedules in the new lottery.

| Date in 2026 | Lower | Prior upper | New upper | Gap removed | Schedules |
|---|---:|---:|---:|---:|---:|
| 10-02 | 7.627821047708 | 7.630434783 | 7.627821048202 | 99.999981% | 5,474 |
| 10-06 | 9.548572430724 | 9.550000000 | 9.548572431323 | 99.999958% | 5,463 |
| 10-08 | 9.284826809923 | 9.285714286 | 9.284826810520 | 99.999933% | 5,388 |
| 10-27 | 10.929376064178 | 10.931034483 | 10.929376064741 | 99.999966% | 5,251 |
| 10-29 | 14.286357238797 | 14.290322581 | 14.286357239432 | 99.999984% | 4,950 |
| 10-31 | 12.400869989349 | 12.406250000 | 12.400869989885 | 99.999990% | 5,233 |
| 11-28 | 19.272177171766 | 19.272727273 | 19.272177172357 | 99.999893% | 5,107 |

## What failed, and what helped

1. **Try the old safe schedules alone.** A pilot put nonnegative weights on these tickets and reserved mass for the unmet inclusion counts. It reduced the previous upper bound on six dates. On October 8 the numerical proposal was near $65/7$. After rounding and filling it cost about 9.285714296, slightly *worse* than the old $65/7$. It was discarded. The pilot figures are search notes. The certified results above use only the final published tickets.
2. **Find tickets just inside the limit.** Pair four companions with four more that cover the remaining cost of a high-loss start. Uniform draws had few close matches near the two ends of the cost range. The [published search](../scripts/reweight_study.py) proposes 3.2 million quartets from the full pool and 800,000 from each end at each of two widths, one third and one tenth by rank. Seed 18421 restarts on each date. Up to 524,288 left quartets per anchor are paired by sorted cost. At most 48 new rows per anchor survive spacing, sign and duplicate checks. Many potentially legal combinations are never proposed.
3. **Give useful tickets more mass.** Solve a restricted sparse linear program with HiGHS IPM. On this set of columns, fixing certain inclusion counts makes minimizing total slack equivalent to putting more mass on the remaining difficult starts. Refine the active equations when this improves the residual. Neither the numerical objective nor the solver's status establishes a bound.
4. **Turn weights into a lottery.** Floor the exact binary fractions of the proposed weights at a starting scale of $10^{17}$, restore the middle group and complete all unmet counts by an offset sweep. Flooring alone can still overfill a boundary start after restoring the middle. The final scales had to increase by 26 to 33 units. The [proof](REWEIGHT-PROOF.md) includes a small counterexample and the exact completion condition.

Across seven dates the archive uses **36,866 distinct schedules**. Expanding each date's integer multiplicities would require 2,289,000,000,000,000,647,460 entries in total. That number describes this encoding. The separate minimum-length result for [October 4](SHARP-FOUR.md) does not extend to these seven dates. Pooling the copies would give dates unequal weights.

## Check without trusting a numerical solver

~~~sh
python -B -S verify_breach.py
python -B -S verify_fractional.py
python -B -S verify_sharp_four.py
python -B -S verify_reweight.py --json
~~~

The first two checks restore the equal-ticket and fractional price bounds and witnesses. The third prices even unlisted safe schedules on October 4. The fourth checks the October 4 lottery and the seven new lotteries against the stored losses, including every spacing rule, positive integer weight, inclusion count and breach sign. It reports exact fractions and recomputes the mean. Use [reweight.sh](../reweight.sh) in the pinned environment to rebuild both certificates and compare the decompressed records. The October 4 reconstruction uses the saved 81-column basis. It does not repeat the numerical search that found that basis. A platform that chooses a different numerical basis may find different tickets. The standard-library checks of the supplied weights require no basis selection.

A smaller upper bound would need a better feasible law. A claim of exactness would also need a lower bound that meets it. The largest remaining daily gap is below $6.34\times10^{-10}$ units of $b$, on October 29.

For a different constraint, fix the number of equally likely rows at a multiple of 3,270. [The finite-table study](RESOLUTION-RESULTS.md) uses these lower bounds to certify the first 32 widths on all 76 dates. Rounding can close the finite problem even when the unrestricted optimum is unknown.
