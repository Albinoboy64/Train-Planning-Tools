@echo off
REM Optional: build the app yourself on a Windows PC (no admin rights needed): the folder dist\TrainPlanningTools
REM and TrainPlanningTools-portable.zip, as the release does.
REM Mirrors the release build (.github\workflows\build-windows.yml): Python 3.15, the same pinned packages
REM (packaging\build-requirements.txt), lint, type-check, tests with coverage, build, smoke tests of the exe and the SBOM.
REM One deliberate difference: the release compiles PyInstaller's bootloader from source (fewer false virus
REM warnings), which needs a C compiler; this script uses PyInstaller's ready-made bootloader instead.
REM Requires Python 3.15 installed for the current user (python.org installer, "Install for me only"): `python` on
REM PATH, or else the py launcher (which the installer puts on PATH even when Python itself is not).
set "PY="
python -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 15) else 1)" >nul 2>&1 && set "PY=python"
if not defined PY py -3.15 -c "import sys" >nul 2>&1 && set "PY=py -3.15"
if not defined PY (
    echo Python 3.15 is needed - the release is built with 3.15 and the pinned packages are for it.
    goto :failed
)
REM the whole build holds the PC's heavy run lock (packaging\heavylock.py; one build or full suite at a time across
REM the PC's projects): the script runs itself again under it
if not defined CLAUDE_HEAVY_RUN_HELD (
    %PY% packaging\heavylock.py hold "Windows build" SUITE -- cmd /c "%~f0"
    exit /b
)
REM a clean environment of its own each time (.venv-build, never the working .venv), so nothing left from an
REM earlier build changes this one
%PY% -m venv --clear .venv-build || goto :failed
call .venv-build\Scripts\activate.bat
python packaging\pins.py install-pip || goto :failed
pip install --require-hashes --no-deps -r packaging\build-requirements.txt || goto :failed
pip check || goto :failed
ruff check . || goto :failed
mypy || goto :failed
python packaging/run_tests.py -q tests --cov --cov-report=term || goto :failed
python packaging\make_version_file.py version_info.txt || goto :failed
python packaging\make_notices.py build\notices\THIRD_PARTY_NOTICES.txt || goto :failed
pyinstaller --noconfirm packaging\TrainPlanningTools.spec || goto :failed
REM smoke tests: every subcommand and major mode run with the built exe, side by side, and the console exe's
REM checks (packaging\smoke.py, the same list the release build runs)
python packaging\smoke.py dist\TrainPlanningTools || goto :failed
REM the release zip
python packaging\make_portable.py dist\TrainPlanningTools TrainPlanningTools-portable.zip || goto :failed
REM the software bill of materials (as attached to releases), checked against the pinned runtime packages
python packaging\make_sbom.py TrainPlanningTools.cdx.json || goto :failed
python packaging\check_sbom.py TrainPlanningTools.cdx.json || goto :failed
echo.
echo Built: dist\TrainPlanningTools (the app) and TrainPlanningTools-portable.zip
echo SBOM: TrainPlanningTools.cdx.json
pause
exit /b 0
:failed
echo.
echo The build stopped because a check failed (see above).
pause
exit /b 1
