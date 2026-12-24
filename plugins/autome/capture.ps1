# Windows PowerShell 5.1. Never focus a control or press keys.
param([int]$Owner, [long]$Window)
$ErrorActionPreference = 'Stop'
$env:LIB = ''
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Drawing,UIAutomationClient,UIAutomationTypes,System.Runtime.WindowsRuntime
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @"
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
public static class ComposerFrame {
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr window, IntPtr dc, uint flags);
 [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
 public static bool HasCaret(Bitmap bmp) {
   for (int x=0;x<Math.Min(8,bmp.Width);x++) {
     int run=0;
     for(int y=0;y<bmp.Height;y++) {
       if(Math.Abs(bmp.GetPixel(x,y).G-bmp.GetPixel(bmp.Width-1,0).G)>85) run++; else run=0;
       if(run>=12) return true;
     }
   }
   return false;
 }
 public static byte[] Pixels(Bitmap src,int factor) {
   int w=src.Width*factor+48,h=src.Height*factor+48;
   using(var bmp=new Bitmap(w,h,PixelFormat.Format32bppArgb)) {
     using(var g=Graphics.FromImage(bmp)) {
       g.Clear(src.GetPixel(src.Width-1,0));
       g.InterpolationMode=System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
       g.DrawImage(src,new Rectangle(24,24,w-48,h-48));
     }
     var data=bmp.LockBits(new Rectangle(0,0,w,h),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
     byte[] bytes=new byte[w*h*4];
     Marshal.Copy(data.Scan0,bytes,0,bytes.Length);
     bmp.UnlockBits(data);
     int bg=bytes[1], max=0;
     for(int i=0;i<bytes.Length;i+=4) max=Math.Max(max,Math.Abs(bytes[i+1]-bg));
     if(max<12) throw new Exception("blank");
     for(int i=0;i<bytes.Length;i+=4) {
       byte value=(byte)Math.Max(0,255-(Math.Abs(bytes[i+1]-bg)*285/max));
       bytes[i]=bytes[i+1]=bytes[i+2]=value;bytes[i+3]=255;
     }
     return bytes;
   }
 }
}
"@
[void][Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (!$engine) { throw 'Windows OCR unavailable' }
$asTask=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetGenericArguments().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1'
} | Select-Object -First 1
$asTask=$asTask.MakeGenericMethod([Windows.Media.Ocr.OcrResult])
function Read-Crop([Drawing.Bitmap]$Picture,[int]$Scale) {
    $bytes=[ComposerFrame]::Pixels($Picture,$Scale)
    $buffer=[System.Runtime.InteropServices.WindowsRuntime.WindowsRuntimeBufferExtensions]::AsBuffer($bytes)
    $software=[Windows.Graphics.Imaging.SoftwareBitmap]::CreateCopyFromBuffer($buffer,
        [Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8,($Picture.Width*$Scale+48),($Picture.Height*$Scale+48),
        [Windows.Graphics.Imaging.BitmapAlphaMode]::Ignore)
    try {
        $task=$asTask.Invoke($null,@($engine.RecognizeAsync($software)))
        if (!$task.Wait(5000)) { throw 'OCR timeout' }
        return (($task.Result.Lines | ForEach-Object { $_.Text }) -join ' ').Trim()
    } finally { $software.Dispose() }
}
function Get-EmptyComposer {
    $app=Get-Process -Id $Owner
    if ($app.MainWindowHandle.ToInt64() -ne $Window) {throw 'Window changed'}
    if ($app.Path -notlike '*\WindowsApps\OpenAI.Codex_*\app\ChatGPT.exe' -or !$app.MainWindowHandle.ToInt64()) {throw 'No visible Codex window'}
    $root=[System.Windows.Automation.AutomationElement]::FromHandle($app.MainWindowHandle)
    $q=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit)
    $edits=@($root.FindAll([System.Windows.Automation.TreeScope]::Descendants,$q) | Where-Object {
        !$_.Current.IsOffscreen -and $_.Current.ClassName -match '\bProseMirror\b' -and $_.Current.Name -eq 'Work with Codex'
    })
    if ($edits.Count -ne 1) { throw 'Need one visible Work with Codex field' }
    $editor=$edits[0]
    $pattern=$editor.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
    if ($pattern.Current.Value.Trim().Length -ne 0) { throw 'Composer has a draft' }
    $r=$root.Current.BoundingRectangle
    $box=$editor.Current.BoundingRectangle
    $rect=[Drawing.Rectangle]::new($box.X-$r.X,$box.Y-$r.Y,$box.Width,$box.Height)
    if ($rect.Left -lt 0 -or $rect.Top -lt 0 -or $rect.Right -gt $r.Width -or $rect.Bottom -gt $r.Height -or
        $rect.Width -lt 70 -or $rect.Height -lt 10 -or $rect.Height -gt 700 -or $r.Width*$r.Height -gt 36000000) {throw 'Invalid field bounds'}
    return @{handle=$app.MainWindowHandle; area=$rect; window=$r}
}
function Get-Preview {
    $frame=Get-EmptyComposer
    $bmp=[Drawing.Bitmap]::new([int]$frame.window.Width,[int]$frame.window.Height)
    try {
        $g=[Drawing.Graphics]::FromImage($bmp)
        $dc=$g.GetHdc()
        try { $ok=[ComposerFrame]::PrintWindow($frame.handle,$dc,2) }
        finally { $g.ReleaseHdc($dc); $g.Dispose() }
        if (!$ok) { throw 'Window unavailable' }
        $after=Get-EmptyComposer
        if ($frame.handle -ne $after.handle -or $frame.area -ne $after.area -or $frame.window -ne $after.window) {throw 'Composer moved'}
        return $bmp.Clone($frame.area,[Drawing.Imaging.PixelFormat]::Format24bppRgb)
    } finally { $bmp.Dispose() }
}
$old=[ComposerFrame]::SetThreadDpiAwarenessContext([IntPtr](-4))
try {
    for ($attempt=0;$attempt -lt 8;$attempt++) {
        $crop=Get-Preview
        if (![ComposerFrame]::HasCaret($crop)) {break}
        $crop.Dispose()
        if ($attempt -eq 7) {throw 'Caret obscured the first letter'}
        Start-Sleep -Milliseconds 140
    }
    try {
        $first=Read-Crop $crop 1
        $second=if ($crop.Width*2+48 -le [Windows.Media.Ocr.OcrEngine]::MaxImageDimension) {Read-Crop $crop 2} else {''}
        @{first=$first;second=$second;language=$engine.RecognizerLanguage.LanguageTag} | ConvertTo-Json -Compress
    } finally {$crop.Dispose()}
} finally {[void][ComposerFrame]::SetThreadDpiAwarenessContext($old)}
