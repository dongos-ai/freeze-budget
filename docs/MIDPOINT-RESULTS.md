# Six false directions and a changed optimum

[Comparison design](MIDPOINT.md) · [Six quotes](../results/midpoint/events.csv) · [All retained days](../results/midpoint/daily.csv) · [Feature counts](../results/midpoint/feature.csv.gz) · [Try both prices](../common.html)

**The rounding correction changed no deployment decision.** It did change which lottery minimizes overrun. The second result required following the intervention through model inputs, delayed feedback, losses and the final optimization.

## Exact ties

On Binance on October 2, 2023, the bid and ask in cents were 2,804,880 and 2,805,010. The next pair was 2,804,940 and 2,804,950. Both sums are 5,609,890. Binary floating-point addition on the dollar prices reported an upward change. Comparing the integer sums records a tie and preserves half cents. The other five recorded cases include both upward and downward classifications.

We identified six discrepancies on the retained panel before defining the two replays. *Directions* corrects only the class sequence and its consequences, including feedback. *Cents* also requires source prices to round-trip to integer cents and reconstructs spread, differences, travel and travel sums in integer units. This changes continuous features even on dates with no false direction. The original evidence remains available.

| Split | Venue-days | Label uses | Up → flat | Down → flat | Stall origins affected directly | Trailing rates changed |
|---|---:|---:|---:|---:|---:|---:|
| train | 60 | 1,078,755 | 0 | 0 | 0 | 0 |
| fit | 62 | 223,200 | 0 | 0 | 0 | 0 |
| joint | 426 | 1,533,600 | 2 | 1 | 12 | 360 |
| forward | 365 | 1,314,000 | 0 | 2 | 8 | 240 |
| pilot | 10 | 36,000 | 0 | 0 | 0 | 0 |
| reserve | 365 | 1,314,000 | 1 | 0 | 4 | 120 |
| tilt | 76 | 273,600 | 0 | 0 | 0 | 0 |
| bridge | 119 | 428,400 | 0 | 0 | 0 | 0 |

Training counts five horizon labels per retained training vector. Other splits count 3,600 scored targets per session. The 426 paired venue-days represent 213 dates. Across all 1,483 retained venue-days the six ties affected 24 four-slot windows and 720 trailing frequency vectors. An additional directional difference on Bybit on February 8, 2024 occurred outside the matched panel. It appears in the input audit and contributes no paired observation.

## Follow the representation through the classifier

All 1,514 independently usable venue-days, including 31 unpaired sessions, contribute to the [full grid audit](../results/midpoint/grid.csv). Integer arithmetic changed 887,160 within-bin travel values in binary64. Only two changed when those values were cast individually to binary32. The old positive values were about $1.46 \times 10^{-11}$ on May 21, 2024 in bin 189 and $7.28 \times 10^{-12}$ on July 29, 2026 in bin 898, both on Bybit. Both become zero. Casting single bins does not test differences or rolling sums, so the replay also compares the actual 28 features passed to the classifiers.

| Retained support | Rows | Changed rows, Original → Directions | Directions → Cents | Original → Cents | Changed cells, Original → Cents |
|---|---:|---:|---:|---:|---:|
| All grid rows | 5,519,726 | 720 | 16 | 730 | 2,328 |
| Fitting the five forecasts | 215,751 | 0 | 0 | 0 | 0 |
| All origins outside training | 5,118,531 | 720 | 15 | 729 | 2,327 |
| Origins with a clean window | 5,116,050 | 720 | 15 | 729 | 2,327 |

These rows overlap. Some vectors have changes in both sets of channels. The classifier fit and the July policy-weight records were identical under both interventions after retraining. No study was retimed. These are the stored arithmetic paths under the original clocks.

## Replay the original decisions

The table shows percentage reductions in nine-stall regret and the endpoints that govern the decision. All intervals are paired 95% calendar intervals with the original primary 14-day blocks. Regret saved must have a lower endpoint above 0.005. The upper bounds for extra damage at one, nine and 45 stalls must each be at most 0.0005. Uniform excess for Envelope must have an upper endpoint at most 0.0001. Guarded uses an observed prefix guarantee instead. Its uniform interval is descriptive.

| Study | Basis | Saving | Lower, regret | Upper, D1 | Upper, D9 | Upper, D45 | Upper, uniform |
|---|---|---:|---:|---:|---:|---:|---:|
| Paired | Original | 13.3511013% | 0.024938137 | 0.001641050 | -0.000773953 | -0.000959695 | 0.000750893 |
| Paired | Directions | 13.3511198% | 0.024938149 | 0.001641050 | -0.000773953 | -0.000959596 | 0.000750931 |
| Paired | Cents | 13.3511198% | 0.024938149 | 0.001641050 | -0.000773953 | -0.000959596 | 0.000750930 |
| Forward | Original | 12.5471958% | 0.033568189 | -0.003235486 | -0.007359073 | -0.007652478 | 0.002761950 |
| Forward | Directions | 12.5478781% | 0.033572651 | -0.003235486 | -0.007359098 | -0.007653091 | 0.002762046 |
| Forward | Cents | 12.5478781% | 0.033572651 | -0.003235486 | -0.007359098 | -0.007653091 | 0.002762046 |
| Guarded | Original | 2.4944002% | 0.005062872 | -0.000168421 | 0.000319780 | 0.000513248 | 0.000058143 |
| Guarded | Directions | 2.4853137% | 0.005044383 | -0.000168421 | 0.000319780 | 0.000516107 | 0.000058143 |
| Guarded | Cents | 2.4853129% | 0.005044381 | -0.000168421 | 0.000319780 | 0.000516101 | 0.000058143 |

- **Envelope.** Both panels pass the regret test. Uniform excess fails in both. Single-stall damage also fails on paired dates. The estimated mean timing savings were 0.000486 and 0.000694 basis points on the two Original panels, then 0.000487 and 0.000694 after correction. Neither meets 0.01. The economic decisions stay negative.
- **Guarded.** The ten pilot sessions have no changed daily rows. On the next 365 dates the lower regret bound moves closer to 0.005 while the 45-stall damage miss widens. The prefix mechanism still stays within 0.0001.
- **Tilted.** Guarded breaches the 1.01 stress on 72 of 76 later dates under each calculation. Tilted protects the stressed expectation at 1.10 on every date. Its mean saving is 0.000967276 with lower endpoint 0.000687500 in all three versions. It misses the regret requirement. The separate bridge still covers 119 of the required 120 dates. Its mean gain of 0.000556790 cannot cure that shortfall.

Compared with Original, daily output changed on 3 paired venue-days, 2 forward dates and 1 Guarded date under Directions. Cents changed 3, 3 and 3 respectively, plus a single Tilted date. All 119 bridge loss tapes match both policies exactly. Directions changes no forward placement tape. Cents changes **252 Guarded starts and 295 Tilted starts** on October 14, 2026. All other forward dates match.

## One changed cell has a long tail

The October 14 receipt grid at bin 2,202 compares a bid and ask of 83,415.00 and 83,415.10 with the pair 83,414.90 and 83,415.20 four bins earlier. Both midpoints equal 83,415.05. At start 2,082 the old four-step difference was about $1.46 \times 10^{-11}$. Cents makes it zero. This is the only changed input cell on the session and the first changed loss index in both policies.

In the fitted Bybit ensemble, **trees 35 and 38** (zero-based) split this feature at exactly zero. Both comparisons take the right branch for Original and the left for Cents. These trees update the up-class logit at stages 11 and 12 of the carry forecast. The other four heads stay fixed. In down / flat / up order the carry probabilities change from (0.038125, 0.752684, 0.209190) to (0.039435, 0.778541, 0.182024). A single bit of branch direction can move a probability by **2.72 percentage points**.

At start 2,082 both calculations use the same gain, 0.660645. Guarded moves from level 556 to 623 and Tilted from 450 to 504. The observation first enters a past-only 240-start gain calculation at 2,087 and leaves after 2,326. Within that range 108 gains and 106 rounded proposals differ. Afterward the proposal streams match again. The account states can still differ.

| Account | Direct input | Later changed proposal | Same proposal, changed level only | Total changed losses | Of which after 2,326 | Last changed index |
|---|---:|---:|---:|---:|---:|---:|
| Guarded | 1 | 106 | 145 | 252 | 116 | 3,591 |
| Tilted | 1 | 106 | 188 | 295 | 166 | 3,578 |

The first three counts partition changed start losses according to the inputs at that start. A changed proposal can coincide with a changed level. Across the whole day 173 Guarded and 221 Tilted levels change. The [69 kB trace](../results/midpoint/roundoff.json.gz) includes the two price pairs, affected tree contributions, 489 local forecast vectors, gains and sparse level differences. The [standalone checker](../verify_roundoff.py) reconstructs the probabilities, quantization, charges and exact decisions against the BTC Cents tape. Rebuilding the whole ensemble and verifying that the two paths were the only forks requires the full source replay.

Original [placement](PLACEMENT-RESULTS.md), [dependence](DEPENDENCE-RESULTS.md), [overrun](LOWER-RESULTS.md) and [frequency](BREACH-RESULTS.md) results refer to their deposited tapes. The eight weighted cases and the twenty traced frontiers omit October 14. For the changed date the [two-tape proof](COMMON-RESULTS.md) prices the old and new optimum on each other's inputs and produces a sharp common guarantee. It rechecks the minimum breach probability separately. New [all-schedule results](TICKET-RESULTS.md) use Cents.

## Verify and reconstruct

~~~sh
python -B -S verify_midpoint.py
python -B -S verify_features.py
python -B -S verify_sensitivity.py
python -B -S verify_roundoff.py
python -B -S verify_common.py
bash midpoint.sh
FULL=1 bash midpoint.sh
~~~

The first five checks read the reduced records. The ordinary shell replay restores the archived changes and resamples the daily rows. Full replay uses the original cached prefixes and grid files in the [reproduction guide](CHECKS.md) to scan for omissions, rebuild features, refit and reproduce both sets of daily results. The [Directions](../results/midpoint/directions.zip) and [Cents](../results/midpoint/cents.zip) archives contain only changed files plus the digests of all 23 compared artifacts under each basis.
