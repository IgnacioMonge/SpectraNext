# Compatibility wrapper. Cross-platform implementation: tools/dev.py.

param(
    [int]$Port = 8000,
    [string]$Root = "$PSScriptRoot\..\serve"
)

$ErrorActionPreference = 'Stop'
& "$PSScriptRoot\dev.cmd" http --port $Port --root $Root
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
