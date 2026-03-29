@echo off
title AI Employee - Stop Watchers
echo.
echo  Stopping AI Employee Watchers...
echo.

taskkill /fi "WindowTitle eq GmailWatcher" /f > nul 2>&1
taskkill /fi "WindowTitle eq FilesystemWatcher" /f > nul 2>&1
taskkill /fi "WindowTitle eq WhatsAppWatcher" /f > nul 2>&1

echo  Done. All watchers stopped.
echo.
pause
