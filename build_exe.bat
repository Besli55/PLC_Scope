@echo off
python -m pip install -r requirements.txt || goto :err
python -m unittest test_core || goto :err
python -m PyInstaller --noconfirm --clean --onefile --windowed --name PLCScope --collect-all snap7 --collect-all scapy --collect-all openpyxl main.py || goto :err
echo TAMAM: dist\PLCScope.exe
pause & exit /b 0
:err
echo HATA olustu.
pause
