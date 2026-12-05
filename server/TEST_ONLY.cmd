@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0quick_install.ps1" -SyntheticOnly -SkipNetwork
pause
