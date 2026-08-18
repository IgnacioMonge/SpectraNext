# Send keystrokes to FuseX. The emulator reads the keyboard below the
# window-message layer, so PostMessage is useless here: this injects at
# the OS input level with scan codes, after raising the window.
#
#   .\tools\fusex_key.ps1 -Keys 0x1B            # Escape
#   .\tools\fusex_key.ps1 -Keys 0x20 -Shift     # BREAK (Caps Shift+Space)
#   .\tools\fusex_key.ps1 -Keys 0x4A,0x0D       # J, Enter
#
# Fuse maps Shift to Caps Shift and Ctrl to Symbol Shift.

param([int[]]$Keys, [switch]$Shift, [switch]$Ctrl, [int]$DelayMs = 150)

$ErrorActionPreference = 'Stop'
$sig = @'
using System;
using System.Runtime.InteropServices;
public class RawKey {
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, IntPtr extra);
  [DllImport("user32.dll")] public static extern uint MapVirtualKey(uint code, uint type);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
}
'@
if (-not ('RawKey' -as [type])) { Add-Type -TypeDefinition $sig }

$KEYUP = 0x0002
$SCAN = 0x0008
$VK_SHIFT = 0x10
$VK_CTRL = 0x11

function Send-Raw([int]$vk, [uint32]$flags) {
    $scan = [byte][RawKey]::MapVirtualKey([uint32]$vk, 0)
    [RawKey]::keybd_event([byte]$vk, $scan, $flags, [IntPtr]::Zero)
}

$p = Get-Process fuse -ErrorAction Stop | Select-Object -First 1
[void][RawKey]::ShowWindow($p.MainWindowHandle, 9)
[void][RawKey]::SetForegroundWindow($p.MainWindowHandle)
Start-Sleep -Milliseconds 400

if ($Shift) { Send-Raw $VK_SHIFT $SCAN }
if ($Ctrl) { Send-Raw $VK_CTRL $SCAN }
foreach ($k in $Keys) {
    Send-Raw $k $SCAN
    Start-Sleep -Milliseconds 60
    Send-Raw $k ($SCAN -bor $KEYUP)
    Start-Sleep -Milliseconds $DelayMs
}
if ($Ctrl) { Send-Raw $VK_CTRL ($SCAN -bor $KEYUP) }
if ($Shift) { Send-Raw $VK_SHIFT ($SCAN -bor $KEYUP) }
