# How rare can a breach be?

This exploratory question uses the [same 76 dates and supports](LOWER.md). The outcomes of the overrun search and the high and low dates are known. The present record precedes searching for schedules that minimize **breach probability**. It changes no previous metric or decision.

On each date use the 3,270 highest Tilted start losses relative to Average, with earlier index first at ties. Give each of them marginal probability 9/3,270, the rest zero. Keep nine starts and require a gap of at least five indices. Count a breach if the arithmetic mean of the nine stored binary64 losses is **strictly greater** than the exact decimal 0.0001. Calculate signs without tolerances.

The primary example remains the original midpoint date, November 8. Report the full panel without selecting dates by success. Try to prove a lower bound first by identifying starts that cannot be placed on any safe ticket. Account for the number that can occur on a single ticket and for spacing. A legal lottery matching such a bound proves a minimum over arbitrary distributions at these marginals. Further refinements are allowed with derivations and independent validation.

Search initially over 3,270 equally likely tickets per date. When a search does not certify a minimum, deposit a feasible lottery, give its distance from the lower bound and count the date as unresolved. Compare the breach rates to those of the chronological lottery and the earlier minimum-overrun witness. Record **how costly** the resulting breaches are as well as their frequency. A minimum-frequency witness need not be unique. Never attribute its severity to every minimizer. Report chance, unconditional mean overrun and conditional overrun given a breach where defined.

All laws may use the realized date's loss tape. None gives an estimate of real-world outage risk. A lower bound on frequency addresses a different objective from a lower bound on the expected size of overruns. These results have no bearing on which forecasting policy passed a deployment criterion.
