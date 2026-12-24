param([Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{32}$')][string]$Run,
      [Parameter(Mandatory)][ValidateRange(1,4)][int]$Step,
      [Parameter(Mandatory)][long]$Window,[switch]$Submit,[switch]$ReadSuggestion)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$folder=Join-Path $env:LOCALAPPDATA "AutoMe\relay\$Run"
$ownerId=[int](Get-Content -LiteralPath "$folder\desktop.pid")
$expected=if($Step -eq 1){'/'}else{'/local/'+(Get-Content "$folder\step1\turn.json" | ConvertFrom-Json).thread}
if ($Submit -and $ReadSuggestion) {throw 'Read only'}
if ($Step -gt 3 -and !$ReadSuggestion) {throw 'Observation only after two follow-ups'}
function Confirm-Target {
    if ((Test-Path "$folder\interrupted") -or (Test-Path "$folder\STOP") -or (!$ReadSuggestion -and (Test-Path "$folder\step$Step"))){throw 'Stopped or already submitted'}
    $app=Get-Process -Id $ownerId
    if ($app.MainWindowHandle.ToInt64() -ne $Window -or $Window -le 0 -or $app.Path -notlike '*\WindowsApps\OpenAI.Codex_*\app\ChatGPT.exe'){throw 'Window mismatch'}
    $process=Get-CimInstance Win32_Process -Filter "ProcessId=$ownerId"
    if(!$process.CommandLine.Contains("--user-data-dir=""$folder\desktop""")){throw 'Wrong desktop profile'}
    $logs=Get-ChildItem "$env:LOCALAPPDATA\Codex\Logs" -Recurse -Filter "*-$ownerId-t0-*.log" -File | Sort-Object LastWriteTime
    $route=$logs | Select-String -Pattern 'ownerRoutePath=([^ ]+)' | Select-Object -Last 1
    if(!$route -or $route.Matches[0].Groups[1].Value -ne $expected){throw 'Wrong route'}
    $script:appRoot=[System.Windows.Automation.AutomationElement]::FromHandle($app.MainWindowHandle)
}
function Find-Controls($type) {
    $q=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,$type)
    $appRoot.FindAll([System.Windows.Automation.TreeScope]::Descendants,$q) | Where-Object {!$_.Current.IsOffscreen}
}
function Get-Composer {
    $edits=@(Find-Controls ([System.Windows.Automation.ControlType]::Edit) | Where-Object {
        $_.Current.ClassName -match '\bProseMirror\b' -and $_.Current.Name -in @('Work with Codex','Do anything')
    })
    if ($edits.Count -ne 1) {throw 'No unique composer'}
    $script:field=$edits[0]
    $edits[0].GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
}
Confirm-Target
if ($Step -eq 1 -and !$ReadSuggestion) {
    # Accessing the Chromium accessibility tree may start its provider asynchronously.
    for ($tryIndex=0; $tryIndex -lt 18; $tryIndex++) {
        try { $null=Get-Composer; break }
        catch { Start-Sleep -Milliseconds 400; Confirm-Target }
    }
}
$editor=Get-Composer
if ($ReadSuggestion) {
    $env:LIB=''
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class DraftKey {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, int k, int l);
}
"@
    for ($i=0;$i -lt 12 -and [DraftKey]::GetForegroundWindow().ToInt64() -ne $Window;$i++){ Start-Sleep -Milliseconds 350 }
    Confirm-Target
    $editor=Get-Composer
    if ($editor.Current.Value.Trim() -or !$field.Current.HasKeyboardFocus -or [DraftKey]::GetForegroundWindow().ToInt64() -ne $Window) {throw 'Need empty focused composer'}
    [void][DraftKey]::PostMessage([IntPtr]$Window,256,9,0x000F0001)
    [void][DraftKey]::PostMessage([IntPtr]$Window,257,9,0xC00F0001)
    Start-Sleep -Milliseconds 600
    Confirm-Target
    $draft=(Get-Composer).Current.Value.Trim()
    if (!$draft){throw 'No suggestion accepted'}
    [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
    Write-Output $draft
    return
}
$message=[IO.File]::ReadAllText("$folder\message$Step.txt")
if (!$message.Trim() -or $message -match '[\r\n]'){throw 'Invalid draft'}
if (!$editor.Current.Value.Trim()) {
    if($Step -ne 1){throw 'Native draft was cleared'}
    $editor.SetValue($message)
    Start-Sleep -Milliseconds 850
}
Confirm-Target
$editor=Get-Composer
if ($editor.Current.Value.Trim() -cne $message){throw 'Draft mismatch'}
$buttons=@(Find-Controls ([System.Windows.Automation.ControlType]::Button) | Where-Object {$_.Current.IsEnabled -and $_.Current.Name -match '^Send\b'})
if (!$Submit) {$buttons | ForEach-Object {$_.Current.Name};return}
if ($buttons.Count -ne 1 -or $buttons[0].Current.Name -notin @('Send','Send message','Send prompt')){throw 'No unique send button'}
$send=$buttons[0].GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
Confirm-Target
if ($editor.Current.Value.Trim() -cne $message){throw 'Draft changed'}
if ($Step -gt 1 -and (!$field.Current.HasKeyboardFocus -or !(Test-Path "$folder\step$($Step-1)\native.txt") -or [IO.File]::ReadAllText("$folder\step$($Step-1)\native.txt") -cne $message)){throw 'Lost native draft'}
$send.Invoke()
