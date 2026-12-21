# The policy that wins most dates can lose on average

[Comparison plan](PLACEMENT.md) · [Earlier stress](TILT-RESULTS.md) · [Daily intervals](../results/placement/tilt.csv) · [Source](../scripts/placement_study.py) · [Independent check](../verify_placement.py)

With each start's inclusion probability restricted to within **1% of equal inclusion**, Tilted has lower expected loss than Guarded on **68 of the 76 dates** for every allowable pattern of marginal probabilities. Yet any one pattern applied to all 76 dates gives **higher mean loss for Tilted**. A few dates carry much larger costs.

This exploratory check reuses the earlier tapes after seeing the headline results. It changes the stress model and leaves all previous decisions intact. All differences below are in **millionths of half-Brier per missed decision**. Lower is better.

![Daily ranges of Tilted minus Guarded. Four large losses outweigh the many small gains.](../results/placement/figure.svg)

## Why the signs differ

On 13 October, 30 October, 9 November and 5 December 2026, even the *lowest* expected difference under a common placement law exceeded +984. Across all dates the median daily endpoints were −58.58 and −54.30. Counting days gives each sign one vote. Averaging costs preserves the size of those differences.

Write $G_d$ and $T_d$ for the loss vectors on day $d$ relative to Average and $w$ for a normalized start distribution. A customer seeing the same outages under both policies faces the expected difference $w^\top(T_d-G_d)$. Its maximum can be larger than the difference of worst cases, $\max_w w^\top T_d-\max_w w^\top G_d$. Optimizing a *single* time-of-day law over the period means averaging the vector first. Choosing a new law after seeing each day's losses means optimizing before averaging. Those operations do not generally commute.

Under the symmetric 1% band, the mean of individual daily worst cases for Tilted is 19.13 against Guarded's 25.45. On a common distribution fixed for the whole period, Tilted minus Guarded ranges from **+6.87 to +20.77**. With a separate common distribution for each date, the range is **−6.36 to +34.00**. Mixing the two endpoint constructions attains every intermediate value. These are exact optimization ranges on the stored tapes, subject to binary64 rounding. They are not confidence intervals.

## Which assumption matters?

A ceiling of 101% alone permits zero inclusion. Requiring at least 99% removes that option. Each row uses its stated bounds relative to equal inclusion. All rows require nine two-second stalls with a refresh between them.

| Band | Guarded maximum mean | Dates above 100 | Tilted maximum mean | Always favors Tilted | Always favors Guarded | Allows a tie | Common-law range for the period |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0–101% | 213.36 | 72 | 42.24 | 27 | 4 | 45 | −12.11 to +40.26 |
| 99–101% | 25.45 | 60 | 19.13 | 68 | 8 | 0 | +6.87 to +20.77 |
| 0–110% | 819.47 | 76 | 98.67 | 0 | 0 | 76 | −153.02 to +179.89 |
| 90–110% | 223.29 | 74 | 35.74 | 53 | 1 | 22 | −55.67 to +83.31 |

The first three numerical columns optimize separately for each policy and day. Tilted has zero daily breaches in all four cases. The next three columns compare both policies on the **same** distribution within each day. The last column uses that same distribution across the entire period as well. In the original 0–110% stress, **all 76** daily intervals include zero. Applying the distribution chosen against Guarded to both policies gives mean costs of 819.47 and 84.32. The distribution chosen against Tilted gives 517.29 and 98.67. Neither pair supplies a guarantee about the ordering under every common distribution.

A daily breach count can be high even when a mean appears small. Daily excesses are signed. Large improvements on a few dates can cancel smaller overruns on many others.

## How much did hindsight buy?

The original stress is an ex post upper bound. The next comparison uses only the immediately preceding **calendar day** to choose weights against Guarded. It applies that same rule to both policies the next day, without observing that day's tape. There are 75 such dates. A third comparison fits one law in hindsight to maximize Guarded's mean over **all 76** dates.

| Band | Yesterday's choice, mean and breaches | Today's optimum on those same 75 | Fixed time-of-day optimum across 76 |
|---|---:|---:|---:|
| 0–101% | 3.36 · 11 | 213.90 · 71 | 30.22 · 25 |
| 99–101% | 2.30 · 3 | 24.43 · 59 | 10.62 · 16 |
| 0–110% | 10.81 · 27 | 827.19 · 75 | 175.31 · 58 |
| 90–110% | 3.28 · 19 | 224.56 · 73 | 75.03 · 45 |

At 0–110% the prior-day choice exceeded Guarded's threshold on 27 of 75 dates, down from 75 of 75 with the same day's maximizing law. This control has no access to actual subscriber telemetry. Treating any of these breach rates as the incident rate at a venue would require new evidence.

The [earlier window](../results/placement/bridge.json) retained only 119 of 153 sessions. There are 105 eligible consecutive-day pairs. The symmetric floor cut Guarded breaches from 113 to 92 at 1.01, and from 119 to 111 at 1.10. For 99–101%, 107 dates favor Tilted under every common law, eleven favor Guarded and one allows a tie. The fixed mean difference ranges from +79.28 to +90.70. This is a descriptive comparison because coverage failed.

## The one-day coverage miss

In April–August 2025 the original rule required an opening record on the correct date. There were 32 files with first snapshots 1 to 3 milliseconds before midnight. For a **post hoc** sensitivity check, initialize from that snapshot at midnight only when every subsequent record is on or after midnight. The [new ledger](../results/opening/calendar.csv) retains another 27 dates, all between 9 April and 22 May. Five files had more pre-midnight records. Two other dates retain their original gap or late-opening exclusions.

| Sample | Dates | Guarded breaches at 1.01 | Guarded breaches at 1.10 | Tilted breaches at 1.10 | Nine-stall regret saved by Tilted vs Average |
|---|---:|---:|---:|---:|---:|
| Frozen | 119 | 113 | 119 | 0 | .000557 |
| Additional | 27 | 22 | 27 | 0 | .000869 |
| Expanded | 146 | 135 | 146 | 0 | .000615 |

The original study still has **119 of 120 required dates**. The expanded estimate mixes two cohorts, using the original 119 records unchanged. For a mean, its change is 27/146 times the difference between cohorts. It cannot isolate a causal effect of shifting the first timestamp.

## Reproduction

Run `python -S verify_placement.py` from the project root. It recovers all 780 band-by-date records from the archived per-start loss vectors. It checks 2,340 original prices across the six cap settings, period ranges, cross-prices and calendar lags. `python -S verify_opening.py` checks the calendar, rejections and reconstructed cohort estimates. Only [full reconstruction](CHECKS.md) replays the original quotes, including the 32 opening cases. The [joint distribution study](DEPENDENCE-RESULTS.md) keeps even the individual start probabilities fixed and changes which stalls happen together.
