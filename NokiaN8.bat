@echo off
rem Nokia N8 (RM-596 111.040.1511) in a window; its memory is kept in build\drives\nokia-n8-rm596-v111-euro2
rem   NokiaN8.bat --fresh    factory-fresh phone (erases that memory)
cd /d "%~dp0"
python scripts\win\run.py --device nokia-n8-rm596-v111-euro2 --qmp 4489 --serial-log build\logs\n8-serial.log %*
if errorlevel 1 pause
