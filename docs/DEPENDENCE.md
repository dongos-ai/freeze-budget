# What if every start keeps the same probability?

A post hoc question suggested by [the November example](TILT-RESULTS.md#a-concrete-schedule-can-still-be-worse). The earlier studies already revealed the daily means, several paths and the costs of some individual schedules. Record this analysis on the same tapes before computing the new contrasts. It cannot revise a test or describe an actual outage frequency.

## Quantity of interest

In one session, let $d_i$ denote the four-age mean loss increase over Average at possible start $i$. A legal schedule $A$ contains nine starts with successive differences at least five. Let $D(A)$ denote their arithmetic mean. Given a threshold of $b=0.0001$, measure **expected excess above the limit**,

$$
L=\mathbb E\big[(D(A)-b)_+\big].
$$

A session below the limit contributes zero. Report the chance that $D(A)>b$ separately. Neither statistic equals the positive part of the expected increase. The earlier guarantee concerns the expectation of $D(A)$ alone.

Use both policies on all 76 later and 119 retained earlier sessions in [the previous analysis](PLACEMENT.md). Keep panels separate. For each session and policy, run two comparisons.

- **Equal inclusion.** Every one of 3,597 starts occurs with probability $9/3597$.
- **At the 1.10 cap.** Keep the 3,270 largest losses for that policy, breaking ties in favor of earlier starts. Every retained start occurs with probability $9/3270$ and no other start occurs. Different policies can retain different sets. Compare the two schedules for the same policy only.

## Two joint distributions

**Chronological.** Apply the [systematic construction](TILT-METHOD.md) to all retained starts in time order. For a list of $m$ starts, an integer offset $j$ from zero to $m-1$ selects indices $\lfloor (j+qm)/9\rfloor$, $q=0,\ldots,8$. This deliberately keeps repeated schedules at their true frequencies.

**Separated by loss.** Split the retained list into starts strictly above the limit and the complement. Select a list in proportion to its length and apply the same construction within that list. A sufficient spacing condition is that no five adjacent times contain more than one ninth of a list. Ignore an empty list. Verify every selected schedule explicitly. Report construction failures, if any, without asserting attainment in those cells.

The second construction, when valid, attains the convexity upper bound on $L$. It may change the incidence of a breach in either direction. It is a retrospective stress on the joint distribution. Neither policy can observe that distribution while issuing forecasts.

For each cell check all schedule counts, separation, marginal frequencies and the identical mean including reconciliation with the earlier results. Report mean loss, expected excess and probability above the limit under both constructions, construction coverage, and number with a strict increase in expected excess. Do not use the change in incidence as an optimization target. Report the forward midpoint example for Tilted at the cap regardless of its size. Preserve the 119-date coverage failure. An optional search for less damaging schedules is a separate diagnostic and cannot establish minimality without a matching lower bound.
