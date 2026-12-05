"""Adapter checks against a toy objective or the frozen DFN task."""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
EXPERIMENT = HERE.parent
ROOT = EXPERIMENT.parents[1]
ARCHIVE = EXPERIMENT / "config"
UPSTREAM = EXPERIMENT / "upstream"
SOURCE = ROOT / ("workspace/LLMBO_Para_latest_20261111/restored_experiments/runs/f1101/"
                 "s872104-A00/20261101T055556Z_8d2778e12d1d_bfe03b33/source")
SEED = 192583
N_INIT = 8
SCALE = [0.1, 1.0]
METHODS = ("NSGA-II", "SMPSO", "GDE3", "MOEA-D", "qLogEHVI", "STAGE-BO",
           "MOBO-OSD", "LMABO", "LGBO")

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
os.environ["PYBAMM_DISABLE_TELEMETRY"] = "true"
os.environ["MPLCONFIGDIR"] = str(EXPERIMENT / "environment/matplotlib-cache")
os.environ["CUDA_VISIBLE_DEVICES"] = ""
if "--physical" not in sys.argv and "--worker" not in sys.argv:
    sys.path.insert(0, str(EXPERIMENT / "environment" /
                         ("osd" if "MOBO-OSD" in sys.argv else "modern")))
sys.path.insert(0, str(SOURCE / "src"))
sys.path.append(str(ROOT / "tools/formal20261120"))

import numpy as np
from scipy.stats import qmc
import metrics


class LimitReached(Exception):
    pass


class IncompleteEvaluation(Exception):
    pass


def offline_only(event, _):
    if event in {"socket.getaddrinfo", "socket.connect", "socket.gethostbyname"}:
        raise PermissionError("Smoke tests are offline")


def points():
    return qmc.Sobol(6, scramble=True, seed=SEED).random_base2(3)


def toy(x):
    cross = np.square(x[1:] - 0.5).mean()
    errors = [0.003 + 0.06 * (x[0] ** 2 + cross),
              0.012 + 0.6 * ((1 - x[0]) ** 2 + cross)]
    return {"objectives": errors, "costs": {"solver_calls": 0}}


def battery(proposed, maximum):
    from llmbo_para.electrothermal_evaluation import ElectrothermalEvaluator
    from llmbo_para.electrothermal_provenance import source_fingerprint
    from llmbo_para.electrothermal_workflow import (
        SolverBudget, make_electrothermal_backend, prepare_electrothermal_experiment,
    )

    protocol = json.loads((ARCHIVE / "protocol.json").read_text(encoding="utf-8"))
    fingerprint = source_fingerprint(SOURCE)
    if fingerprint != protocol["source_fingerprint"]:
        raise ValueError(f"Frozen evaluator fingerprint mismatch: {fingerprint}")
    config = json.loads((ARCHIVE / "base-config.json").read_text(encoding="utf-8"))
    report, prepared = prepare_electrothermal_experiment(config, base_dir=ARCHIVE)
    if prepared is None:
        raise ValueError(report["errors"])
    rates = ("0.5C", "1C", "2C")
    if (prepared.dataset.fit_rates != rates
            or any(prepared.dataset.cases[r].voltage.time_s[-1] != 60
                   or prepared.dataset.cases[r].cell_temperature_k.time_s[-1] != 60
                   for r in rates)):
        raise ValueError("DFN rate or time grid mismatch")
    budget = SolverBudget(maximum, 600)
    simulator = make_electrothermal_backend(config, budget=budget)
    evaluator = ElectrothermalEvaluator(prepared.space, simulator, fit_rates=rates,
                                        max_rate_attempts=1, stop_on_failure=True)
    completed = []
    for proposal in proposed:
        budget.require_candidate(3)
        result = evaluator.evaluate(prepared.space.denormalize(proposal), prepared.dataset)
        if result.costs["solver_calls"] != budget.calls - sum(
                r["costs"]["solver_calls"] for r in completed):
            raise ValueError("DFN budget and simulator call counts disagree")
        record = {"x": list(proposal), "parameters": list(result.parameters),
                  "evaluation_id": result.evaluation_id, "objectives": result.objectives,
                  "costs": result.costs, "rates": list(result.fit_rates)}
        if result.complete_pair_valid:
            for name, channel, factor in (("voltage", "voltage", 1000),
                                          ("temperature", "cell_temperature", 1)):
                outputs = [getattr(rate, channel) for rate in result.rates]
                record[name + "_mae"] = float(factor * np.mean([
                    np.abs(np.subtract(output.predicted, output.observed)).mean()
                    for output in outputs]))
        else:
            record["rate_attempts"] = [r.attempts for r in result.rates]
        completed.append(record)
    return completed, {"DFN_calls": budget.calls, "dataset": prepared.dataset.data_signature,
                       "source": fingerprint, "pybamm": importlib.metadata.version("pybamm")}


class Ledger:
    def __init__(self, initial_records, maximum, evaluate_new):
        self.initial = {tuple(x): r for x, r in zip(points(), initial_records)}
        self.history = []
        self.maximum = maximum
        self.proposals = []
        self.evaluate_new = evaluate_new
        self.new_records = []

    def evaluate(self, x):
        x = np.asarray(x, dtype=float)
        if x.shape != (6,) or not np.isfinite(x).all() or (x < 0).any() or (x > 1).any():
            raise ValueError(f"Invalid candidate {x}")
        initial_phase = len(self.history) < N_INIT
        if len(self.history) == self.maximum:
            raise LimitReached
        if initial_phase:
            record = self.initial[tuple(x)]
        else:
            self.proposals.append(x.tolist())
            record = self.evaluate_new(x)
            self.new_records.append(record)
        raw = record["objectives"]
        if raw is None:
            raise IncompleteEvaluation("Incomplete pair stopped before optimizer feedback")
        self.history.append({"x": x.tolist(), "objectives": raw, "initial": initial_phase})
        return (np.asarray(raw) / SCALE).tolist()


def run_classical(method, ledger):
    from jmetal.algorithm.multiobjective.gde3 import GDE3
    from jmetal.algorithm.multiobjective.nsgaii import NSGAII
    from jmetal.algorithm.multiobjective.smpso import SMPSO
    from jmetal.core.problem import FloatProblem
    from jmetal.core.solution import FloatSolution
    from jmetal.operator.crossover import SBXCrossover
    from jmetal.operator.mutation import PolynomialMutation
    from jmetal.util.archive import CrowdingDistanceArchive
    from jmetal.util.termination_criterion import StoppingByEvaluations

    class Problem(FloatProblem):
        def __init__(self):
            super().__init__()
            self.lower_bound, self.upper_bound = [0.] * 6, [1.] * 6
            self.obj_directions = [self.MINIMIZE] * 2
            self.obj_labels = ["voltage", "temperature"]
            self.start = iter(points())

        def number_of_objectives(self): return 2
        def number_of_constraints(self): return 0
        def name(self): return "Normalized two-error problem"

        def create_solution(self):
            solution = FloatSolution(self.lower_bound, self.upper_bound, 2, 0)
            solution.variables = next(self.start).tolist()
            return solution

        def evaluate(self, solution):
            solution.objectives = ledger.evaluate(solution.variables)
            return solution

    problem = Problem()
    stop = StoppingByEvaluations(ledger.maximum)
    mutation = PolynomialMutation(probability=1 / 6, distribution_index=20)
    if method == "NSGA-II":
        algorithm = NSGAII(problem, N_INIT, N_INIT, mutation,
                           SBXCrossover(probability=.9, distribution_index=15),
                           termination_criterion=stop)
    elif method == "SMPSO":
        algorithm = SMPSO(problem, N_INIT, mutation, CrowdingDistanceArchive(16),
                          termination_criterion=stop)
    else:
        algorithm = GDE3(problem, N_INIT, cr=.5, f=.5, termination_criterion=stop)
    try:
        algorithm.run()
    except LimitReached:
        return {"truncated_generation": True}
    return {"truncated_generation": False}


def moead(ledger):
    from pymoo.algorithms.moo.moead import MOEAD
    from pymoo.core.individual import Individual
    from pymoo.core.problem import Problem
    from pymoo.util.ref_dirs import get_reference_directions

    algorithm = MOEAD(ref_dirs=get_reference_directions("das-dennis", 2, n_partitions=7),
                      n_neighbors=4, sampling=points())
    algorithm.setup(Problem(n_var=6, n_obj=2, xl=0., xu=1.), seed=SEED)
    while len(ledger.history) < ledger.maximum:
        candidates = algorithm.ask()
        if isinstance(candidates, Individual):
            candidates.set("F", np.asarray(ledger.evaluate(candidates.get("X"))))
            algorithm.tell(infills=candidates)
            continue
        evaluated = candidates[:ledger.maximum - len(ledger.history)]
        evaluated.set("F", np.asarray([ledger.evaluate(x) for x in evaluated.get("X")]))
        if len(evaluated) != len(candidates):
            return {"truncated_generation": True}
        algorithm.tell(infills=evaluated)
    return {"truncated_generation": False}


def train_data(ledger):
    import torch
    x = torch.as_tensor(points(), dtype=torch.double)
    y = torch.tensor([ledger.evaluate(row) for row in points()], dtype=torch.double)
    return x, y


def qlog(ledger):
    import torch
    from botorch.acquisition.multi_objective.logei import qLogExpectedHypervolumeImprovement
    from botorch.fit import fit_gpytorch_mll
    from botorch.models import SingleTaskGP
    from botorch.models.transforms.outcome import Standardize
    from botorch.optim import optimize_acqf
    from botorch.sampling.normal import SobolQMCNormalSampler
    from botorch.utils.multi_objective.box_decompositions.non_dominated import (
        FastNondominatedPartitioning,
    )
    from gpytorch.mlls import ExactMarginalLogLikelihood

    x, scaled_errors = train_data(ledger)
    y = -scaled_errors
    bounds = torch.tensor([[0.] * 6, [1.] * 6], dtype=x.dtype)
    reference = torch.tensor([-1., -1.], dtype=x.dtype)
    while len(ledger.history) < ledger.maximum:
        model = SingleTaskGP(x, y, torch.full_like(y, 1e-6), outcome_transform=Standardize(2))
        fit_gpytorch_mll(ExactMarginalLogLikelihood(model.likelihood, model))
        acquisition = qLogExpectedHypervolumeImprovement(
            model, reference, FastNondominatedPartitioning(reference, y),
            sampler=SobolQMCNormalSampler(torch.Size([64]), seed=SEED),
        )
        proposal, _ = optimize_acqf(acquisition, bounds, q=1, num_restarts=4,
                                    raw_samples=64, options={"maxiter": 60})
        feedback = -torch.tensor([ledger.evaluate(proposal[0].numpy())], dtype=x.dtype)
        x, y = torch.cat((x, proposal)), torch.cat((y, feedback))
    return {"q": 1, "reference_in_acquisition_space": [-1., -1.]}


def stage_bo(ledger):
    import torch
    sys.path.insert(0, str(UPSTREAM / "stage/src"))
    from algorithms.constraint_selection import select_constraint_via_maxmin
    from algorithms.stage_bo import PreferenceStageBO
    from config import MethodConfig
    from models.gp import fit_model_list
    from solvers.solver import MethodSolver

    x, errors = train_data(ledger)
    y = -100 * errors
    bounds = torch.tensor([[0.] * 6, [1.] * 6], dtype=x.dtype)

    class PosteriorOnlyProblem:
        dim, num_objectives = 6, 2
        ref_point = torch.tensor([-100., -100.], dtype=x.dtype)

        def __call__(self, x_pf):
            # The upstream diagnostic evaluates the black box at every predicted
            # Pareto point. Only the predicted objectives are used for selection.
            with torch.no_grad():
                return model.posterior(x_pf).mean

    problem = PosteriorOnlyProblem()
    problem.bounds = bounds
    upstream = PreferenceStageBO(problem, torch.zeros(2, dtype=x.dtype), seed=SEED)
    solver = MethodSolver.__new__(MethodSolver)
    solver.problem = problem
    solver.config = MethodConfig("battery", "unconstrained", steps=1, seed=SEED)
    for step in range(1, ledger.maximum - N_INIT + 1):
        model = fit_model_list(x, y)
        _, _, predicted, _ = upstream.get_pareto_nsga2(
            model, ThompsonSampling=True, max_gen=8, seed=SEED + step)
        constraint, _, _, index = select_constraint_via_maxmin(predicted, y, step)
        aux = solver._build_aux_targets(y, None, index)
        relaxed = solver._relax_bounds_if_needed(aux, constraint)
        candidate = solver._optimize_inner_acquisition(model, x, index, relaxed)
        feedback = -100 * torch.tensor([ledger.evaluate(candidate[0].numpy())], dtype=x.dtype)
        x, y = torch.cat((x, candidate)), torch.cat((y, feedback))
    return {"posterior_generations": 8, "true_outcomes_rounded": False,
            "diagnostic_truth_queries": 0, "objective_multiplier": -100}


def launch(method, initial, extra, evaluate_new=toy, live_api=None):
    random.seed(SEED)
    np.random.seed(SEED)
    if method in METHODS[4:]:
        import torch
        torch.manual_seed(SEED)
        torch.set_num_threads(1)
    ledger = Ledger(initial, N_INIT + extra, evaluate_new)
    if method in METHODS[:3]:
        details = run_classical(method, ledger)
    else:
        if method in ("MOBO-OSD", "LMABO", "LGBO"):
            from recent_adapters import ADAPTERS
            execute = ADAPTERS[method]
        else:
            execute = {"MOEA-D": moead, "qLogEHVI": qlog, "STAGE-BO": stage_bo}[method]
        details = execute(ledger) if live_api is None else execute(ledger, live_api)
    if len(ledger.history) != ledger.maximum or len(ledger.proposals) != extra:
        raise ValueError("Wrong number of observed points")
    hvs = [metrics.hv([r["objectives"] for r in ledger.history[:i]])
           for i in range(1, ledger.maximum + 1)]
    if any(a > b + 1e-12 for a, b in zip(hvs, hvs[1:])):
        raise ValueError("Cumulative HV decreased")
    return {"details": details, "history": ledger.history, "proposals": ledger.proposals,
            "HV": hvs[-1], "api_requests": int(live_api is not None),
            "new_records": ledger.new_records}


def run_dfn_worker(x):
    command = [str(ROOT / "env/bin/python"), "-B", str(__file__), "--worker"]
    process = subprocess.run(command, input=json.dumps(x.tolist()), capture_output=True,
                             encoding="utf-8", errors="replace", timeout=180)
    if process.returncode:
        raise RuntimeError(process.stderr[-4000:])
    return json.loads(process.stdout.strip().splitlines()[-1])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--method", choices=METHODS)
    parser.add_argument("--init", type=Path)
    parser.add_argument("--physical", action="store_true")
    parser.add_argument("--proposals", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--live-api", action="store_true")
    args = parser.parse_args()
    if not args.live_api:
        sys.addaudithook(offline_only)
    elif (args.method not in ("LMABO", "LGBO") or args.physical or args.worker
          or args.proposals or not args.init or not args.output
          or args.init.resolve() != EXPERIMENT / "raw/smoke/physical-init.json"
          or not args.output.resolve().is_relative_to(EXPERIMENT / "raw/live-api-smoke")):
        parser.error("--live-api requires LMABO or LGBO, the shared DFN initialization, "
                     "and an output under raw/live-api-smoke")
    if abs(metrics.hv([(0.01, .1)]) - .81) >= 1e-12:
        raise ValueError("HV units do not match the archive")
    if args.worker:
        rows, _ = battery([json.load(sys.stdin)], 3)
        print(json.dumps(rows[0]))
        return 0
    if args.output is None:
        parser.error("--output is required")
    if args.output.exists():
        parser.error("--output already exists")
    if args.physical:
        if args.proposals:
            proposed = json.loads(args.proposals.read_text(encoding="utf-8"))["proposals"][:1]
        else:
            proposed = points().tolist()
        rows, accounting = battery(proposed, 3 * len(proposed))
        result = {"status": "pass" if rows and all(r["objectives"] for r in rows) else "failed",
                  "records": rows, **accounting}
    else:
        initial = (json.loads(args.init.read_text(encoding="utf-8"))["records"]
                   if args.init else [toy(x) for x in points()])
        start = time.perf_counter()
        live_api = None
        evaluated = []

        def evaluate_new(x):
            record = run_dfn_worker(x)
            evaluated.append(record)
            return record

        try:
            if args.live_api:
                from live_api import LiveAPI
                live_api = LiveAPI(ROOT)
            extra = 1 if live_api else (9 if not args.init and args.method in METHODS[:3] else 2)
            result = {"status": "pass", **launch(
                args.method, initial, extra, evaluate_new=evaluate_new if args.init else toy,
                live_api=live_api)}
        except Exception:
            result = {"status": "failed", "error": traceback.format_exc()}
        result["new_DFN_calls"] = sum(r["costs"]["solver_calls"] for r in evaluated)
        if args.live_api:
            result.update(api_requests=int(bool(live_api and live_api.sent)),
                          api=live_api.record if live_api else {}, new_records=evaluated)
        result.update(seconds=round(time.perf_counter() - start, 3), method=args.method,
                      seed=SEED, physical_initialization=bool(args.init))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    print(json.dumps({k: v for k, v in result.items()
                      if k not in ("history", "records", "proposals", "new_records")}, ensure_ascii=True))
    return int(result["status"] != "pass")


if __name__ == "__main__":
    sys.exit(main())
