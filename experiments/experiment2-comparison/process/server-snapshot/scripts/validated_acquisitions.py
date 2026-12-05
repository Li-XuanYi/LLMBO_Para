"""Experiment 02 exact-budget adapters; imports are scoped by environment."""
from types import SimpleNamespace
import sys

import numpy as np
import smoke


def moead(ledger):
    from pymoo.algorithms.moo.moead import MOEAD
    from pymoo.core.individual import Individual
    from pymoo.core.problem import Problem
    from pymoo.util.ref_dirs import get_reference_directions

    n = smoke.N_INIT
    algorithm = MOEAD(ref_dirs=get_reference_directions("das-dennis", 2, n_partitions=n - 1),
                      n_neighbors=min(n, 20), sampling=smoke.points())
    algorithm.setup(Problem(n_var=6, n_obj=2, xl=0., xu=1.), seed=smoke.SEED)
    while len(ledger.history) < ledger.maximum:
        candidates = algorithm.ask()
        if isinstance(candidates, Individual):
            candidates.set("F", np.asarray(ledger.evaluate(candidates.get("X"))))
        else:
            candidates.set("F", np.asarray([ledger.evaluate(x) for x in candidates.get("X")]))
        algorithm.tell(infills=candidates)
    return {"population": n, "n_neighbors": min(n, 20), "sequential_offspring": True}


def bayes(ledger, method):
    import torch
    from botorch.acquisition.multi_objective.joint_entropy_search import (
        qLowerBoundMultiObjectiveJointEntropySearch,
    )
    from botorch.acquisition.multi_objective.logei import (
        qLogExpectedHypervolumeImprovement, qLogNoisyExpectedHypervolumeImprovement,
    )
    from botorch.acquisition.multi_objective.utils import (
        compute_sample_box_decomposition, sample_optimal_points,
    )
    from botorch.fit import fit_gpytorch_mll
    from botorch.models import SingleTaskGP
    from botorch.models.transforms.outcome import Standardize
    from botorch.optim import optimize_acqf
    from botorch.sampling.normal import SobolQMCNormalSampler
    from botorch.utils.multi_objective.box_decompositions.non_dominated import (
        FastNondominatedPartitioning,
    )
    from gpytorch.mlls import ExactMarginalLogLikelihood

    x, errors = smoke.train_data(ledger)
    y = -errors
    bounds = torch.tensor([[0.] * 6, [1.] * 6], dtype=x.dtype)
    reference = [-1., -1.]
    settings = {"q": 1, "fixed_observation_variance": 1e-6, "num_restarts": 8,
                "raw_samples": 128}
    if method == "JES-LB":
        settings.pop("fixed_observation_variance")
        settings.update(posterior_paths=10, pareto_points_per_path=6,
                        sample_optimizer="BoTorch Sobol search", entropy_estimator="LB",
                        observation_noise="inferred")
    else:
        settings.update(reference=reference, mc_samples=128)
    for i in range(ledger.maximum - smoke.N_INIT):
        torch.manual_seed(smoke.SEED + i)
        variance = None if method == "JES-LB" else torch.full_like(y, 1e-6)
        model = SingleTaskGP(x, y, variance, outcome_transform=Standardize(2))
        fit_gpytorch_mll(ExactMarginalLogLikelihood(model.likelihood, model))
        if method == "JES-LB":
            with torch.no_grad():
                sets, fronts = sample_optimal_points(model, bounds, num_samples=10, num_points=6,
                                                     optimizer_kwargs={"pop_size": 2048})
                cells = compute_sample_box_decomposition(fronts)
            acq = qLowerBoundMultiObjectiveJointEntropySearch(
                model, sets, fronts, hypercell_bounds=cells, estimation_type="LB")
        else:
            sampler = SobolQMCNormalSampler(torch.Size([128]), seed=smoke.SEED + i)
            if method == "qLogEHVI":
                partition = FastNondominatedPartitioning(torch.as_tensor(reference, dtype=x.dtype), y)
                acq = qLogExpectedHypervolumeImprovement(model, reference, partition, sampler=sampler)
            else:
                acq = qLogNoisyExpectedHypervolumeImprovement(
                    model, reference, x, sampler=sampler, prune_baseline=True)
        proposal, score = optimize_acqf(acq, bounds, q=1, num_restarts=8, raw_samples=128,
                                        options={"maxiter": 100})
        if not torch.isfinite(score).all():
            raise ValueError(f"Nonfinite {method} acquisition at iteration {i + 1}")
        loss = -torch.tensor([ledger.evaluate(proposal[0].detach().numpy())], dtype=x.dtype)
        x, y = torch.cat((x, proposal)), torch.cat((y, loss))
    return settings


def stage_bo(ledger):
    import torch
    sys.path.insert(0, str(smoke.UPSTREAM / "stage/src"))
    from algorithms.constraint_selection import select_constraint_via_maxmin
    from algorithms.stage_bo import PreferenceStageBO
    from config import MethodConfig
    from models.gp import fit_model_list
    from solvers.solver import MethodSolver

    x, errors = smoke.train_data(ledger)
    y = -100 * errors
    bounds = torch.tensor([[0.] * 6, [1.] * 6], dtype=x.dtype)

    class PosteriorOnlyProblem:
        dim, num_objectives = 6, 2
        ref_point = torch.tensor([-100., -100.], dtype=x.dtype)

        def __call__(self, x_pf):
            # Upstream diagnostic output does not influence the search.
            with torch.no_grad():
                return model.posterior(x_pf).mean

    problem = PosteriorOnlyProblem()
    problem.bounds = bounds
    upstream = PreferenceStageBO(problem, torch.zeros(2, dtype=x.dtype), seed=smoke.SEED)
    solver = MethodSolver.__new__(MethodSolver)
    solver.problem = problem
    solver.config = MethodConfig("battery", "unconstrained", steps=ledger.maximum - smoke.N_INIT,
                                 seed=smoke.SEED)
    for step in range(1, ledger.maximum - smoke.N_INIT + 1):
        model = fit_model_list(x, y)
        _, _, predicted, _ = upstream.get_pareto_nsga2(
            model, ThompsonSampling=True, seed=smoke.SEED + step)
        constraint, _, _, index = select_constraint_via_maxmin(predicted, y, step)
        aux = solver._build_aux_targets(y, None, index)
        relaxed = solver._relax_bounds_if_needed(aux, constraint)
        candidate = solver._optimize_inner_acquisition(model, x, index, relaxed)
        feedback = -100 * torch.tensor([ledger.evaluate(candidate[0].detach().numpy())], dtype=x.dtype)
        x, y = torch.cat((x, candidate)), torch.cat((y, feedback))
    return {"posterior_generations": 50, "posterior_population": 300, "q": 1,
            "true_outcomes_rounded": False, "diagnostic_truth_queries": 0}


def mobo_osd(ledger):
    sys.path.insert(0, str(smoke.UPSTREAM / "osd"))
    from mobo_osd.mobo_osd import (
        MOBO_OSD, ParetoEstimationSet, StandardScaler, estimate_mean_and_std,
        get_reference_directions, train_gp,
    )

    x, y = smoke.train_data(ledger)
    problem = SimpleNamespace(bounds=np.tile([0., 1.], (6, 1)), input_dims=6,
                              num_objectives=2, ref_point=np.ones(2))
    model = MOBO_OSD(problem, ledger.maximum, batch_size=4, n_init=smoke.N_INIT, n_beta=20)
    model.observed_x, model.observed_f = x.numpy(), y.numpy()
    batches, completed = [], []
    while len(ledger.history) < ledger.maximum:
        batch = min(4, ledger.maximum - len(ledger.history))
        scaler = StandardScaler().fit(model.observed_f)
        model.observed_f_scaled = scaler.transform(model.observed_f)
        reference = scaler.transform([problem.ref_point])[0]
        boundary = model._compute_boundary_points()
        direction = model._compute_osd(boundary)
        origins = get_reference_directions("energy", 2, model.n_beta,
                                           seed=np.random.randint(1_000_000)) @ boundary
        gp = train_gp(model.observed_x, model.observed_f_scaled)
        patches = [model._optimize_osb_subprob(6, origin, direction, gp, model.observed_x,
                                              model.observed_f_scaled) for origin in origins]
        candidates = np.vstack(patches)
        labels = np.repeat(np.arange(len(patches)), [len(patch) for patch in patches])
        pfs = ParetoEstimationSet(n=100, xs=model.observed_x, ys=model.observed_f_scaled,
                                  boundary_points=boundary, ortho_direction=direction)
        pfs.insert_data(candidates, estimate_mean_and_std(candidates, gp)[0], labels)
        pfs.update_cell()
        candidates = np.concatenate([p for p in pfs.x if len(p)])
        labels = np.concatenate([p for p in pfs.ids if len(p)])
        available = labels >= 0
        model.batch_size = min(batch, len(np.unique(labels[available])))
        if model.batch_size:
            new_x, _ = model.select_by_hvi_kb(candidates[available], gp, labels[available], reference)
        else:
            new_x = np.empty((0, 6))
        fallback = batch - len(new_x)
        if fallback:
            # Avoid the upstream empty-label path when fewer distinct patches survive.
            new_x = np.vstack((new_x, np.random.uniform(0, 1, (fallback, 6))))
        before = len(model.observed_x)
        feedback = [ledger.evaluate(row) for row in new_x]
        model.observed_x = np.vstack([model.observed_x, new_x])
        model.observed_f = np.vstack([model.observed_f, feedback])
        if len(model.observed_x) != before + batch or len(ledger.history) != before + batch:
            raise ValueError("Incorrect MOBO-OSD batch feedback")
        batches.append(batch)
        completed.append({"history_before": before, "distinct_patch_fallback": fallback})
    return {"batch_size": 4, "n_beta": 20, "batch_sizes": batches, "batches": completed,
            "feedback_after_batch": True}


ADAPTERS = {
    "qLogEHVI": lambda ledger: bayes(ledger, "qLogEHVI"),
    "qLogNEHVI": lambda ledger: bayes(ledger, "qLogNEHVI"),
    "JES-LB": lambda ledger: bayes(ledger, "JES-LB"),
    "STAGE-BO": stage_bo,
    "MOBO-OSD": mobo_osd,
}
