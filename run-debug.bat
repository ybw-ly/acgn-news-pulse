@echo off
rem Dimension Pulse - run in foreground with console logs
cd /d "%~dp0"
"C:\py\python.exe" -X utf8 "%~dp0server\app.py"
