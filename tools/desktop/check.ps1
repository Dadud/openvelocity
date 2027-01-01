# Starts the built program on a Windows machine without a wheel, the way a person gets it, and looks at both windows.
# A picture of each goes into the log as text. Nothing is written anywhere: there is no wheel and no stock file.
param([string]$Folder)
$ErrorActionPreference = 'Stop'
$exe = Join-Path $Folder 'OpenVelocity.exe'
Get-ChildItem $Folder -Recurse -File | ForEach-Object { Set-Content -LiteralPath $_.FullName -Stream Zone.Identifier -Value "[ZoneTransfer]`r`nZoneId=3" }
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
function Look($name, [string[]]$arguments, $wanted) {
  $told = Join-Path $env:TEMP "$name.json"
  Remove-Item $told -ErrorAction Ignore
  $line = (@('--check', $told) + $arguments | ForEach-Object { '"' + $_ + '"' }) -join ' '
  # Start-Process would go through the desktop, which asks a person about a downloaded program first.
  $how = New-Object Diagnostics.ProcessStartInfo $exe, $line
  $how.UseShellExecute = $false
  $p = [Diagnostics.Process]::Start($how)
  Write-Output "$name started"
  $black = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p.Id)" | Where-Object Name -eq 'conhost.exe')
  for ($i = 0; $i -lt 20 -and -not $p.HasExited; $i++) {
    Start-Sleep -Milliseconds 900
    if ($i -ge 2) {
      $b = New-Object Drawing.Bitmap ([Windows.Forms.Screen]::PrimaryScreen.Bounds.Width), ([Windows.Forms.Screen]::PrimaryScreen.Bounds.Height)
      [Drawing.Graphics]::FromImage($b).CopyFromScreen(0, 0, 0, 0, $b.Size)
      if (-not $p.HasExited) { $b.Save("$env:TEMP\$name.jpg", [Drawing.Imaging.ImageFormat]::Jpeg) }
    }
  }
  $ended = $p.WaitForExit(40000)
  if (-not $ended) { taskkill /T /F /PID $p.Id | Out-Null }
  # whatever is left of it would keep this check's output open for ever
  Get-Process msedgewebview2, OpenVelocity -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore
  Write-Output "$name ended by itself: $ended"
  Get-ChildItem (Join-Path $Folder 'notes') -Filter error.txt -ErrorAction Ignore | Get-Content
  Write-Output "PICTURE $name $([Convert]::ToBase64String([IO.File]::ReadAllBytes("$env:TEMP\$name.jpg")))"
  if (-not $ended) { throw "$name didn't end" }
  if (-not (Test-Path $told)) { throw "$name said nothing (exit code $($p.ExitCode))" }
  $answer = Get-Content $told -Raw
  Write-Output $answer
  if ($black) { throw "$name opened a command window" }
  if ($answer -notmatch $wanted -or -not ($answer | ConvertFrom-Json).ready) { throw "$name isn't what it should be" }
}
Look 'app' @() "(?s)No wheel found.*Wheel settings.*can't be used"   # the firmware file here isn't one
$firmware = (Get-ChildItem (Join-Path $Folder 'firmware') -Filter *.ovfw)[0].FullName
Look 'change' @('--change', 'ours', $firmware, '--stock', (Join-Path $Folder 'stock\none.bin'), '--notes', (Join-Path $Folder 'notes')) 'STOPPED: No usable copy'
Write-Output 'Both windows work.'
