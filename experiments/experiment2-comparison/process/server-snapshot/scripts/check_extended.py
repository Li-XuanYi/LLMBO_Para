"""Fail closed on a mismatch between the validation ledger and reported results."""
import argparse
import json
from pathlib import Path

import numpy as np
from pymoo.indicators.hv import HV


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def audit(root, run):
    records = [read(path) for path in sorted(run.glob("eval-*.json"))]
    pending = (run / "pending.json").exists()
    if (run / "summary.json").exists():
        info = read(run / "summary.json")
        assert not pending and len(records) == info["extra"]
        if info["physical"]:
            x = np.asarray([r["x"] for r in records])
            y = np.asarray([r["objectives"] for r in records])
            data = read(root / "analysis/formal-preflight.json")
            initial = next(d for d in data["initialization"] if d["seed"] == info["seed"])
            first = np.array([r["objectives"] for r in initial["records"]])
            hv = HV(ref_point=np.ones(2))(np.vstack((first, y)) / [.1, 1.])
            assert np.isclose(info["metrics"]["final_HV"], hv, atol=1e-10, rtol=0)
            assert np.isfinite(x).all() and np.all((0 <= x) & (x <= 1))
            assert all(r["rates"] == ["0.5C", "1C", "2C"] for r in records)
            assert info["new_DFN_calls"] == 3 * len(records)
            for row in records:
                v, t = row["objectives"]
                assert 0 <= row["voltage_mae"] <= 1000 * v + 1e-10
                assert 0 <= row["temperature_mae"] <= t + 1e-10
        return dict(status="pass", **{k: info[k] for k in (
            "method", "new_DFN_calls", "simulated_budget", "settings", "seconds", "metrics")})
    trajectory = run / "trajectory.csv"
    if trajectory.exists():
        history = np.loadtxt(trajectory, delimiter=",", ndmin=2)
        batches = np.loadtxt(run / "batches.csv", delimiter=",", ndmin=1, dtype=int).ravel()
        init = np.loadtxt(run / "initial.csv", delimiter=",", ndmin=2)
        assert not pending and batches[0] == 16 and len(history) == batches.sum()
        assert np.isfinite(history).all() and (history[:,6:] >= 0).all()
        assert np.allclose(history[:16, :6], init[:, :6], rtol=0, atol=1e-12)
        details = {}
        if records:
            assert len(history) == 16 + len(records)
            assert np.allclose(history[:16], init, rtol=0, atol=1e-12)
            for manual, actual in zip(history[16:], records):
                assert actual["costs"]["solver_calls"] == 3
                assert actual["rates"] == ["0.5C", "1C", "2C"]
                assert np.allclose(manual[:6], actual["x"], rtol=0, atol=1e-12)
                assert np.allclose(manual[6:], np.divide(actual["objectives"], [.1, 1.]),
                                   rtol=0, atol=1e-12)
            data = read(root / "analysis/formal-preflight.json")
            initial_records = next(d["records"] for d in data["initialization"] if d["seed"] == 192583)
            objectives = history[:, 6:]
            score = .5 * objectives.max(axis=1) + .025 * objectives.sum(axis=1)
            combined = initial_records + records
            rep_index = min(range(len(score)), key=lambda i: (
                score[i], tuple(combined[i]["x"]), combined[i]["evaluation_id"]))
            rep = combined[rep_index]
            indicator = HV(ref_point=np.ones(2))
            hv = [0.0] + [float(indicator(objectives[:i])) for i in range(1, len(history) + 1)]
            assert (np.diff(hv) >= -1e-12).all()
            details["metrics"] = {
                "final_HV": hv[-1],
                "HV_AUC": float(np.mean(hv[:-1])),
                "early_HV_AUC_48_to_78": float(np.mean(hv[16:26])) if len(hv) > 26 else None,
                "voltage_RMSE_mV": 1000 * rep["objectives"][0],
                "temperature_RMSE_K": rep["objectives"][1],
                "voltage_MAE_mV": rep["voltage_mae"],
                "temperature_MAE_K": rep["temperature_mae"],
                "IGD_plus": None,
            }
        return dict(status="pass", simulated_budget=3 * len(history),
                    new_DFN_calls=3 * len(records), evaluation_batch_sizes=batches.tolist(),
                    final_HV=float(HV(ref_point=np.ones(2))(history[:,6:])), **details)
    return dict(status="no_completion_record", completed_journals=len(records), pending=pending)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("labels", nargs="+")
    a = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    report = {label: audit(root, root / "raw/extended-validation" / label) for label in a.labels}
    print(json.dumps(report, indent=2, allow_nan=False))
