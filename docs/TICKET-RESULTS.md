# When every legal outage schedule must be safe

[Try the recorded sessions](../ticket.html) · [Local design](TICKET.md) · [Proof](TICKET-PROOF.md) · [Delayed settlement](LATE-RESULTS.md) · [ETH evidence](../results/ticket/ETHUSDT/summary.json) · [BTC evidence](../results/ticket/BTCUSDT/summary.json)

**Keep Average.** The new rule met the loss limit under every legal schedule on both instruments. The primary reserve reduced worst-schedule regret on 74 of the 76 ETH dates, yet its mean saving was only **0.000124398**. The 95% interval was **[0.000113433, 0.000135403]**. The lower endpoint had to exceed **0.005**. The simplest control, an independent cap on each start, beat the primary on 73 of the 76 dates. Its own improvement was also too small.

**Could a different choice have met the target?** The [hindsight ceiling](CEILING-RESULTS.md) proves the answer is no for these endpoints and the padded loss guarantee on all 152 recorded sessions. This stronger conclusion was derived after seeing the experiment.

## A decision under an adversarial outage schedule

A publisher forecasts three possible midpoint directions every half second. When the downstream feed stalls for two seconds a consumer uses the last healthy forecast bundle. Nine stalls hide 36 of 3,600 forecasts. There are 3,597 candidate starts. Two selected starts must be at least five indices apart so that a healthy refresh separates them. The publisher keeps observing outcomes while the consumer stalls.

An outage schedule can be chosen **after** seeing the losses. The [earlier limit](TILT-RESULTS.md) protected the expectation over a family of start probabilities. The new rule protects every eligible schedule, even a single worst case chosen with certainty. At each opportunity, choose the largest of 16,385 interpolation levels between rounded Average and the proposal that remains affordable under every completion of the unknown labels. Unused slots carry reserve $r$. A schedule of $k$ starts may have total excess over rounded Average of at most $891-(9-k)r$ millionths. The rounding allowance keeps the nine-stall average below 100 against the original unrounded forecast.

The [proof](TICKET-PROOF.md) relies on the spacing. At decision $i$, labels through $i-2$ have settled. An earlier start on the same schedule must be at or before $i-5$. Its four labels are known. A small dynamic program tracks the largest prior debit for each allowed number of starts. Compare that debit plus the current worst possible charge to the total budget. This proves local maximality. A larger step can limit later choices in the same session. At reserve 49 a single start can spend 499 millionths against rounded Average. The 100-millionth mean limit applies to exactly nine stalls.

## Two separate panels

The BTC data were already known. The [design record](TICKET.md) fixed the second instrument and dates before this project's first acquisition of the Bybit ETHUSDT inputs. This local record has no independent timestamp. For **each** instrument the June 2023 forecast fit used 30 of 30 eligible sessions and the July calibration used 31 of 31. The inputs use integer cents and half-cent midpoint differences. All 76 sessions from October 1 through December 15, 2026 qualified. No date or target label was replaced. The first feature windows can include zero grid values before the opening update. See the [warm-up check](WARMUP.md) for a separate test of both clocks using complete histories. Both markets share the dates and exchange. This checks transfer to another instrument with its own fit. It provides no independent market regime.

The inputs are public order-book prefixes. [BTC](../results/ticket/BTCUSDT/inputs_tilt.csv) and [ETH](../results/ticket/ETHUSDT/inputs_tilt.csv) have disjoint hashes. Each replay checks the symbol, grid metadata and calendar. The verifier also checks post-study digests of the six input manifests and every archived forecast array. These identify the measured inputs separately from the study design.

## A worst case has to be optimized twice

For each policy and date separately, maximize the excess over original Average on a legal schedule. Then maximize regret, allowing an adversary to choose one of the three fixed experts and a potentially different schedule. No switching experts within the 36 misses. The scoring optimizer uses exact integer comparisons on the quantized forecasts and recorded binary64 control losses. The verifier independently prices the submitted schedules and checks their global maxima.

The columns **Mean worst**, **Peak** and **Saved** use millionths per miss. Peak is the maximum of the 76 daily maxima. Breach counts dates with a worst excess above 100. Regret uses ordinary half-Brier units. Saved is the equal-date mean regret reduction relative to Average.

| Asset | Reserve or rule | Mean worst | Peak | Breaches | Mean regret | Saved |
|---|---|---:|---:|---:|---:|---:|
| ETH | Average | 0.000 | 0.000 | 0 | 0.208713723 | 0.000 |
| ETH | Guarded | 49,094.070 | 124,254.217 | 76 | 0.196436782 | 12,276.942 |
| ETH | Tilted | 6,012.876 | 18,858.034 | 76 | 0.206005690 | 2,708.033 |
| ETH | 0 | 99.023 | 99.039 | 0 | 0.208701256 | 12.467 |
| ETH | **49** | 99.003 | 99.009 | 0 | 0.208589325 | 124.398 |
| ETH | 99 | 99.000 | 99.010 | 0 | 0.208472156 | 241.567 |
| BTC | Average | 0.000 | 0.000 | 0 | 0.261269504 | 0.000 |
| BTC | Guarded | 31,693.348 | 98,530.495 | 76 | 0.255626485 | 5,643.018 |
| BTC | Tilted | 3,292.037 | 13,190.428 | 76 | 0.260302227 | 967.276 |
| BTC | 0 | 99.024 | 99.038 | 0 | 0.261255843 | 13.661 |
| BTC | **49** | 98.998 | 99.007 | 0 | 0.261143659 | 125.845 |
| BTC | 99 | 98.995 | 99.006 | 0 | 0.261023229 | 246.274 |

Guarded and Tilted solve different problems. Their larger reductions in worst-case regret come with larger possible increases over Average. Applying the new adversary to them leaves their earlier guarantees intact.

Try **ETH on October 1** in the [explorer](../ticket.html). The primary reserve's worst schedule uses starts 7, 32, 48, 67, 72, 859, 1,063, 2,160 and 2,612. The first costs almost 499 millionths by itself. The nine average **99.0057**. Guarded and Tilted on those same starts cost about 559 and 239. On their own worst schedules they cost about 42,871 and 9,905. A common schedule measures the response to the same outage. Letting each row select its worst schedule answers a different question.

## Spending more now can leave less later

At $r=99$ the capacity calculation reduces to a cap of 99 per start. At $r=0$ the first start could spend 891. That flexibility leaves zero levels on 94.13% of BTC starts and 69.90% of ETH starts. The primary $r=49$ sits between them. The results keep the primary choice fixed even though 99 performed better on average.

There is a trap in reading the prespecified level statistic. On ETH **67,373 of 273,372** proposed probability vectors were identical to rounded Average across all four ages, so level 100% changed nothing. On BTC the count was 4,532. The post-study [displacement check](../scripts/ticket_motion.py) reports the mean on nonidentical endpoints and the total actual absolute probability change divided by the proposed total. The last ratio weights each level by the size of its proposed change. All columns use rounded endpoints.

| Asset | Reserve or rule | Mean level | Last 600 | Zero level | Nonidentical only | Share of change | Starts moved |
|---|---|---:|---:|---:|---:|---:|---:|
| ETH | Guarded | 58.657% | 63.803% | 0.000% | 45.135% | 42.798% | 205,999 |
| ETH | Tilted | 36.298% | 36.253% | 1.287% | 15.464% | 3.303% | 202,481 |
| ETH | 0 | 24.969% | 24.510% | 69.896% | 0.429% | 0.034% | 14,924 |
| ETH | **49** | 30.596% | 30.547% | 0.000% | 7.897% | 0.804% | 205,999 |
| ETH | 99 | 33.753% | 33.899% | 0.000% | 12.086% | 1.490% | 205,999 |
| BTC | Guarded | 24.029% | 28.240% | 0.000% | 22.748% | 13.098% | 268,840 |
| BTC | Tilted | 12.311% | 13.564% | 0.114% | 10.833% | 2.063% | 268,528 |
| BTC | 0 | 2.989% | 3.454% | 94.134% | 1.353% | 0.071% | 11,503 |
| BTC | **49** | 8.757% | 9.840% | 0.000% | 7.219% | 0.822% | 268,840 |
| BTC | 99 | 11.872% | 13.104% | 0.000% | 10.387% | 1.448% | 268,840 |

At the primary reserve the mean proposed total variation per forecast on ETH was 0.028944. The mean actual change was **0.000233**. The apparent 30.60% average level translated into only **0.804%** of the proposed probability change. Use *Weight by change size* in the explorer to see the discrepancy on any day.

## Paired calendar uncertainty

Each entry is a 95% percentile interval in millionths for the mean regret saved by the first policy versus the second. Sign counts are positive, tied and negative days. Compare paired dates using 10,000 circular calendar-block draws and seed 917030. Seven days is primary. The longer blocks are sensitivity checks. Only the ETH 49 vs Average contrast bears the transfer decision. Serial dependence beyond the block lengths and the small number of calendar blocks limit interpretation.

| Asset | Contrast | Signs | 7 days | 14 days | 28 days |
|---|---|---:|---:|---:|---:|
| ETH | Guarded vs Avg | 72/0/4 | [9,171.630, 15,652.924] | [8,958.859, 15,632.538] | [8,782.465, 15,775.152] |
| ETH | Tilted vs Avg | 73/0/3 | [1,861.110, 3,679.888] | [1,768.338, 3,800.495] | [1,613.102, 3,883.752] |
| ETH | 0 vs Avg | 45/0/31 | [4.113, 21.887] | [4.433, 21.058] | [3.229, 21.590] |
| ETH | **49** vs Avg | 74/0/2 | [113.433, 135.403] | [114.513, 134.409] | [116.332, 133.109] |
| ETH | 99 vs Avg | 74/0/2 | [220.029, 261.415] | [222.366, 261.243] | [228.293, 258.876] |
| ETH | 49 vs 99 | 3/0/73 | [-127.603, -105.421] | [-127.821, -106.112] | [-126.739, -108.631] |
| ETH | 49 vs 0 | 72/1/3 | [101.204, 120.743] | [102.102, 120.512] | [104.226, 119.861] |
| BTC | Guarded vs Avg | 76/0/0 | [3,639.744, 7,967.979] | [3,882.070, 7,433.854] | [4,229.632, 7,216.224] |
| BTC | Tilted vs Avg | 75/0/1 | [705.068, 1,301.407] | [687.500, 1,365.874] | [685.987, 1,345.160] |
| BTC | 0 vs Avg | 34/0/42 | [2.324, 28.797] | [3.272, 26.155] | [4.675, 24.190] |
| BTC | **49** vs Avg | 76/0/0 | [110.505, 142.250] | [108.441, 143.878] | [109.114, 145.062] |
| BTC | 99 vs Avg | 76/0/0 | [221.261, 271.723] | [217.717, 275.593] | [218.835, 277.957] |
| BTC | 49 vs 99 | 2/0/74 | [-132.901, -108.512] | [-134.137, -107.776] | [-134.107, -108.749] |
| BTC | 49 vs 0 | 73/1/2 | [101.639, 123.013] | [101.457, 123.239] | [102.141, 123.465] |

## One C++20 update

The [benchmark](../scripts/bench_ticket.cpp) checked the level, settled amount, new reservation and successor rejection at 64,746 opportunities before timing. The first, middle and last eligible dates of both instruments and all three floors give 18 streams. Each was repeated 20 times with a fresh account, for **1,294,920 calls per pass**. One thread on an AMD Ryzen 7 9800X3D under Linux on WSL2, GCC 13.3.0, C++20, `-O3 -DNDEBUG`.

| [Measurement](../results/ticket/stream.json) | Result |
|---|---:|
| Entire account / mutable state | 1,280 / 1,264 bytes |
| Median / p99 update, clock included | 110 / 131 ns |
| Median adjacent clock pair | 20 ns |
| Separate throughput pass | 11,430,084 updates/s |

The throughput pass uses one clock pair per session and includes result checks and the level checksum. The timed input consists of ready integer probability vectors and one due class if present. Order-book processing, model inference, quantization, transport and settlement arrival are outside the measurement. A fast update does not establish that a publisher actually receives a final label before the deadline. [Late settlement](LATE-RESULTS.md) tests that assumption.

## Recheck

From the repository root the first two commands use the standard library only. The full level check covers **1,640,232 decisions**. The later commands require [the Linux environment](CHECKS.md). Source reconstruction needs the pinned order-book prefixes or network access. A fresh timing run prints its own measurements separately.

~~~sh
python -B -S verify_ticket.py --exact
python -B -S scripts/ticket_motion.py
bash ticket.sh
FULL=1 bash ticket.sh
make bench-ticket
~~~

This is a stress test of prediction loss. It measures neither actual outage probabilities nor executable returns.
