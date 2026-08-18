# Compatibility wrapper. Cross-platform implementation: tools/dev.py.

param(
    [int]$Port = 16384,
    [string]$Root = "$PSScriptRoot\..\serve",
    [string]$Exe
)

$ErrorActionPreference = 'Stop'
$argv = @('tnfs', '--port', $Port, '--root', $Root)
if ($Exe) { $argv += @('--exe', $Exe) }
& "$PSScriptRoot\dev.cmd" @argv
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
