param(
    [Parameter(Mandatory=$true)][string]$InputPath,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)
# Read-only Word rendering; the input DOCX is never saved or modified.
$ErrorActionPreference = 'Stop'
$taskInput = (Resolve-Path -LiteralPath $InputPath).ProviderPath
$taskOutput = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
New-Item -ItemType Directory -Path $taskOutput -Force | Out-Null
$taskPdf = Join-Path $taskOutput 'report.pdf'
$taskWord = $null
$taskDocument = $null
try {
    $taskWord = New-Object -ComObject Word.Application
    $taskWord.Visible = $false
    $taskWord.DisplayAlerts = 0
    $taskDocument = $taskWord.Documents.Open($taskInput, $false, $true, $false)
    $taskDocument.ExportAsFixedFormat($taskPdf, 17)
    Write-Output ('PAGES=' + $taskDocument.ComputeStatistics(2))
} finally {
    if ($null -ne $taskDocument) { $taskDocument.Close(0) }
    if ($null -ne $taskWord) { $taskWord.Quit() }
}
$taskPoppler = (Get-Command pdftoppm.exe -ErrorAction Stop).Source
& $taskPoppler -scale-to 1600 -png $taskPdf (Join-Path $taskOutput 'page')
if ($LASTEXITCODE -ne 0) { throw 'PDF rasterization failed.' }
Write-Output ('PDF=' + $taskPdf)
