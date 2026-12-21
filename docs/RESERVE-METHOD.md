# A loss budget for forecasts with delayed outcomes

**The guarantee.** At every prefix of a session, the guarded policy's extra mean half-Brier loss over the original average policy is at most 0.0001, counting each hypothetical four-slot outage start equally. This holds for any sequence of three-class outcomes under the timing and accounting assumptions below. A subscriber whose actual outages concentrate on particular starts can experience a larger increase.

[Follow-up protocol](RESERVE.md) · [Forecast geometry and verifier](../src/reserve.py) · [Integer kernel](../src/reserve.cpp) · [Independent tests](../tests/test_reserve.py)

## Which outcomes can the publisher see?

Index potential starts from zero. For start $i$, the last healthy bundle contains predictions for target slots $i,i+1,i+2,i+3$. Each label $y_u$ records the direction over the following half-second and becomes known at $u+1$. The bundle is built at $i-1$, so the publisher knows labels only through $i-2$. All start indices here are relative to the first scored decision after feature warmup.

The publisher needs a continuous quote feed and scores **every** potential start, even when no message was lost. The subscriber receives the precomputed age-specific predictions in the preceding healthy bundle. If the publisher itself loses observations, settling an unavailable outcome would invalidate the accounting. The implementation requires $n+3$ valid labels for $n$ complete four-slot scores. It rejects censored arrays. A real stream with additional delay would need to retain the corresponding liabilities until observation.

Write $\ell(p,c)=\tfrac12\lVert p-e_c\rVert^2$ for a prediction on the three-class simplex, and let $L_i$ average this loss over the four ages at start $i$. The July average blend provides the baseline $p$. The next three operations construct a proposal. The prefix guarantee works for any causal proposal.

## Constructing the proposal

**Trailing fit.** Let $d_{jh}$ be the trailing-rate prediction minus the baseline at start $j$, age $h\in\{0,1,2,3\}$. All four labels for start $j$ have arrived once $j+3\le i-2$. Thus at start $i$ the available training window is

$$
J_i=\{j:\max(0,i-4-240)\le j<i-4\}.
$$

Minimizing the sum of $L_j(p+\alpha d)$ on this window plus $0.05\alpha^2/2$ gives

$$
\alpha_i=\operatorname{clip}_{[0,1]}
\frac{\sum_{j\in J_i,h}(e_{y_{j+h}}-p_{jh})^\top d_{jh}/4}
{0.05+\sum_{j\in J_i,h}\lVert d_{jh}\rVert^2/4}.
$$

The first five starts have no completed history. At $i=5$ only start zero is usable. A cumulative sum implements these windows without fitting on partially observed outcomes.

**Minimax center.** At one age, let $a_j$ range over carry, rate and ahead. Define $u_c=\max_j(a_{jc}-\lVert a_j\rVert^2/2)$. Regret relative to the best expert for class $c$ is

$$
R_c(q)=\ell(q,c)-\min_j\ell(a_j,c)=\tfrac12\lVert q\rVert^2-q_c+u_c.
$$

The unique minimizer of $\max_c R_c(q)$ is the simplex projection $z_c=\max(0,u_c-\tau)$ with $\sum_c z_c=1$. Indeed, $u_c-z_c$ equals $\tau$ wherever $z_c>0$ and is at most $\tau$ elsewhere. Thus $z$ weights only the worst classes at $z$. For any $q$,

$$
\max_c R_c(q)\ \ge\ \sum_c z_c R_c(q)
=\max_c R_c(z)+\tfrac12\lVert q-z\rVert^2.
$$

Computing $z$ requires only the experts' probability vectors. This class-specific comparator is stronger than the single fixed expert in the [outage scheduler](METHOD.md). It provides a local design criterion.

**Two geometric restrictions.** First move on the segment from $z$ toward the trailing fit. Let $d$ be the direction and $T=\max(0.20,\max_c R_c(z))$. For each class the feasible fractions satisfy

$$
A x^2+B_c x+C_c\le0,\quad
A=\lVert d\rVert^2/2,\quad B_c=z^\top d-d_c,\quad C_c=R_c(z)-T\le0.
$$

For $A>0$ the nonnegative upper endpoint is $(\sqrt{B_c^2-4AC_c}-B_c)/(2A)$. If $B_c\ge0$, rationalizing to $-2C_c/(B_c+\sqrt{B_c^2-4AC_c})$ avoids cancellation. When $C_c=0$ and $B_c\ge0$ the endpoint is zero. A zero direction or a feasible full step allows one. Take the smallest permitted fraction across classes and one.

Second, move from the uniform forecast toward that result, this time requiring $\ell(q,c)\le\max(0.50,\ell(p,c))$ for every class. The same root calculation applies with $B_c=-d_c$ and $C_c=1/3-\max(0.50,\ell(p,c))$ because the uniform forecast has loss $1/3$ and $d$ sums to zero. Any floor from $1/3$ to one leaves the origin of this segment feasible. Convexity keeps this loss cap along the subsequent segment to $p$ in exact real arithmetic, before rounding. The second restriction and final shrinkage can undo the first regret ceiling. Only the prefix constraint below receives an integer certificate.

## One reserve per unresolved outcome

Round both endpoints on a simplex grid of $Q=10^7$ ticks per unit, using largest remainders. Write $a,b$ for their integer vectors, $M=16384$, $D=QM$ and $S=2\cdot4D^2$. For level $k\in\{0,\ldots,M\}$ the forecast numerator is $v(k)=Ma+k(b-a)$. The integer contribution at one age for class $c$ is

$$
\Delta_c(k)=\lVert v(k)-De_c\rVert^2-\lVert Ma-De_c\rVert^2
=2k(Ma-De_c)^\top(b-a)+k^2\lVert b-a\rVert^2.
$$

Summing the four contributions and dividing by $S$ yields the exact excess in $L_i$ relative to the rounded baseline. Negative excess earns back credit.

At start $i$, settle the newly known slot $i-2$ into a signed running total $P$. For every unresolved target $u$ let $B_{uc}(k)$ sum the contributions from **all** starts through $i$ predicting that target, using their accepted levels and the new trial level $k$. At most five labels are outstanding, $i-1$ through $i+3$, restricted to nonnegative indices. The worst possible cumulative charge is

$$
U_i(k)=P+\sum_{u\ \mathrm{unresolved}}\max_c B_{uc}(k).
$$

All forecasts of the same slot see the same class. Maximizing separately per prediction can count incompatible outcomes. For example, take the baseline $(1/2,1/2,0)$ and alternate proposals $(1,0,0)$ and $(0,1,0)$ across starts, repeating each proposal for all four ages. At a deliberately large credit of 0.03 per start both rules initially choose level 955. At the next start the shared reserve allows 2,259 while separate reserves allow 955. This comparison concerns one prefix. Different accepted levels change future balances.

### Feasibility and maximality

Allow $b_0=99S/10^6$ integer units per start. The following induction applies to every session.

1. At the first start level zero costs zero. On subsequent starts each settlement replaces a maximum by one realized component, which cannot increase the total liability. A zero step adds nothing. Hence level zero remains feasible.
2. Each class contributes a convex quadratic in $k$. Sums and pointwise maxima preserve convexity, so the feasible levels for $U_i(k)\le(i+1)b_0$ form an initial interval. Binary search finds the largest level. The verifier checks the accepted level and, unless it is full, rejects a feasible successor.
3. For every completion of unresolved labels, the actual cumulative excess is bounded above by $U_i(k)$. Dividing by $S(i+1)$ gives the 99-millionth bound for every prefix. No independence assumptions enter this argument.

This is a greedy maximum for the current start. It gives no optimality guarantee for the entire sequence of future decisions. With four ages and three classes fixed, each start takes $O(\log M)$ comparisons and constant working state. The kernel stores the trace separately. At most three million starts contribute at most $S$ in magnitude each, under $6.5\times10^{29}$ total. The larger intermediate polynomial terms also fit comfortably in signed 128-bit arithmetic. Only diagnostics use floating-point division in the kernel.

### Returning to the original baseline

For simplex vectors $p,q$, the gradient of $\ell(\cdot,c)$ has 1-norm at most two along their segment. Thus changing the baseline by at most $\delta$ per coordinate changes its loss by at most $2\delta$. The quantizer checks $\delta\le1.0001/Q$ after clipping tiny negative roundoff. Even allowing the input tolerance of $10^{-12}$ per negative coordinate and using the looser coordinatewise gradient bound of $1+10^{-10}$, the resulting loss change is below $3.01\times10^{-7}$. Consequently the original-baseline excess stays below $0.000099301<0.0001$. The certificate covers the exact rational forecast. The rendered double-precision predictions and reported loss sums are numerical checks.

## How to challenge the claim

Run on Linux with the repository dependencies installed.

~~~bash
make build/reserve.so
python -m unittest discover -s tests -p test_reserve.py -v
~~~

[The tests](../tests/test_reserve.py) scan all 16,385 coefficients on small integer examples and enumerate consistent unresolved outcomes at the selected level and its successor. They also test the payoff lower bound, segment roots, future-label mutations, censoring and tampered receipts. The verifier checks the forecasts supplied to it. Authenticating their origin and rerunning the causal forecast construction are separate tasks.

The prefix bound controls the mean of hypothetical outage starts. It does not establish a limit on the most damaging schedule, a frequency-weighted service trace, an execution price or a return. Those require their own evaluations.

[Wu et al.](https://proceedings.mlr.press/v48/wu16.html) study conservative exploration subject to baseline constraints over time. [Vovk and Zhdanov](https://www.jmlr.org/papers/v10/vovk09a.html) analyze expert aggregation under Brier loss. The implementation here uses publisher-side feedback, one shared liability for overlapping forecasts and a discrete certificate for a specified surrogate objective. It makes no priority claim about these broader methods.
