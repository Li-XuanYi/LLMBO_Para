# Formal four-arm experiment

Status: complete. Complete paired seeds: 30/30.

Synthetic DFN observations, 0.5C + 1C + 2C, 60 s, six parameters, 50 sequential rounds. Main HV reference is (100 mV, 1 K); the common accounted budget is 198 DFN calls including screening.

| Method | n | HV at 198 calls | HV-AUC | Representative U RMSE / mV | Representative T RMSE / K |
| --- | --- | --- | --- | --- | --- |
| BO | 30 | 0.967456 +/- 0.010854 | 0.889323 +/- 0.017166 | 3.535814 +/- 1.274006 | 0.033578 +/- 0.015876 |
| WarmStart + BO | 30 | 0.971586 +/- 0.011273 | 0.918570 +/- 0.021756 | 2.828316 +/- 1.415851 | 0.025106 +/- 0.012219 |
| BO + Region | 30 | 0.969443 +/- 0.010500 | 0.891490 +/- 0.017684 | 2.749478 +/- 1.239007 | 0.034688 +/- 0.014739 |
| WarmStart + BO + Region | 30 | 0.972235 +/- 0.011572 | 0.919246 +/- 0.021825 | 2.998551 +/- 1.358318 | 0.026767 +/- 0.013289 |

Entries are mean +/- sample SD. RMSE describes a fixed balanced representative; HV describes all attained nondominated solutions, including screened initialization points.

Actual campaign cost for these complete seeds: {"DFN": 21820, "API": 3309, "algorithm_API_requests_retained": 3031, "gateway_retries_retained": 0, "LLM_invalid": 150, "prompt_tokens_available": 51955244, "completion_tokens_available": 399585, "total_tokens_available": 52354829, "responses_with_usage": 3171, "coordinator_wall_clock_s": 3073.0372958271764, "DFN_simulation_s_worker_sum": 36551.90268901782, "GP_fit_s_worker_sum": 165.82211900642142, "LLM_request_s_worker_sum": 27735.143497418096, "interrupted_DFN_with_unknown_duration": 4, "component_timing_coverage": "Includes saved discarded-attempt timings; unsaved interrupted solver durations unavailable", "coordinator_active_wall_clock_s": 33887.849071473815}.

Service-outage recovery adds 940 DFN and 278 API calls above retained method phases (including the provider check). Detailed preserved attempts and incomplete timing coverage are in recovery_extra_costs.csv. These extra costs do not extend any method's fixed optimization budget.

| Metric | Contrast | Mean difference | 95% paired CI | W/T/L | Holm p |
| --- | --- | --- | --- | --- | --- |
| HV_at_198_DFN_calls | A11 - A00 | 0.00477892 | [-0.000887087, 0.0106582] | 21/0/9 | 0.484795 |
| HV_at_198_DFN_calls | A11 - A10 | 0.000648862 | [-0.00342983, 0.00487725] | 15/0/15 | 1 |
| HV_at_198_DFN_calls | A11 - A01 | 0.0027917 | [-0.00289862, 0.0083851] | 17/0/13 | 1 |
| HV_AUC_0_198_DFN_calls | A11 - A00 | 0.0299227 | [0.0210106, 0.0392489] | 29/0/1 | 5.99994e-05 |
| HV_AUC_0_198_DFN_calls | A11 - A10 | 0.000675349 | [-0.00228939, 0.00363668] | 16/0/14 | 1 |
| HV_AUC_0_198_DFN_calls | A11 - A01 | 0.0277556 | [0.0184497, 0.0373093] | 27/0/3 | 0.000149999 |

All prespecified secondary outcomes are retained in the CSV tables. No seed is replaced or selected based on its outcome. These optimization replicates do not establish generalization across cells, datasets, noise levels, or observation windows.
