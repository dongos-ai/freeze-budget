# Can one lottery protect both price calculations?

This exploratory follow-up uses the [known midpoint replays](MIDPOINT.md). Only October 14, 2026 changes the Tilted placement tape under Cents. A preliminary calculation found that the original minimum-overrun lottery was no longer optimal and that rebuilding a lottery on Cents reached that tape's companion bound. That second solution was suboptimal on the original tape. The same 3,270 starts and the same 222 high starts enter both calculations. Eight of the 1,776 cheapest companions differ. No new data or holdout is claimed.

## Question

Use the fixed one-sided 1.10× inclusion cap and the rounding convention of [the overrun study](LOWER.md). Each of the 3,270 retained starts must have marginal probability 9/3,270. Exactly nine starts are chosen with gaps at least five. Let $O_b(L)$ be the expected positive part of the increase in mean half-Brier above $1/10000$ on basis $b$ under distribution $L$. Let $m_b$ be its own optimum. Determine

$$
\min_L\max\{O_{\rm Original}(L)-m_{\rm Original},\ O_{\rm Cents}(L)-m_{\rm Cents}\}.
$$

Both tapes must use the same distribution over physical start indices. Permit arbitrary probabilities subject to the fixed inclusion rates. The question concerns preserving the original optimization under a change in arithmetic. Cents is the price representation for new work. A probability that one implementation is correct is not part of the objective.

## Approach

Compute a lower bound from the 222-start companion argument applied to a convex mixture of the two tapes. Try to find a rational mixture of two legal distributions meeting the best such bound. Use exact integer or rational arithmetic to compare the two endpoints and all costs. Report any gap, including a zero lower bound if the proof is inconclusive. Compare using either tape's original solution unchanged. Keep the uncorrected results and any previous failures visible. This does not modify the original tests of the forecasters, tighten a loss cap or recommend a trading strategy.
