# Does the headline depend on how the outages are chosen?

Exploratory analysis specified after seeing both [placement experiments](TILT-RESULTS.md), before computing these contrasts. It reuses the same prices. No new test sample or replacement decision is intended. The original test was at 1.10 with only an upper marginal restriction. The 1.01 result came from the original sensitivity grid.

## Three distinct restrictions

Use the full 3,597-element vectors G and T of Guarded and Tilted excess loss per start over unrounded Average for every eligible day of each panel. Use actual outcomes, four half-second ages and no credit floor in scoring. Recover them from the original scorer. Reconcile the two paths against each of the six reported daily capped expectations before doing anything else.

1. **One side or both.** Compare the original 1.01 and 1.10 ceilings with symmetric bands [0.99, 1.01] and [0.90, 1.10], always relative to equal inclusion. Report individual worst-case means and breaches above 100 millionths. If a lower bound changes the answer, report the change explicitly.
2. **Same outages for both methods.** With one draw applying to both, report the entire attainable range of the expected difference T minus G. In particular, giving each policy its own worst distribution estimates a difference of maxima. The maximum of the difference can have a different sign. Report how often the range includes zero, and score each policy on the law chosen against the other one.
3. **Same law across dates.** The primary stress lets a scheduler see today's full tape and choose weights separately for each policy each day. Compare against the best fixed time-of-day law in hindsight, obtained by averaging loss vectors first. As a time-ordered control, reuse yesterday’s Guarded-maximizing law for both policies when yesterday qualified. Do not fill weekend or coverage gaps. Report the number of paired dates and average on that subset. This control uses the preceding day's realized losses and does not see the current tape.

All comparisons are on separate windows. The earlier sample failed its original coverage test. The diagnostics have no additional pass/fail rule and supply no estimate of an operational outage frequency. Keep all original decisions even if the stress comparison changes sign.

## Calculation

For lower and upper integer percentages L and H, assign every index L units out of 100N. Allocate the remaining (100 − L)N units to the largest values first, at most H − L more apiece. Break ties by earlier start. The exchange argument for [the original cap](TILT-METHOD.md) still applies after subtracting the common floor. Exact integer inclusion masses are nine times these weights' numerators. Every five consecutive masses must sum to at most 100N. This permits the same systematic construction of legal schedules with exactly nine stalls. Test all three constraints on the masses before converting them to floating-point probabilities for pricing.

For a shared law w, compute the maximum w·(T−G) and the negative maximum w·(G−T). Mixtures of legal laws give every value between these endpoints. Compare against max w·T minus max w·G and assert this difference is inside the interval. At a fixed law used across dates, the mean objective is linear in the mean loss vector. Maximizing the mean cannot cost more than choosing an optimum per date. These statements apply to the historical sample at hand.

A separate [opening-snapshot diagnostic](../scripts/opening_sensitivity.py) concerns the date filter. It cannot count toward the original transfer test.
