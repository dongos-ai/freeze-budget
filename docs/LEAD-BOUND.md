# Could any shared benchmark explain the gain?

On October 29, 2026, the early ETH forecast appeared to reduce worst regret by **0.26109** against each clock’s own experts. Even on the nine stalls most favorable to the early forecast, it beat the ordinary forecast by only **0.08335** in mean half-Brier loss per miss. Different worst schedules cannot account for that gap.

![Early minus ordinary regret on Bybit. The own-clock ETH mean falls below the range for any common expert set. Both means favor the ordinary forecast against all six experts.](../results/lead/benchmark.svg)

## Exchange the two witnesses

Fix one date of the [original paired experiment](LEAD-RESULTS.md). Both reserve-49 forecasts cover the same 3,596 starts. A schedule $S$ chooses nine starts at least five half-second slots apart. Write $L_p(S)$ for forecast $p$’s mean loss across those starts and their four missed intervals. Define

$$
d(S)=L_{\rm early}(S)-L_{\rm ordinary}(S),\qquad
R_p(E)=\max_{e\in E,\,S}\{L_p(S)-L_e(S)\}.
$$

One expert covers the whole schedule. Let $A_o,A_e$ be the sets of schedules attaining ordinary and early regret respectively against **the same** expert set $E$. Take any ordinary maximizing schedule and its expert. The early maximum is at least as high as the early regret evaluated at that pair. Subtracting the ordinary maximum cancels the expert loss. Reverse the argument at an early maximizer. Both statements hold for every tie, so

$$
\min_S d(S)
\le \max_{S\in A_o} d(S)
\le R_{\rm early}(E)-R_{\rm ordinary}(E)
\le \min_{S\in A_e} d(S)
\le \max_S d(S).
$$

On October 29 the six-expert comparison gives **+0.10637**, between the tighter bounds **+0.09210 and +0.13306**. Ordinary Carry maximizes regret on both sides, on different schedules.

## Which bounds are sharp?

The outer endpoints allow arbitrary hindsight references. For $0\le t\le1$, give a single reference the loss vector $(1-t)L_{\rm early}+tL_{\rm ordinary}$. Its regret difference is $(1-t)\min d+t\max d$, filling the interval. Even a prescribed half-Brier loss $r\in[0,1]$ can be realized after the outcome by placing probability $\sqrt r$ on one wrong class and the remainder on the true class. This construction uses the answers. Membership alone cannot establish a feasible real-time explanation.

Average the inequalities across dates. The ETH mean against separate experts lies **0.04251 below** the mean lower endpoint. The BTC mean lies inside, yet **29 of 76** individual BTC comparisons fall below their own dates’ bounds. ETH has **59 of 76**. Neither panel has an upper violation. These are post hoc comparisons on known dates, with each forecast path held fixed.

The [integer check](../scripts/lead_envelope.py) writes start $j$ as $5j+t_j$ with nondecreasing slack $t_j$. It breaks regret ties by optimizing the signed schedule difference second. One tick of primary regret outweighs the entire range of that second score. Run the check and [inspect the schedules](../lead.html) from the repository root.

~~~sh
python -B -S scripts/lead_envelope.py results --json
~~~
