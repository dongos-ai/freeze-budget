# The October 4 minimum with arbitrary weights

The [first fractional search](FRACTIONAL-RESULTS.md) placed the optimum for October 4, 2026 between 21.877615… and 21.88 expected breaches per 3,270 draws. A later search on the same tape closes that interval. The exact value is

$$
b_* = \frac{115502051653061281}{5279462573028040}
    \simeq 21.877615392737784.
$$

Divide by 3,270 for the minimum probability. The difference from the earlier feasible law is tiny. The mathematical question was whether **every** probability distribution must pay at least as much as a specific feasible one.

Use the same 3,270 highest Tilted excesses, breaking ties by time. Each start must appear with probability $9/3270$. A ticket contains nine starts at least five indices apart. Write $x_i$ for the stored binary64 loss increase over Average at start $i$ minus exactly $1/10000$. A ticket breaches when its sum of $x_i$ is positive. The support and lottery use the observed day. They do not describe an outage process that can be chosen in advance.

## Why no law can improve the result

The [packet](../results/fractional/sharp_four.json.gz) gives each start a price $w_i$ in units of the reciprocal of the recorded scale. Omitted prices are zero. Every price is at most one. If every safe ticket has nonpositive total price, then for any law with the required marginals,

$$
\frac9{3270}\sum_i w_i
= \mathbb E\!\left[\sum_{i\text{ on ticket}}w_i\right]
\le 9\Pr(\text{breach}).
$$

The prices sum to $b_*$. The following checks cover all safe tickets, including those that the search never considered.

Use the October 4 parameter $t$ from [breach pricing](../results/breach/daily.csv) and the positive cutoff $s$ from the [fractional study](../results/fractional/daily.csv). Call the 31 starts with $x_i>8t$ hot and the 72 with $x_i<-t$ cold. Only hot starts have positive price. Cold starts have negative prices. The 21 largest starts force a breach even with the eight cheapest companions and no spacing constraint.

**Two or more hot starts.** For the [earlier prices](FRACTIONAL-PROOF.md) $y_i=(x_i-8t)_+-(-x_i-t)_+$ the checker confirms $s w_i\le y_i+t$ for each start. A hot start contributes $x_i-8t$ to the sum of $y_i$. Every other start contributes at most $x_i+t$. With $h\ge2$ hot starts on a safe ticket,

$$
s\sum w_i\le\sum y_i+9t\le\sum x_i-9(h-1)t+9t\le0.
$$

**One hot start.** Ten possible anchors remain after removing the forced starts. For anchor $a$, a safe set of eight companions must have total discount $\sum_i(-x_i-t)\ge x_a-8t$. It suffices to consider the 72 cold starts and eight virtual positions. If a ticket uses $p$ zero-price starts, replace them with the $p$ cheapest zero-price starts at virtual positions far from each other and every real start. This preserves price and can only increase the discount. Any violation on the real support would survive this relaxation.

The [pricing code](../scripts/sharp_four.py) enumerates legal quartets of the 80 positions. Each eight-element set splits uniquely after its fourth position. For each possible fourth position, keep right quartets that begin at least five positions later. Remove quartets that conflict with the anchor. Sort the right quartets by discount and tabulate their maximum price from each index to the end. For each left quartet, a binary search finds the first right discount that makes the ticket safe. Its suffix maximum gives the best feasible price for this left quartet. All ten maxima are nonpositive. The calculation uses integer sums and checks their range before converting to fixed-width arrays.

## How the matching lottery was found

Normalize a full start's inclusion mass to one. Candidate safe tickets each use one of the ten anchors and eight of the 72 cold starts or the single boundary start with $x_i=-t$, ID 2. Give all cold starts and the last nine anchors one unit each. Maximize the safe mass $\mu$ on the first optional anchor, ID 404. There are $9+\mu$ units of such tickets, so the boundary start must supply $8(9+\mu)-72=8\mu$ units.

The search began with 227 distinct safe anchor tickets from the earlier lottery. It sampled complementary quartets close to the cutoff and added columns with improving prices. A floating-point simplex search selected an 81-column basis. The [generator](../scripts/sharp_four.py) retains only their unweighted rank lists. For their incidence matrix $A$ on the 81 full-mass starts, let $c$ indicate columns containing 404. Exact elimination solves

$$
A\lambda=\mathbf1,\qquad A^\top u=c.
$$

The nonnegative masses $\lambda$ have 76 positive entries. They give $\mu=c^\top\lambda=\sum_i u_i$. Assign price one to the 21 forced starts and 404, and prices $-u_i$ on the 81 equation rows. The prices sum to $22-\mu$. The separate pricing argument above establishes global validity beyond this restricted basis.

Restore the middle group with the [two-layer construction](FRACTIONAL-PROOF.md). Include ID 2 in the layer of weight $1-8\mu$ and omit it in the layer of weight $8\mu$. The [offset sweep](../scripts/offsets.py) completes the remaining appearances on the forced starts and ID 404. The resulting **742 distinct tickets** have the required spacing and marginals. Their exact weighted breach count equals the price sum. Neither floating search tolerances nor an assumption that the chosen basis was optimal enters this equality.

## Reconstruct the certificate

From the repository root, with the project NumPy environment active, run

~~~sh
python -B -m scripts.sharp_four results rebuilt-four.json.gz
~~~

The packet stores integer price numerators as pairs of start ID and price, and integer ticket multiplicities followed by nine sorted IDs. Divide each price by the scale and each multiplicity by $3270$ times the scale. The common scale is 5,279,462,573,028,040. The [older eight-date results](FRACTIONAL-RESULTS.md) describe the earlier search and remain separate.

## How long must an equal-weight list be?

For an optimal lottery implemented as $N$ equally likely tickets, each start appears $3N/1090$ times. This integer forces $N=1090r$. If exactly $B$ tickets breach, then $b_*=3B/r$. Write the fraction at the top of this page in lowest terms as $m/d$. Its numerator is coprime to three, so $mr=3Bd$ forces $3d$ to divide $r$.

The shortest possible equal-weight list therefore contains **17,263,842,613,801,690,800 tickets**. The supplied multiplicities sum to precisely this lower bound, $3270d$. Repeated tickets count separately. How few *distinct* schedules could suffice remains open. Use arbitrary-precision integers to sum the multiplicities, which together exceed the signed 64-bit range.
