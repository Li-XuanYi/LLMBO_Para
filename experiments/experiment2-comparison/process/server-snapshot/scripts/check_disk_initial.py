"""Check the covariance DISK actually constructs from each starting archive."""
import json
from pathlib import Path

import numpy as np
from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting


root = Path(__file__).resolve().parents[1]
data = json.loads((root / "analysis/formal-preflight.json").read_text(encoding="utf-8"))
out = []
for group in data["initialization"]:
    records = group["records"]
    x = np.array([r["x"] for r in records])
    y = np.array([r["objectives"] for r in records])
    fronts = NonDominatedSorting().do(y)
    indices = fronts[0] if len(fronts[0]) > 1 else np.concatenate(fronts[:2])
    covariance = np.cov(x[indices].T)
    out.append({"seed": group["seed"], "front_size": len(fronts[0]),
                "distribution_points": len(indices),
                "covariance_rank": int(np.linalg.matrix_rank(covariance)),
                "usable_in_unregularized_DISK": bool(np.linalg.matrix_rank(covariance) == x.shape[1])})
print(json.dumps(out, indent=2))
