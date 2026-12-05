# Experiment 02: external baseline pre-run validation

Scope: one validation seed (`192583`), six normalized electrothermal decision variables, two RMSE objectives, and the frozen DFN evaluator at 0.5C, 1C, and 2C for 60 s. Formal 12-seed jobs and Experiment 01 are out of scope for these commands. No LLM API is used.

## Benchmark settings

All new baselines start with the same 16 archived numerical designs for each seed, counted as 48 condition solves. A 198-solve run has room for 50 additional complete candidates. Older BO and full-framework results remain frozen at their original initialization and search rules. In particular, although all 16 archived numerical initial evaluations count in the BO ledger, only eight were selected for its initial GP; this is a common-cost comparison, not an identical-information ablation.

| Method | Settings under validation | Numerical panel decision |
|---|---|---|
| NSGA-II | jMetalPy; population and offspring 16, SBX `p=.9, eta=15`, polynomial mutation `p=1/6, eta=20` | Keep |
| SMPSO | jMetalPy; 16 particles, 16-member crowding archive, polynomial mutation `p=1/6, eta=20` | Keep |
| GDE3 | jMetalPy; population 16, `CR=.5, F=.5` | Keep |
| MOEA/D | pymoo standard operator, 16 evenly spaced directions, neighborhood clipped to 16, sequential offspring | Keep; not MOEA/D-DE |
| qLogEHVI | BoTorch 0.16.1; `q=1`, 128 QMC samples, eight restarts, 128 raw starts; fixed variance `1e-6` on errors scaled by their physical reference | Keep as originally specified |
| qLogNEHVI | Separate BoTorch class; same `q`, acquisition optimizer and fixed variance, pruning enabled | Sensitivity baseline; not another name for qLogEHVI |
| JES-LB | Multi-output BoTorch JES lower bound, `q=1`, 10 posterior paths, six Pareto points per path using BoTorch Sobol search, inferred observation noise | Keep; report approximation settings |
| STAGE-BO | Yang et al. unmodified posterior-search and cEI components, population 300 and 50 posterior generations, one posterior path; per-step seed and exact black-box errors | Keep subject to validation and source-use terms; 2026 preprint |
| MOBO-OSD | Ngo et al. multi-batch configuration `q=4, n_beta=20`; serial directions; last batch sized to remaining budget | Keep subject to batch validation; log any missing-region fallback |
| PIMD | Upstream `wmax=15, eta=5` in isolated Octave; 16-member working population | Supplemental; size 16 always selects the original `p=1` fallback |
| DISK | Upstream `wmax=60, alpha=5`; its estimated covariance is singular at the 16-point start of 11/12 frozen seeds | Exclude unmodified; a ridge variant must have a distinct name and validation |
| LMABO, LGBO | Original methods solve single-objective tasks; no new requests | Textual discussion only |

DISK computes a density over the archived nondominated designs (it may supplement a singleton front with the second front). In six dimensions, at least seven affinely independent points are necessary for a full-rank sample covariance. This audit was done before considering final performance. A separate ridge sensitivity variant would replace `K` with `K + lambda I` on normalized designs, with `lambda` fixed independently of the final benchmark results; that change is not part of the original baseline.

## Extended smoke outcomes

Each line below reused 16 archived points and consumed five new complete candidates (15 real DFN condition solves per method, 90 in total). HV was independently checked with pymoo at `(100 mV, 1 K)`. These numbers only establish that the adapters returned complete observations; they are not comparisons of full-budget performance.

| Method | Feedback | Final HV at 63 | Representative voltage RMSE (mV) | Representative temperature RMSE (K) |
|---|---|---:|---:|---:|
| qLogEHVI | Five sequential updates | 0.920690 | 6.4775 | 0.05431 |
| qLogNEHVI | Five sequential updates | 0.924030 | 6.4942 | 0.05406 |
| JES-LB | Five sequential updates | 0.910018 | 6.7499 | 0.05812 |
| STAGE-BO | Five sequential updates, zero additional simulator diagnostics | 0.921211 | 4.9830 | 0.09220 |
| MOBO-OSD | Two batches `4+1`, history counts `16, 20`, zero random fill-in candidates | 0.938675 | 7.4026 | 0.07069 |
| PIMD | Two batches `2+3`, with objectives checked against raw DFN journals | 0.929161 | See audit | See audit |

The four classical baselines previously completed real DFN smoke tests with eight initial designs, and now each completes a 16-initial plus 50-new-candidate toy accounting test. qLogNEHVI and PIMD also passed that 198-equivalent-solve check. BoTorch automatically retried an acquisition-optimizer warning in the qLogNEHVI toy test; STAGE-BO emitted feasibility warnings for some inner acquisitions but completed the feedback loop. No 50-new-candidate physical trajectory or formal multi-seed dispatcher was validated in this round.

## Provenance and metric boundaries

- JES: Tu, Gandy, Kantas and Shafei, *Joint Entropy Search for Multi-objective Bayesian Optimization* (NeurIPS 2022), arXiv:2210.02905. The first fixed-noise run stopped before producing any proposals because the BoTorch implementation conditions on sampled optima without a fixed-noise argument.
- DISK: Zhang et al., *A Distribution Information-Based Kriging-Assisted Evolutionary Algorithm for Expensive Many-Objective Optimization Problems*, IEEE TEVC 29(6), DOI `10.1109/TEVC.2024.3519185`.
- PIMD: Li et al., *An infill sampling criterion based on improvement of probability and mapping crowding distance for expensive multi/many-objective optimization*, Engineering Applications of Artificial Intelligence 133, 108616, DOI `10.1016/j.engappai.2024.108616`.
- PIMD and DISK upstream algorithm files: PlatEMO `e2d58cb4850acf1af5c48dffb669e86e9a89da9e`. The Octave bridge substitutes archive and evaluator interfaces and supplies compatible distance computations; this is not a verified bit-for-bit MATLAB replay. Cite PlatEMO if using the results.
- STAGE-BO: arXiv:2604.15959, upstream `0334f55958af1a197af5bed823b94c78dc68c867`. MOBO-OSD: NeurIPS 2025, upstream `114195634070ba3e111f9b25c5edd041c8c78398`.
- Formal metrics: final HV, full and early HV-AUC, IGD+, voltage RMSE/MAE, and temperature RMSE/MAE. The common HV reference is `(100 mV, 1 K)`; full AUC uses `0..198`, and early AUC uses `48..78`. A real validation run ending at 63 cannot report the full early AUC. Formal IGD+ will use a common frozen empirical Pareto reference built from all eligible 198-solve trajectories. The Word source table stays unchanged; any IGD+ recalculation from older trajectories must retain its separate provenance.
- Files: server `experiments/02_comparison/raw/extended-validation/` for individual journals and `analysis/disk-initial-covariance.json` for the covariance audit. NSGA-II replay matched a clean run after reusing eight complete entries; a physical in-flight ticket with unknown solve count is a hard stop requiring audit, not an automatic resubmit.
