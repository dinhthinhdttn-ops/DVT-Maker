@echo off
rem Dong ban cai DVT Maker tren may Windows (giong het may build tren GitHub).
rem Can: Python 3.11 (python.org, tick "Add python.exe to PATH") va mang Internet.
rem Tuy chon: Inno Setup 6 (jrsoftware.org) de ra file cai DVT-Maker-Setup-x.y.z.exe.
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo [1/7] Kiem tra Python 3.11
py -3.11 --version >nul 2>nul
if errorlevel 1 (
  echo Chua co Python 3.11. Cai tu https://www.python.org/downloads/release/python-3119/ roi chay lai.
  goto fail
)

echo [2/7] Tao moi truong build .venv-build
if not exist ".venv-build\Scripts\python.exe" py -3.11 -m venv .venv-build || goto fail
set "PY=%cd%\.venv-build\Scripts\python.exe"
"%PY%" -m pip install --upgrade pip || goto fail
"%PY%" -m pip install -r requirements-app.txt pyinstaller==6.22.3 fonttools || goto fail

echo [3/7] Tai font, ffmpeg va Python rieng cho tool (vai tram MB)
"%PY%" ci\fetch_assets.py || goto fail

echo [4/7] Dung video xem thu cho cac mau phoi, ve icon
set "PATH=%CD%\ffmpeg;%PATH%"
set "DVT_ROOT=%TEMP%\dvt_previews_root"
pushd app
"%PY%" -m dvt.previews ..\assets\previews || (popd & goto fail)
popd
set "DVT_ROOT="
"%PY%" installer\make_icon.py || goto fail

echo [5/7] Dong goi bang PyInstaller
if exist "dist\DVT Maker" rmdir /s /q "dist\DVT Maker"
"%PY%" -m PyInstaller installer\dvt.spec --noconfirm --distpath dist --workpath build || goto fail
xcopy /e /i /y /q python "dist\DVT Maker\python" >nul || goto fail
xcopy /e /i /y /q ffmpeg "dist\DVT Maker\ffmpeg" >nul || goto fail

echo [6/7] Tu kiem tra ban vua dong goi
start "" /wait "dist\DVT Maker\DVT Maker.exe" --selftest "%cd%\selftest_built"
if errorlevel 1 (
  echo Tu kiem tra loi, xem selftest_built\selftest.json
  goto fail
)
echo Tu kiem tra dat.

echo [7/7] Tao file cai
for /f "delims=" %%v in ('"%PY%" -c "import sys;sys.path.insert(0,'app');import dvt;print(dvt.__version__)"') do set "VER=%%v"
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%ISCC%" (
  "%ISCC%" "/DAppVersion=%VER%" "/DSrc=%cd%\dist\DVT Maker" installer\dvt.iss || goto fail
  echo.
  echo XONG. File cai: dist\DVT-Maker-Setup-%VER%.exe
) else (
  echo.
  echo XONG, nhung may chua co Inno Setup 6 nen khong tao file cai.
  echo Dung luon tool: mo "dist\DVT Maker\DVT Maker.exe"
)
pause
exit /b 0

:fail
echo.
echo DUNG LAI VI LOI o buoc tren. Chup man hinh gui em.
pause
exit /b 1
