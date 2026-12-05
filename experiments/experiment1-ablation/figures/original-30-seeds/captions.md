# Figure captions

## 01_convergence

Mean quality versus all accounted DFN calls, including initialization screening. Shading denotes pointwise 95% seed-bootstrap intervals (20,000 resamples). Log HV gap uses the final pooled empirical reference HV and a 1e-12 floor; smaller is better. n = 30 paired optimization seeds. All observations are from one fixed synthetic DFN dataset.

## 02_primary_metrics

Paired seed outcomes at the prespecified common budget. Gray lines connect the same seed across four methods. Boxes show median and interquartile range; every seed is plotted. n = 30 paired optimization seeds. All observations are from one fixed synthetic DFN dataset.

## 03_paired_effects

Full framework minus each baseline, with paired 95% percentile-bootstrap intervals. Positive differences favor the full framework. Win/tie/loss counts use tolerance 1e-12. Two-sided paired permutation p values with Holm correction over six primary tests are provided in paired_comparisons.csv. n = 30 paired optimization seeds. All observations are from one fixed synthetic DFN dataset.

## 04_reference_distances

Distances to the nondominated union of all evaluated valid solutions from all methods and completed seeds. Fixed distance scales are 0.1 V and 1 K. Smaller is better. This finite empirical reference includes each method's own contributions. n = 30 paired optimization seeds. All observations are from one fixed synthetic DFN dataset.

## 05_representative_errors

Accuracy of the same prespecified balanced representative at 198 calls. RMSE and MAE are independently recomputed from residuals and averaged equally over the three fitted C-rates. Lower values indicate better fitting. n = 30 paired optimization seeds. All observations are from one fixed synthetic DFN dataset.

## 06_target_hit_rates

Prespecified target attainment, with unreached targets retained as misses. Joint thresholds must be met by the same physical candidate. Shading is the pointwise 95% seed-bootstrap interval. Other frozen thresholds are retained in target_summary.csv. n = 30 paired optimization seeds. All observations are from one fixed synthetic DFN dataset.

## 07_budget_conversion

Mean candidate proportions including initialization screening. Competitive denotes a strict increase (>1e-12) in HV relative to information available immediately before that candidate. The three classes partition every attempted candidate. n = 30 paired optimization seeds. All observations are from one fixed synthetic DFN dataset.

## 08_compute_costs

Full-system per-method costs, with the whole associated initialization pool charged to every method using it. Initialization is physically executed once and shared. Actual campaign totals are separately deduplicated in summary.json. DFN timing includes preparation, solution and output extraction. Currency fees are unavailable; all supplier token fields are retained in LLM_requests.csv. Token totals are shown only when every attributed request reports that field; missing usage is not zero. n = 30 paired optimization seeds. All observations are from one fixed synthetic DFN dataset.

## 09_region_diagnostics

Original lgbo_v2 behavior across 50 requests per Region arm. Points are individual seeds, bars are means, and intervals are 95% seed-bootstrap intervals. A valid suggestion that leaves EI selection unchanged is not an API failure. n = 30 paired optimization seeds. All observations are from one fixed synthetic DFN dataset.

## 10_prespecified_seed_fits

Balanced representative fits for the prespecified first seed 564973. Open black circles show synthetic observations, and colored curves show fitted responses. The same representative parameter vector supplies all three rates. n = 30 paired optimization seeds. All observations are from one fixed synthetic DFN dataset.

## 11_per_seed_fronts

Complete attained nondominated sets at the common 198-call budget. Gray curves show the pooled empirical reference; both axes are logarithmic. Per-seed panels are retained irrespective of which method performs best. n = 30 paired optimization seeds. All observations are from one fixed synthetic DFN dataset.

## 12_parameter_recovery

Six-parameter recovery errors for balanced representatives relative to the recorded synthetic generating vector. Accurate response fitting does not by itself prove unique parameter recovery in the short observation window. n = 30 paired optimization seeds. All observations are from one fixed synthetic DFN dataset.
