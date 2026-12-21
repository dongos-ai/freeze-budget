# The best overrun at a chosen breach probability

[Move the budget](../frequency.html#frontier) · [Selection rule](FRONTIER.md) · [Proof](FRONTIER-PROOF.md) · [Certificates](../results/frontier/certificates.json.gz) · [Exporter](../scripts/frontier_ticket.py)

**The two original optima leave room for a better third lottery.** With a fixed probability for each stall start, choose which starts occur together. On November 8, the old rare-breach example gives expected overrun of 19.42. A new grouping costs **18.28**, 5.85% less, with the same 18 breaches per 3,270 draws. No legal grouping meeting that frequency limit costs less. All values here are millionths of half-Brier loss per miss, averaged over all tickets. A ticket that stays below the limit contributes zero.

![An attainable trade-off on November 8 and an exact improvement on the original mixture](../results/frontier/figure.svg)

| November 8 construction | Breaches per 3,270 | Expected overrun | Overrun given a breach |
|---|---:|---:|---:|
| [A · Smallest mean overrun](LOWER-RESULTS.md) | 99 | 16.25181 | 536.80 |
| [B · Original fewest-breach example](BREACH-RESULTS.md) | 18 | 19.41932 | 3,527.84 |
| Best at the same 18 limit | 18 | 18.28329 | 3,321.46 |
| Draw from A or B with equal probability | 58.5 | 17.83557 | 996.96 |
| Best at the same 58.5 limit | 58.5 | 17.26176 | 964.89 |

At 58.5 expected breaches, mixing the optimal laws at 58 and 59 reduces overrun by 3.22% relative to the original half-and-half mixture. The new rare-breach example has substantially higher conditional severity than A. The earlier warning survives the improvement. The example with a fractional limit has **611 distinct schedules** with positive integer multiplicities adding to 6,540. Exactly 117 of those 6,540 tickets breach. Every retained stall start occurs 18 times. Vary the budget directly or change the two original mixture weights and compare the resulting mean overrun with the lower curve.

## How to know when a curve is optimal

The nine starts of each ticket must be at least five indices apart. For every start that **forces a breach**, all of its probability must go to breached tickets. On November 8 there are 11 such starts. Two, 2805 and 2807, cannot occur together, so at least 18 of every 3,270 tickets must breach in expectation. The first line also charges for the scarce space at indices 931 through 935. Its slope changes at a budget of 153/8, where the minimum is 18.25479. A larger probability budget allows more of the cheap companions to occupy the remaining places on those tickets. Even an arbitrarily cheap companion has a limited supply. It has inclusion probability 9/3,270 just like the other starts. Conflicts also limit how many cheap starts can share the allocation.

The [price solver](../scripts/frontier_prices.py) relaxes the constraint of matching complete tickets and charges for each scarce place. It gives a lower bound on the mean overrun at every frequency limit. [The constructor](../scripts/frontier_study.py) then builds actual lotteries. For each segment, one line supports two attainable endpoint values. Every mix between those neighboring endpoints is optimal. A direct mix of the original A and B can miss many bends.

## Which dates were eligible?

Take each date's 3,270 most expensive eligible starts under Tilted at the 1.10× ceiling. Every legal ticket misses nine blocks of four forecasts. The [selection rule](FRONTIER.md) uses already known endpoint counts. It requires the original A count to equal nine times the number of forced starts and to exceed the B count. **20 of 76 dates qualify.** This cohort was chosen to test a construction. These are the same historical tapes used for the earlier risk calculations. The comparison makes no claim about how often outages happen.

On every selected date the proof covers the whole continuum. There are **1,133 segments**, with 1,153 endpoints counted once per date. Of those endpoints, 67 are fractional, spread over ten dates. The proofs use nonzero prices for a local five-position window on 72 of the 1,133 segments. Below the smallest displayed budget no feasible law exists. Above the largest, the attainable minimum stays constant. On 16 of 20 dates regrouping improves on B even at the lowest feasible frequency. The [weighted search](FRACTIONAL-RESULTS.md) addresses a different question on a different eight-date cohort.

The last two columns use the maximum **absolute** difference between the original mixture and the optimal curve at equal frequency. A piecewise linear function on a closed interval attains a maximum at a knot. Budgets count expected breaches per 3,270 draws. The first two numeric overrun columns refer to the same lowest budget. The third refers to the highest.

| 2026 date | Budget range | Segments | Fractional knots | Old B | Optimal at B | A | Budget at biggest gap | Gap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 10-03 | 36 to 324 | 278 | 0 | 39.58027 | 39.58027 | 30.77281 | 150 | 0.00003 |
| 10-05 | 9 to 27 | 18 | 2 | 6.53902 | 2.80209 | 1.28512 | 9 | 3.73694 |
| 10-07 | 24 to 216 | 182 | 0 | 21.43949 | 21.43949 | 15.56787 | 102 | 0.00002 |
| 10-09 | 9 to 27 | 18 | 0 | 4.70823 | 1.57193 | 0.12363 | 9 | 3.13630 |
| 10-10 | 13 to 117 | 94 | 3 | 14.25733 | 14.25733 | 11.07686 | 55 | 0.00001 |
| 10-11 | 21 to 189 | 158 | 0 | 44.57258 | 44.57258 | 39.44501 | 156 | 0.00782 |
| 10-13 | 9 to 27 | 18 | 0 | 15.91779 | 5.28393 | 1.16484 | 9 | 10.63386 |
| 10-17 | 18 to 135 | 112 | 5 | 20.60337 | 19.88871 | 16.31071 | 18 | 0.71466 |
| 10-22 | 9 to 18 | 9 | 0 | 5.77709 | 1.34415 | 0.60086 | 9 | 4.43294 |
| 11-03 | 9 to 18 | 8 | 7 | 5.33897 | 1.33388 | 0.52662 | 9 | 4.00509 |
| 11-04 | 9 to 27 | 18 | 0 | 11.38208 | 4.50094 | 0.98917 | 9 | 6.88114 |
| 11-08 | 18 to 99 | 77 | 20 | 19.41932 | 18.28329 | 16.25181 | 18 | 1.13603 |
| 11-09 | 9 to 27 | 18 | 6 | 18.82606 | 6.36246 | 0.82307 | 9 | 12.46360 |
| 11-13 | 9 to 36 | 27 | 0 | 5.53287 | 2.76477 | 0.67280 | 9 | 2.76810 |
| 11-15 | 9 to 36 | 27 | 0 | 16.77465 | 8.71450 | 3.11680 | 9 | 8.06015 |
| 11-26 | 9 to 18 | 8 | 7 | 14.05566 | 2.92569 | 0.73604 | 9 | 11.12997 |
| 11-30 | 18 to 36 | 18 | 0 | 21.30154 | 6.00843 | 2.82277 | 18 | 15.29312 |
| 12-01 | 9 to 27 | 18 | 6 | 5.46721 | 1.98860 | 0.39627 | 9 | 3.47862 |
| 12-02 | 9 to 27 | 18 | 6 | 5.78685 | 1.85690 | 0.30085 | 9 | 3.92995 |
| 12-08 | 9 to 18 | 9 | 5 | 14.16121 | 3.23959 | 1.25567 | 9 | 10.92162 |

## Verify one of the infinitely many budgets

From the repository root, use Python 3.10 or newer with no dependencies. The final command will only create a new file. Divide each row’s integer weight by the sum of all weights to obtain its probability.

~~~sh
python -S verify_breach.py
python -S verify_frontier.py
python -S scripts/frontier_ticket.py --date 2026-11-08 --budget 117/2 --csv nov8.csv
~~~

The second check verifies every price inequality and the existence of every residual packing, independently of the search. The third command materializes and scores the complete lottery for this budget. [Full reconstruction](CHECKS.md) starts from the quote prefixes. Every proof is conditional on the stored loss vector, the recorded precision, the retained support and the spacing rule. The largest absolute gap occurs on November 30 at the smallest budget, with a reduction from 21.30154 to 6.00843. The 56 dates outside the cohort remain outside the scope of these certificates.
