@echo off
title FX Vol Dashboard
echo Starting FX Vol Dashboard...
echo.
echo Keep this window open while you use the app.
echo Close it or press Ctrl+C to stop.
echo.
cd /d "%~dp0FX_Vol_Dashboard"
python -m streamlit run app.py
pause
