"""Verify data and the original schematic, then regenerate the quantitative figures and tables."""
import hashlib, subprocess, sys
from plot_style import INPUTS, ROOT, FIGURES, data_file

FRAMEWORK_HASH = "30ecb74ed3172e57c1d9602ab3003b4a94588479e099c46fbd1c3f2d222442ab"

def verify():
    for name, item in INPUTS.items():
        # Git may check out text files using CRLF on Windows.
        raw = data_file(name).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(raw).hexdigest() != item["sha256"]:
            raise ValueError(f"Input digest mismatch for {name}")
    print(f"{len(INPUTS)} input files checked")

    if hashlib.sha256((FIGURES/"framework.pdf").read_bytes()).hexdigest() != FRAMEWORK_HASH:
        raise ValueError("The original framework file has changed.")

if __name__ == "__main__":
    verify()
    for script in ("build_tables", "plot_optimizers", "plot_ablation", "plot_backend"):
        subprocess.run([sys.executable, str(ROOT / "scripts" / (script + ".py"))], check=True)
    # Matplotlib writes spaces before path line breaks in SVG files.
    for stem in ("optimizer_comparison", "ablation_six_metrics", "A11_radar", "A11_route_comparison_heatmap"):
        svg = FIGURES / (stem + ".svg")
        lines = svg.read_bytes().splitlines()
        svg.write_bytes(b"\n".join(line.rstrip() for line in lines) + b"\n")
    print("Rebuilt Tables 3-7 and Figures 2-5. Figure 1 preserved.")
