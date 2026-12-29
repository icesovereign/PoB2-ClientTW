@echo off
setlocal
cd /d "%~dp0"
if not exist "kit\deps" mkdir "kit\deps"
set "host=kit\deps\PythonHost-%RANDOM%-%RANDOM%.exe"
"%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /codepage:65001 /platform:x64 /define:STANDALONE /r:System.IO.Compression.dll /out:"%host%" "kit\PythonHost.cs" "kit\Transfer.cs"
if errorlevel 1 goto failed
"%host%" %*
set "status=%errorlevel%"
if exist "%host%" del /q "%host%"
if not "%status%"=="0" goto failed
echo Done.
if not defined TW_BATCH pause
exit /b 0
:failed
echo Update failed. An existing active release has been preserved.
if not defined TW_BATCH pause
exit /b 1
