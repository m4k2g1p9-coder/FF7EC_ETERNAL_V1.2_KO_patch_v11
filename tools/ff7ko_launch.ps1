# FF7EC ETERNAL Korean patch - launcher: starts the offline server, waits for the game, and closes the server again
# when the game has been closed (so that the server removes its hosts-file lines itself, as it does on Ctrl+C).
# Started by the desktop shortcut that ff7ko_install.py creates (the shortcut asks for administrator rights once,
# the server needs them). Log: <game>\FF7EC_KO_Patch\ff7ko_launch.log
param(
    [Parameter(Mandatory = $true)][string]$GameDir,
    [string]$ServerExe = 'FF7ECServer.exe',
    [string]$ServerArgs = '',
    [string]$GameProcess = 'FF7EC',
    [int]$StartTimeoutSec = 300,
    [int]$GraceSec = 3,
    [int]$CloseWaitSec = 20
)
$ErrorActionPreference = 'Stop'
$srvPath = if ([IO.Path]::IsPathRooted($ServerExe)) { $ServerExe } else { Join-Path $GameDir $ServerExe }
$srvName = [IO.Path]::GetFileNameWithoutExtension($srvPath)
$logDir = Join-Path $GameDir 'FF7EC_KO_Patch'
if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Path $logDir | Out-Null }
$log = Join-Path $logDir 'ff7ko_launch.log'
function Log($m) { try { Add-Content -LiteralPath $log -Value ('[{0}] {1}' -f (Get-Date -Format s), $m) } catch {} }
function Msg($m) {
    Add-Type -AssemblyName System.Windows.Forms
    [void][System.Windows.Forms.MessageBox]::Show($m, 'FF7 Ever Crisis')
}

Add-Type @"
using System;
using System.Runtime.InteropServices;
public class KoWin {
  delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc p, IntPtr l);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  // close=false: hide the visible windows of these processes; close=true: post WM_CLOSE (a clean close)
  public static int Apply(uint[] pids, bool close) {
    int n = 0;
    EnumWindows(delegate(IntPtr h, IntPtr l) {
      uint pid; GetWindowThreadProcessId(h, out pid);
      if (Array.IndexOf(pids, pid) >= 0) {
        if (close) { PostMessage(h, 0x0010, IntPtr.Zero, IntPtr.Zero); n++; }
        else if (IsWindowVisible(h)) { ShowWindow(h, 0); n++; }
      }
      return true;
    }, IntPtr.Zero);
    return n;
  }
}
"@

# the server's pids plus its console hosts (the console window belongs to conhost.exe)
function Get-ServerPids {
    $ids = @()
    foreach ($s in @(Get-Process -Name $srvName -ErrorAction SilentlyContinue)) {
        $ids += [uint32]$s.Id
        foreach ($c in @(Get-CimInstance Win32_Process -Filter ('ParentProcessId=' + $s.Id + " AND Name='conhost.exe'") -ErrorAction SilentlyContinue)) {
            $ids += [uint32]$c.ProcessId
        }
    }
    return , $ids
}
function Server-Running { return [bool](Get-Process -Name $srvName -ErrorAction SilentlyContinue) }
function Game-Running { return [bool](Get-Process -Name $GameProcess -ErrorAction SilentlyContinue) }

# Close the server the clean way (never killed: a killed server leaves its hosts-file lines behind).
function Close-Server {
    if (-not (Server-Running)) { return $true }
    [void][KoWin]::Apply([uint32[]](Get-ServerPids), $true)
    foreach ($s in @(Get-Process -Name $srvName -ErrorAction SilentlyContinue)) { [void]$s.CloseMainWindow() }
    $n = 0
    while ((Server-Running) -and $n -lt ($CloseWaitSec * 2)) { Start-Sleep -Milliseconds 500; $n++ }
    return -not (Server-Running)
}

$proc = $null
try {
    Log ('start; game folder ' + $GameDir)
    if (Server-Running) {
        Log 'a server from an earlier run is still open: closing it first'
        if (-not (Close-Server)) { throw 'The old server window did not close. Close it (Ctrl+C in its window) and start again.' }
    }
    # Start-Process rejects an empty -ArgumentList, so it is passed only when there is something to pass
    $sp = @{ FilePath = $srvPath; WorkingDirectory = $GameDir; WindowStyle = 'Hidden'; PassThru = $true }
    if ($ServerArgs) { $sp.ArgumentList = $ServerArgs }
    $proc = Start-Process @sp
    Log ('server started, pid ' + $proc.Id)

    $deadline = (Get-Date).AddSeconds($StartTimeoutSec)
    $started = $false
    while ((Get-Date) -lt $deadline) {
        [void][KoWin]::Apply([uint32[]](Get-ServerPids), $false)
        if (Game-Running) { $started = $true; break }
        if ($proc.HasExited -and -not (Server-Running)) { break }
        Start-Sleep -Milliseconds 400
    }
    if (-not $started) {
        Log 'the game did not start'
        Msg ('게임이 시작되지 않았습니다. ' + $log + ' 를 확인해 주세요.')
    }
    else {
        Log 'game detected'
        while ($true) {
            while (Game-Running) {
                [void][KoWin]::Apply([uint32[]](Get-ServerPids), $false)
                Start-Sleep -Milliseconds 1000
            }
            Start-Sleep -Seconds $GraceSec   # the game may restart itself
            if (-not (Game-Running)) { break }
        }
        Log 'game closed'
    }
}
catch {
    Log ('ERROR: ' + $_.Exception.Message)
    Msg ('오류: ' + $_.Exception.Message)
}
finally {
    try {
        if (Close-Server) { Log 'server closed cleanly' }
        else { Log 'WARNING: the server did not close within the time limit; it is left running (close it with Ctrl+C or from the task bar)' }
    }
    catch { Log ('WARNING while closing the server: ' + $_.Exception.Message) }
    Log 'end'
}
