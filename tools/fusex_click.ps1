# Click somewhere in the FuseX window (window coordinates, since the
# shot helper parks the window at 0,0).
#
#   .\tools\fusex_click.ps1 -X 158 -Y 51     # the Machine menu

param([int]$X, [int]$Y)

$ErrorActionPreference = 'Stop'
$sig = @'
using System;
using System.Runtime.InteropServices;
public class Mouse {
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, IntPtr e);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
}
'@
if (-not ('Mouse' -as [type])) { Add-Type -TypeDefinition $sig }

$p = Get-Process fuse -ErrorAction Stop | Select-Object -First 1
[void][Mouse]::SetForegroundWindow($p.MainWindowHandle)
Start-Sleep -Milliseconds 200
[void][Mouse]::SetCursorPos($X, $Y)
Start-Sleep -Milliseconds 150
[Mouse]::mouse_event(0x0002, 0, 0, 0, [IntPtr]::Zero)
Start-Sleep -Milliseconds 80
[Mouse]::mouse_event(0x0004, 0, 0, 0, [IntPtr]::Zero)
Start-Sleep -Milliseconds 300
