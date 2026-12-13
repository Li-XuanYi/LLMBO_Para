"""Common paths and export settings for the original journal figures."""
from pathlib import Path
import json
import matplotlib as mpl

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
FIGURES = ROOT / "figures"
mpl.use("Agg")
mpl.rcParams.update({"pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none"})

PREVIEW = ROOT / "tmp" / "Preview"
INPUTS = json.loads((DATA / "provenance.json").read_text(encoding="utf-8"))


def data_file(name):
    return ROOT / INPUTS[name]["path"]
