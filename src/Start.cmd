@echo off
setlocal
cd /d "%~dp0"
if not exist "current.txt" goto first
set "tag="
for /f "delims=" %%T in ('findstr.exe /r /x "[0-9][0-9a-zA-Z.-]*" "current.txt"') do set "tag=%%T"
if not defined tag goto problem
if not exist "versions\%tag%\ready.json" goto problem
if not exist "versions\%tag%\PoB2-ClientTW.exe" goto problem
cd /d "versions\%tag%"
start "" "PoB2-ClientTW.exe"
exit /b 0
:first
call "%~dp0Update.cmd"
if exist "%~dp0current.txt" goto ready
exit /b 1
:ready
"%~dp0Start.cmd"
:problem
echo No valid release was found. Run Update.cmd --force or Rollback.cmd.
pause
exit /b 1
