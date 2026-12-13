# Energy manuscript

**LLM-guided multiobjective Bayesian optimization for joint identification of electrochemical and thermal parameters in lithium-ion batteries**

Tao Kuang, Xuanyi Li, Bingchuan Wang

[Read the paper](main.pdf) · [LaTeX source](main.tex) · [Highlights](highlights.tex) · [Separate prompt templates](supplementary_prompts.tex)

The manuscript contains the nomenclature, Sections 1–5, five figures, seven tables and 35 references. The prompt templates are a separate submission file. The study uses synthetic observations from the same coupled model used for identification. It does not establish unique parameter recovery or validation on an experimental cell.

## Build the manuscript

Run these commands in `paper_energy` with a full TeX Live installation on the path. The build uses latexmk, pdfLaTeX, BibTeX, elsarticle, newtx, algorithm2e, stfloats and flushend.

```powershell
.\build.ps1
```

The script uses the figures and tables already in the repository. It writes the paper to `main.pdf` and keeps auxiliary files under `tmp/build`. Run `.\build.ps1 -Clean` to clean the auxiliary files.

## Reproduce the figures and tables

The optimizer comparison and ablation study use the same 12 paired runs. The six language models are compared over three runs each. The radar plots and heatmap use per-metric scaling across those six models.

To regenerate Figures 2–5 and Tables 3–7, install the packages in `requirements.txt` and use Times New Roman for the original typography. Figure 1 is the supplied framework image. The following workflow checks the input hashes and recomputes results from the archived evaluations without contacting model providers.

```powershell
python scripts/rebuild.py
.\build.ps1
python scripts/check_results.py
```

[The data manifest](data/provenance.json) lists each input path relative to this directory. CSV hashes use LF line endings. The checks cover hypervolume trajectories, IGD+, parameter recovery, thermal sensitivity, prediction errors and the figures embedded in the paper. Preview images are written to `tmp/Preview`.

The source files under `sections/`, the tables under `sections/generated/` and the PDFs directly under `figures/` are used by `main.tex`. Earlier audits, review notes and exploratory results remain in their original locations for provenance.
