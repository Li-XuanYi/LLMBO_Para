# Energy manuscript project

English manuscript reformatted for Energy submission review on December 16, 2026.

**Title:** LLM-informed multiobjective Bayesian optimization for electrochemical-thermal parameter identification of lithium-ion batteries

**Author line:** `Author 1`, `Author 2`, and `Author 3` remain as placeholders for the supervisor review copy. Final names, affiliations, corresponding-author details, and author contributions must be confirmed before submission.

## Read the draft

Open `main.pdf` for the latest compiled draft. The manuscript includes the abstract, nomenclature, Sections 1--5, and a verified 35-entry bibliography. Appendix A source material remains archived in the project but is not compiled into this manuscript. The full Chinese review translation is in the parent `paper_energy` directory; submission metadata still needing confirmation is listed in `submission_readiness.md`.

The December 6 revision retains the author's supplied Conclusion, revises literature support and citation placement in Sections 1--4, and reconstructs Appendix A from the frozen implementation. Existing equations, experimental tables, figures, result values, and run cohorts are preserved. The scientific source is the electrochemical-thermal LLMBO-MO method, specifically LGBO-v2, together with the frozen f1101 worker.

## Directory layout

```text
paper_energy/
  main.tex                         Main manuscript and author list
  main.pdf                         Compiled manuscript
  build.ps1                        Build with the recorded local TeX Live
  highlights.txt                   Separate Energy Highlights file
  Energy_LaTeX_Source.zip          Flat source archive for Editorial Manager
  submission_readiness.md           Remaining author-confirmation items
  sections/
    abstract.tex
    01_introduction.tex
    02_model_problem.tex
    03_proposed_method.tex
    04_experiments.tex
    04_experimental_setup_zh.md       Chinese review translation
    04_author_checks.md                Outstanding data and author confirmations
  figures/
    framework.pdf                  New vector Figure 1
    framework_preview.png          Stable rendered preview
    source/framework.tex           Editable TikZ source
    selected_results/exp1/         Exact selected ablation figures
    selected_results/exp2/         Exact selected optimizer curves
    selected_results/exp3/         Exact selected LLM comparisons
    pilots/                        Separately labelled historical figures
  references/
    reference_inventory.md         Metadata and future citation locations
  evidence/
    experiment_plan_and_results.md Experimental arrangements and selections
    figure_table_inventory.md      Asset locations and caption requirements
    method_and_editorial_decisions.md
    accepted_drafts/               Unchanged previously accepted text
    method_snapshot/               Method and relevant frozen scientific code
    exp1/                         Word-authoritative ablation tables and audit
    exp2/                         Six-method optimizer comparison records
    exp3/                         A11 combination-2 LLM comparison
    pilots/                       Historical and exploratory substudies
    file_manifest.json            Original paths and SHA-256 checksums
    quality_review.md             Content and visual review record
  scripts/
    prepare_evidence.py             Copy existing evidence; no experiment runs
    render_review.py               Render PDF pages and selected figures
  tmp/                             Build files, reference reading, QA previews
```

## Build locally

The project uses the existing installation at `C:\texlive\2026\bin\windows`, without installing or modifying a LaTeX environment. In PowerShell:

```powershell
Set-Location -LiteralPath 'D:\A科研相关\参数识别\LLMBO_Para\paper_energy'
.\build.ps1
```

The script first compiles the editable framework and then the manuscript. It places intermediate files in `tmp/figure_build` and `tmp/build`, copies the framework PDF to `figures/framework.pdf`, and publishes the manuscript as `main.pdf`. `build.ps1 -Clean` removes manuscript auxiliary files. Source file paths and filenames are deliberately separated from compilation artifacts.

To rebuild the root-level LaTeX archive for Editorial Manager, run:

```powershell
.\scripts\package_energy_submission.ps1
```

The Python plotting script uses the existing `reproduction_20261114/.venv-pybamm312` environment with Matplotlib and pandas. `prepare_evidence.py` copies a fixed list of existing sources and verifies each copy's checksum. It does not execute scientific optimization or request LLM responses. `render_review.py` renders the current PDFs for inspection.

## Journal format and citation status

The manuscript uses Elsevier's installed `elsarticle` class in its standard `final,5p,twocolumn` journal layout. The abstract, keywords, sections, nomenclature, figures, tables, and numeric references remain editable LaTeX sources.

The current Energy Guide for Authors was verified on December 16, 2026. The manuscript uses the Elsevier `elsarticle` class in a two-column LaTeX layout, which the journal permits. The separate Highlights file and flat LaTeX source archive are prepared. Author metadata and submission declarations still require author confirmation; see `submission_readiness.md`.

References use `references/references.bib` and `elsarticle-num`; `\refnote` expands to a numeric citation. The bibliography contains 35 cited entries, including five Energy papers. Twelve references were added and two unverified unpublished manuscripts were removed. The old `reference_inventory.md` is retained as a historical record. The current complete verification table, publication records, and citation locations are in `evidence/reference_revision/reference_verification.md`.

Appendix changes, source mapping, hashes, and unresolved provenance items are documented in `evidence/appendix_interfaces/appendix_revision_report.md`. Reproducible checks are in `scripts/audit_appendix_interfaces.py` and `scripts/finalize_revision_audit.py`. No optimization experiments were rerun for this revision.

## Evidence boundaries

Use the cohorts recorded in `evidence/section4_result_lock.json`. The optimizer final-HV distributions use 12 completed runs per method; its table reports the three-run subset and the cumulative-HV panel the four-run trajectory subset. Their captions and text keep these summaries distinct. The ablation retains the 12-pair Word summary, while the LLM heatmap, five-axis radar, and request-overhead table retain the previously specified three-run cohort. The radar removes only Warm-start HV; its remaining normalized scores are unchanged. Historical reproduction and modified-Region pilots remain separate.

Experiment 1 follows the user's instruction to retain the Word tables. The pre-existing audit records 102 differences from the raw method-column mapping; this also prevents full agreement with reused raw comparison results. The Section 4.3 numerical interpretations remain provisional until this mapping is confirmed. Both the supplied table and audit are preserved; incompatible raw ablation trajectories have not been mixed in. No experiments were rerun, missing observations fabricated, or paid model calls made for this revision.

All reported validation is based on same-model synthetic observations without added noise. Low response-fitting errors do not establish unique recovery of the six physical parameters or validation on an experimental cell. The 60-s main window is a deliberately short-observation setting; preliminary tests did not show it to be the best horizon for common long-window prediction.
