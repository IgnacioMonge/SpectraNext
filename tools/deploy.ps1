# Compatibility wrapper. Cross-platform implementation: tools/dev.py.

param(
    [Parameter(Mandatory = $true)][string]$Path,
    [string]$Name = 'app.tap'
)

$ErrorActionPreference = 'Stop'
& "$PSScriptRoot\dev.cmd" deploy $Path --name $Name
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
