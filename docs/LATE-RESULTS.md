# A late class can be safer than a punctual guess

[Timing design](LATE.md) · [Delayed account proof](LATE-PROOF.md) · [Four-case example](../examples/late_settlement.cpp) · [ETH dates](../results/late/ETHUSDT/daily.csv) · [BTC dates](../results/late/BTCUSDT/daily.csv)

**A provisional answer must never be booked as final.** A constructed 41-start session has only one legal schedule of nine stalls. When the fourth outcome is prematurely settled at a plausible but wrong class, that schedule costs **110.889 millionths** over the rounded base after correction. The accounting limit is 99. Using its true class, waiting or explicitly reporting the class as unknown holds the excess to **60.889 millionths** in each case. A slot number can prove that a report belongs to the right time. It cannot establish finality.

### What the replay changes

The [primary experiment](TICKET-RESULTS.md) settles class $i-2$ immediately before decision $i$. At half-second cadence, that leaves no time between the nominal label boundary and the decision. In this sensitivity test only the account sees delayed settlement. **The proposals remain fixed**, including the information through $i-2$ used to produce them. This isolates an accounting failure. It does not establish end-to-end feasibility with a slower input feed.

Use reserve 49 throughout. **One** and **Four** hold the account back by an extra half second and two seconds. **Blind** never discloses a class to the account. Charge every unresolved outcome at its worst possible value whenever it can enter a schedule. The [proof](LATE-PROOF.md) exploits the mandatory gap between starts. With at most four extra slots of delay, at most one eligible unsettled predecessor fits any chosen history. The implementation never needs to retain the whole session.

### Every level on 152 tapes

Each row covers 76 dates on the same exchange, with 3,597 starts per date. Mean and peak excess are the mean and maximum of the daily worst excesses against unrounded Average in millionths per missed forecast. Mean regret is in half-Brier units and has its own adversarial schedule and fixed expert. The down / up counts compare daily regret to Original using exact costs. Full-period and final 600 mean levels are fractions of the available interpolation. Changed and higher count individual starts against Original.

| Asset | Settlement | Mean excess | Peak excess | Mean regret | Down / up | Mean level | Final 600 | Changed | Higher |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ETH | Original | 99.003 | 99.009 | 0.208589325 | 0 / 0 | 30.596% | 30.547% | 0 | 0 |
| ETH | One | 99.003 | 99.009 | 0.208589320 | 2 / 1 | 30.596% | 30.547% | 2,634 | 1,949 |
| ETH | Four | 99.003 | 99.008 | 0.208589672 | 7 / 3 | 30.595% | 30.548% | 13,061 | 11,572 |
| ETH | Blind | 82.382 | 99.008 | 0.208590949 | 0 / 7 | 30.576% | 30.528% | 6,518 | 204 |
| BTC | Original | 98.998 | 99.007 | 0.261143659 | 0 / 0 | 8.757% | 9.840% | 0 | 0 |
| BTC | One | 98.998 | 99.008 | 0.261143525 | 2 / 0 | 8.758% | 9.842% | 3,946 | 3,754 |
| BTC | Four | 98.998 | 99.007 | 0.261143474 | 5 / 3 | 8.759% | 9.843% | 15,213 | 13,961 |
| BTC | Blind | 89.616 | 99.004 | 0.261143852 | 0 / 4 | 8.753% | 9.839% | 5,734 | 131 |

Every level was positive. Even Blind stayed below 100 on every date. Lower mean excess for Blind came with slightly higher average regret on both instruments. No precision beyond this fixed replay is implied by the displayed decimals.

On ETH, 11,572 of the 13,061 changes under Four went **up**. A less informed account with an identical past can only be more conservative. Here its past changes too. An earlier small choice frees budget that can be used elsewhere. This is why comparing level sequences slot by slot is different from comparing the feasible sets with the same history.

A high fraction of a tiny proposal can still move a forecast very little. Weight each level by the sum of the absolute coordinate differences between the rounded base and target at that start. The fraction of available movement on ETH is 0.8043%, 0.8042%, 0.8032%, 0.7982% for Original, One, Four and Blind. BTC gives 0.8217%, 0.8219%, 0.8221%, 0.8207%. Identical base and target contribute zero to both sums. The delay experiment leaves the recommendation to retain Average intact.

### Reproduce or try to break it

~~~sh
make build/late_example && ./build/late_example
python -B -S verify_late.py --exact
python -B -S -m scripts.ticket_motion
bash late.sh
~~~

The [independent recurrence](../scripts/late_bound.py) checks affordability and maximality for **2,186,976 decisions**. The verifier re-prices the loss schedules after the entire truth is available. The [native tests](../tests/test_late_native.cpp) also check missing values, invalid reports, retries and forbidden future reads. The primary stream timings apply to the original implementation only. No measured exchange latency or money return is claimed.
