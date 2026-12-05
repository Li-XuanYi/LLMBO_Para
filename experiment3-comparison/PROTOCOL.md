# Experiment 3: LLM Backend Comparison

**Formal execution authorized on 2026-11-21.** The server queue started
after a no-API software fixture. Each route's first formal seed provides
the live integration check.

**Scope amendment, 2026-11-22.** The user reduced the model comparison to
five paired seeds per route during execution to reduce runtime. The five
seeds are the first entries in the original frozen order: `192583`,
`446704`, `993676`, `713332`, and `211290`. The original manifest records
the 12-seed design. The active panel is recorded in
`runs/formal-v1/seed-scope.json`. The analysis uses only this panel for
performance metrics, paired comparisons, hit rates, and the pooled IGD+
reference. Retain artifacts and charges from all previously started jobs.

## Design

Compare WarmStart + BO (`A10`) and WarmStart + BO + Region (`A11`) across
eight supplier routes. A11 uses the same assigned route for WarmStart and
Region. Gemini is included once. A route name is not independent proof of an upstream
model version or of a provider's default reasoning settings. Archive both
the exact request ID and the response `model` field. A stable alias is
documented; unexpected route drift is flagged. Never silently change models.
Use `deepseek-v4.1-flash` (without the supplier's official-route suffix) as
the reference route and `kimi-k3` for Kimi. The historical routes are not
included in the comparison.

Pair the routes on the active five-seed panel, using the order recorded in
`design.json`. Keep the benchmark fixed: one noise-free
synthetic electrothermal DFN dataset (0.5C, 1C, and 2C discharges; 0 through
60 s sampled every 10 s), six parameters (two solid-phase volume fractions,
two reference solid diffusion coefficients, thermal capacitance, and thermal
conductance), up to 16 screened initialization candidates, eight GP initial
observations, and 50 sequential BO rounds. Use the original GitHub f1101
`lgbo_v2` Region policy (eligible each round), WarmStart logic, and strict
parsers. Keep the task messages, response schema, request settings and
numerical settings identical where supported; never give just one route a
larger token budget or a tuned prompt. If a common payload is unsupported,
report that incompatibility; any common change requires a new, frozen config
and another pilot. Live history may diverge after the LLMs make different
suggestions, which is part of the comparison by design.

Nominal budget per run is 198 DFN solves: `(16 + 50) * 3`. One solve means one
candidate at one C-rate, whether the solver succeeds or fails. Count every
screening solve even if its candidate never enters the GP, and log actual
counts rather than filling in nonexistent solves. A partial multi-rate
candidate cannot update objectives until all three rates are complete. No
shared response, initialization pool, or solver-result cache across routes
or seeds. Each route-seed pair shares one signed WarmStart pool across A10
and A11, with the full initialization cost attributed to either arm in an
independent-run comparison. The original queue was sequential across routes.
The continuation initially ran two routes concurrently and was then expanded
to all eight routes. Each route still executes one
seed at a time in WarmStart, A10, A11 order. The original manifest and queue
status are retained. Parallel execution and route statuses are recorded in
`runs/formal-v1/parallel/`. Provider latency can depend on concurrent traffic,
so timing comparisons should report the scheduling regime.

There are 80 formal arms across 40 pairs, with nominally 13,920 actual DFN
solves and 2,040 to 2,120 logical LLM requests. The standard screening
liveness allowance is up to 64 attempts to obtain 16 valid observations.
Per pair, the physical HTTP caps are 18 for WarmStart and 75 for A11
(3,720 across 40 pairs). Currency cost remains unavailable without a tariff.

## Evaluation And Acceptance

| Tier | Metrics | Definition |
| --- | --- | --- |
| Primary | Final HV; End-to-End HV-AUC | Normalized cumulative two-objective HV, same fixed reference `(100 mV, 1 K)` for all routes/seeds/budgets. Final HV is at 198 solves; AUC is the average of the right-continuous HV step curve over `[0,198]`, starting at zero and including initialization. |
| Secondary | Initialization HV; Post-Init Early10 HV-AUC | Accumulate all valid screened and sequential observations in the assessment archive, independent of the eight-point GP subset. Early AUC covers post-initialization rounds `[0,10]`, using the same HV reference; it excludes screening time from its integration axis. |
| Secondary | IGD+; voltage/temperature RMSE and MAE | Compute IGD+ against the deduplicated nondominated union of valid within-budget observations from completed arms on the active panel, with fixed scales `100 mV` and `1 K`. Use one balanced representative per run for all four error measures: minimize the fixed augmented Tchebycheff score `0.5*max(z_U,z_T) + 0.025*(z_U+z_T)` on the run front, with normalized parameter vector and evaluation ID as tiebreakers. Also report original-unit RMSE at each single-objective endpoint. |
| Fixed targets | DFN solves to target; hit rate | Proposed main thresholds: `HV >= 0.97` and, separately, a single candidate with `RMSE_U <= 3 mV` **and** `RMSE_T <= 0.03 K`. Supplementary: `0.98` and `2 mV / 0.02 K`. Count from before screening; show a hit-rate curve and hits out of five, and give calls among hits alongside the capped effort statistic (assign 198 to a miss). Mark early interruptions and missing metrics explicitly. |
| Mechanism | WarmStart yield and Region effectiveness | Report parse-valid WarmStart proposals, in-bounds distinct proposals, screening feasibility, and source of each GP point. For Region separate `none` (valid abstention), invalid/empty, accepted guidance, and changed selection relative to unguided EI on the same candidate pool; give denominators by stage. |
| Resource | DFN, GP, API, tokens, wall clock and monetary cost | Count attempted and successful DFN solves and solver time, GP fit time, logical LLM calls and physical attempts by stage/status, latency and backoff, cached/reasoning tokens when reported, usage-field coverage, and end-to-end wall time. Where tariffs or billing usage cannot be verified, report cost as unavailable, not zero. Retain timeout attempt costs if available. |

The same HV trace must be nondecreasing; compare the two AUCs by their
defined axes and origins, not as averages of the same prefix. Report fitting
errors as mV and K. Use one primary HV reference, not a route-dependent or
post-hoc reference. The pooled IGD+ reference is empirical, not the true
Pareto front. Optional appendices: ordinary IGD, log HV gap to that pooled
front (`log10(max(HV_pool - HV_run, 1e-12))`), and balanced best-so-far AUC
(loss capped at 0.55, including before the first valid observation). True
parameter recovery is a useful synthetic-only diagnostic: report six errors
on the prespecified linear/log search scales, not just a pooled scalar.

Report all five seed rows per route, completion and failure counts, and mean
and SD for each computable endpoint. Pair seven challengers against the
requested DeepSeek Flash route within each arm, and compare A11 against A10
within each route. Report wins/ties/
losses out of usable pairs (absolute tolerance `1e-12`), the number of
missing pairs out of five, and paired mean differences with 95% seed-bootstrap
intervals (20,000 resamples, fixed analysis seed). A descriptive exact
binomial win-rate interval may accompany wins/usable pairs. If reporting
tests, use two-sided paired sign-flip tests with Holm correction over the
28 backend contrasts, with the within-route arm contrasts reported separately. Other
comparisons are exploratory; do not weight metrics into a single score.

Incomplete runs keep their telemetry and contribute to operational hit and
failure counts, but cannot be padded to 198 and treated as fully completed
for primary paired inference. A completed run using the original documented
numerical fallback remains in the main comparison, with its fallback count
reported. Results are conditional on these selected seeds, this one
synthetic dataset, and this gateway. Seed pairing does not undo prior seed
selection or turn the design into an independent cell-validation study.

Acceptance is a data-integrity check, not a required ranking: all 80 arm slots
must have a traceable outcome (or an explicit reason for no start), and
report completion by route. Every counted result must reconcile candidates,
DFN calls, API logs, seeds and hashes; HV must be monotone and in `[0,1]`,
independently cross-checked; recompute representative RMSE/MAE from the same
stored residuals and verify IGD+ and first-hit calls from raw logs. A failed
or missing pair is visible and never replaced by a different seed.

## Gateway Policy

The post-402 continuation uses a 240 s hard deadline (including body reads),
retains audited phases, and restarts interrupted phases from their beginning.
The eight routes are isolated: a gateway failure triggers a 30-minute
cooldown and at most one phase retry for the affected seed, not a global
stop. New response model labels are held for review. The two exact DeepSeek
labels observed under their requested routes are recorded as gateway
aliases in the continuation manifest. The GLM label `workbuddy/glm-5.3-flash`
was approved separately and is recorded with the interrupted response and
prior status. Upstream identity is not verified by a gateway response label.
All failed and retried request costs are archived separately.

Read the new gateway settings at runtime. Do not copy the credentials file
or embed its key in config, source, command arguments, or logs. Implement
the following in the Experiment 3 runner only:

- The initial execution used a hard 300 s deadline per physical HTTP attempt.
  The pilot must demonstrate a real deadline, not just a socket read timeout.
- Up to five retries after the initial attempt (six physical attempts total).
  Retry only transient transport failures, deadlines, HTTP 408/429/5xx,
  honoring a bounded `Retry-After`/backoff. Disable nested client retries.
  No retry for authentication, model-not-found, or bad requests. An HTTP
  200 with empty content, `finish_reason=length`, or an invalid schema is a
  distinct model/output failure, not a transport retry. Valid `none` is
  not an error. A planned extra WarmStart proposal is a new logical request.
- Retries count once in the algorithm's logical-call budget and separately
  in physical attempts, time, supplied tokens and billed costs. Keep route,
  seed, stage, logical ID, attempt index, status, latency and outcome.
- Stop only the affected run at ten terminal invalid logical responses,
  or its pre-approved cost/deadline cap. Isolate route-level permanent
  errors without interrupting healthy routes or seeds. A confirmed shared
  credential/billing failure pauses new requests globally. Preserve records;
  do not automatically start paid replacements.

## Preflight Before Formal Runs

1. **Catalog and minimal chat (completed).** All eight current IDs have
   exact catalog matches and returned HTTP 200 with the expected JSON.
   `preflight/minimal_chat.json` preserves the first checks; the replacement
   routes each passed twice using the same prompt, as recorded in
   `preflight/alternative_routes.json`. These lightweight local probes do not
   test the 300 s hard deadline, retry logic, or application schema.
2. **Offline checks.** The server software fixture completed both arms
   and checked the signed initialization, frozen source, and native audit.
3. **Live compatibility.** Use the first formal seed (`192583`) of each
   route for the application check. A valid WarmStart contribution is
   required on that seed. In the parallel continuation, a permanent gateway
   error or unexpected response model pauses the affected route. Two routes
   reporting the same HTTP 401 or 402 trigger a shared stop. An affected seed
   can retry once after 30 minutes for gateway failures, response identity
   mismatches or the terminal invalid-response limit. Completed phases are
   reused, stopped phases are archived, and retry-attempt cost is included.
4. **Monitoring.** Read the queue status at roughly ten-minute intervals,
   with longer intervals once stable. Status checks are read-only.

## Metric Sources

- *Battery Fast-Charging Protocol Design via Large Language Model-Informed
  Multiobjective Bayesian Optimization* (`main(6).pdf`), Section V-D / Table
  VII: matched backend settings and HV snapshots at initialization, round 15,
  and final budget. This protocol extends that design to paired seeds.
- *Large language model-enhanced Bayesian optimization for parameter
  identification of lithium-ion batteries* (`manuscript1.pdf`), Section 4.2:
  backend comparison by fitting error, convergence and compute time.
- *Generative Parameter Identification of Electrochemical Model of Lithium-Ion
  Batteries via Response-Guided Distribution Learning*
  (`5ecf5ec1-3c09-4f15-acbf-4e5ce9328b8d(1).pdf`), Section IV / Table III and
  Fig. 6: fixed-budget paired wins, best-so-far AUC, invalid evaluations and
  fixed-target hit curves.
- Liu et al., *Large Language Models to Enhance Bayesian Optimization*
  (arXiv:2402.03921): LLM assistance at different BO stages, motivating
  separate WarmStart and Region diagnostics.
- Hansen et al., *COCO: Performance Assessment* (arXiv:1605.03560):
  function evaluations to target and accounting for unsuccessful runs.
- Ishibuchi et al., *Modified Distance Calculation in Generational Distance
  and Inverted Generational Distance* (DOI: 10.1007/978-3-319-15892-1_8):
  the positive-part distance used by IGD+.
