# Compatibility wrapper for the generic, non-interactive FuseX TAP runner.
# FuseX installation, private profile, menu-state ROM, timeout and stdout
# verdict all belong to tools/dev.py. This script performs no UI automation.

param(
    [Parameter(Mandatory = $true)][string]$Tap,
    [int]$Seconds = 30,
    [int]$Speed = 100,
    [ValidateSet('48', '128', 'plus2', 'plus2a', 'plus3')][string]$Machine = '48',
    [string[]]$Expect = @('PASS'),
    [string[]]$Reject = @('FAIL'),
    [string]$Exe
)

$ErrorActionPreference = 'Stop'
if ($Speed -ne 100) { throw 'FuseX speed is fixed at 100%' }

$argv = @('fusex-test', $Tap, '--timeout', $Seconds, '--machine', $Machine)
foreach ($text in $Expect) { $argv += @('--expect', $text) }
foreach ($text in $Reject) { $argv += @('--reject', $text) }
if ($Exe) { $argv += @('--exe', $Exe) }

& "$PSScriptRoot\dev.cmd" @argv
exit $LASTEXITCODE
