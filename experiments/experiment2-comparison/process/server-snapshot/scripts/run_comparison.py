"""Run the Experiment 02 main panel, one method and seed at a time."""
import argparse
import csv
from datetime import datetime, timezone
import fcntl
import json
import math
import os
from pathlib import Path
import random
import select
import subprocess
import sys
import time
from contextlib import redirect_stdout

import numpy as np
import smoke
from preflight import COLUMNS, RATES, csv_rows, digest, read
from validate_baselines import CLASSICAL, ValidationLedger, write_new

EXPERIMENT = smoke.EXPERIMENT
PREFLIGHT = EXPERIMENT / "analysis/formal-preflight.json"
ORIGINAL = EXPERIMENT.parent / "01_ablation/analysis/original_30_seeds"
RUNS = EXPERIMENT / "raw/formal-comparison"
PLAN = ("NSGA-II", "SMPSO", "GDE3", "MOEA-D", "qLogEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD")
ARMS = {"A00": "BO", "A11": "Full framework"}
N_INIT, EXTRA = 16, 50
BUDGET, EARLY = 198, (48, 78)
SCALE = np.asarray(smoke.metrics.REFERENCE)


class StopRequested(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def snapshot(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def input_manifest():
    data = read(PREFLIGHT)
    seeds = read(smoke.ARCHIVE / "selected_12_seeds.json")["order"]
    if (len(set(seeds)) != 12 or seeds != data["seed_order"]
            or [p["seed"] for p in data["initialization"]] != seeds
            or data["formal_DFN_budget_including_initialization"] != BUDGET
            or data["additional_DFN_budget_per_run"] != 3 * EXTRA
            or data["source"] != read(smoke.ARCHIVE / "protocol.json")["source_fingerprint"]):
        raise ValueError("Frozen inputs do not match the formal design")
    for pool in data["initialization"]:
        records = pool["records"]
        if pool["initial_cost"] != 48 or len(records) != N_INIT:
            raise ValueError("Incomplete archived initialization")
        for row in records:
            verify_record(row)
    inputs = [PREFLIGHT, smoke.ARCHIVE / "selected_12_seeds.json",
              smoke.ARCHIVE / "base-config.json", smoke.ARCHIVE / "protocol.json",
              ORIGINAL / "candidate_trajectories.csv", ORIGINAL / "per_seed_metrics.csv",
              Path(__file__), Path(smoke.__file__), Path(smoke.metrics.__file__)]
    inputs.extend(Path(__file__).with_name(name) for name in (
        "preflight.py", "validate_baselines.py", "validated_acquisitions.py"))
    manifest = {"method_order": list(PLAN), "seed_order": seeds, "rates": RATES,
                "window_s": 60, "budget_DFN": BUDGET, "HV_reference_V_K": SCALE.tolist(),
                "early_AUC_DFN": list(EARLY), "sha256": {str(p): digest(p) for p in inputs}}
    return data, manifest


def verify_record(row):
    x, objectives = np.asarray(row["x"]), np.asarray(row["objectives"], dtype=float)
    if (x.shape != (6,) or not np.isfinite(x).all() or (x < 0).any() or (x > 1).any()
            or objectives.shape != (2,) or not np.isfinite(objectives).all()
            or (objectives < 0).any() or row["rates"] != RATES
            or row["costs"]["solver_calls"] != 3):
        raise ValueError("Invalid candidate, objective pair or DFN accounting")
    for name, error in zip(("voltage", "temperature"), objectives * [1000, 1], strict=True):
        if not 0 <= row[f"{name}_mae"] <= error + 1e-10:
            raise ValueError(f"Invalid {name} MAE")


class DFN:
    """Keep the evaluator interpreter alive; build a fresh simulator per candidate."""
    def __init__(self, directory):
        self.directory = directory
        self.process = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.process:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process.stdout.close()

    def __call__(self, x):
        if self.process is None:
            command = [str(smoke.ROOT / "env/bin/python"), "-B", str(__file__), "--worker"]
            with (self.directory / "dfn.log").open("ab") as log:
                self.process = subprocess.Popen(command, stdin=subprocess.PIPE,
                                                stdout=subprocess.PIPE, stderr=log, text=True)
        process = self.process
        process.stdin.write(json.dumps(x.tolist()) + "\n")
        process.stdin.flush()
        if not select.select([process.stdout], [], [], 180)[0]:
            raise TimeoutError("DFN worker did not return within 180 seconds; audit pending cost")
        line = process.stdout.readline()
        if not line:
            raise RuntimeError("DFN worker exited; see dfn.log and pending.json")
        return json.loads(line)


class FormalLedger(ValidationLedger):
    def __init__(self, initial, output, resume, dfn, stop_file):
        self.dfn, self.stop_file = dfn, stop_file
        super().__init__(initial, EXTRA, output, True, resume, 0)
        for record in self.saved.values():
            verify_record(record)

    def evaluate_candidate(self, x):
        if self.stop_file.exists():
            raise StopRequested("STOP file present")
        index = len(self.new_records) + 1
        if index in self.saved:
            return super().evaluate_candidate(x)
        pending = self.output / "pending.json"
        write_new(pending, {"index": index, "x": x.tolist(), "utc": now()})
        record = self.dfn(x)
        record["x"] = x.tolist()
        write_new(self.output / f"eval-{index:03d}.json", record)
        verify_record(record)
        pending.unlink()
        return record


def scores(records):
    from pymoo.indicators.hv import HV

    if len(records) != N_INIT + EXTRA or sum(r["costs"]["solver_calls"] for r in records) != BUDGET:
        raise ValueError("The formal budget was not consumed exactly")
    for row in records:
        verify_record(row)
    points = [r["objectives"] for r in records]
    xs = list(range(0, BUDGET + 1, 3))
    hvs = [smoke.metrics.hv(points[:i]) for i in range(len(xs))]
    independent = float(HV(ref_point=np.ones(2))(np.asarray(points) / SCALE))
    if abs(independent - hvs[-1]) > 1e-10 or np.any(np.diff(hvs) < -1e-12):
        raise ValueError("Independent HV or monotonicity check failed")
    positions = {id(row["parameters"]): row["x"] for row in records}
    rep = smoke.metrics.representative(records, lambda parameters: positions[id(parameters)])
    return {"final_hv": hvs[-1], "full_budget_hv_auc": smoke.metrics.step_auc(xs, hvs, 0, BUDGET),
            "early10_hv_auc": smoke.metrics.step_auc(xs, hvs, *EARLY),
            "voltage_rmse_mV": rep["objectives"][0] * 1000,
            "temperature_rmse_K": rep["objectives"][1],
            "voltage_mae_mV": rep["voltage_mae"], "temperature_mae_K": rep["temperature_mae"],
            "representative_id": rep["evaluation_id"],
            "front": smoke.metrics.front(points), "HV_by_DFN": dict(zip(xs, hvs))}


def seed_run(root, method, seed):
    data = read(PREFLIGHT)
    initial = next(p["records"] for p in data["initialization"] if p["seed"] == seed)
    if method not in PLAN or seed not in data["seed_order"]:
        raise ValueError("Unknown method or seed")
    output = root / method / f"s{seed}"
    output.mkdir(parents=True, exist_ok=True)
    inputs = root / "manifest.json"
    meta = {"seed": seed, "method": method, "manifest_sha256": digest(inputs)}
    meta_path = output / "meta.json"
    resume = meta_path.exists()
    if resume:
        if read(meta_path) != meta:
            raise ValueError("Journal belongs to a different protocol")
    else:
        write_new(meta_path, meta)
    if (output / "summary.json").exists():
        raise ValueError("Seed already completed")
    random.seed(seed)
    np.random.seed(seed)
    initial_x = np.asarray([row["x"] for row in initial])
    smoke.SEED, smoke.N_INIT, smoke.points = seed, N_INIT, lambda: initial_x
    start = time.monotonic()
    with DFN(output) as worker:
        ledger = FormalLedger(initial, output, resume, worker, root / "STOP")
        if method in CLASSICAL[:3]:
            settings = smoke.run_classical(method, ledger)
        elif method == "MOEA-D":
            from validated_acquisitions import moead
            settings = moead(ledger)
        else:
            import torch
            from validated_acquisitions import ADAPTERS
            torch.manual_seed(seed)
            torch.set_num_threads(1)
            settings = ADAPTERS[method](ledger)
    if len(ledger.saved) > len(ledger.new_records) or len(ledger.history) != N_INIT + EXTRA:
        raise ValueError("Incomplete optimizer history")
    initial_by_x = {tuple(row["x"]): row for row in initial}
    records = [initial_by_x[tuple(h["x"])] for h in ledger.history[:N_INIT]] + ledger.new_records
    result = {**meta, "status": "complete", "settings": settings, "new_DFN_accounted": 3 * EXTRA,
              "replayed_candidates": len(ledger.saved), "attempt_seconds": time.monotonic() - start,
              "fresh_DFN_this_attempt": 3 * (EXTRA - len(ledger.saved)), "API_requests": 0,
              "metrics": scores(records)}
    write_new(output / "summary.json", result)


def historical(seeds):
    traces = {(s, a): [] for s in seeds for a in ARMS}
    for row in csv_rows(ORIGINAL / "candidate_trajectories.csv"):
        key = int(row["seed"]), row["arm"]
        if key in traces and int(row["cumulative_DFN"]) <= BUDGET:
            traces[key].append(row)
    rows = {}
    for row in csv_rows(ORIGINAL / "per_seed_metrics.csv"):
        seed, arm = int(row["seed"]), row["arm"]
        if (seed, arm) not in traces:
            continue
        history = traces[seed, arm]
        xs = [0] + [int(r["cumulative_DFN"]) for r in history]
        hvs = [0.] + [float(r["HV"]) for r in history]
        front = smoke.metrics.front([(float(r["candidate_U_RMSE_V"]), float(r["candidate_T_RMSE_K"]))
                                     for r in history if r["valid"] == "True"])
        values = {key: float(row[col]) for key, col in COLUMNS.items() if key != "igd_plus"}
        if (not front or abs(values["final_hv"] - smoke.metrics.hv(front)) > 1e-12
                or abs(values["full_budget_hv_auc"] - smoke.metrics.step_auc(xs, hvs, 0, BUDGET)) > 1e-12
                or abs(values["early10_hv_auc"] - smoke.metrics.step_auc(xs, hvs, *EARLY)) > 1e-12):
            raise ValueError(f"Original archive mismatch: {seed}, {arm}")
        rows[seed, arm] = {"seed": seed, "method": ARMS[arm], "source": f"Experiment 01 archive {arm}",
                           **values, "front": front}
    if rows.keys() != traces.keys():
        raise ValueError("Original comparison panel is incomplete")
    return list(rows.values())


def publish(root, rows, methods_done, seeds):
    final = methods_done == list(PLAN)
    reference = smoke.metrics.front([p for r in rows for p in r["front"]]) if final else []
    table = []
    for row in rows:
        table.append({k: row[k] for k in ("seed", "method", "source", *COLUMNS)
                      if k != "igd_plus"} | {
                          "igd_plus": smoke.metrics.distance(row["front"], reference, plus=True)})
    output = root / ("comparison-final.csv" if final else "comparison-progress.csv")
    temporary = output.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["seed", "method", "source", *COLUMNS])
        writer.writeheader()
        writer.writerows(table)
    os.replace(temporary, output)
    if final:
        snapshot(root / "igd-plus-reference.json", {"reference": reference, "seed_order": seeds,
                 "methods": [*ARMS.values(), *PLAN], "budget_DFN": BUDGET,
                 "normalization_V_K": SCALE.tolist(), "historical_source": str(ORIGINAL)})


def completed_result(path, root, method, seed):
    result = read(path)
    metrics = result["metrics"]
    if (result["status"] != "complete" or result["seed"] != seed or result["method"] != method
            or result["manifest_sha256"] != digest(root / "manifest.json")
            or result["new_DFN_accounted"] != 150 or result["API_requests"] != 0
            or (path.parent / "pending.json").exists()
            or len(list(path.parent.glob("eval-*.json"))) != EXTRA
            or not all(math.isfinite(metrics[k]) for k in COLUMNS if k != "igd_plus")):
        raise ValueError(f"Completed checkpoint failed audit: {path}")
    return {"seed": seed, "method": method, "source": "Experiment 02 formal DFN", **metrics}


def campaign(root, osd_python):
    data, manifest = input_manifest()
    seeds = data["seed_order"]
    rows = historical(seeds)
    manifest["python"] = str(Path(sys.executable).resolve())
    manifest["osd_python"] = str(osd_python.resolve(strict=True))
    root.mkdir(parents=True, exist_ok=True)
    with (RUNS / "coordinator.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest_path = root / "manifest.json"
        if manifest_path.exists():
            if read(manifest_path) != manifest:
                raise ValueError("Campaign manifest differs; refusing to mix runs")
        else:
            write_new(manifest_path, manifest)
        methods_done, current_method, current_seed, completed = [], None, None, 0

        def status(state, **details):
            snapshot(root / "status.json", {"status": state, "utc": now(), "pid": os.getpid(),
                     "method": current_method, "seed": current_seed, "completed_methods": methods_done,
                     "completed_seeds_this_method": completed, "total_seeds_this_method": len(seeds),
                     **details})

        try:
            for current_method in PLAN:
                completed = 0
                current_seed = None
                for current_seed in seeds:
                    if (root / "STOP").exists():
                        raise StopRequested("STOP file present")
                    run = root / current_method / f"s{current_seed}"
                    summary = run / "summary.json"
                    if not summary.exists():
                        run.mkdir(parents=True, exist_ok=True)
                        status("running")
                        interpreter = osd_python if current_method == "MOBO-OSD" else sys.executable
                        command = [str(interpreter), "-B", str(__file__), "--seed", str(current_seed),
                                   "--method", current_method, "--output", str(root)]
                        with (run / "optimizer.log").open("ab") as log:
                            log.write(f"\n[{now()}] {current_method} seed {current_seed}\n".encode())
                            log.flush()
                            execution = subprocess.run(command, stdout=log, stderr=log)
                        if execution.returncode == 75:
                            raise StopRequested("Stopped at candidate boundary")
                        if execution.returncode:
                            raise RuntimeError(f"Seed exit {execution.returncode}; see {run}/optimizer.log")
                    rows.append(completed_result(summary, root, current_method, current_seed))
                    completed += 1
                    print(f"{now()} {current_method} {completed}/{len(seeds)}: {current_seed}", flush=True)
                    status("running")
                methods_done.append(current_method)
                publish(root, rows, methods_done, seeds)
            status("completed")
        except StopRequested as exc:
            status("paused", reason=str(exc))
            return 75
        except Exception as exc:
            status("error", reason=str(exc))
            raise
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--method", choices=PLAN)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--osd-python", type=Path)
    args = parser.parse_args()
    sys.addaudithook(smoke.offline_only)
    if args.worker:
        for line in sys.stdin:
            with redirect_stdout(sys.stderr):
                records, _ = smoke.battery([json.loads(line)], 3)
            print(json.dumps(records[0], allow_nan=False), flush=True)
        return 0
    if args.check:
        data, manifest = input_manifest()
        print(json.dumps({"methods": manifest["method_order"], "seeds": data["seed_order"],
                          "original_rows_checked": len(historical(data["seed_order"]))}))
        return 0
    if args.output is None:
        parser.error("--output is required")
    root = args.output.resolve()
    if root.parent != RUNS.resolve():
        parser.error("Output must be a direct child of the Experiment 02 formal directory")
    if args.seed is not None:
        try:
            seed_run(root, args.method, args.seed)
        except StopRequested:
            return 75
        return 0
    if args.osd_python is None:
        parser.error("--osd-python is required")
    return campaign(root, args.osd_python)


if __name__ == "__main__":
    sys.exit(main())
