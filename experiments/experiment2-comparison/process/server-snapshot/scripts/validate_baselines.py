"""Experiment 02 pre-run validation; never dispatches a formal DFN run."""

import argparse
import json
import os
from pathlib import Path
import random
import sys
import time

import smoke
import numpy as np


CLASSICAL = ("NSGA-II", "SMPSO", "GDE3", "MOEA-D")
METHODS = (*CLASSICAL, "qLogEHVI", "qLogNEHVI", "JES-LB", "STAGE-BO", "MOBO-OSD")
SEED = 192583
N_INIT = 16
SCALE = np.asarray([0.1, 1.0])


class ValidationLedger(smoke.Ledger):
    def __init__(self, records, extra, output, physical, resume, fail_at):
        self.remaining = extra
        self.output = output
        self.physical = physical
        self.fail_at = fail_at
        self.saved = {}
        if resume:
            pending = self.output / "pending.json"
            for file in sorted(self.output.glob("eval-*.json")):
                self.saved[int(file.stem.split("-")[1])] = json.loads(file.read_text())
            if pending.exists():
                ticket = json.loads(pending.read_text())
                prior = self.saved.get(ticket["index"])
                if prior is None or prior["x"] != ticket["x"]:
                    raise ValueError("Unresolved evaluation; audit its DFN cost before resuming")
                pending.unlink()
            if set(self.saved) != set(range(1, len(self.saved) + 1)):
                raise ValueError("Evaluation journal has gaps")
        super().__init__(records, N_INIT + extra, self.evaluate_candidate)

    def evaluate_candidate(self, x):
        index = len(self.new_records) + 1
        target = self.output / f"eval-{index:03d}.json"
        if index in self.saved:
            record = self.saved[index]
            if not np.allclose(record["x"], x, rtol=0, atol=1e-12):
                raise ValueError(f"Replay proposal mismatch at {index}")
            return record

        pending = self.output / "pending.json"
        write_new(pending, {"index": index, "x": x.tolist()})
        if index == self.fail_at:
            record = {"objectives": None, "costs": {"solver_calls": 0},
                      "failure": "injected test failure"}
        elif self.physical:
            record = smoke.run_dfn_worker(x)
        else:
            record = {**smoke.toy(x), "costs": {"solver_calls": 0}}
        record["x"] = x.tolist()
        write_new(target, record)
        if self.physical and record["costs"]["solver_calls"] != 3:
            raise ValueError("Incomplete DFN cost; run stopped without optimizer feedback")
        pending.unlink()
        return record


def write_new(path, data):
    file = path.with_suffix(".tmp")
    with file.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    if path.exists():
        raise FileExistsError(path)
    file.rename(path)


def metrics_for(ledger):
    hv_values = np.array([0.0] + [
        smoke.metrics.hv([r["objectives"] for r in ledger.history[:i]])
        for i in range(1, len(ledger.history) + 1)
    ])
    if (np.diff(hv_values) < -1e-12).any():
        raise ValueError("Cumulative hypervolume decreased")
    all_records = list(ledger.initial.values()) + ledger.new_records
    objectives = np.array([r["objectives"] for r in all_records])
    normalized = objectives / SCALE
    index = int(np.argmin(normalized.max(axis=1) + .05 * normalized.sum(axis=1)))
    representative = all_records[index]
    return {
        "final_HV": float(hv_values[-1]),
        "HV_AUC": float(hv_values[:-1].mean()),
        "early_HV_AUC_48_to_78": float(hv_values[16:26].mean()) if len(hv_values) > 26 else None,
        "voltage_RMSE_mV": representative["objectives"][0] * 1000,
        "temperature_RMSE_K": representative["objectives"][1],
        "voltage_MAE_mV": representative.get("voltage_mae"),
        "temperature_MAE_K": representative.get("temperature_mae"),
        "IGD_plus": None,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("method", choices=METHODS)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--extra", type=int, default=50)
    parser.add_argument("--dfn", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--fail-at", type=int, default=0)
    args = parser.parse_args()
    if not 1 <= args.extra <= (10 if args.dfn else 50):
        parser.error("Validation run only: at most 10 real DFN candidates or 50 toy candidates")
    if args.fail_at and (args.dfn or not 1 <= args.fail_at <= args.extra):
        parser.error("Failure injection is only for a toy validation at an index in the budget")
    output = args.output.resolve()
    base = (smoke.EXPERIMENT / "raw/extended-validation").resolve()
    if not output.is_relative_to(base) or output == base:
        parser.error(f"Output must be a fresh run below {base}")
    sys.addaudithook(smoke.offline_only)
    output.mkdir(parents=True, exist_ok=args.resume)
    if (output / "summary.json").exists():
        parser.error("Validation already complete")
    start = time.perf_counter()
    data = json.loads((smoke.EXPERIMENT / "analysis/formal-preflight.json").read_text())
    initial = next(row["records"] for row in data["initialization"] if row["seed"] == SEED)
    initial_x = np.asarray([r["x"] for r in initial])
    if initial_x.shape != (N_INIT, 6):
        raise ValueError("Expected the frozen 16-point initialization")
    if not args.dfn:
        initial = [{"x": row.tolist(), **smoke.toy(row)} for row in initial_x]
    meta = {"method": args.method, "seed": SEED, "physical": args.dfn, "extra": args.extra,
            "source": data["source"], "data": data["data"], "initial_count": N_INIT}
    if args.resume:
        if json.loads((output / "meta.json").read_text()) != meta:
            raise ValueError("Validation configuration differs from journal")
    else:
        write_new(output / "meta.json", meta)
    smoke.N_INIT, smoke.SEED, smoke.points = N_INIT, SEED, lambda: initial_x
    random.seed(SEED)
    np.random.seed(SEED)
    ledger = ValidationLedger(initial, args.extra, output, args.dfn, args.resume, args.fail_at)
    if args.method in CLASSICAL[:3]:
        details = smoke.run_classical(args.method, ledger)
    elif args.method == "MOEA-D":
        from validated_acquisitions import moead
        details = moead(ledger)
    else:
        import torch
        from validated_acquisitions import ADAPTERS
        torch.manual_seed(SEED)
        torch.set_num_threads(1)
        details = ADAPTERS[args.method](ledger)

    if len(ledger.history) != N_INIT + args.extra or len(ledger.new_records) != args.extra:
        raise ValueError("Evaluation budget was not consumed exactly")
    if args.dfn and sum(row["costs"]["solver_calls"] for row in ledger.new_records) != 3 * args.extra:
        raise ValueError("DFN calls disagree with the candidate ledger")
    result = {**meta, "status": "pass", "settings": details,
              "simulated_budget": 3 * len(ledger.history),
              "new_DFN_calls": sum(row["costs"]["solver_calls"] for row in ledger.new_records),
              "replayed_candidates": len(ledger.saved),
              "seconds": round(time.perf_counter() - start, 3),
              "metrics": metrics_for(ledger)}
    write_new(output / "summary.json", result)
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
