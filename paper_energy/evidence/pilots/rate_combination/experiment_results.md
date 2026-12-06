# Original Region: two fitting-rate configurations

Completed: 2026-11-19T10:27:50.869101+00:00.

Seed 872104, six parameters, synthetic coupled DFN observations, 60 s windows, 50 sequential BO rounds in each method. Only two fitting sets are studied; 3C and standalone 2C optimization are excluded.

| Fitting rates | Method | BO rounds | Voltage RMSE / mV | Temperature RMSE / K | Normalized HV (100 mV, 1 K) | Valid Region / attempts | Region changed selection |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0.5C+1C | BO | 50 | 2.016831 | 0.025683 | 0.972956177 | 0/0 | 0 |
| 0.5C+1C | WarmStart + BO | 50 | 0.995017 | 0.025466 | 0.979639167 | 0/0 | 0 |
| 0.5C+1C | BO + Region | 50 | 2.016831 | 0.025683 | 0.984916260 | 50/50 | 12 |
| 0.5C+1C | WarmStart + BO + Region | 50 | 1.173866 | 0.008530 | 0.985952703 | 48/50 | 10 |
| 0.5C+1C+2C | BO | 50 | 2.893404 | 0.038519 | 0.979023046 | 0/0 | 0 |
| 0.5C+1C+2C | WarmStart + BO | 50 | 1.567616 | 0.024379 | 0.962424205 | 0/0 | 0 |
| 0.5C+1C+2C | BO + Region | 50 | 3.654195 | 0.050820 | 0.965458566 | 49/50 | 13 |
| 0.5C+1C+2C | WarmStart + BO + Region | 50 | 2.761870 | 0.028689 | 0.976975305 | 50/50 | 12 |

RMSE belongs to one symmetric compromise representative selected consistently from the attained nondominated set. It is the arithmetic mean of channel RMSE across the stated fitting rates. HV describes the entire attained front, including all valid 16 initialization screening observations and 50 sequential observations; it is divided by the fixed reference rectangle (100 mV, 1 K), so it is dimensionless in [0,1]. The representative and the entire front are different evaluation objects.

Adding 2C changes each objective's averaging set; a direct difference in own-fit averages alone does not prove greater shared-rate accuracy or parameter identifiability. One seed provides a pilot comparison, not statistical evidence.

## Supplier and failure policy

The five originally completed methods and all signed initialization pools are preserved. r2-A11, r3-A01 and r3-A11 restart at round zero using those same pools with `newapi.xinghengcode.shop` and `deepseek-v4.1-flash`. The Region algorithm and one-request-per-round schedule remain the original GitHub f1101 lgbo_v2.

Only the new supplier's request allowance changes: 180 s per request, cumulative invalid count within each arm, and stop immediately at the sixth invalid response. Timeouts, transport/HTTP errors, empty or unfinished text, and invalid JSON or request bindings count as invalid. Valid abstention and a valid region that does not change EI selection do not count as invalid. Up to five failed requests may use the archived algorithm's plain-EI fallback and are reported explicitly.

Earlier failed or stopped supplier attempts remain archived and do not enter these completed methods' fronts. Supplier differences confound a controlled comparison of Region benefits, so this mixed-provider continuation should be treated as exploratory.

New formal-run cost: {"DFN": 400, "API": 150}; preflight requests are separate.
