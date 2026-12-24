# Start a separate, temporary desktop instance. No machine or user settings are changed.
[CmdletBinding(DefaultParameterSetName='Existing')]
param([Parameter(Mandatory,ParameterSetName='Existing')][guid]$Thread,
      [Parameter(Mandatory,ParameterSetName='Existing')][guid]$Turn,
      [Parameter(Mandatory,ParameterSetName='Next')][switch]$NextTurn,
      [Parameter(ParameterSetName='Next')][switch]$MusicLoop,
      [Parameter(ParameterSetName='Next')][switch]$Guided,
      [Parameter(ParameterSetName='Existing')][switch]$StartAtHome,
      [ValidatePattern('^[a-f0-9]{32}$')][string]$Reuse,
      [string]$Relay = "$PSScriptRoot\bin\Release\net10.0\AutoMeRelay.exe")
$ErrorActionPreference = 'Stop'
if($Guided){if ($Reuse){throw 'Guided mode needs a new profile'}; $MusicLoop=$true}
if ($NextTurn -eq $false -and ($Thread -eq [guid]::Empty -or $Turn -eq [guid]::Empty)) {throw 'Specify valid thread and turn IDs.'}
$pkg=Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1
if (!$pkg) {throw 'Install the Windows Store Codex desktop app first.'}
$client=Join-Path $pkg.InstallLocation 'app\ChatGPT.exe'
$cli=Join-Path $pkg.InstallLocation 'app\resources\codex.exe'
$root=Join-Path $env:LOCALAPPDATA ('AutoMe\relay\'+[guid]::NewGuid().ToString('N'))
$logRoot=Join-Path $env:LOCALAPPDATA "Codex\Logs"
$profile=Join-Path $root 'desktop'
if ($Reuse) {
    $previous=Join-Path $env:LOCALAPPDATA ("AutoMe\relay\"+$Reuse)
    $previousPid=[int](Get-Content -LiteralPath (Join-Path $previous 'desktop.pid'))
    if (Get-Process -Id $previousPid -ErrorAction SilentlyContinue) {throw 'Previous instance is still open.'}
    $profile=Join-Path $previous 'desktop'
    if (!(Test-Path -LiteralPath $profile)) {throw 'No previous test desktop.'}
    if(Get-CimInstance Win32_Process -Filter "Name='ChatGPT.exe'" | Where-Object {$_.CommandLine -and $_.CommandLine.Contains($profile)}) {throw 'This profile is already in use.'}
}
foreach($item in @($client,$cli,$Relay)) {if(!(Test-Path -LiteralPath $item)) {throw "Missing $item"}}
[void](New-Item -Path $root -ItemType Directory -Force)
[void](New-Item -Path $profile -ItemType Directory -Force)
$start=[Diagnostics.ProcessStartInfo]::new()
$start.FileName=$client
$start.WorkingDirectory=Split-Path $client
$start.UseShellExecute=$false
$start.Arguments="--user-data-dir=""$profile"""
if ($MusicLoop) { $start.Arguments+=" codex://threads/new" }
if (!$NextTurn -and !$StartAtHome) { $start.Arguments+=" codex://threads/$Thread" }
# Do not hand this command's MCP connections to the new client.
foreach ($key in @($start.EnvironmentVariables.Keys)) {
    if ($key -like 'CODEX_*' -and $key -ne 'CODEX_HOME') { $start.EnvironmentVariables.Remove($key) }
}
$start.EnvironmentVariables['CODEX_ELECTRON_USER_DATA_PATH']=$profile
$start.EnvironmentVariables['CODEX_CLI_PATH']=(Resolve-Path -LiteralPath $Relay).Path
$start.EnvironmentVariables['AUTOME_REAL_CLI']=$cli
$start.EnvironmentVariables['AUTOME_GUIDED']=if($Guided){'1'}else{'0'}
$start.EnvironmentVariables['AUTOME_MULTI']=if($MusicLoop){'1'}else{'0'}
$start.EnvironmentVariables['AUTOME_THREAD']=if ($NextTurn) {'next'} else {$Thread.ToString()}
$start.EnvironmentVariables['AUTOME_TURN']=if ($NextTurn) {'next'} else {$Turn.ToString()}
$start.EnvironmentVariables['AUTOME_OUT']=$root
$start.EnvironmentVariables['AUTOME_LOGS']=$logRoot
$clientProcess=[Diagnostics.Process]::Start($start)
[IO.File]::WriteAllText((Join-Path $root 'desktop.pid'),$clientProcess.Id.ToString())
[pscustomobject]@{ Desktop=$clientProcess.Id; Folder=$root }
