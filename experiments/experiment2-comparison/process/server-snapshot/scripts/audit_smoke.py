"""Read-only checks and metrics for completed DFN smoke runs."""
import csv
import json
import math
from pathlib import Path
import sys

from smoke import METHODS, N_INIT, SEED

RUN = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RUN.parents[1] / "tools/formal20261120"))
from metrics import distance, front, hv, hv_independent, scalar, step_auc, step_value


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def measure(records, reference):
    cost = [0]
    quality = [0.]
    for i, row in enumerate(records):
        cost.append(cost[-1] + row["costs"]["solver_calls"])
        objectives = [r["objectives"] for r in records[:i+1] if r["objectives"] is not None]
        quality.append(hv(objectives))
        assert abs(quality[-1] - hv_independent(objectives)) < 1e-12
        assert quality[-1] >= quality[-2] - 1e-12
    valid = [r for r in records if r["objectives"] is not None]
    representative = min(valid, key=lambda r: (scalar(r["objectives"]), r["x"], r["evaluation_id"]))
    uv, tk = representative["objectives"]
    assert representative["voltage_mae"] <= 1000 * uv + 1e-10
    assert representative["temperature_mae"] <= tk + 1e-10
    return {
        "final_hv_at_30_calls": quality[-1],
        "full_budget_hv_auc_0_30": step_auc(cost, quality, 0, 30),
        "early10_hv_auc": None,
        "igd_plus_smoke_reference": distance(front([r["objectives"] for r in valid]),
                                             reference, plus=True),
        "voltage_rmse_mV": 1000 * uv, "temperature_rmse_K": tk,
        "voltage_mae_mV": representative["voltage_mae"],
        "temperature_mae_K": representative["temperature_mae"],
    }


def main():
    init = read(RUN / "raw/smoke/physical-init.json")
    assert init["status"] == "pass" and init["DFN_calls"] == 3 * N_INIT
    files = {}
    for method in METHODS:
        for path in sorted((RUN / "raw/smoke").glob(f"dfn-{method}*.json")):
            files.setdefault(method, []).append((path, read(path)))
    passed = {m: next((r for _, r in runs if r["status"] == "pass"), None)
              for m, runs in files.items()}
    reference = front(r["objectives"] for p in passed.values() if p is not None
                      for r in [*init["records"], *p["new_records"]])

    report = {}
    for method in METHODS:
        runs = files.get(method, ())
        result = passed.get(method)
        if result is None:
            report[method] = {"status": "blocked" if not runs else "failed",
                              "error": (runs[-1][1].get("error") or "").splitlines()[-1] if runs else None}
            continue
        assert result["new_DFN_calls"] == 6 and result["api_requests"] == 0
        assert len(result["new_records"]) == 2
        assert [r["x"] for r in result["new_records"]] == result["proposals"]
        for i, row in enumerate(result["new_records"]):
            assert row["rates"] == ["0.5C", "1C", "2C"] and row["costs"]["solver_calls"] == 3
            assert row["objectives"] == result["history"][N_INIT + i]["objectives"]
        report[method] = {"status": "pass", "seconds": result["seconds"],
                          "new_DFN_calls": result["new_DFN_calls"], **result["details"],
                          **measure([*init["records"], *result["new_records"]], reference)}

    doc_rows = list(csv.DictReader((RUN / "inputs/source_values.csv").open(encoding="utf-8-sig")))
    seeds = read(RUN / "config/selected_12_seeds.json")["order"]
    assert list(dict.fromkeys(int(r["seed"]) for r in doc_rows)) == seeds and len(doc_rows) == 384
    # AUC endpoints for the archive are the left-endpoint checkpoints of ten 3-call steps.
    grid = list(range(0, 199, 3))
    monotone = [b / 198 for b in grid]
    assert math.isclose(step_auc(grid, monotone, 48, 78), sum(
        step_value(grid, monotone, b) for b in range(48, 78, 3)) / 10)

    payload = {"seed": SEED, "selected_formal_seeds": seeds,
               "shared_initial_rate_solves": init["DFN_calls"],
               "measured_new_DFN_calls_on_passed_runs": sum(
                   r.get("new_DFN_calls", 0) for r in report.values()),
               "methods": report, "smoke_reference": reference}
    with (RUN / "analysis/smoke-summary.json").open("x", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    for method, result in report.items():
        print(method, result["status"], result.get("seconds"), result.get("error"))


if __name__ == "__main__":
    main()
