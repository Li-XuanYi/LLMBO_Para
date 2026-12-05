"""Repair the JES posterior-front sampler without changing frozen Experiment 02 files."""
import argparse
import json
from pathlib import Path
import re
import sys

import numpy as np
import run_comparison as run
from run_comparison_isolated import READY, jes_ready


METHOD = "JES-LB"
INCIDENT_SEED = 192583
SAVED = 43
MAX_TRIES = 32
SHORT_FRONT = re.compile(r"Only found (\d+) optimal points instead of (\d+)\.")


def repair_adapter():
    import torch
    from botorch.acquisition.multi_objective import utils
    from botorch.utils.multi_objective.pareto import is_non_dominated
    from botorch.utils.sampling import draw_sobol_samples
    from validated_acquisitions import ADAPTERS

    original = utils.sample_optimal_points
    diagnostics = []

    def sample(model, bounds, num_samples, num_points, optimizer_kwargs):
        sizes, expanded = [], []

        def solve(model, bounds, num_points, maximize, pop_size):
            start = torch.random.get_rng_state()
            try:
                result = utils.random_search_optimizer(model, bounds, num_points, maximize, pop_size)
            except RuntimeError as exc:
                match = SHORT_FRONT.fullmatch(str(exc))
                if not match or int(match[2]) != num_points:
                    raise
                torch.random.set_rng_state(start)
                xs = ys = None
                for _ in range(MAX_TRIES):
                    x = draw_sobol_samples(bounds=bounds, n=pop_size, q=1).squeeze(-2)
                    y = model.posterior(x).mean
                    if xs is not None:
                        x, y = torch.cat((xs, x)), torch.cat((ys, y))
                    keep = is_non_dominated(y if maximize else -y)
                    xs, ys = x[keep], y[keep]
                    if len(xs) >= num_points:
                        break
                if len(xs) == 0 or not torch.isfinite(ys).all():
                    raise ValueError("JES posterior search returned no finite nondominated front")
                result = xs[:num_points], ys[:num_points]
                expanded.append({"path": len(sizes) + 1, "original_size": int(match[1]),
                                 "repaired_size": len(result[0])})
            size = len(result[0])
            sizes.append(size)
            # BoTorch stacks the paths; padding is removed before GP conditioning.
            return tuple(torch.cat((a, a[-1:].expand(num_points - size, -1))) for a in result)

        sets, fronts = original(model, bounds, num_samples, num_points, optimizer=solve,
                                optimizer_kwargs=optimizer_kwargs)
        common_size = min(sizes)
        if expanded:
            record = {"iteration": diagnostics[-1]["iteration"] + 1 if diagnostics else 1,
                      "expanded_paths": expanded, "points_used_per_path": common_size}
            print(f"{run.now()} JES posterior front recovery: {json.dumps(record)}", flush=True)
        else:
            record = {"iteration": diagnostics[-1]["iteration"] + 1 if diagnostics else 1,
                      "points_used_per_path": common_size}
        diagnostics.append(record)
        return sets[:, :common_size].contiguous(), fronts[:, :common_size].contiguous()

    def adapter(ledger):
        from validated_acquisitions import bayes

        utils.sample_optimal_points = sample
        try:
            settings = bayes(ledger, METHOD)
        finally:
            utils.sample_optimal_points = original
        return {**settings, "pareto_points_per_path": 6, "pareto_points_is_target": True,
                "posterior_search_max_tries_on_short_front": MAX_TRIES,
                "posterior_front_recovery": [r for r in diagnostics if "expanded_paths" in r],
                "recovery_runner_sha256": run.digest(Path(__file__).resolve())}

    ADAPTERS[METHOD] = adapter
    return adapter, diagnostics


class CandidateRecovered(Exception):
    pass


def validate(root, seed, adapter, diagnostics):
    import random
    import torch

    folder = root / METHOD / f"s{seed}"
    if seed != INCIDENT_SEED or len(list(folder.glob("eval-*.json"))) != SAVED or any(
            (folder / name).exists() for name in ("pending.json", "summary.json")):
        raise RuntimeError("Unexpected incident journal; do not continue without checking DFN cost")
    files = sorted(folder.glob("eval-*.json"))
    before = {p: run.digest(p) for p in files}
    initial = next(p["records"] for p in run.read(run.PREFLIGHT)["initialization"] if p["seed"] == seed)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    initial_x = np.asarray([row["x"] for row in initial])
    run.smoke.SEED, run.smoke.N_INIT, run.smoke.points = seed, run.N_INIT, lambda: initial_x
    proposal = None

    class ReplayOnly(run.FormalLedger):
        def evaluate_candidate(self, x):
            nonlocal proposal
            if len(self.new_records) == SAVED:
                proposal = x.tolist()
                raise CandidateRecovered()
            return super().evaluate_candidate(x)

    ledger = ReplayOnly(initial, folder, True, None, root / "STOP")
    try:
        adapter(ledger)
    except CandidateRecovered:
        pass
    if (len(ledger.new_records) != SAVED or np.shape(proposal) != (6,)
            or not np.isfinite(proposal).all() or not all(0 <= v <= 1 for v in proposal)
            or len(diagnostics) != SAVED + 1
            or any("expanded_paths" in r for r in diagnostics[:SAVED])
            or "expanded_paths" not in diagnostics[-1]
            or (folder / "pending.json").exists() or any(run.digest(p) != h for p, h in before.items())):
        raise RuntimeError("JES recovery did not replay exactly through the incident")
    receipt = {"method": METHOD, "seed": seed, "validation": "saved_prefix_and_next_candidate",
               "replayed_without_DFN": SAVED, "additional_DFN_used": 0, "next_candidate": proposal,
               "recovery": diagnostics[-1], "manifest_sha256": run.digest(root / "manifest.json"),
               "runner_sha256": run.digest(Path(__file__).resolve()), "utc": run.now()}
    print(json.dumps(receipt), flush=True)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("seed", type=int)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--validate", action="store_true")
    mode.add_argument("--approve", action="store_true", help="Validate zero-cost replay, then admit JES to the queue")
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    if root.parent != run.RUNS.resolve():
        parser.error("Expected Experiment 02 formal run folder")
    sys.addaudithook(run.smoke.offline_only)
    adapter, diagnostics = repair_adapter()
    if args.validate or args.approve:
        receipt = validate(root, args.seed, adapter, diagnostics)
        if args.approve:
            run.write_new(root / READY, receipt)
    else:
        if not jes_ready(root):
            raise RuntimeError("JES recovery has not passed zero-cost replay")
        try:
            run.seed_run(root, METHOD, args.seed)
        except run.StopRequested:
            return 75
    return 0


if __name__ == "__main__":
    sys.exit(main())
