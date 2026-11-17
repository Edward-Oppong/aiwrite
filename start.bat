@echo off
REM AntiSlop Full-Stack Windows Launcher
REM Starts both FastAPI backend (port 8000) and Streamlit frontend (port 8501)
title AntiSlop Full-Stack Engine
echo ======================================================
echo    Starting AntiSlop Backend and Frontend ...
echo ======================================================
python start.py %*
pause
