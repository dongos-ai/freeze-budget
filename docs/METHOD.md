# The scheduling and learning problems

## Timeline

Let t denote a half-second edge in collector time. Build a quote from the last update **strictly before** t. Order ties by file position. The boosted predictor sees bid/ask size, imbalance, spread, time since update, trailing class rates and recent movement, activity and imbalance at 0.5, 2, 10 and 60 seconds. The response is the sign of the change between the observed mids at t and t + 0.5 seconds. It is a prediction about that collector's view. It does not resolve exchange latency.

After a healthy publication at s − 1, a subscriber misses four consecutive bundles. The subscriber knows the age of its last good bundle. In the absence of a model update, it still has the original forecast, the lagged rate, and four extra predictions for later horizons. The outage does not freeze feature computation. This distinction matters when service resumes.

## Sharp fixed-count stress

For a frozen policy and a fixed comparator, precompute one number per possible start. It is the difference in mean half-Brier loss over that stall's four decisions. Round to 10⁻⁷. Every outage costs the same number of slots and requires a healthy slot afterward. The discrete optimization is

    F(k) = max Σ w[i]   over k allowed starts at pairwise distance at least g = 5.

There are three comparators. Taking the maximum of three optimizations is valid because the maxima over schedules and over a **single fixed comparator** commute. Maximizing separately over the comparator at each slot would change the question.

The independent baseline is D[i,k] = max(D[i−1,k], D[max(0,i−g),k−1] + w[i−1]), with forbidden takes omitted and impossible states at minus infinity. This costs O(nk) time and two rows of memory. In the priced problem subtract a tax λ per start, dropping the count dimension. One pass returns a score and the largest achieving count.

### Why a price exists

Take optimal sets of sizes k−1 and k+1. Sort their multiset union. No three consecutive entries can span less than g, since two must come from the same feasible set. Alternating entries therefore give two feasible k-sets, including when a start is shared. All entries are allowed. Their combined score is unchanged, proving 2F(k) ≥ F(k−1) + F(k+1). This works on every prefix, even with eligibility holes and negative scores.

Thus marginal values are nonincreasing integers. The largest integer tax where a maximizer still has at least k starts equals the kth marginal value. At that price, **every count between the minimum and maximum optimum is attainable**. A final pass stores those ranges on each prefix. Backtracking prefers skipping when the desired count remains achievable. This resolves enormous tie sets without tiny floating perturbations. The code guards against infeasible inputs and unsafe integer ranges.

### An independently checkable answer

For any λ the arbitrary-count relaxed value V(λ) gives an upper bound V(λ)+kλ. The returned witness provides a lower bound. A small Python verifier checks the indices, recomputes the bound using arbitrary-precision integers, and demands equality. This argument works independently of the proof that a price exists. Scores are re-evaluated in floating point. Rounding a window costs at most half a unit in the last place, so the loss of optimality in the mean for the chosen schedule is at most one such full unit, 10⁻⁷. The guarantee applies to the specified schedule family and stored probabilities only.

The price search uses O(n log R) time for integer tax range R and O(g) working memory during search. The trace adds O(n). A long freeze followed by a gradual recovery is outside this model.

## Learning through the scheduler

There are four ages and three experts at each age. Choose weights in a product of four probability simplices. For a start s and age h, let E be the matrix whose rows are expert probability vectors minus the one-hot target. Then G = EEᵀ/2 is positive semidefinite. The loss is wᵀGw. A fixed comparator subtracts a constant.

For each calibration day the maximum over legal schedules and comparators is a convex function of the weights. At the current iterate the scheduler finds a feasible maximizer to 10⁻⁷. Even if rounding changed the choice, the tangent of that **particular feasible quadratic** is a valid global lower bound. Add one cut per day to an epigraph LP. Its solution proposes new weights. A feasible incumbent supplies an upper estimate after the rounding correction. Reweighting each day's cuts by nonnegative, normalized LP dual multipliers gives a second way to evaluate a lower bound. Minimize the resulting linear form on each simplex by taking its smallest coordinate. The bounds in [cuts.csv](../results/cuts.csv) are numerical, subject to floating-point and optimizer tolerances. They cover calibration only.

## Prior work and boundary of the contribution

[Banerjee and Ulukus](https://user.eng.umd.edu/~ulukus/papers/conf/infocom2022.pdf) analyze an adversary with a limited number of blocked slots under an age-of-information objective. In our experiment each incident has a fixed duration and must leave a refresh before the next one. All legal schedules with a given count produce identical age histograms. Forecast loss is what distinguishes one placement from another.

[Lehalle and Mounjid](https://arxiv.org/abs/1610.00261) study order-book imbalance and execution latency. [HftBacktest's implementation](https://github.com/nkaz001/hftbacktest/blob/master/hftbacktest/src/backtest/models/latency.rs) models latency in historical simulations. [Cardinality pricing](https://usaco.guide/adv/lagrange?lang=cpp) and [Kelley's cutting planes](https://doi.org/10.1137/0108053) are established techniques.

The new work here connects a subscriber's stale forecast decision to an exact, independently checked placement of a fixed outage budget, then uses that same scheduler to train a fallback against regret. The comparison keeps the service budget fixed while moving the missing publications. No claim of inventing these optimization methods or of being first in the literature.
