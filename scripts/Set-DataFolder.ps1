<#
.SYNOPSIS
  Points the DataFolder parameter in the semantic model at this repo's data folder.

.DESCRIPTION
  Power Query can't read files by a path relative to the .pbip, so the model keeps the
  CSV folder in one text parameter, DataFolder. Run this once after you clone the repo,
  with Power BI Desktop closed, then open RidgelineSales.pbip and press Refresh.
  You can also skip the script and set it in Power BI Desktop under
  Transform data > Edit parameters.

.PARAMETER DataFolder
  Optional. The folder that holds the CSV files. Defaults to the data folder next to this script's folder.

.EXAMPLE
  .\scripts\Set-DataFolder.ps1
#>
param([string]$DataFolder)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not $DataFolder) { $DataFolder = Join-Path $root 'data' }
$DataFolder = (Resolve-Path -LiteralPath $DataFolder).Path.TrimEnd('\') + '\'

if (-not (Test-Path -LiteralPath (Join-Path $DataFolder 'Invoice Lines.csv'))) {
    throw "No 'Invoice Lines.csv' in $DataFolder. Point -DataFolder at the folder that holds the CSV files."
}

$file = Join-Path $root 'RidgelineSales.SemanticModel\definition\expressions.tmdl'
$text = [IO.File]::ReadAllText($file)
$pattern = 'expression DataFolder = "[^"]*"'
if ($text -notmatch $pattern) { throw "Could not find the DataFolder parameter in $file." }

# M text literals double their quotes; a Windows path has none, but stay safe.
$literal = $DataFolder.Replace('"', '""')
$text = [regex]::Replace($text, $pattern, { param($m) "expression DataFolder = `"$literal`"" }, 1)
[IO.File]::WriteAllText($file, $text, (New-Object System.Text.UTF8Encoding($false)))

Write-Host "DataFolder is now $DataFolder"
Write-Host "Open RidgelineSales.pbip in Power BI Desktop and press Refresh."
