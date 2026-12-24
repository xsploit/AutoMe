# Console display for a single prediction. No clipboard or chat interaction.
[CmdletBinding(DefaultParameterSetName='Next')]
param([Parameter(Mandatory,ParameterSetName='Existing')][guid]$Thread,
      [Parameter(Mandatory,ParameterSetName='Existing')][guid]$Turn)
$ErrorActionPreference='Stop'
if (!(Get-Command dotnet -ErrorAction SilentlyContinue) -or !((dotnet --list-runtimes) -match '^Microsoft.NETCore.App 10\.')) {
    throw 'The x64 .NET 10 runtime is required.'
}
if (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'bin/Release/net10.0/AutoMeRelay.exe'))) {
    throw 'Build first from the repository root with dotnet build relay -c Release'
}
Write-Host 'AutoMe | Direct prediction preview'
Write-Host 'A separate desktop window will open. Quit it from File > Quit ChatGPT when finished.'
if ($PSCmdlet.ParameterSetName -eq 'Existing') {
    Write-Host 'Open the selected chat from its sidebar once the window has finished loading.'
    $info=& "$PSScriptRoot\launch.ps1" -Thread $Thread -Turn $Turn -StartAtHome
} else {
    Write-Host 'Use the test window for one normal prompt. AutoMe will never send one.'
    $info=& "$PSScriptRoot\launch.ps1" -NextTurn
}
$until=(Get-Date).AddMinutes(10)
$stateFile=Join-Path $info.Folder 'state.txt'
$resultFile=Join-Path $info.Folder 'prediction.json'
Write-Host ("Local run folder: " + $info.Folder)
$previous=''
while((Get-Date) -lt $until) {
    if (Test-Path -LiteralPath $resultFile) {
        $data=Get-Content -Raw -LiteralPath $resultFile -Encoding UTF8 | ConvertFrom-Json
        if ($data.source -eq 'thread/sample' -and $data.suggestion) {
            Write-Host 'Native suggestion'
            Write-Host ($data.suggestion -replace '[\x00-\x09\x0b-\x1f\x7f-\x9f]', '')
            Write-Host 'Preview only. Nothing was accepted or sent by AutoMe.'
            return
        }
    }
    if (!(Get-Process -Id $info.Desktop -ErrorAction SilentlyContinue)) {Write-Host 'Test window exited.'; return}
    if (Test-Path -LiteralPath $stateFile) {
        $state=Get-Content -LiteralPath $stateFile -Encoding UTF8 -ErrorAction SilentlyContinue
        if ($state -and $state -ne $previous) {
            Write-Host $state
            $previous=$state
            if ($state -in @('suppressed','no-desktop-confirmation','turn-unavailable','no-suggestion','no-result','invalid-suggestion','expired','missing-desktop-pid','ambiguous-samples')) { return }
        }
    }
    Start-Sleep -Milliseconds 450
}
Write-Host 'Timed out without a confirmed prediction. Quit the test window to end the relay.'
