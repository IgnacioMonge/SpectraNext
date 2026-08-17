# Serve the deploy folder over TNFS, the cart's read-WRITE network
# filesystem. Preferred over serve.ps1 (HTTP) for hardware, because the
# Spectrum can also save back into the folder.
#
# TNFS is UDP 16384. tnfsd binds every interface by itself, so there is
# no bind trap here, but the inbound firewall rule still applies.

param(
    [int]$Port = 16384,
    [string]$Root = "$PSScriptRoot\..\serve",
    [string]$Exe = "$PSScriptRoot\tnfsd\tnfsd.exe"
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path $Exe)) {
    throw "tnfsd not found at $Exe. Download the win-x64 asset from https://github.com/FujiNetWIFI/tnfsd/releases and unzip it there."
}

$Root = (Resolve-Path $Root).Path

$ip = (Get-NetIPConfiguration |
    Where-Object { $_.IPv4DefaultGateway } |
    Select-Object -First 1).IPv4Address.IPAddress
if (-not $ip) { throw "No IPv4 interface with a default gateway." }

$subnet = ($ip -replace '\.\d+$', '.0') + '/24'
$ruleName = "Spectranext TNFS $Port"

if (-not (Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue)) {
    Write-Warning "No inbound rule '$ruleName'. The Spectrum will report a mount error. Run once in an ELEVATED PowerShell:"
    Write-Output  "  New-NetFirewallRule -DisplayName '$ruleName' -Direction Inbound -Action Allow -Protocol UDP -LocalPort $Port -RemoteAddress $subnet -Profile Any"
    Write-Output  ""
}

Write-Output "Serving $Root over TNFS at ${ip}:$Port (UDP)"
Write-Output ""
Write-Output "Spectrum, once per session:"
Write-Output ('  %mount 3, "tnfs://{0}/"' -f $ip)
Write-Output '  %fs 3'
Write-Output ""
Write-Output "Per build:  %tapein ""app.tap""  then  LOAD """""
Write-Output "Health check from the PC:  python tools\tnfs_probe.py"
Write-Output ""

& $Exe $Root -p $Port
