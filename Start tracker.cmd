@echo off
setlocal
cd /d "%~dp0"
echo Starting Folio. Keep this window open while you use the dashboard.
echo The first run may download Python and Streamlit with uv.
uv run --locked streamlit run app.py
if errorlevel 1 (
    echo.
    echo The tracker stopped. See the message above and the steps in README.md.
    pause
)
