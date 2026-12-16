$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $PSScriptRoot
$stageRoot = Join-Path $env:TEMP ("energy-flat-source-" + [guid]::NewGuid().ToString('N'))
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
New-Item -ItemType Directory -Path $stageRoot | Out-Null

$sourceFiles = [ordered]@{
    'sections/abstract.tex' = 'abstract.tex'
    'sections/nomenclature.tex' = 'nomenclature.tex'
    'sections/01_introduction.tex' = '01_introduction.tex'
    'sections/02_model_problem.tex' = '02_model_problem.tex'
    'sections/03_proposed_method.tex' = '03_proposed_method.tex'
    'sections/04_experiments.tex' = '04_experiments.tex'
    'sections/05_conclusion.tex' = '05_conclusion.tex'
    'sections/generated/optimizer_summary.tex' = 'optimizer_summary.tex'
    'sections/generated/parameter_recovery_summary.tex' = 'parameter_recovery_summary.tex'
    'sections/generated/ablation_summary.tex' = 'ablation_summary.tex'
    'sections/generated/ablation_additional_summary.tex' = 'ablation_additional_summary.tex'
    'sections/generated/llm_cost_summary.tex' = 'llm_cost_summary.tex'
    'references/references.bib' = 'references.bib'
    'highlights.txt' = 'highlights.txt'
    'figures/framework.pdf' = 'Figure_1_framework.pdf'
    'figures/selected_results/exp2/optimizer_comparison.pdf' = 'Figure_2_optimizer_comparison.pdf'
    'figures/selected_results/exp1/ablation_six_metrics.pdf' = 'Figure_3_ablation_metrics.pdf'
    'figures/selected_results/exp3/A11_radar.pdf' = 'Figure_4_llm_radar.pdf'
    'figures/selected_results/exp3/A11_route_comparison_heatmap.pdf' = 'Figure_5_llm_heatmap.pdf'
}

foreach ($source in $sourceFiles.Keys) {
    $sourcePath = Join-Path $projectRoot $source
    if (-not (Test-Path -LiteralPath $sourcePath -PathType Leaf)) {
        throw "Required source file is missing: $sourcePath"
    }
    Copy-Item -LiteralPath $sourcePath -Destination (Join-Path $stageRoot $sourceFiles[$source])
}

$figureReferences = [ordered]@{
    'figures/framework.pdf' = 'Figure_1_framework.pdf'
    'figures/selected_results/exp2/optimizer_comparison.pdf' = 'Figure_2_optimizer_comparison.pdf'
    'figures/selected_results/exp1/ablation_six_metrics.pdf' = 'Figure_3_ablation_metrics.pdf'
    'figures/selected_results/exp3/A11_radar.pdf' = 'Figure_4_llm_radar.pdf'
    'figures/selected_results/exp3/A11_route_comparison_heatmap.pdf' = 'Figure_5_llm_heatmap.pdf'
}
$tableReferences = [ordered]@{
    'sections/generated/optimizer_summary.tex' = 'optimizer_summary.tex'
    'sections/generated/parameter_recovery_summary.tex' = 'parameter_recovery_summary.tex'
    'sections/generated/ablation_summary.tex' = 'ablation_summary.tex'
    'sections/generated/ablation_additional_summary.tex' = 'ablation_additional_summary.tex'
    'sections/generated/llm_cost_summary.tex' = 'llm_cost_summary.tex'
}
foreach ($targetName in @('03_proposed_method.tex', '04_experiments.tex')) {
    $targetPath = Join-Path $stageRoot $targetName
    $content = Get-Content -Raw -LiteralPath $targetPath
    foreach ($sourceFigure in $figureReferences.Keys) {
        $content = $content.Replace($sourceFigure, $figureReferences[$sourceFigure])
    }
    foreach ($sourceTable in $tableReferences.Keys) {
        $content = $content.Replace($sourceTable, $tableReferences[$sourceTable])
    }
    [System.IO.File]::WriteAllText($targetPath, $content, $utf8NoBom)
}

$main = Get-Content -Raw -LiteralPath (Join-Path $projectRoot 'main.tex')
$main = $main.Replace('sections/abstract', 'abstract')
$main = $main.Replace('sections/nomenclature', 'nomenclature')
$main = $main.Replace('sections/01_introduction', '01_introduction')
$main = $main.Replace('sections/02_model_problem', '02_model_problem')
$main = $main.Replace('sections/03_proposed_method', '03_proposed_method')
$main = $main.Replace('sections/04_experiments', '04_experiments')
$main = $main.Replace('sections/05_conclusion', '05_conclusion')
$main = $main.Replace('sections/generated/optimizer_summary.tex', 'optimizer_summary.tex')
$main = $main.Replace('sections/generated/parameter_recovery_summary.tex', 'parameter_recovery_summary.tex')
$main = $main.Replace('sections/generated/ablation_summary.tex', 'ablation_summary.tex')
$main = $main.Replace('sections/generated/ablation_additional_summary.tex', 'ablation_additional_summary.tex')
$main = $main.Replace('sections/generated/llm_cost_summary.tex', 'llm_cost_summary.tex')
$main = $main.Replace('references/references', 'references')
$main = $main.Replace('figures/framework.pdf', 'Figure_1_framework.pdf')
$main = $main.Replace('figures/selected_results/exp2/optimizer_comparison.pdf', 'Figure_2_optimizer_comparison.pdf')
$main = $main.Replace('figures/selected_results/exp1/ablation_six_metrics.pdf', 'Figure_3_ablation_metrics.pdf')
$main = $main.Replace('figures/selected_results/exp3/A11_radar.pdf', 'Figure_4_llm_radar.pdf')
$main = $main.Replace('figures/selected_results/exp3/A11_route_comparison_heatmap.pdf', 'Figure_5_llm_heatmap.pdf')
[System.IO.File]::WriteAllText((Join-Path $stageRoot 'main.tex'), $main, $utf8NoBom)

$readme = @'
Energy manuscript LaTeX source package.

All source files and figures are at the archive root for Editorial Manager.
Compile with: latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex
'@
[System.IO.File]::WriteAllText((Join-Path $stageRoot 'README_submission.txt'), $readme, $utf8NoBom)

$classPath = (& kpsewhich elsarticle.cls).Trim()
$bstPath = (& kpsewhich elsarticle-num.bst).Trim()
if (-not $classPath -or -not $bstPath) {
    throw 'The installed TeX distribution could not locate elsarticle.cls and elsarticle-num.bst.'
}
Copy-Item -LiteralPath $classPath -Destination (Join-Path $stageRoot 'elsarticle.cls')
Copy-Item -LiteralPath $bstPath -Destination (Join-Path $stageRoot 'elsarticle-num.bst')

$latexmk = (Get-Command latexmk -ErrorAction Stop).Source
Push-Location -LiteralPath $stageRoot
try {
    & $latexmk -pdf -interaction=nonstopmode -halt-on-error -file-line-error '-outdir=build' main.tex
    if ($LASTEXITCODE -ne 0) {
        throw 'The flattened source package failed to compile.'
    }
    if (-not (Test-Path -LiteralPath (Join-Path $stageRoot 'build/main.pdf') -PathType Leaf)) {
        throw 'The flattened source package produced no PDF.'
    }
} finally {
    Pop-Location
}

$archivePath = Join-Path $projectRoot 'Energy_LaTeX_Source.zip'
if (Test-Path -LiteralPath $archivePath) {
    $suffix = Get-Date -Format 'yyyyMMdd-HHmmss'
    $archivePath = Join-Path $projectRoot "Energy_LaTeX_Source_$suffix.zip"
}
$zipTemp = Join-Path $env:TEMP ("energy-source-" + [guid]::NewGuid().ToString('N') + '.zip')
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [System.IO.Compression.ZipFile]::Open(
    $zipTemp,
    [System.IO.Compression.ZipArchiveMode]::Create
)
try {
    Get-ChildItem -LiteralPath $stageRoot -File | ForEach-Object {
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
            $archive,
            $_.FullName,
            $_.Name
        ) | Out-Null
    }
} finally {
    $archive.Dispose()
}
Move-Item -LiteralPath $zipTemp -Destination $archivePath

$check = [System.IO.Compression.ZipFile]::OpenRead($archivePath)
try {
    $nestedEntries = @($check.Entries | Where-Object { $_.FullName.Contains('/') -or $_.FullName.Contains('\') })
    if ($nestedEntries.Count -gt 0) {
        throw 'The LaTeX source archive unexpectedly contains subfolders.'
    }
    [pscustomobject]@{
        Archive = $archivePath
        RootFiles = $check.Entries.Count
        ValidationPDF = Join-Path $stageRoot 'build/main.pdf'
        StagingDirectory = $stageRoot
    }
} finally {
    $check.Dispose()
}
