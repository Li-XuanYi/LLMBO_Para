param(
    [Parameter(Mandatory = $true)][string]$InputPath,
    [Parameter(Mandatory = $true)][string]$OutputPath,
    [Parameter(Mandatory = $true)][string]$BackupPath,
    [Parameter(Mandatory = $true)][string]$PdfPath,
    [Parameter(Mandatory = $true)][string]$EvidencePath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$session = [System.Diagnostics.Process]::GetCurrentProcess().SessionId
if ($env:OS -ne 'Windows_NT' -or $session -eq 0) {
    throw 'Word automation requires the signed-in desktop user session.'
}
$wordType = [Type]::GetTypeFromProgID('Word.Application')
if ($null -eq $wordType) {
    throw 'Microsoft Word is not registered.'
}
$inputFull = (Resolve-Path -LiteralPath $InputPath).Path
$outputFull = [System.IO.Path]::GetFullPath($OutputPath)
if ($inputFull -eq $outputFull) {
    throw 'Use a working copy; verify it before replacing the input.'
}
if (-not (Test-Path -LiteralPath $BackupPath)) {
    Copy-Item -LiteralPath $inputFull -Destination $BackupPath
}
Copy-Item -LiteralPath $inputFull -Destination $outputFull -Force

$word = $null
$doc = $null
$smoke = $null
$initialPids = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object Id)
$evidence = [ordered]@{
    engine = 'Microsoft Word COM, task-specific desktop-user script'
    user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    session_id = $session
    input_sha256 = (Get-FileHash -LiteralPath $inputFull -Algorithm SHA256).Hash
    backup = $BackupPath
}
try {
    $word = [Activator]::CreateInstance($wordType)
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $word.AutomationSecurity = 3
    $evidence.word_version = $word.Version

    # A small separate document verifies save and PDF export before production.
    $smoke = $word.Documents.Add()
    $smoke.Content.Text = 'Word label-edit preflight.'
    $smokeDocx = Join-Path (Split-Path -Parent $OutputPath) 'word-preflight.docx'
    $smokePdf = Join-Path (Split-Path -Parent $OutputPath) 'word-preflight.pdf'
    $smoke.SaveAs2($smokeDocx, 16)
    $smoke.ExportAsFixedFormat($smokePdf, 17)
    $smoke.Close(0)
    [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($smoke)
    $smoke = $null
    $evidence.preflight_save_and_export = (
        (Test-Path -LiteralPath $smokeDocx) -and (Test-Path -LiteralPath $smokePdf))

    $doc = $word.Documents.Open($outputFull, $false, $false)
    if ($doc.ReadOnly) {
        throw 'The working document opened read-only.'
    }
    if ($doc.TrackRevisions) {
        throw 'Existing tracked edits need to be preserved; automatic clean replacement is unsuitable.'
    }
    $evidence.tables_before = $doc.Tables.Count
    $evidence.pages_before = $doc.ComputeStatistics(2)
    $replacements = @(
        @('Full-Budget HV-AUC', 'End-to-End HV-AUC'),
        @('Early 10-Round HV-AUC', 'Post-Init Early10 HV-AUC')
    )
    $counts = [ordered]@{}
    foreach ($pair in $replacements) {
        $old = $pair[0]
        $new = $pair[1]
        $before = $doc.Content.Text
        $count = [regex]::Matches($before, [regex]::Escape($old)).Count
        if ($count -ne 12) {
            throw "Expected twelve instances of '$old'; found $count."
        }
        $find = $doc.Content.Find
        $find.ClearFormatting()
        $find.Replacement.ClearFormatting()
        $null = $find.Execute($old, $true, $false, $false, $false, $false,
                             $true, 1, $false, $new, 2)
        if ($doc.Content.Text.Contains($old)) {
            throw "A label replacement was incomplete: $old"
        }
        $counts[$new] = $count
        [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($find)
    }
    $evidence.replacement_counts = $counts

    foreach ($toc in @($doc.TablesOfContents)) {
        $toc.Update() | Out-Null
    }
    $doc.Fields.Update() | Out-Null
    $doc.Repaginate()
    $evidence.tables_after = $doc.Tables.Count
    $evidence.pages_after = $doc.ComputeStatistics(2)
    $doc.Save()
    $doc.ExportAsFixedFormat([System.IO.Path]::GetFullPath($PdfPath), 17)
    $evidence.output = $outputFull
    $evidence.pdf = $PdfPath
    $evidence.status = 'completed'
}
finally {
    if ($null -ne $smoke) {
        try { $smoke.Close(0) } catch {}
        [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($smoke)
    }
    if ($null -ne $doc) {
        try { $doc.Close(0) } catch {}
        [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($doc)
    }
    if ($null -ne $word) {
        try { $word.Quit() } catch {}
        [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($word)
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    $evidence.new_word_processes_after_cleanup = @(
        Get-Process WINWORD -ErrorAction SilentlyContinue |
        Where-Object { $_.Id -notin $initialPids } | ForEach-Object Id)
    if ($evidence.new_word_processes_after_cleanup.Count -gt 0) {
        foreach ($processId in $evidence.new_word_processes_after_cleanup) {
            $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
            if ($null -ne $process -and $process.MainWindowHandle -eq 0) {
                Stop-Process -Id $processId
                Wait-Process -Id $processId -Timeout 5 -ErrorAction SilentlyContinue
            }
        }
        $evidence.new_word_processes_after_cleanup = @(
            Get-Process WINWORD -ErrorAction SilentlyContinue |
            Where-Object { $_.Id -notin $initialPids } | ForEach-Object Id)
    }
    $evidence | ConvertTo-Json -Depth 10 |
        Set-Content -LiteralPath $EvidencePath -Encoding utf8
}
$evidence | ConvertTo-Json -Depth 10
