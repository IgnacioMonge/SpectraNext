# Serve the deploy folder so the Spectrum can pull builds over Wi-Fi.
# Wi-Fi only by policy: no USB while the Spectrum is powered, no cart
# removal. See docs/toolchain.md.
#
# ponytail: python's stdlib server, not a custom one. It only exists to
# get the bind address and the firewall check right, which cost a
# hardware session once already.

param(
    [int]$Port = 8000,
    [string]$Root = "$PSScriptRoot\..\serve"
)

$ErrorActionPreference = 'Stop'

$Root = (Resolve-Path $Root).Path

# The interface that actually reaches the LAN, not the Bluetooth or the
# 169.254.* link-local ones.
$ip = (Get-NetIPConfiguration |
    Where-Object { $_.IPv4DefaultGateway } |
    Select-Object -First 1).IPv4Address.IPAddress
if (-not $ip) { throw "No IPv4 interface with a default gateway." }

$subnet = ($ip -replace '\.\d+$', '.0') + '/24'
$ruleName = "Spectranext HTTP $Port"

if (-not (Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue)) {
    Write-Warning "No inbound rule '$ruleName'. This profile is likely Public, so the Spectrum will report an I/O error on %mount."
    Write-Output  "Run once in an ELEVATED PowerShell:"
    Write-Output  "  New-NetFirewallRule -DisplayName '$ruleName' -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -RemoteAddress $subnet -Profile Any"
    Write-Output  ""
}

Write-Output "Serving $Root at http://${ip}:$Port/"
Write-Output ""
Write-Output "Spectrum, once per session (after a reset):"
Write-Output ('  %mount 3, "http://{0}:{1}/"' -f $ip, $Port)
Write-Output '  %fs 3'
Write-Output '  %cat'
Write-Output ""
Write-Output "Spectrum, per build:"
Write-Output '  %tapein "app.tap"'
Write-Output '  LOAD ""'
Write-Output ""

# --bind 0.0.0.0 is not optional: the default can listen on :: only,
# and the Spectrum is IPv4.
python -m http.server $Port --bind 0.0.0.0 --directory $Root
