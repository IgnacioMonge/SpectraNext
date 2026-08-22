# Screenshot the FuseX window, so a headless session can see what the
# emulated Spectrum is actually showing.
#
#   .\tools\fusex_shot.ps1 -Out shot.png

param(
    [string]$Out = "$env:TEMP\fusex.png",
    [string]$Process = 'fuse',
    [switch]$Raw
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$sig = @'
using System;
using System.Runtime.InteropServices;
public class Win {
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h, int x, int y, int w, int ht, bool repaint);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
}
'@
if (-not ('Win' -as [type])) { Add-Type -TypeDefinition $sig }

$p = Get-Process $Process -ErrorAction Stop | Select-Object -First 1
$h = $p.MainWindowHandle
if ($h -eq 0) { throw "no window for $Process" }

# Park the window fully on screen, or the capture is a slice of it.
# -Raw skips this: raising or moving the window closes any open menu.
if (-not $Raw) {
    [void][Win]::MoveWindow($h, 0, 0, 720, 640, $true)
    [void][Win]::SetForegroundWindow($h)
    Start-Sleep -Milliseconds 400
}

$r = New-Object Win+RECT
[void][Win]::GetWindowRect($h, [ref]$r)
$w = $r.R - $r.L
$ht = $r.B - $r.T

$bmp = New-Object System.Drawing.Bitmap $w, $ht
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($r.L, $r.T, 0, 0, $bmp.Size)
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output $Out
