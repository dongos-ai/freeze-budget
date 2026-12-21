# What outage timing adds to a fixed-marginal risk problem

Nine two-second stalls hide 36 of 3,600 half-second forecasts. Every legal placement exposes the subscriber to each of four stale forecast ages exactly nine times. Yet the same ages can coincide with quiet quotes or abrupt changes. Freeze Budget asks how much that alignment matters, first for a single schedule and then for a distribution over schedules.

## Moving the stalls

[Banerjee and Ulukus](https://user.eng.umd.edu/~ulukus/papers/conf/infocom2022.pdf) study a blocking adversary with a budget of lost slots. For their randomized scheduler, a consecutive block is optimal under an age-of-information objective. Here each stall must leave room for a refresh before the next one. With the age histogram fixed, the score comes from the four forecasts at each candidate start.

[Arkin and Silverberg](https://www.sciencedirect.com/science/article/pii/0166218X87900370) optimize the value of jobs with fixed time intervals and limited machine availability. A stall plus its refresh is a five-position interval. Given a fixed comparator, the [scheduler](METHOD.md) selects exactly nine compatible starts with the greatest total loss difference. An independent [network flow formulation](FLOW.md) checks the integer objective and supports extra interval caps.

## Protecting the mean

[Vovk and Zhdanov](https://www.jmlr.org/papers/v10/vovk09a.html) derive an expert aggregation rule for Brier loss. [Wu et al.](https://proceedings.mlr.press/v48/wu16.html) study exploration subject to a baseline constraint throughout a bandit run. The [publisher](RESERVE-METHOD.md) here observes outcomes even when a subscriber misses an update. Before choosing a blend it accounts for overlapping, unresolved forecasts under every completion of their shared labels. A guarantee over hypothetical starts depends on that feedback continuing.

Maximizing expected loss under a cap on each start’s inclusion probability gives the upper-tail mean studied by [Rockafellar and Uryasev](https://sites.math.washington.edu/~rtr/papers/rtr187-CVaR2.pdf). With a cap of 1.10 times uniform inclusion, a maximizer puts all weight on the largest 3,270 of 3,597 start losses. Can nine legal stalls realize those marginals? [Madow’s systematic sampling](https://doi.org/10.1214/aoms/1177729988) uses equally spaced points with a random offset. In chronological order, any five consecutive starts here have combined inclusion probability at most one. Their intervals can contain at most one point. This [spacing check](TILT-METHOD.md) turns the relaxed bound into an attainable mean for the full session.

## Protecting the realized schedule

Moradipari, Thrampoulidis and Alizadeh study [stage-wise conservative linear bandits](https://arxiv.org/abs/2010.00081) with an instantaneous baseline constraint. A pointwise cap is an important comparator here. Setting the reserve to 99 millionths in the [schedule account](TICKET-PROOF.md) recovers one. The forecaster here sees the labels from the underlying market stream whether or not a subscriber disconnects. The comparison concerns delayed full information and a legal family of disjoint windows.

A smaller reserve lets one start use more of the common allowance. The computation uses the standard take-or-skip recurrence for spaced intervals. The specific result is that an exact eight-predecessor table with padding gives the **largest** affordable interpolation at every publication tick. With up to four additional ticks of settlement delay, at most one compatible predecessor can still be awaiting a report on any selected schedule. The [delayed version](LATE-PROOF.md) checks these cases explicitly. Neither result maximizes future regret savings over all possible ways to spend the budget.

## Holding the mean fixed

[Hauser, Shahverdyan and Embrechts](https://link.springer.com/chapter/10.1007/978-3-319-09114-3_22) formulate risk aggregation through linear programming and dual bounds. [Bartl et al.](https://arxiv.org/abs/1709.00641) develop transport duality with restrictions on marginals and dependence. [Padmanabhan et al.](https://arxiv.org/abs/2109.01591) bound the chance that a combinatorial optimum exceeds a threshold when objective coefficients have known marginals. Here the recorded losses are fixed. The random object is the schedule.

Let $D$ be a schedule’s mean excess half-Brier loss over Average. Fixing every start’s inclusion probability fixes $\mathbb E D$. The expected overrun $\mathbb E[(D-0.0001)_+]$ and the breach probability $\Pr(D>0.0001)$ still depend on which starts occur together. For Tilted at the 1.10 cap, [matching schedules and bounds](LOWER-RESULTS.md) establish both overrun endpoints on all 76 forward dates.

## Why the number of equally likely tickets matters

[Friesecke](https://arxiv.org/abs/1808.04318) gives a finite example with three marginals where permutation assignments miss the optimum over general joint distributions. The same distinction has a precise interpretation here.

Build a bipartite graph with 3,270 equally likely tickets on one side and 3,270 retained starts on the other. Each ticket lists nine starts and each start appears nine times. Any $q$ tickets therefore touch at least $q$ starts by counting edges. [Hall’s theorem](https://doi.org/10.1112/jlms/s1-10.37.26) gives a perfect matching. Remove it and repeat. The nine matchings assign the starts to nine columns, each a permutation. Conversely, any such array with legal rows gives an equal-ticket lottery. Column labels carry no time ordering.

Under arbitrary ticket probabilities, uniformly shuffling each row’s nine entries gives every column a uniform marginal. Conversely, forgetting column order in any such joint law on legal rows recovers the required inclusion probabilities. The [equal-ticket optimum](BREACH-RESULTS.md) therefore solves the permutation problem. On 68 dates it also solves the unrestricted problem. On the remaining eight, [fractional witnesses](FRACTIONAL-RESULTS.md) strictly beat every such permutation array. A later [October 4 proof](SHARP-FOUR.md) matches prices to rational weights. The [other seven dates](REWEIGHT-RESULTS.md) still have intervals.

These comparisons price constructed outages on historical losses. Estimating real outage frequencies or trading returns would require separate evidence. [Lehalle and Mounjid](https://arxiv.org/abs/1610.00261) model how latency affects limit-order decisions, including opportunities to cancel and reinsert orders. The quote replay here cannot identify actual fills.
