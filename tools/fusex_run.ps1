# Run a TAP in FuseX and return whatever the cart's console printed.
#
# The emulated cart forwards port $043B to the emulator's own stdout
# (peripherals/nic/spectranext_stdout.c), so a test TAP can report its
# results without anyone watching the screen. Run the explicit diagnostic
# peer from docs/toolchain.md as well; this script only owns FuseX and stdout.
#
#   .\tools\fusex_run.ps1 -Tap driver\build\proof.tap
#
# This is an emulator diagnostic, not the binding proof. Attached-cart FuseX
# can run the TAP, but its socket/report model is not binding hardware evidence
# (docs/driver.md).
# Exit code is 0 only if phase B printed its terminal diagnostic verdict and
# no check failed anywhere in the run.

param(
    [Parameter(Mandatory = $true)][string]$Tap,
    [int]$Seconds = 15,
    [int]$Speed = 1000,
    [ValidateSet('48', '128', 'plus2', 'plus2a', 'plus3')][string]$Machine = '48',
    [string]$Exe = 'C:\Program Files (x86)\FuseX\fuse.exe'
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path $Exe)) { throw "FuseX not found at $Exe" }
$tapPath = (Resolve-Path -LiteralPath $Tap).Path

$out = New-TemporaryFile
$err = New-TemporaryFile

$argv = @(
    '--machine', $Machine,
    '--spectranet',
    '--auto-load',
    '--traps',
    '--no-sound',
    '--speed', $Speed,
    '--tape', $tapPath
)

$p = Start-Process -FilePath $Exe -ArgumentList $argv -PassThru `
    -RedirectStandardOutput $out -RedirectStandardError $err

if (-not $p.WaitForExit($Seconds * 1000)) {
    # The TAP never exits on its own; it prints and then sits.
    Stop-Process -Id $p.Id -Force
    $p.WaitForExit(5000) | Out-Null
}

$text = Get-Content $out -Raw
$errText = Get-Content $err -Raw
Remove-Item $out, $err -Force

if ($text) { Write-Output $text.TrimEnd() }
if ($errText) { Write-Output "--- stderr ---"; Write-Output $errText.TrimEnd() }

if (($text -match '(?m)^FUSEX PASS diagnostic complete\r?$') -and
    ($text -notmatch '(?m)^FAIL ')) {
    exit 0
} else {
    Write-Warning "no clean terminal FuseX diagnostic verdict"
    exit 1
}
