# Compiles PyInstaller's bootloader from source and installs it over the pip-shipped one.
#
# Why: the bootloader that pip's PyInstaller wheel ships is a prebuilt stub whose exact bytes are
# shared by millions of apps (malware among them), so Windows Defender's content model flags apps
# built with it (e.g. Trojan:Win32/Bearfoos.A!ml). Compiling your own bootloader gives the final
# .exe unique launcher bytes and clears that false positive. No application code changes.
#
# Run this ONCE after installing or upgrading PyInstaller, before installer\build.ps1.
# Needs: the Microsoft C++ build tools (Visual Studio or Build Tools, "Desktop development with C++").
$ErrorActionPreference = 'Stop'

$ver = (python -c "import PyInstaller, sys; sys.stdout.write(PyInstaller.__version__)")
if ($LASTEXITCODE) { throw 'PyInstaller is not installed in this Python' }
$dest = python -c "import PyInstaller, os, sys; sys.stdout.write(os.path.join(os.path.dirname(PyInstaller.__file__), 'bootloader', 'Windows-64bit-intel'))"
Write-Host "PyInstaller $ver -> $dest"

# find vcvars64.bat (MSVC)
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) { throw 'Visual Studio Installer (vswhere.exe) not found; install the MSVC C++ build tools' }
$vsPath = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $vsPath) { throw 'MSVC x64 C++ tools not found; install "Desktop development with C++"' }
$vcvars = Join-Path $vsPath 'VC\Auxiliary\Build\vcvars64.bat'
if (-not (Test-Path $vcvars)) { throw "vcvars64.bat not found at $vcvars" }

$work = Join-Path $env:TEMP "pyi-bootloader-$ver"
Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Path $work | Out-Null
Write-Host "Downloading PyInstaller $ver source..."
python -m pip download --no-binary :all: --no-deps "pyinstaller==$ver" -d $work
if ($LASTEXITCODE) { throw 'pip download failed' }

$sdist = Get-ChildItem $work -Filter 'pyinstaller-*.tar.gz' | Select-Object -First 1
tar -xzf $sdist.FullName -C $work
$srcRoot = Join-Path $work "pyinstaller-$ver"
$boot = Join-Path $srcRoot 'bootloader'

Write-Host "Compiling bootloader (MSVC)..."
# waf needs its own dir on PYTHONPATH (do not use python -I)
cmd /c "`"$vcvars`" >nul 2>&1 && cd /d `"$boot`" && set PYTHONPATH=$boot && python waf all"
if ($LASTEXITCODE) { throw 'bootloader compile failed' }

$built = Join-Path $srcRoot 'PyInstaller\bootloader\Windows-64bit-intel'
if (-not (Test-Path (Join-Path $built 'run.exe'))) { throw 'compile produced no run.exe' }
if (-not (Test-Path "$dest.prebuilt")) { Copy-Item $dest "$dest.prebuilt" -Recurse -Force }  # keep the original once
Copy-Item "$built\*" $dest -Force
Write-Host "Installed self-compiled bootloader:"
Get-ChildItem $dest -Filter '*.exe' | Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize
