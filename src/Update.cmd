@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
if exist "kit\deps\py\ready" if exist "kit\deps\py\python.exe" goto embedded
py -3 -c "import struct,sys;sys.exit(sys.version_info < (3,11) or struct.calcsize('P')!=8)" >nul 2>nul
if not errorlevel 1 goto systempy
echo Preparing a local copy of Python 3.12 for the builder ...
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop';$ProgressPreference='SilentlyContinue';$d=Join-Path (Get-Location) 'kit\deps';[void][IO.Directory]::CreateDirectory($d);$f=Join-Path $d 'python.zip';$h=[Security.Cryptography.SHA256]::Create();function Test-PythonZip { [IO.File]::Exists($f) -and ([BitConverter]::ToString($h.ComputeHash([IO.File]::ReadAllBytes($f)))).Replace('-','') -eq '4ACBED6DD1C744B0376E3B1CF57CE906F9DC9E95E68824584C8099A63025A3C3' };if(!(Test-PythonZip)){Invoke-WebRequest -UseBasicParsing -TimeoutSec 180 -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' -OutFile $f};if(!(Test-PythonZip)){throw 'Invalid Python archive'};[void][Reflection.Assembly]::Load('System.IO.Compression.FileSystem, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089');$dir=Join-Path $d 'py';[void][IO.Directory]::CreateDirectory($dir);$zip=[IO.Compression.ZipFile]::OpenRead($f);try{foreach($e in $zip.Entries){if($e.Name -ne $e.FullName){throw 'Unexpected Python zip entry'};[IO.Compression.ZipFileExtensions]::ExtractToFile($e,(Join-Path $dir $e.Name),$true)}}finally{$zip.Dispose()};[IO.File]::WriteAllLines((Join-Path $dir 'python312._pth'),[string[]]@('python312.zip','.','..\..'),[Text.Encoding]::ASCII);[IO.File]::WriteAllText((Join-Path $dir 'ready'),'3.12.10')"
if errorlevel 1 goto failed
:embedded
"kit\deps\py\python.exe" -X utf8 "kit\update.py" %*
goto finished
:systempy
py -3 -X utf8 "kit\update.py" %*
:finished
if errorlevel 1 goto failed
echo Done.
if not defined TW_BATCH pause
exit /b 0
:failed
echo Update failed. An existing active release has been preserved.
if not defined TW_BATCH pause
exit /b 1
