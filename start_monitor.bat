@echo off
REM FinSight AI monitor auto-start (used by Scheduled Task "FinSightMonitor" at logon)
cd /d "C:\Users\Admin\Desktop\Python-Codes\Ai-Agents\FinSight AI"
python main.py monitor >> data\monitor_autostart.log 2>&1
