# Put a build where the Spectrum can pull it. Callable by an agent after
# every build: .\tools\deploy.ps1 ..\sampleboard\build\APPBOARD.tap
#
# The served name stays constant so the Spectrum command never changes.
# The HTTP mount fetches on open, so no remount is needed between builds.

param(
    [Parameter(Mandatory = $true)][string]$Path,
    [string]$Name = 'app.tap'
)

$ErrorActionPreference = 'Stop'

$src  = Get-Item -LiteralPath $Path
$dest = Join-Path (Resolve-Path "$PSScriptRoot\..\serve").Path $Name

Copy-Item -LiteralPath $src.FullName -Destination $dest -Force

$out = Get-Item -LiteralPath $dest
if ($out.Length -ne $src.Length) {
    throw "Short copy: $($out.Length) of $($src.Length) bytes in $dest"
}

Write-Output ("{0}  {1} bytes  {2}" -f $Name, $out.Length, (Get-Date -Format 'HH:mm:ss'))
Write-Output ('Spectrum:  %tapein "{0}"  then  LOAD ""' -f $Name)

# FuseX's emulated disk is a plain host folder, so the same build can go
# straight in with no server and nothing typed on the Spectrum.
$ramfs = Join-Path $env:USERPROFILE 'xfs'
if (Test-Path $ramfs) {
    Copy-Item -LiteralPath $src.FullName -Destination (Join-Path $ramfs $Name) -Force
    Write-Output ("FuseX   :  {0}\{1}  (xfs://ram/)" -f $ramfs, $Name)
}

# ponytail: if the cart ever serves a stale copy, deploy under a new
# name instead of adding cache headers here.
