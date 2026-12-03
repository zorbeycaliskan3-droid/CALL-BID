@echo off
title FX Vol Dashboard
echo Starting FX Vol Dashboard on port 8511...
echo.
echo Keep this window open while you use the app.
echo Close it or press Ctrl+C to stop.
echo.
cd /d "%~dp0FX_Vol_Dashboard"
python -m streamlit run fx_vol_dashboard.py --server.port 8511
pause
