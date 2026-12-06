# PyInstaller build spec for the single TrainPlanningTools.exe published with each release since 3.42.143: it
# carries the release's TrainPlanningTools-portable.zip and moves a copy of the app from before 3.42.143 (one file,
# whose updater downloads 'TrainPlanningTools.exe') to the folder app. See packaging/move_to_folder.py.
#
# Build (after packaging/TrainPlanningTools.spec and packaging/make_portable.py):
#   pyinstaller --noconfirm packaging/TrainPlanningTools-mover.spec
# The zip is TrainPlanningTools-portable.zip in the repository folder (TPT_PORTABLE_ZIP names another).
# Makes dist/TrainPlanningTools.exe (beside the folder app's dist/TrainPlanningTools/). Only the standard library and
# rstools/install.py go in, so it adds little to the zip's size.
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ICON = os.path.join(ROOT, "packaging", "TrainPlanningTools.ico")
VERSION_FILE = os.path.join(ROOT, "version_info.txt")
ZIP = os.path.abspath(os.environ.get("TPT_PORTABLE_ZIP") or os.path.join(ROOT, "TrainPlanningTools-portable.zip"))
for need, how in ((VERSION_FILE, "python packaging/make_version_file.py version_info.txt"),
                  (ZIP, "python packaging/make_portable.py dist/TrainPlanningTools TrainPlanningTools-portable.zip")):
    if not os.path.isfile(need):
        raise SystemExit(f"{need} is missing: run {how} first")

a = Analysis(
    [os.path.join(ROOT, "packaging", "move_to_folder.py")],
    pathex=[ROOT],
    datas=[(ZIP, ".")],
    excludes=["tkinter", "_tkinter", "unittest", "pydoc", "doctest", "pdb", "email", "http", "urllib", "xml",
              "ssl", "_ssl", "sqlite3", "asyncio", "multiprocessing", "bz2", "lzma", "decimal"],
    optimize=2,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="TrainPlanningTools",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=ICON if os.path.exists(ICON) else None,
    version=VERSION_FILE,
)
