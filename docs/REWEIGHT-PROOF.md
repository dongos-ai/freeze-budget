# Why a numerical search can yield an exact lottery

[Design](REWEIGHT.md) · [Search](../scripts/reweight_study.py) · [Independent check](../verify_reweight.py) · [Small examples](../tests/test_reweight_study.py)

The proof of attainability needs only the final schedules, their integer weights and the recorded losses. The optimizer helps find schedules. Its objective value never enters a certified endpoint.

Fix one date and its $M=3270$ retained starts. Each ticket contains $K=9$ starts at least five positions apart. Let $x_i$ be the recorded binary64 excess over Average minus exactly $1/10000$. A ticket breaches when its sum is positive. Every retained start must occur with probability $9/M$. Write $b=M\Pr(\text{breach})$.

## Why minimize slack?

At the earlier [price parameter](FRACTIONAL-PROOF.md) $t$, split the starts into hot $H$ with $x_i>8t$, cold $C$ with $x_i<-t$ and the middle $J$ between them. These instances have one boundary start $e$ with $x_e=-t$. It belongs to $J$.

The search retains selected safe tickets with one hot anchor and eight companions from $C\cup\{e\}$. A hot anchor needs $a_i=x_i-8t>0$. A companion offers discount $d_j=-x_j-t$, including $d_e=0$. A ticket $T$ with anchor $i$ has slack

$$
g_T=-\sum_{j\in T}x_j=\sum_{j\in T\cap C}d_j-a_i.
$$

Only nonnegative slack is eligible. The search supplements earlier tickets by pairing sampled quartets with nearly matching discounts. It checks spacing and the exact sign after the floating-point match. This search can miss useful tickets.

Use column weights $\lambda_T$ in units of one full start inclusion, so a ticket's probability would be $9\lambda_T/M$. Let $P$ be the fixed anchors and $F$ the flexible anchors. The auxiliary program requires degree $\sum_{T\ni i}\lambda_T$ equal to one for every cold start and each member of $P$. Each member of $F$ has the **same** degree $z$. Other hot starts are omitted. Summing the slack identity gives

$$
\sum_T\lambda_T g_T
=\sum_{j\in C}d_j-\sum_{i\in P}a_i-z\sum_{i\in F}a_i.
$$

The coefficient of $z$ is strictly negative. Minimizing weighted slack on these equations maximizes $z$. Scaling by a common positive factor leaves the exact comparison unchanged.

Suppose the degrees are exact, $z$ and the boundary usage are in $[0,1]$, and a safe middle packing fills every remaining middle degree. If a legal completion exists, only hot starts still need mass. Every residual ticket would breach. Summing the missing degrees then gives

$$
b=|H|-|P|-|F|z.
$$

For an earlier upper endpoint $u\ge9$, the search omits the hottest $\lfloor u\rfloor$ starts and makes the next one flexible, giving $\lfloor u\rfloor+1-z$. For $u<9$ it makes the first nine flexible and omits none, giving $9(1-z)$. This explains the objective. The equations alone do not ensure the required boundary usage or a legal residual. Nor do they span all possible safe tickets.

## Turning approximate weights into a legal law

The search may refine a proposed basis to reduce its inclusion errors. It converts each nonnegative binary64 weight to its exact integer ratio and retains $\lfloor 9D\lambda_T\rfloor$ copies at the starting scale $D=10^{17}$. This floors the number actually returned. It gives no guarantee of proximity to an exact optimizer.

Let the boundary appear $9v+r$ times in those copies, with $0\le r<9$. Require $0\le v\le D$. The two middle packings use $J$ and $J\setminus\{e\}$, each supplying nine appearances per member before multiplication. Weight them by $D-v$ and $v$ respectively. Every middle start except $e$ now has $9D$ appearances. The boundary has **$9D+r$**, so even flooring can require a larger final scale. For example, eight boundary rows of weight $1/8$ at $D=10$ each give 11 copies. The middle adds nine appearances, giving 97 against a target of 90. The [test case](../tests/test_reweight_study.py) needs scale 11.

Each retained middle row must pass the exact sign test. Write $L$ for the combined number of copies and $c_i$ for the resulting appearances of each start. At integer scale $d\ge D$ the residual needs $r_i=9d-c_i$ appearances and $R=Md-L$ tickets. The [completion code](../scripts/offsets.py) increases $d$ until all $r_i\ge0$ and every five-position window $W$ satisfies

$$
\sum_{i\in W}r_i\le R
\quad\Longleftrightarrow\quad
(M-9|W|)d\ge L-\sum_{i\in W}c_i,
$$

where $W$ contains only retained starts. These are necessary since conflicting starts cannot share a ticket. They suffice because the residual counts sum to $9R$. For $R>0$ lay out intervals of lengths $r_i$ in time order and read the nine positions $u+jR$ for $0\le j<9$ at each integer offset $0\le u<R$. Every unit is used once. A conflict window spans at most one period and cannot be hit twice. Equal tickets can be grouped without expanding the repetitions. At $R=0$ the counts are already complete.

## What the independent check proves

After rounding and completion some residual tickets may be safe. The verifier prices every row again from the loss tape. It checks positive integer multiplicities, distinct ordered schedules, spacing, support, total mass $Md$ and exactly $9d$ appearances of each retained start. If $B$ is the weight on strictly positive rows and $E$ is the weighted sum of their signed ticket losses, then

$$
b=B/d,\qquad \Pr(\text{breach})=B/(Md),\qquad
\text{overrun}=E/(9Md),\qquad
\text{conditional severity}=E/(9B).
$$

Here $B>0$ follows from the earlier positive lower bounds. An improved feasible law reduces the upper endpoint. It cannot exclude a better law outside the sampled columns. Reductions in the remaining interval quantify optimization progress on the fixed tapes. The 76-date mean gives each date equal weight regardless of its integer scale.
