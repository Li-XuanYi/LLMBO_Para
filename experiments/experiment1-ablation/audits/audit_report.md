# Experiment 1 data audit

No experiment was rerun. Original Word, figures, raw data and scientific code remain unchanged.

Word SHA256: `d127c4d0443506bc3b1e1fdf131d85be9eb9903b83d8f4ddbe696f0ecd8015d4`. Selected seeds: [192583, 446704, 993676, 713332, 211290, 644353, 853734, 845958, 245821, 328096, 711237, 673607].

## Data consistency

102/384 printed cells differ from the retained raw analysis beyond rounding. Every discrepant value matches another method for that same seed and metric. These are method-column swaps; this audit does not establish how they entered the document. See word_vs_raw_differences.csv. The supplied Word remains preserved as a separate source.

| Seed | Different Cells |
| --- | --- |
| 211290 | 2 |
| 245821 | 6 |
| 328096 | 16 |
| 644353 | 16 |
| 711237 | 16 |
| 713332 | 14 |
| 845958 | 16 |
| 853734 | 16 |

## Current Word Arithmetic Means and Sample SD

### Word

| Metric | BO | WarmStart + BO | BO + Region | Full framework |
| --- | --- | --- | --- | --- |
| final_hv | 0.96134400 +/- 0.01102167 | 0.97634517 +/- 0.00640138 | 0.97025008 +/- 0.00844953 | 0.98141317 +/- 0.00653332 |
| full_budget_hv_auc | 0.88094333 +/- 0.01392990 | 0.92441850 +/- 0.02292105 | 0.89145117 +/- 0.01354080 | 0.92305617 +/- 0.02588175 |
| early10_hv_auc | 0.88499417 +/- 0.02771642 | 0.92930733 +/- 0.03684590 | 0.88858942 +/- 0.02215712 | 0.92982400 +/- 0.03432268 |
| igd_plus | 0.03795258 +/- 0.01212747 | 0.01858742 +/- 0.00871446 | 0.02473717 +/- 0.00829389 | 0.01125267 +/- 0.00401618 |
| voltage_rmse_mV | 4.38133333 +/- 1.33491664 | 2.79650000 +/- 1.12043113 | 2.34800000 +/- 1.13374945 | 2.47291667 +/- 0.54391952 |
| temperature_rmse_K | 0.04050250 +/- 0.01823455 | 0.02201583 +/- 0.01263626 | 0.03645083 +/- 0.00996015 | 0.01349750 +/- 0.00877197 |
| voltage_mae_mV | 3.67941667 +/- 0.98307888 | 2.48783333 +/- 0.99743488 | 1.98716667 +/- 1.03042673 | 2.22191667 +/- 0.59090231 |
| temperature_mae_K | 0.03380833 +/- 0.01538387 | 0.01842333 +/- 0.01020568 | 0.03042333 +/- 0.00823054 | 0.01129083 +/- 0.00740444 |

### Retained Raw Runs, Same 12 Seeds

| Metric | BO | WarmStart + BO | BO + Region | Full framework |
| --- | --- | --- | --- | --- |
| final_hv | 0.96134397 +/- 0.01102163 | 0.97705630 +/- 0.00640368 | 0.97227047 +/- 0.00859497 | 0.97868192 +/- 0.00917086 |
| full_budget_hv_auc | 0.88094328 +/- 0.01392992 | 0.92349054 +/- 0.02332384 | 0.89116891 +/- 0.01332044 | 0.92426629 +/- 0.02525515 |
| early10_hv_auc | 0.88499403 +/- 0.02771637 | 0.92892948 +/- 0.03595621 | 0.89083844 +/- 0.02299952 | 0.92795252 +/- 0.03737934 |
| igd_plus | 0.03795254 +/- 0.01212745 | 0.01403054 +/- 0.00684329 | 0.02268129 +/- 0.00805934 | 0.01786530 +/- 0.01036898 |
| voltage_rmse_mV | 4.38136046 +/- 1.33483014 | 2.60082616 +/- 0.66278145 | 2.42443708 +/- 1.12597326 | 2.59248479 +/- 1.10654946 |
| temperature_rmse_K | 0.04050278 +/- 0.01823549 | 0.01678199 +/- 0.01124799 | 0.03228475 +/- 0.01127052 | 0.02289835 +/- 0.01558838 |
| voltage_mae_mV | 3.67940625 +/- 0.98312032 | 2.29854444 +/- 0.62806742 | 2.06355172 +/- 1.03305586 | 2.33475248 +/- 1.01694506 |
| temperature_mae_K | 0.03380861 +/- 0.01538220 | 0.01401834 +/- 0.00931071 | 0.02693279 +/- 0.00919803 | 0.01918672 +/- 0.01293366 |

## HV-AUC Definitions

All curves use the same fixed physical HV reference (100 mV, 1 K), normalized by its rectangle area. Recomputed HV matches all 120 stored trajectories from 30 seeds within 1e-12, and every trajectory is nondecreasing.

Original Full-Budget HV-AUC = integral over cumulative DFN calls [0,198] / 198; the origin has HV=0. Original Early10 = sum of post-initialization H_0,...,H_9 / 10, equivalent here to integral over calls [48,78] / 30. They have different origins; Early10 is not the first ten-candidate prefix of the full-budget metric. The original labels did not communicate this distinction.

For a uniform iteration axis, use Early10 over [0,10] and Post-init50 over [0,50], both with initialization already complete. For a uniform end-to-end budget axis, use Early calls [0,78] and Full calls [0,198], both including screening. Every same-origin comparison obeys early <= full. Recomputed alternatives are stored separately; original values are not silently replaced.

| Seed / Method | Original Early10 | Original Full | Comparable Post-init50 | Early Including Init |
| --- | --- | --- | --- | --- |
| 192583 / BO | 0.903756 | 0.875700 | 0.925391 | 0.790931 |
| 446704 / WarmStart + BO | 0.973997 | 0.947460 | 0.977348 | 0.900189 |
| 644353 / BO | 0.942082 | 0.905150 | 0.959268 | 0.815282 |

## Repeated Representatives

The frozen optimizer initializes its global candidate sequence with Sobol6(1) for every run. Initialization Sobol points and local random proposals use the run seed. Identical global candidates can therefore be selected by different models and seeds. BO evaluation IDs are deterministic hashes of candidate parameters and experiment signatures. Equal IDs do not themselves mean a cache hit.

MOOptimizer.cache is an instance dictionary. Within each seed the numeric pool is intentionally paired between A00/A01, and the LLM pool between A10/A11. These explain possible shared initial representatives, but the prominent repeated IDs listed by the user are sequential BO candidates.

48 selected method runs were verified against server candidate files and saved-event SHA256 hashes. See remote_raw_verification.csv for round numbers, cache flags, solver calls and Sobol indices.

The trials vary initialization and local proposals; they do not randomize the global candidate grid. This implementation detail should be disclosed when describing random-seed repetitions. Shared deterministic grids alone do not prove cross-run cache leakage or invalidate paired comparisons.
