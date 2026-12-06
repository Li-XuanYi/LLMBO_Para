param([switch]$Clean)
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$texBin = 'C:\texlive\2026\bin\windows'
$latexmk = Join-Path $texBin 'latexmk.exe'
if (-not (Test-Path -LiteralPath $latexmk)) {
    throw "The recorded TeX Live compiler was not found: $latexmk"
}
$env:PATH = "$texBin;$env:PATH"
Push-Location -LiteralPath $projectRoot
try {
    New-Item -ItemType Directory -Force -Path 'tmp/build', 'tmp/figure_build' | Out-Null
    if ($Clean) {
        & $latexmk -c '-outdir=tmp/build' main.tex
        if ($LASTEXITCODE -ne 0) { throw 'LaTeX cleanup failed.' }
        return
    }
    & $latexmk -pdf -interaction=nonstopmode -halt-on-error -file-line-error '-outdir=tmp/figure_build' figures/source/framework.tex
    if ($LASTEXITCODE -ne 0) { throw 'Framework compilation failed.' }
    Copy-Item -LiteralPath 'tmp/figure_build/framework.pdf' -Destination 'figures/framework.pdf' -Force
    & $latexmk -pdf -interaction=nonstopmode -halt-on-error -file-line-error '-outdir=tmp/build' main.tex
    if ($LASTEXITCODE -ne 0) { throw 'Manuscript compilation failed.' }
    Copy-Item -LiteralPath 'tmp/build/main.pdf' -Destination 'main.pdf' -Force
    Write-Output "Built: $(Join-Path $projectRoot 'main.pdf')"
} finally {
    Pop-Location
}
