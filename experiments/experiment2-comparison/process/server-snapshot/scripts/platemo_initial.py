"""Export the frozen baseline initialization for the Octave bridge."""
import csv
import json
from pathlib import Path
import sys


root = Path(__file__).resolve().parents[1]
source = json.loads((root / "analysis/formal-preflight.json").read_text(encoding="utf-8"))
records = next(row["records"] for row in source["initialization"] if row["seed"] == 192583)
assert len(records) == 16
with (Path(sys.argv[1]) / "initial.csv").open("x", newline="", encoding="ascii") as stream:
    writer = csv.writer(stream)
    writer.writerows([*row["x"], row["objectives"][0] / .1, row["objectives"][1]]
                     for row in records)
