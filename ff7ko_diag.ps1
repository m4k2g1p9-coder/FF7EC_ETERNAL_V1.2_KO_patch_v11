# FF7EC 한글패치 - 검은 화면 진단 (읽기 전용: 게임·hosts·설정을 바꾸지 않습니다)
# 결과: 바탕화면의 FF7EC_진단_<시각>.zip (보고서 + 로그 사본). 로그 속 Windows 사용자 이름·PC 이름은 가립니다.
param([string]$GameDir = '', [string]$OutDir = '')
$ErrorActionPreference = 'Continue'
$SERVER_NEW = '3ceb1aa1450b4154de07ba573a5363e3bc557b8cf3debcb1944fbdcb4e8f7199'  # NeverCrisis 1.0.6f (patch 'server' part)
$SERVER_OLD = 'ba810373648b33e451c8e6bdc46a16b0f7c2612257141b067339b88469fe606f'  # ETERNAL V1.2 original
$ITEMS_NEW = '21e6f93ab3ebdcec3c3effdf23a9fb8e1d2f9f71f65924269c73f6ce7538ab34'

$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$out = Join-Path $env:TEMP "FF7EC_diag_$stamp"
New-Item -ItemType Directory -Path $out -Force | Out-Null
$report = New-Object System.Collections.Generic.List[string]
$flags = New-Object System.Collections.Generic.List[string]
function Say($s) { $report.Add([string]$s); Write-Host $s }
function Flag($s) { $flags.Add($s); Say ('  [확인 필요] ' + $s) }
function Mask($t) {
    if ($null -eq $t) { return $t }
    foreach ($v in @($env:USERNAME, $env:COMPUTERNAME) | Where-Object { $_ }) { $t = $t -replace [regex]::Escape($v), '<user>' }
    $t
}
function IsGame($d) { $d -and (Test-Path -LiteralPath (Join-Path $d 'FF7EC.exe')) }
function ReadShared($p) {
    # the running game keeps Player.log open for writing; File.ReadAllText would fail on it
    $fs = New-Object System.IO.FileStream($p, 'Open', 'Read', 'ReadWrite, Delete')
    try { (New-Object System.IO.StreamReader($fs, (New-Object System.Text.UTF8Encoding $false), $true)).ReadToEnd() } finally { $fs.Dispose() }
}
# files of a working ETERNAL V1.2 game folder (the patch does not change these)
$KNOWN = @{
    'UnityPlayer.dll' = 'b057c84fdeaf56566a8d2d47fe5e2f2b77e63ac2117ad080f2610c1ca5037aef'
    'FF7EC_Data\Plugins\x86_64\steam_api64.dll' = 'e6656df4d65b58cbf304817423c5b0baccd526a11da1dcb41482eb3cb1fb9fd0'
    'GameAssembly.dll' = '76f07e70c25b9a6a26841d61f272dd9614028e92b28e1adb9e7d52fc20ef94f0'
    'FF7EC.exe' = '00bd227269f4cb01bd5fbe2e49cf3202a65ac5e55ca9dc798194f4e5887b1a2a'
}

# --- game folder
$here = $PSScriptRoot
$cands = @($GameDir)
$gp = Join-Path $here 'game_path.txt'
if (Test-Path -LiteralPath $gp) { $cands += ([IO.File]::ReadAllText($gp)).Trim().Trim('"') }
$d = $here
while ($d) { $cands += $d; $cands += (Join-Path $d 'FF7EC'); $d = Split-Path $d -Parent }
$cands += 'E:\FINAL FANTASY VII EVER CRISIS ETERNAL V1.2\FF7EC'
$game = $cands | Where-Object { IsGame $_ } | Select-Object -First 1
while (-not $game) {
    $ans = Read-Host '게임 폴더(FF7EC.exe 가 있는 폴더)를 찾지 못했습니다. 경로를 붙여 넣고 Enter (그냥 Enter = 건너뜀)'
    if (-not $ans) { break }
    $ans = $ans.Trim().Trim('"')
    if (IsGame $ans) { $game = $ans } elseif (IsGame (Join-Path $ans 'FF7EC')) { $game = Join-Path $ans 'FF7EC' }
}

Say "FF7EC 한글패치 검은 화면 진단  $(Get-Date -Format s)"
$os = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue
Say "Windows: $($os.Caption) build $($os.BuildNumber)"
Say ''

Say '== 1. 실행 중인 프로그램 (검은 화면이 떠 있는 상태에서 실행하면 가장 정확합니다)'
$procs = Get-Process -Name FF7EC, FF7ECServer, RunAsDate, Launcher -ErrorAction SilentlyContinue
foreach ($p in $procs) { Say ("  {0} (pid {1})  {2}" -f $p.ProcessName, $p.Id, (Mask $p.Path)) }
$serverUp = [bool]($procs | Where-Object { $_.ProcessName -eq 'FF7ECServer' })
$gameUp = [bool]($procs | Where-Object { $_.ProcessName -eq 'FF7EC' })
if (-not $procs) { Say '  (없음)' }
if (-not $serverUp) { Say '  서버가 꺼져 있습니다. 2·3번의 hosts/포트 결과는 "서버 실행 중" 기준이 아닙니다.' }
if ($procs | Where-Object { $_.ProcessName -eq 'RunAsDate' }) { Flag 'RunAsDate.exe 가 실행 중입니다. 새 서버에는 필요 없습니다(Launch.bat 사용 금지).' }
Say ''

Say '== 2. hosts 파일'
$hosts = Join-Path $env:SystemRoot 'System32\drivers\etc\hosts'
$hostLines = @()
try {
    $hi = Get-Item -LiteralPath $hosts -Force
    Say "  읽기 전용: $($hi.IsReadOnly)"
    if ($hi.IsReadOnly) { Flag 'hosts 파일이 읽기 전용입니다. 서버가 게임 주소를 등록할 수 없습니다.' }
    $hostLines = @(Get-Content -LiteralPath $hosts -ErrorAction Stop | Where-Object { $_ -match 'ff7ec' })
    Say "  ff7ec 관련 줄: $($hostLines.Count)"
    $hostLines | Select-Object -First 12 | ForEach-Object { Say "    $_" }
} catch { Flag "hosts 파일을 읽지 못했습니다: $($_.Exception.Message)" }
if ($serverUp -and $hostLines.Count -eq 0) { Flag '서버가 실행 중인데 hosts 에 게임 주소가 없습니다. 백신(V3·알약·Defender 등)의 hosts 보호를 의심하세요.' }
if ($hostLines.Count -gt 0) {
    $name = ($hostLines[0] -split '\s+' | Where-Object { $_ -and $_ -notmatch '^\d' -and $_ -notmatch '^#' -and $_ -ne '::1' } | Select-Object -First 1)
    if ($name) {
        try {
            $ips = [System.Net.Dns]::GetHostAddresses($name) | ForEach-Object { $_.IPAddressToString }
            Say "  $name -> $($ips -join ', ')"
            if (-not ($ips | Where-Object { $_ -eq '127.0.0.1' -or $_ -eq '::1' })) { Flag "게임 주소($name)가 이 PC(127.0.0.1)로 연결되지 않습니다. VPN·DNS 변경 프로그램을 끄세요." }
        } catch { Say "  $name 주소 확인 실패: $($_.Exception.Message)" }
    }
}
Say ''

Say '== 3. 포트 443'
$ls = @(Get-NetTCPConnection -LocalPort 443 -State Listen -ErrorAction SilentlyContinue)
foreach ($c in $ls) {
    $pn = (Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue).ProcessName
    Say ("  {0}:443 <- {1} (pid {2})" -f $c.LocalAddress, $pn, $c.OwningProcess)
    if ($pn -and $pn -ne 'FF7ECServer') { Flag "다른 프로그램($pn)이 443 포트를 쓰고 있습니다. 그 프로그램을 끄고 다시 시도하세요." }
}
if (-not $ls) { Say '  443 을 쓰는 프로그램 없음' }
if ($serverUp -and -not ($ls | Where-Object { (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName -eq 'FF7ECServer' })) { Flag '서버가 실행 중인데 443 포트를 열지 못했습니다(서버 창의 오류 메시지를 확인하세요).' }
if ($serverUp) {
    $tc = New-Object System.Net.Sockets.TcpClient
    try { $ok = $tc.ConnectAsync('127.0.0.1', 443).Wait(3000) } catch { $ok = $false }
    $tc.Close()
    Say "  127.0.0.1:443 접속: $ok"
}
Say ''

Say '== 4. 프록시 / VPN / 백신'
$ie = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue
Say "  시스템 프록시 사용: $($ie.ProxyEnable)  $($ie.ProxyServer)  자동구성: $($ie.AutoConfigURL)"
if ($ie.ProxyEnable -eq 1 -or $ie.AutoConfigURL) { Flag '시스템 프록시가 켜져 있습니다.' }
Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object Status -eq 'Up' | ForEach-Object { Say "  네트워크: $($_.Name) - $($_.InterfaceDescription)" }
Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction SilentlyContinue | ForEach-Object { Say "  백신: $($_.displayName)" }
Say ''

Say '== 5. 그래픽카드'
$gpus = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue)
$gpus | ForEach-Object { Say "  $($_.Name)  (상태 $($_.Status), 드라이버 $($_.DriverVersion))" }
if (($gpus | Where-Object { $_.Status -eq 'OK' }).Count -gt 1) { Flag '사용 중인 그래픽카드가 2개 이상입니다(설치방법.txt 의 검은 화면 1번 참고).' }
Say ''

Say '== 6. 문서 폴더'
$docs = [Environment]::GetFolderPath('MyDocuments')
Say "  $(Mask $docs)"
if ($docs -match 'OneDrive') { Flag '문서 폴더가 OneDrive 안에 있습니다(서버 저장소 이슈 #14 와 같은 조건).' }
Say ''

Say '== 7. 게임 폴더'
if ($game) {
    Say "  $(Mask $game)"
    if ($game -match '[^\x00-\x7F]') { Say '  (경로에 영문이 아닌 글자가 있습니다)' }
    foreach ($rel in 'FF7ECServer.exe', 'items.txt', 'FF7EC_Data\data.unity3d') {
        $p = Join-Path $game $rel
        if (-not (Test-Path -LiteralPath $p)) { Flag "$rel 이 없습니다."; continue }
        $h = (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower()
        $what = switch ($h) { $SERVER_NEW { '새 서버 NeverCrisis 1.0.6f' } $SERVER_OLD { '원래 서버(교체 안 됨)' } $ITEMS_NEW { '1.0.6f 용' } default { '' } }
        Say ("  {0}: {1}... {2}" -f $rel, $h.Substring(0, 16), $what)
        if ($h -eq $SERVER_OLD) { Flag '서버가 교체되지 않았습니다. Install.bat 을 다시 실행하세요.' }
    }
    foreach ($rel in $KNOWN.Keys) {
        $p = Join-Path $game $rel
        if (-not (Test-Path -LiteralPath $p)) { Flag "$rel 이 없습니다."; continue }
        $h = (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower()
        Say ("  {0}: {1}... {2}" -f $rel, $h.Substring(0, 16), $(if ($h -eq $KNOWN[$rel]) { '정상(ETERNAL V1.2)' } else { 'ETERNAL V1.2 와 다름' }))
        if ($h -ne $KNOWN[$rel]) { Flag "$rel 이 정상 동작하는 ETERNAL V1.2 파일과 다릅니다." }
    }
    # octo = the downloaded game data (46.5 GB, about 235,000 files); without it the game stops on a black screen
    $octo = Join-Path $game 'octo'
    if (Test-Path -LiteralPath $octo) {
        Write-Host '  octo 폴더 확인 중 (1~2분 걸릴 수 있습니다)...'
        $n = 0; $bytes = 0
        try {
            foreach ($f in (New-Object System.IO.DirectoryInfo($octo)).EnumerateFiles('*', 'AllDirectories')) { $n++; $bytes += $f.Length }
        } catch { Say "  octo 폴더를 끝까지 읽지 못했습니다: $($_.Exception.Message)" }
        $subs = (Get-ChildItem -LiteralPath $octo -Directory -ErrorAction SilentlyContinue | ForEach-Object Name) -join ', '
        Say ("  octo: 파일 {0:N0}개, {1:N1} GB, 하위 폴더: {2}" -f $n, ($bytes / 1GB), $subs)
        if ($n -lt 200000 -or $bytes -lt 40GB) { Flag ("octo 폴더가 불완전합니다(파일 {0:N0}개, {1:N1} GB). 정상은 약 235,000개, 46.5 GB 입니다. 게임 데이터가 덜 풀렸거나 다른 폴더에 풀렸을 수 있습니다." -f $n, ($bytes / 1GB)) }
        if (-not (Test-Path -LiteralPath (Join-Path $octo 'v1\3001'))) { Flag 'octo\v1\3001 폴더가 없습니다. octo 폴더 구조가 다릅니다(octo\octo 처럼 한 단계 더 들어가 있지 않은지 확인).' }
    } else { Flag 'octo 폴더가 없습니다. 게임 데이터(46.5 GB)가 없으면 TAP TO START 뒤 검은 화면에서 멈춥니다.' }
    $work = Join-Path $game 'FF7EC_KO_Patch'
    $st = Join-Path $work 'state2.json'
    if (Test-Path -LiteralPath $st) {
        try {
            $j = [IO.File]::ReadAllText($st) | ConvertFrom-Json
            Say "  설치된 부분: $($j.parts -join ', ')  (설치 시각 $($j.installed))"
            if ($j.last_result) { $j.last_result.PSObject.Properties | ForEach-Object { Say ("  {0}: {1} {2}/{3}" -f $_.Name, $_.Value.status, $_.Value.applied, $_.Value.total) } }
        } catch { Say "  state2.json 읽기 실패: $($_.Exception.Message)" }
    } else { Flag '한글패치 설치 기록(state2.json)이 없습니다.' }
} else { Flag '게임 폴더를 찾지 못해 7번을 건너뛰었습니다.' }
Say ''

Say '== 8. 로그 사본'
$logs = @(
    @{ src = Join-Path $env:USERPROFILE 'AppData\LocalLow\SquareEnix\FF7EC\Player.log'; dst = 'Player.log' },
    @{ src = Join-Path $env:USERPROFILE 'AppData\LocalLow\SquareEnix\FF7EC\Player-prev.log'; dst = 'Player-prev.log' }
)
if ($game) {
    $logs += @{ src = Join-Path $game 'FF7EC_KO_Patch\patch2.log'; dst = 'patch2.log' }
    $logs += @{ src = Join-Path $game 'FF7EC_KO_Patch\ff7ko_launch.log'; dst = 'ff7ko_launch.log' }
    $logs += @{ src = Join-Path $game 'FF7EC_KO_Patch\state2.json'; dst = 'state2.json' }
    $logs += @{ src = Join-Path $game 'launcher.log'; dst = 'launcher.log' }
    Get-ChildItem -LiteralPath (Join-Path $game 'data') -Filter *.log -ErrorAction SilentlyContinue | ForEach-Object { $logs += @{ src = $_.FullName; dst = 'server_' + $_.Name } }
}
foreach ($l in $logs) {
    if (Test-Path -LiteralPath $l.src) {
        try { $t = Mask (ReadShared $l.src) } catch { Say "  읽기 실패: $($l.dst) - $($_.Exception.Message)"; continue }
        [IO.File]::WriteAllText((Join-Path $out $l.dst), $t, (New-Object System.Text.UTF8Encoding $false))
        $fi = Get-Item -LiteralPath $l.src
        Say ("  {0} ({1} KB, {2})" -f $l.dst, [math]::Ceiling($fi.Length / 1KB), $fi.LastWriteTime.ToString('s'))
        if ($l.dst -like 'Player*.log') {
            $from = [regex]::Match($t, 'Loading player data from (.+)').Groups[1].Value.Trim()
            if ($from) { Say "    실행된 게임: $from" }
            $occ = [regex]::Matches($t, 'Octo caching is ready: occupied=(\d+)')
            if ($occ.Count) {
                $v = [int64]$occ[$occ.Count - 1].Groups[1].Value
                Say ("    게임 데이터 캐시: {0:N1} GB" -f ($v / 1GB))
                if ($v -eq 0) { Flag "$($l.dst): 게임이 octo 폴더의 데이터를 하나도 찾지 못했습니다(occupied=0). 검은 화면의 원인입니다." }
            }
        }
    } else { Say "  없음: $($l.dst)" }
}
Say ''
Say '== 요약'
if ($flags.Count) { $flags | ForEach-Object { Say "  - $_" } } else { Say '  눈에 띄는 문제를 찾지 못했습니다. 로그를 함께 보내 주세요.' }

[IO.File]::WriteAllText((Join-Path $out '진단결과.txt'), (Mask ($report -join "`r`n")), (New-Object System.Text.UTF8Encoding $true))
if (-not $OutDir) { $OutDir = [Environment]::GetFolderPath('Desktop') }
$zip = Join-Path $OutDir "FF7EC_진단_$stamp.zip"
Compress-Archive -Path (Join-Path $out '*') -DestinationPath $zip -Force
Remove-Item -LiteralPath $out -Recurse -Force
Write-Host ''
Write-Host "진단 파일을 만들었습니다: $zip"
Write-Host '이 ZIP 파일을 패치 제작자에게 보내 주세요. (Windows 사용자 이름과 PC 이름은 가려져 있습니다)'
