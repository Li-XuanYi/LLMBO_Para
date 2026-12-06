# Energy manuscript project

English manuscript draft updated on December 5, 2026.

**Title:** LLM-informed multiobjective Bayesian optimization for electrochemical-thermal parameter identification of lithium-ion batteries

**Authors, in the confirmed order:** Tao Kuang, Xuanyi Li, Bingchuan Wang. Affiliations, corresponding-author information, and author contributions have not yet been supplied.

## Read the draft

Open `main.pdf` for the latest compiled draft. The 10-page manuscript includes the abstract and Sections 1--4, a vector framework figure, model and experimental-setting tables, a numbered algorithm, selected optimizer results, ablation results, and the LLM-route comparison. The matching Chinese review text for Section 4 is in `sections/04_experimental_setup_zh.md`; outstanding data and author-confirmation items are listed separately in `sections/04_author_checks.md`.

The previously accepted Introduction and Section 2 have been retained with limited corrections needed to match the completed experiments and the final method. The scientific source is the current electrochemical-thermal LLMBO-MO method, specifically LGBO-v2, together with the frozen f1101 worker. The abandoned voltage-only v0.2 document is not a source for this paper.

## Directory layout

```text
paper_energy/
  main.tex                         Main manuscript and author list
  main.pdf                         Compiled manuscript
  build.ps1                        Build with the recorded local TeX Live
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
Set-Location -LiteralPath 'D:\A科研相关\参数识别\paper_energy'
.\build.ps1
```

The script first compiles the editable framework and then the manuscript. It places intermediate files in `tmp/figure_build` and `tmp/build`, copies the framework PDF to `figures/framework.pdf`, and publishes the manuscript as `main.pdf`. `build.ps1 -Clean` removes manuscript auxiliary files. Source file paths and filenames are deliberately separated from compilation artifacts.

The Python plotting script uses the existing `reproduction_20261114/.venv-pybamm312` environment with Matplotlib and pandas. `prepare_evidence.py` copies a fixed list of existing sources and verifies each copy's checksum. It does not execute scientific optimization or request LLM responses. `render_review.py` renders the current PDFs for inspection.

## Journal format and citation status

The manuscript uses Elsevier's installed `elsarticle` class in its 10-point, `final,5p,twocolumn` configuration. The title and confirmed author names are centered across the page; the unruled abstract and keywords occupy one column, followed by the two-column body. Equations and parameter/performance tables fit one column. Section 4 begins on page 7; its 12-run optimizer figure is on page 8, and the three-panel ablation is on page 9. Page 10 combines the five-axis LLM radar, single-column heatmap, and request-overhead table. The laboratory photograph is excluded. The earlier single-column draft is preserved under `tmp/previous_single_column/`.

The live Energy Guide for Authors could not be fully retrieved during preparation because the publisher access route presented a verification page and the search tool did not return usable text. Accordingly, current journal-specific requirements have not all been independently verified. The draft is not labelled submission-ready. The official guide should be checked again before final submission, together with highlights, declarations, author metadata, and any required separate files.

As requested, references are listed only in `references/reference_inventory.md`. The source contains invisible `\refnote{R...}` markers to preserve future citation positions. No numbered literature citations or bibliography have been inserted into the PDF. Author-attribution prose remains visible. Unpublished supplied manuscripts are identified as such in the inventory.

## Evidence boundaries

Use the cohorts recorded in `evidence/section4_result_lock.json`. The optimizer final-HV distributions use 12 completed runs per method; its table reports the three-run subset and the cumulative-HV panel the four-run trajectory subset. Their captions and text keep these summaries distinct. The ablation retains the 12-pair Word summary, while the LLM heatmap, five-axis radar, and request-overhead table retain the previously specified three-run cohort. The radar removes only Warm-start HV; its remaining normalized scores are unchanged. Historical reproduction and modified-Region pilots remain separate.

Experiment 1 follows the user's instruction to retain the Word tables. The pre-existing audit records 102 differences from the raw method-column mapping; this also prevents full agreement with reused raw comparison results. The Section 4.3 numerical interpretations remain provisional until this mapping is confirmed. Both the supplied table and audit are preserved; incompatible raw ablation trajectories have not been mixed in. No experiments were rerun, missing observations fabricated, or paid model calls made for this revision.

All reported validation is based on same-model synthetic observations without added noise. Low response-fitting errors do not establish unique recovery of the six physical parameters or validation on an experimental cell. The 60-s main window is a deliberately short-observation setting; preliminary tests did not show it to be the best horizon for common long-window prediction.
