param([string]$Goal='Plan a delay and reverb chain for a synth',
      [ValidateRange(0,2)][int]$Limit=0,
      [ValidateSet('guided','preview')][string]$Mode='guided',
      [switch]$Interactive)
$ErrorActionPreference='Stop'
if ($Interactive) {
    Write-Host 'AutoMe  /  Guided music planning'
    Write-Host "Default goal is $Goal"
    $inputGoal=Read-Host 'Type your goal or press Enter for the default'
    if ($inputGoal.Trim()) {$Goal=$inputGoal.Trim()}
    $response=Read-Host 'How many automatic follow-ups? 0 for preview only, 1 or 2'
    if ($response -notin @('0','1','2')) {throw 'Choose 0, 1 or 2'}
    $Limit=[int]$response
    if (!$Limit){$Mode='preview'}
    Write-Host 'A planning-only note will follow your goal. Only verified music suggestions may be sent.'
    Write-Host 'Keep the test chat focused. To stop, press Ctrl+C here. The current turn may still finish.'
}
$env:LIB=''
$relay=Join-Path $PSScriptRoot '..\relay'
dotnet build "$relay\AutoMeRelay.csproj" -c Release --nologo -v:q
if ($LASTEXITCODE){throw 'Build failed'}
$info=& "$relay\launch.ps1" -NextTurn -Guided
Write-Output ("AUTOME_PID="+$info.Desktop+";AUTOME_DIR="+(Split-Path $info.Folder -Leaf))
Write-Output ("Guided test folder "+$info.Folder)
Start-Sleep -Seconds 12
for ($i=0;$i -lt 30;$i++) {
    $window=(Get-Process -Id $info.Desktop).MainWindowHandle.ToInt64()
    if($window -and (Test-Path -LiteralPath "$($info.Folder)\guided")){break}
    Start-Sleep -Seconds 1
}
if(!$window){throw 'No test desktop'}
if (!(Test-Path -LiteralPath "$($info.Folder)\guided")) {throw 'Relay did not arm guided mode. Nothing sent.'}
[IO.File]::WriteAllText("$($info.Folder)\goal.txt",$Goal)
python -B -u "$PSScriptRoot\guide.py" (Split-Path $info.Folder -Leaf) $window --limit $Limit --mode $Mode
if ($LASTEXITCODE){throw "Pilot paused. Check the test window for a draft."}
Write-Output 'Loop stopped. The last prediction is unsent.'
