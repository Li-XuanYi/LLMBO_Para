# Formal four-arm experiment

Status: interim_descriptive_only. Complete paired seeds: 2/30.

Synthetic DFN observations, 0.5C + 1C + 2C, 60 s, six parameters, 50 sequential rounds. Main HV reference is (100 mV, 1 K); the common accounted budget is 198 DFN calls including screening.

| Method | n | HV at 198 calls | HV-AUC | Representative U RMSE / mV | Representative T RMSE / K |
| --- | --- | --- | --- | --- | --- |
| BO | 2 | 0.971227 +/- 0.018238 | 0.901579 +/- 0.028311 | 3.759652 +/- 1.444174 | 0.025223 +/- 0.026747 |
| WarmStart + BO | 2 | 0.968145 +/- 0.012740 | 0.889171 +/- 0.005983 | 4.725618 +/- 3.129307 | 0.023169 +/- 0.002071 |
| BO + Region | 2 | 0.976727 +/- 0.008240 | 0.904527 +/- 0.027660 | 2.238364 +/- 1.852320 | 0.044727 +/- 0.003524 |
| WarmStart + BO + Region | 2 | 0.970060 +/- 0.017002 | 0.898546 +/- 0.005119 | 5.858658 +/- 0.639378 | 0.028778 +/- 0.012314 |

Entries are mean +/- sample SD. RMSE describes a fixed balanced representative; HV describes all attained nondominated solutions, including screened initialization points.

Actual campaign cost for these complete seeds: {"DFN": 1596, "API": 243, "LLM_invalid": 8, "prompt_tokens_available": 3869760, "completion_tokens_available": 29622, "total_tokens_available": 3899382, "responses_with_usage": 236, "coordinator_wall_clock_s": 997.7067907280289, "DFN_simulation_s_worker_sum": 4602.848965711426, "GP_fit_s_worker_sum": 17.456918340642005, "LLM_request_s_worker_sum": 1747.3317619971408, "interrupted_DFN_with_unknown_duration": 3, "component_timing_coverage": "Includes saved discarded-attempt timings; unsaved interrupted solver durations unavailable", "coordinator_active_wall_clock_s": 3694.548245972488}.

Service-outage recovery adds 204 DFN and 41 API calls above retained method phases (including the provider check). Detailed preserved attempts and incomplete timing coverage are in recovery_extra_costs.csv. These extra costs do not extend any method's fixed optimization budget.

All prespecified secondary outcomes are retained in the CSV tables. No seed is replaced or selected based on its outcome. These optimization replicates do not establish generalization across cells, datasets, noise levels, or observation windows.
