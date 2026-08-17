# Launch FuseX already configured for this cart: cartridge on, debug
# server on. Optionally load a .tap at boot.
#
#   .\tools\fusex.ps1
#   .\tools\fusex.ps1 -Tap ..\MirrorShift\build\MIRSHIFT.tap
#
# The emulated cart's disk is the RAMFS folder printed below. Anything
# copied there is visible to the Spectrum at xfs://ram/ (slot 0), so no
# HTTP server is needed in the emulator.

param(
    [string]$Tap,
    [ValidateSet('48', '128', 'plus2', 'plus2a', 'plus3')]
    [string]$Machine = '48',
    [int]$GdbPort = 1337,
    [string]$Exe = 'C:\Program Files (x86)\FuseX\fuse.exe'
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path $Exe)) { throw "FuseX not found at $Exe" }

# peripherals/fs/xfs_worker.c: <config path>/xfs, and on Windows the
# config path is %USERPROFILE% (compat/win32/paths.c).
$ramfs = Join-Path $env:USERPROFILE 'xfs'
if (-not (Test-Path $ramfs)) { New-Item -ItemType Directory -Path $ramfs | Out-Null }

$argv = @('--machine', $Machine, '--spectranet', '--gdbserver-enable', '--gdbserver-port', $GdbPort)
if ($Tap) { $argv += (Resolve-Path -LiteralPath $Tap).Path }

Write-Output "FuseX      : $Exe"
Write-Output "Machine    : $Machine"
Write-Output "RAMFS      : $ramfs   (the cart's xfs://ram/)"
Write-Output "gdbserver  : port $GdbPort"
if ($Tap) { Write-Output "Loading    : $Tap" }

Start-Process -FilePath $Exe -ArgumentList $argv
