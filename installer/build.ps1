# Builds installer\output\OpenMidiEncoders-<version>-setup.exe
# Needs: pip install -r requirements.txt pyinstaller, and Inno Setup 6.
# -NoKofi leaves the Ko-fi link out of Settings → About.
param([switch]$NoKofi)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$version = (Select-String -Path "$root\src\openmidiencoders\__init__.py" -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Inno Setup 6 (ISCC.exe) not found' }

Write-Host "OpenMidiEncoders $version"
$env:PYTHONPATH = "$root\src"
python -m openmidiencoders.gui.icon "$PSScriptRoot\OpenMidiEncoders.ico"
if ($LASTEXITCODE) { throw 'icon failed' }
$options = "$root\src\openmidiencoders\build_options.py"
$kept = [IO.File]::ReadAllText($options)
if ($NoKofi) { [IO.File]::WriteAllText($options, ($kept -replace 'KOFI = True', 'KOFI = False')); Write-Host 'without Ko-fi' }
try {
    python -m PyInstaller --noconfirm --clean --log-level WARN --distpath "$root\build\dist" --workpath "$root\build\work" "$PSScriptRoot\OpenMidiEncoders.spec"
    if ($LASTEXITCODE) { throw 'PyInstaller failed' }
} finally { [IO.File]::WriteAllText($options, $kept) }
# antivirus scanners can hold the new setup.exe while Inno Setup writes its icon: try again
for ($try = 1; $try -le 3; $try++) {
    & $iscc /Q "/DAppVersion=$version" "$PSScriptRoot\OpenMidiEncoders.iss"
    if (-not $LASTEXITCODE) { break }
    if ($try -eq 3) { throw 'Inno Setup failed' }
    Start-Sleep -Seconds 3
}
Get-Item "$PSScriptRoot\output\OpenMidiEncoders-$version-setup.exe"
