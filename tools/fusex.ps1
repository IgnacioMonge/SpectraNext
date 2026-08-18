# Compatibility wrapper. Cross-platform implementation: tools/dev.py.

param(
    [string]$Tap,
    [ValidateSet('48', '128', 'plus2', 'plus2a', 'plus3')]
    [string]$Machine = '48',
    [int]$GdbPort = 1337,
    [string]$Exe
)

$ErrorActionPreference = 'Stop'
$argv = @('fusex', '--machine', $Machine, '--gdb-port', $GdbPort)
if ($Tap) { $argv += @('--tap', $Tap) }
if ($Exe) { $argv += @('--exe', $Exe) }
& "$PSScriptRoot\dev.cmd" @argv
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
