@echo off
REM Builds a single-file Windows executable. Requires Python 3.9+ from python.org (includes Tkinter).
python -m pip install pyinstaller
python -m PyInstaller --noconsole --onefile --name PhotoStudioManager main.py
echo.
echo Done. Your file: dist\PhotoStudioManager.exe
pause
