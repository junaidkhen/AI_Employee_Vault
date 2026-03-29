@echo off
echo ============================================
echo  AI Employee - Restart Watcher + Test
echo ============================================

:: 1. Kill old filesystem_watcher
echo [1] Stopping old filesystem_watcher...
taskkill /F /FI "WINDOWTITLE eq filesystem_watcher*" /T 2>nul
taskkill /F /IM python.exe /FI "MEMUSAGE gt 1" 2>nul
timeout /t 2 /nobreak >nul

:: 2. Run test directly (bypasses old running watcher)
echo [2] Running direct test with new code...
cd /d "E:\Junaid\Hackathon-0\AI_Employee_Vault"
python test_new_flow.py

echo.
echo [3] Restarting filesystem_watcher with new code...
start "filesystem_watcher" /MIN python "E:\Junaid\Hackathon-0\AI_Employee_Vault\Watcher\filesystem_watcher.py"
echo filesystem_watcher restarted!

pause
