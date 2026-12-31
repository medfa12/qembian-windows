@echo off
rem Nokia 808 PureView (RM-807 113.010.1508) in a window; its memory is kept in build\drives\nokia-808-rm807
rem   Nokia808.bat --fresh    factory-fresh phone (erases that memory)
cd /d "%~dp0"
python scripts\win\run.py --serial-log build\logs\phone-serial.log %*
if errorlevel 1 pause
