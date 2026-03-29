@echo off
title AI Employee - Watchers
echo.
echo  ==========================================
echo   AI Employee Watchers - Manual Start
echo  ==========================================
echo.

set VAULT=E:\Junaid\Hackathon-0\AI_Employee_Vault
set PYTHON=python

echo  [1] Starting FilesystemWatcher...
start "FilesystemWatcher" /min %PYTHON% "%VAULT%\Watcher\filesystem_watcher.py"
timeout /t 2 /nobreak > nul

echo  [2] Starting GmailWatcher...
start "GmailWatcher" /min %PYTHON% "%VAULT%\Watcher\gmail_watcher.py"
timeout /t 2 /nobreak > nul

echo  [3] Starting WhatsAppWatcher...
start "WhatsAppWatcher" %PYTHON% "%VAULT%\Watcher\whatsapp_watcher.py"

echo.
echo  All watchers started!
echo  - FilesystemWatcher: minimized
echo  - GmailWatcher:      minimized
echo  - WhatsAppWatcher:   visible (browser needed)
echo.
pause
