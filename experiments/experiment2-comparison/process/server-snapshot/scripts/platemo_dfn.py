"""Evaluate a single paid-in-budget candidate from the Octave bridge."""
import argparse
import sys
from pathlib import Path

import smoke
from validate_baselines import write_new
import numpy as np


def main():
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    p.add_argument("index", type=int)
    p.add_argument("x", type=float, nargs=6)
    a = p.parse_args()
    x = np.array(a.x)
    output = a.output.resolve()
    if (not output.is_relative_to(smoke.EXPERIMENT / "raw/extended-validation")
            or not 1 <= a.index <= 10 or not np.isfinite(x).all()
            or (x < 0).any() or (x > 1).any()):
        p.error("Invalid validation ticket")
    sys.addaudithook(smoke.offline_only)
    journal = output / f"eval-{a.index:03d}.json"
    if journal.exists():
        raise FileExistsError(journal)
    pending = output / "pending.json"
    write_new(pending, {"index": a.index, "x": a.x})
    record = smoke.run_dfn_worker(x)
    write_new(journal, record)
    if record["costs"]["solver_calls"] != 3 or record["objectives"] is None:
        raise ValueError("Incomplete DFN evaluation; no feedback delivered")
    pending.unlink()
    print("%.17g %.17g" % (record["objectives"][0] / .1, record["objectives"][1]))


if __name__ == "__main__":
    main()
