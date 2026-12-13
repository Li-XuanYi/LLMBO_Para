param([switch]$Clean)
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$latexmk = (Get-Command latexmk -CommandType Application -ErrorAction Stop).Source
Push-Location -LiteralPath $projectRoot
try {
    New-Item -ItemType Directory -Force -Path 'tmp/build' | Out-Null
    if ($Clean) {
        & $latexmk -c '-outdir=tmp/build' main.tex
        if ($LASTEXITCODE -ne 0) { throw 'LaTeX cleanup failed.' }
        return
    }
    & $latexmk -pdf -interaction=nonstopmode -halt-on-error -file-line-error '-outdir=tmp/build' main.tex
    if ($LASTEXITCODE -ne 0) { throw 'Manuscript compilation failed.' }
    Copy-Item -LiteralPath 'tmp/build/main.pdf' -Destination 'main.pdf' -Force
    Write-Output "Built: $(Join-Path $projectRoot 'main.pdf')"
} finally {
    Pop-Location
}
