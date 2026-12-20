# Can existing safe schedules carry more probability?

December 20, 2026. Exploratory optimization using fully known loss tapes. The earlier [fractional constructions](FRACTIONAL-RESULTS.md) separate equal tickets from unrestricted probabilities. A subsequent search on [October 4](SHARP-FOUR.md) has found matching witnesses and prices. This record fixes the next comparison on the other **seven** dates before testing a larger-scale linear program. This is an engineering log, with no claim of new or independently held-out data.

## Same feasible set

Keep the original Tilted tapes, the 3,270 highest signed start losses with stable tie order, nine starts per ticket, at least five indices apart, and inclusion probability 9/3,270 for each start on each tape. Prices and breaches use the exact binary64 losses minus the exact decimal limit. Each date is optimized separately. The support uses the losses themselves. No claim about the true law of outages.

Use the original safe rows as candidate columns. Seek larger total mass in such columns using nonnegative weights and exact completion of the remaining inclusion counts. Normalize total mass to 3,270 and each start to nine. For safe mass $L$, unassigned inclusion counts $c_i$ and residual mass $b=3270-L$, require

$$
c_i\ge0,\qquad \sum_{i\in W}c_i \le b
$$

for every five-position conflict window $W$. The [offset construction](../scripts/offsets.py) can then pack the integer-scaled residuals as legal tickets. A residual ticket can itself be safe. Always measure the breach mass of the resulting law.

## Search and checking

Try reweighting existing rows first. Additional candidate construction, pricing, sampling and solver selection may be guided by these known inputs. Report what failed as well as what worked. A numerical solver output is never a certificate. Only count a result when all integer masses are positive, the exact degree and total constraints hold, all rows meet the spacing rule and every row has been rescored with the original signed costs. Keep the old answer whenever no stronger witness is verified.

Publish the best witnessed upper bound, previously verified lower bound and fractional gap reduction for each of seven dates. Update the interval for the equal-date average over the 76 dates including the exact October 4 result. Do not claim any arbitrary-weight minimum without a matching exact lower bound. Count distinct schedules separately from equiprobable replications.
