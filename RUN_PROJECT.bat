@echo off
title TariffAware-Net - Differentiable Tariff-Aware Forecasting
color 0B
echo ===============================================================
echo      ⚡ TARIFF-AWARE NET: DECISION-FOCUSED SMART METER AI ⚡
echo             Academic Research Project & Benchmark
echo ===============================================================
echo.
echo Checking Python installation...
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not added to PATH!
    echo Please install Python 3.10+ from python.org and check 'Add python to PATH'.
    pause
    exit /b
)

echo [1/2] Checking required packages...
python -m pip install -r requirements.txt

echo.
echo [2/2] Launching interactive research benchmark dashboard...
echo The dashboard will automatically open in your web browser at http://localhost:8501
echo.
python -m streamlit run app.py

pause
