# PyInstaller build spec for the Qt 6 preview (tpt_qt): a folder app beside the Tk one, built from branch pushes
# only (the workflow's 'preview' job). It never goes into a release to planners.
#
# Build:  python packaging/make_version_file.py version_info-qt.txt --qt
#         python packaging/make_notices.py build/notices-qt/THIRD_PARTY_NOTICES.txt --qt
#         pyinstaller --noconfirm packaging/TrainPlanningTools-qt.spec
# Makes dist/TrainPlanningTools-qt/ with TrainPlanningTools-qt.exe and its contents folder TrainPlanningTools-qt-app.
# packaging/make_portable.py --qt zips it as TrainPlanningTools-qt-preview.zip.
#
# Qt's DLLs stay loose files in TrainPlanningTools-qt-app (PySide6), so they can be replaced with another build of the
# same Qt version, as the LGPL asks. Left out, as nothing uses them: tkinter and drag and drop for Tk, every QML
# module (the map is drawn with Qt Quick's scene graph from Python, no QML), Qt Designer's plug-ins, the virtual
# keyboard, the software OpenGL (opengl32sw: Qt Quick draws with Direct3D 11, or its own software renderer), the SQL
# drivers, QML tooling, Qt PDF and Qt 3D. UPX is not used (antivirus warnings).
import os
import shutil
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ICON = os.path.join(ROOT, "packaging", "TrainPlanningTools.ico")
VERSION_FILE = os.path.join(ROOT, "version_info-qt.txt")
if not os.path.isfile(VERSION_FILE):
    raise SystemExit("version_info-qt.txt is missing: run python packaging/make_version_file.py version_info-qt.txt "
                     "--qt first")
NOTICES = os.path.join(ROOT, "build", "notices-qt", "THIRD_PARTY_NOTICES.txt")
if not os.path.isfile(NOTICES):
    raise SystemExit("build/notices-qt/THIRD_PARTY_NOTICES.txt is missing: run python packaging/make_notices.py "
                     "build/notices-qt/THIRD_PARTY_NOTICES.txt --qt first")

EXCLUDES = [
    "tkinter", "_tkinter", "tkinterdnd2",     # the Tk window's: the Qt window never imports them
    "bz2", "_bz2", "lzma", "_lzma",
    "numpy", "pandas", "lxml", "cryptography", "charset_normalizer",
    "PIL._avif", "PIL._webp", "PIL._imagingft", "PIL._imagingcms", "PIL._imagingmath", "PIL._imagingmorph",
    "PIL._imagingtk", "PIL.ImageFont", "PIL.ImageCms", "PIL.ImageTk", "PIL.ImageQt", "PIL.ImageShow",
    "PIL.ImageFilter", "PIL.ImageGrab", "PIL.ImageWin", "PIL.SpiderImagePlugin",
    "reportlab.graphics", "reportlab.lib.pygments2xpre", "reportlab.lib.rparsexml",
    "unittest", "pytest", "pytestqt", "doctest", "pdb", "pydoc_data",
    "sqlite3", "_sqlite3", "xmlrpc", "ftplib", "curses", "idlelib", "lib2to3", "setuptools", "pkg_resources",
    # Qt modules the window does not use (QtQml, QtNetwork and QtOpenGL stay: PySide6.QtQuick needs them)
    "PySide6.QtQuickControls2", "PySide6.QtQuickWidgets", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner",
    "PySide6.QtUiTools", "PySide6.QtHelp", "PySide6.QtXml", "PySide6.QtConcurrent", "PySide6.QtDBus",
    "PySide6.QtOpenGLWidgets", "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtQuick3D", "PySide6.QtMultimedia",
    "PySide6.QtWebEngineCore",
]

# parts of PySide6 left out by their path inside the app folder (forward slashes, lower case)
DROP = ("pyside6/qml/", "pyside6/plugins/designer/", "pyside6/plugins/sqldrivers/", "pyside6/plugins/qmltooling/",
        "pyside6/plugins/platforminputcontexts/", "pyside6/plugins/networkinformation/", "pyside6/plugins/tls/",
        "pyside6/plugins/platforms/qdirect2d", "pyside6/plugins/platforms/qminimal",
        "pyside6/opengl32sw.dll", "pyside6/qt6designer", "pyside6/qt6virtualkeyboard", "pyside6/qt6pdf",
        "pyside6/qt63d", "pyside6/qt6quick3d", "pyside6/qt6quickcontrols2", "pyside6/qt6quicktemplates2",
        "pyside6/qt6quickdialogs2", "pyside6/qt6quicklayouts", "pyside6/qt6quickparticles",
        "pyside6/qt6quicktimeline", "pyside6/qt6labs", "pyside6/qt6sql", "pyside6/qt6test", "pyside6/qt6help",
        "pyside6/qt6uitools", "pyside6/qt6multimedia", "pyside6/qt6charts", "pyside6/qt6datavisualization",
        "pyside6/translations/", "pyside6/designer", "pyside6/assistant", "pyside6/linguist", "pyside6/lupdate",
        "pyside6/lrelease", "pyside6/qmlls", "pyside6/qmlformat", "pyside6/qmllint", "pyside6/qsb",
        "pyside6/svgtoqml", "pyside6/balsam", "pyside6/qmlcachegen", "pyside6/qmlimportscanner",
        "pyside6/rcc", "pyside6/uic", "pyside6/examples/", "pyside6/include/", "pyside6/typesystems/",
        "pyside6/glue/", "pyside6/scripts/", "pyside6/support/generate_pyi", "shiboken6/include/")


def _kept(dest: str) -> bool:
    d = dest.replace("\\", "/").lower()
    return not any(d.startswith(p) for p in DROP)


def _app_data():
    """The backend's data files (layouts, default tables, templates), as the Tk build bundles them."""
    out = []
    for folder, _dirs, files in os.walk(os.path.join(ROOT, "rstools")):
        for name in files:
            if not name.endswith((".py", ".pyc")) and "__pycache__" not in folder:
                src = NOTICES if name == "THIRD_PARTY_NOTICES.txt" else os.path.join(folder, name)
                out.append((src, os.path.relpath(folder, ROOT)))
    return out


LICENCE = os.path.join(ROOT, "build", "notices-qt", "LICENSE.txt")
shutil.copyfile(os.path.join(ROOT, "LICENSE"), LICENCE)

a = Analysis(
    [os.path.join(ROOT, "tpt_qt", "__main__.py")],
    pathex=[ROOT],
    binaries=collect_dynamic_libs("pypdfium2_raw"),
    datas=[(ICON, "packaging"), (LICENCE, ".")] + _app_data() + collect_data_files("pypdfium2_raw")
          + collect_data_files("pypdfium2"),
    hiddenimports=(collect_submodules("tpt_qt") + collect_submodules("openpyxl") + collect_submodules("rstools")
                   + collect_submodules("cwn_compare")
                   + collect_submodules("reportlab.pdfbase", lambda m: "_fontdata" in m)
                   + ["reportlab.rl_settings", "reportlab.platypus", "reportlab.lib.styles", "reportlab.pdfgen.canvas"]
                   + collect_submodules("pypdf", lambda m: "crypt" not in m)
                   + collect_submodules("pypdfium2") + collect_submodules("pypdfium2_raw") + ["xlrd", "pyxlsb"]),
    excludes=EXCLUDES,
    noarchive=False,
    optimize=2,
)
# the Tk window's modules (those importing tkinter or tkinterdnd2, as tests/test_hygiene.py counts them) are never
# imported by tpt_qt, but collect_submodules finds them: they are left out, with tkinter
def _tk_window_modules():
    import re
    found = set()
    pattern = re.compile(r"^\s*(import|from)\s+(tkinter|_tkinter|tkinterdnd2)\b", re.M)
    for pkg in ("cwn_compare", "rstools"):
        for folder, _dirs, files in os.walk(os.path.join(ROOT, pkg)):
            for name in files:
                if name.endswith(".py"):
                    path = os.path.join(folder, name)
                    with open(path, encoding="utf-8") as fh:
                        if pattern.search(fh.read()):
                            found.add(os.path.relpath(path, ROOT)[:-3].replace(os.sep, ".").removesuffix(".__init__"))
    return found


TK_WINDOW = _tk_window_modules()


def _tk_window(module: str) -> bool:
    return module in TK_WINDOW


a.pure = [t for t in a.pure if not _tk_window(t[0]) and not t[0].startswith("reportlab.graphics")
          and not ("ImagePlugin" in t[0] and t[0].startswith("PIL."))]
a.datas = [t for t in a.datas if _kept(t[0]) and not t[0].replace("\\", "/").startswith(("_tcl_data/", "_tk_data/",
                                                                                         "tcl", "tk"))]
DROP_BINARIES = ("_avif", "_webp", "_imagingft", "_imagingcms", "_imagingmath", "_imagingmorph", "_imagingtk",
                 "_tkinter", "tcl9", "tk9")
a.binaries = [t for t in a.binaries if _kept(t[0])
              and not any(x in os.path.basename(t[0]).lower() for x in DROP_BINARIES)]

pyz = PYZ(a.pure)
CONTENTS = "TrainPlanningTools-qt-app"

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TrainPlanningTools-qt",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=ICON if os.path.exists(ICON) else None,
    version=VERSION_FILE,
    contents_directory=CONTENTS,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="TrainPlanningTools-qt")
