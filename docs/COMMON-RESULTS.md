# A lottery that is robust to a change of arithmetic

[Question](COMMON.md) · [Price audit](MIDPOINT-RESULTS.md) · [Constructor](../scripts/common_lottery.py) · [Check the certificate](../verify_common.py) · [Recorded schedules](../results/midpoint/common.json.gz)

A single input changed on October 14, 2026. The new price calculation left the deployment decision unchanged. It also left the **same 3,270 starts** in the worst 1.10× distribution under Tilted. Yet a lottery that minimized expected overrun on the original calculation became suboptimal. The two fixed tapes admit **no common optimum**, even with arbitrary probabilities.

The size of the discrepancy matters. Choosing a single lottery without committing to either calculation costs at least **0.000574386424 millionths of half-Brier per miss** above the matching optimum in the worse case. That is about $5.74\times10^{-10}$ in loss units. The construction below attains the bound exactly. This is a numerical reproducibility result. It does not establish a financial effect.

## Price both tapes before making a claim

A schedule contains nine starts at least five indices apart. Each of the 3,270 retained starts has inclusion probability 9/3,270. Entry $x_i$ is the recorded mean loss increase for one start minus the exact decimal $1/10000$. The price of a schedule is the positive part of its mean signed increase. The table gives its expectation in **millionths**, rounded after all comparisons.

| Distribution | Original | Cents | Largest gap from the corresponding minimum |
|---|---:|---:|---:|
| Original optimum | 0.618462708 | 0.621986912 | 0.001727261 |
| Cents optimum | 0.621507443 | 0.620259651 | 0.003044735 |
| Common optimum for the largest gap | 0.619037094 | 0.620834037 | 0.000574386 |

The old minimum-overrun lottery breaches 1,998 times in 3,270 draws on Original and 2,007 times on Cents. The new Cents lottery breaches 2,016 times on Original and 1,998 on Cents. The minimum **frequency** is a different optimization. Starts 3,253 and 3,564 each force a breach. Either one puts a lower bound of 9/3,270 on the event. The [old frequency witness](../results/breach/tickets.csv.gz) attains that bound on both tapes.

## Why neither tape can have its own best price for free

Write $O_x(L)$ for the expected overrun under law $L$ and $m_x$ for its minimum. The centered costs are $D_x(L)=O_x(L)-m_x$ and similarly for the second tape $y$. A lower bound on $\max(D_x,D_y)$ holds for **every** weight $0\le w\le1$.

$$
\begin{aligned}
\max(D_x,D_y)&\ge wD_x+(1-w)D_y \\
&\ge O_{wx+(1-w)y}(L)-wm_x-(1-w)m_y.
\end{aligned}
$$

The second step follows from convexity of positive part on each schedule. For a signed vector $z$, let $H$ be the 222 largest starts and $C$ the 1,776 smallest. Here $H$ is positive and $C$ is negative at the weights being certified. On a schedule containing $q$ high starts there are at most $8q$ companions if $q$ is positive. Their expected count on the event of seeing a high is at most $8 |H|\cdot9/3270$. No companion can use more than $9/3270$ probability. Even if they occupy the cheapest available slots, this gives the [companion bound](LOWER-RESULTS.md)

$$
O_z(L)\ge B(z)=\left(\sum_{i\in H}z_i+\sum_{j\in C}z_j\right)/3270.
$$

Both individual lotteries meet their respective bounds exactly. The 222 high starts coincide. Eight of the cheapest companions differ. The two sets of rows giving individual equality are incompatible. A quantitative certificate of that fact comes from the strictly positive number

$$
B(wx+(1-w)y)-wB(x)-(1-w)B(y)
$$

at $w=17886026253/38944686977$ (about 45.9267% on Original). It is a lower bound for every common lottery, including any law omitted by the search.

## A matching upper bound

For a fixed high set the cheapest-companion sum is the lower envelope of affine functions of $w$. The constructor starts with the active lines at zero and one. It prices their intersection by sorting the mixed costs. When a cheaper set appears, its slope determines which line to replace. On these tapes two active lines of opposite slopes meet at the stated weight. In the resulting two allocations, pack the high rows using the **smaller** of each start’s two signed costs. Pack the remaining rows using the **larger**. The resulting signs are valid simultaneously. Each packing is then checked on both original vectors with the spacing and marginal requirements enforced.

Randomize between those two complete 3,270-ticket lotteries. Use the left one with probability $77196848893/311557495816$ (about 24.7777%) and the right one otherwise. This second probability equalizes the two excess costs. It serves a different role from the weight that proved the lower bound. The achieved gaps coincide with that bound exactly. The search only has to succeed once. The independent verifier checks the final equalities without needing the search to find every optimum.

## Reproduce

From the project root, using Python 3.10 or later with no installed packages, run

~~~sh
python -B -S verify_common.py
python -B -S verify_common.py --json
python -B -S -m scripts.common_lottery rebuilt.json.gz
~~~

The JSON output includes exact rational prices. The last command requires a new filename. The verifier uses both forward and bridge archives to identify the one changed **Tilted** date. It reads the original witnesses from the published lower-bound and breach studies. A match establishes the optimization conditional on those stored losses. Use the full [price replay](CHECKS.md) for the link to quote inputs.
