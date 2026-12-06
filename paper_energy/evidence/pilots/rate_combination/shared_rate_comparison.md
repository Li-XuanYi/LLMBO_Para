# Shared-rate comparison from existing records

All scores below use only archived 0.5C and 1C channels. No API requests or additional DFN simulations are performed. Each representative remains the one selected using that arm's own fitting objectives. The common-rate HV uses all valid initialization and sequential candidates, normalized by the fixed (100 mV, 1 K) rectangle.

| Fitting rates | Method | Shared voltage RMSE / mV | Shared temperature RMSE / K | Shared normalized HV |
| --- | --- | --- | --- | --- |
| 0.5C+1C | BO | 2.016831 | 0.025683 | 0.972956177 |
| 0.5C+1C | WarmStart + BO | 0.995017 | 0.025466 | 0.979639167 |
| 0.5C+1C | BO + Region | 2.016831 | 0.025683 | 0.984916260 |
| 0.5C+1C | WarmStart + BO + Region | 1.173866 | 0.008530 | 0.985952703 |
| 0.5C+1C+2C | BO | 1.844986 | 0.037825 | 0.984830079 |
| 0.5C+1C+2C | WarmStart + BO | 1.416686 | 0.007746 | 0.978936766 |
| 0.5C+1C+2C | BO + Region | 3.494327 | 0.069622 | 0.982381172 |
| 0.5C+1C+2C | WarmStart + BO + Region | 3.051403 | 0.011422 | 0.983125004 |

This table compares shared-rate fit; it cannot evaluate 2C generalization of parameters fitted without 2C. The single seed and mixed suppliers limit causal conclusions about Region or adding 2C.
