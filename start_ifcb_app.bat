@echo off
rem Starts the IFCB pipeline app in the web browser (double-click this file).
rem Keep this black window open while you use the app; close it to stop the app.
rem Uses the conda environment ifcb_app when Miniconda or Anaconda is installed
rem in one of the usual folders, otherwise the Python found on this computer.
cd /d "%~dp0"
title IFCB2EcoTaxa
echo.
echo   IFCB2EcoTaxa is starting. This takes about 20 to 60 seconds: it is normal.
echo   Your web browser opens by itself when the app is ready.
echo   Keep this window open while you use the app; close it to stop the app.
echo.
set PY=python
for %%C in ("%USERPROFILE%\miniconda3" "%USERPROFILE%\anaconda3" "%LOCALAPPDATA%\miniconda3" "%ProgramData%\miniconda3" "%ProgramData%\anaconda3") do (
    if exist "%%~C\condabin\conda.bat" (
        call "%%~C\condabin\conda.bat" activate ifcb_app 2>nul && goto run
    )
)
rem no conda environment: the Python launcher (py) if installed, else python
where py >nul 2>nul && set PY=py -3
:run
echo   [1/3] Checking the installed Python packages...
%PY% -c "import sys, importlib.util as u; sys.exit(any(u.find_spec(m) is None for m in ['streamlit', 'pandas', 'PIL', 'openpyxl', 'vl_convert', 'matplotlib', 'ifcb_features', 'seastartool']))" 2>nul || (echo         Installing the missing packages: first start only, a few minutes... & %PY% -m pip install -r requirements.txt)
echo   [2/3] Checking the versions of SeaSTAR and WHOI ifcb-features...
rem SeaSTAR installed before 2026-12-07 makes one EcoTaxa acquisition per trigger: replaced by the one of requirements.txt
%PY% -c "from seastartool.jobs.ifcb_to_ecotaxa.job import HDR_SETTINGS" 2>nul || (echo         Updating SeaSTAR... & %PY% -m pip install --force-reinstall --no-deps "seastartool @ git+https://github.com/amandaelineau-stack/seastar.git@feature/one-acquisition-per-bin")
rem WHOI ifcb-features of another version than requirements.txt (tag below to keep the same): reinstalled
%PY% -c "import sys; sys.path.insert(0, 'ifcb2ecotaxa'); import project; sys.exit((project.whoi_version() or '').split(' ')[0] != project.whoi_required())" 2>nul || (echo         Updating WHOI ifcb-features... & %PY% -m pip install --force-reinstall --no-deps "ifcb-features @ git+https://github.com/WHOIGit/ifcb-features.git@v1.3.1")
rem Streamlit asks for an e-mail address on its first start: an empty one is saved here, so it does not wait
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
    mkdir "%USERPROFILE%\.streamlit" 2>nul
    (echo [general]& echo email = "") > "%USERPROFILE%\.streamlit\credentials.toml"
)
echo   [3/3] Starting the app: the browser opens in a few seconds...
echo.
%PY% -m streamlit run app.py --browser.gatherUsageStats false
pause
