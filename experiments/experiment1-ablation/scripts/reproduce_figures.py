"""Replot archived ablation outputs without importing the solver or an API client."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = args.output_dir.resolve()
    if output.exists():
        parser.error("Choose a new output directory to preserve archived results.")
    output.mkdir(parents=True)
    subprocess.run([
        sys.executable, "-X", "utf8", str(root / "scripts/execution/plot.py"),
        str(root / "data/original-30-seeds/summary.json"),
        str(output / "original-30-seeds"),
    ], check=True)
    subprocess.run([
        sys.executable, "-X", "utf8", str(root / "scripts/plot_ablation.py"),
        "--source", str(root / "inputs/ablation_results.docx"),
        "--output", str(output / "selected-12-seeds"),
    ], check=True)


if __name__ == "__main__":
    main()
