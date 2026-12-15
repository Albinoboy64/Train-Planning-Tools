# PyInstaller build spec for Train Planning Tools 4: the portable folder app, with the Qt 6 window (tpt_qt).
#
# Build:  python packaging/make_version_file.py version_info.txt
#         python packaging/make_notices.py build/notices/THIRD_PARTY_NOTICES.txt
#         pyinstaller --noconfirm packaging/TrainPlanningTools.spec
# Makes dist/TrainPlanningTools/ with TrainPlanningTools.exe (the window, and the command line when given arguments),
# TrainPlanningTools-cli.exe (packaging/cli_launcher.py, for a Command Prompt or PowerShell: it runs
# TrainPlanningTools.exe with the same arguments and passes on its output and exit code, so it waits, its output can
# be piped and Ctrl+C stops it; since 4.37.21 a small launcher, not a second copy of the app's code) and
# TrainPlanningTools-app/ (Python, Qt, the libraries and the app's data, shared by both).
# packaging/make_portable.py zips it for the release.
#
# A folder rather than one file: nothing is unpacked to a temporary folder at each start, and the app's Python code
# stays packed inside each exe, so nothing in TrainPlanningTools-app is kept open and an update can rename the folder
# while the app runs. Qt's DLLs stay loose files there, so they can be replaced with another build of the same Qt
# version, as the LGPL asks.
#
# Left out, as nothing uses them: every QML module (the track map is drawn with Qt Quick's scene graph from Python,
# no QML), Qt Designer's plug-ins and tools, the virtual keyboard, the software OpenGL (Qt Quick draws with Direct3D
# 11, or its own software renderer), SQL drivers, QML tooling, Qt PDF, Qt 3D, translations; numpy and other optional
# extras; Pillow's image codecs and font engine (reportlab needs only PIL.Image). UPX is not used (antivirus warnings).
import os
import shutil

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ICON = os.path.join(ROOT, "packaging", "TrainPlanningTools.ico")
VERSION_FILE = os.path.join(ROOT, "version_info.txt")
if not os.path.isfile(VERSION_FILE):          # without it the exe has no version or publisher in Properties
    raise SystemExit("version_info.txt is missing: run python packaging/make_version_file.py version_info.txt first")
# the notices with every bundled package's full licence text (packaging/make_notices.py), in place of the summary
NOTICES = os.path.join(ROOT, "build", "notices", "THIRD_PARTY_NOTICES.txt")
if not os.path.isfile(NOTICES):
    raise SystemExit("build/notices/THIRD_PARTY_NOTICES.txt is missing: run python packaging/make_notices.py first")

EXCLUDES = [
    "tkinter", "_tkinter",                # no Tk window since 4.0 (Train Planning Tools Classic keeps it)
    "bz2", "_bz2", "lzma", "_lzma",       # zipfile handles their absence
    "asyncio",                            # nothing the app runs imports it
    "numpy", "pandas", "lxml",            # optional openpyxl extras, not used
    "cryptography",                       # pypdf extra for encrypted PDFs (train prints are not encrypted)
    "charset_normalizer",                 # reportlab: only its XML parser uses it (not used here)
    # Pillow: reportlab needs only PIL.Image; the image codecs and font engine are unused (AVIF alone is ~8 MB)
    "PIL._avif", "PIL._webp", "PIL._imagingft", "PIL._imagingcms", "PIL._imagingmath", "PIL._imagingmorph",
    "PIL._imagingtk", "PIL.ImageFont", "PIL.ImageCms", "PIL.ImageTk", "PIL.ImageQt", "PIL.ImageShow",
    "PIL.ImageFilter", "PIL.ImageGrab", "PIL.ImageWin", "PIL.SpiderImagePlugin", "PIL.ImageDraw",
    # reportlab: charts / barcodes / bitmap renderer are not used (tables and text only)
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
        "pyside6/glue/", "pyside6/scripts/", "pyside6/support/generate_pyi", "shiboken6/include/",
        # Qt Quick and QML helpers the map's scene graph never loads (nothing bundled links to them)
        "pyside6/qt6qmlcore", "pyside6/qt6qmldesignsupport", "pyside6/qt6qmllocalstorage", "pyside6/qt6qmlnetwork",
        "pyside6/qt6qmlxmllistmodel", "pyside6/qt6quickeffects", "pyside6/qt6quicknativestyle",
        "pyside6/qt6quickshapes", "pyside6/qt6quicktest", "pyside6/qt6quickvectorimage", "pyside6/qt6svg",
        # plug-ins: the window reads only its .ico and writes PNG (built in); no SVG, touch over the network or
        # off-screen drawing
        "pyside6/plugins/iconengines/", "pyside6/plugins/generic/", "pyside6/plugins/platforms/qoffscreen",
        "pyside6/plugins/imageformats/qgif", "pyside6/plugins/imageformats/qicns", "pyside6/plugins/imageformats/qjpeg",
        "pyside6/plugins/imageformats/qsvg", "pyside6/plugins/imageformats/qtga", "pyside6/plugins/imageformats/qtiff",
        "pyside6/plugins/imageformats/qwbmp", "pyside6/plugins/imageformats/qwebp")


def _kept(dest: str) -> bool:
    d = dest.replace("\\", "/").lower()
    return not any(d.startswith(p) for p in DROP)


def _app_data():
    """Every data file the app ships with (layouts, default tables, the TT Comparison template)."""
    out = []
    for folder, _dirs, files in os.walk(os.path.join(ROOT, "rstools")):
        for name in files:
            if not name.endswith((".py", ".pyc")) and "__pycache__" not in folder:
                src = NOTICES if name == "THIRD_PARTY_NOTICES.txt" else os.path.join(folder, name)
                out.append((src, os.path.relpath(folder, ROOT)))
    return out


# the licence, as LICENSE.txt in TrainPlanningTools-app (the notices are there too: rstools/assets)
LICENCE = os.path.join(ROOT, "build", "notices", "LICENSE.txt")
shutil.copyfile(os.path.join(ROOT, "LICENSE"), LICENCE)

a = Analysis(
    [os.path.join(ROOT, "TrainPlanningTools.py")],
    pathex=[ROOT],
    binaries=collect_dynamic_libs("pypdfium2_raw"),                # PDFium: the fast PDF reader
    datas=[(ICON, "packaging"), (LICENCE, ".")] + _app_data() + collect_data_files("pypdfium2_raw")
          + collect_data_files("pypdfium2"),      # reportlab's fonts are not needed (core Helvetica)
    hiddenimports=(collect_submodules("tpt_qt") + collect_submodules("openpyxl") + collect_submodules("rstools")
                   + collect_submodules("cwn_compare")
                   + collect_submodules("reportlab.pdfbase", lambda m: "_fontdata" in m)   # loaded by name
                   + ["reportlab.rl_settings", "reportlab.platypus", "reportlab.lib.styles", "reportlab.pdfgen.canvas"]
                   + collect_submodules("pypdf", lambda m: "crypt" not in m)
                   + collect_submodules("pypdfium2") + collect_submodules("pypdfium2_raw") + ["xlrd", "pyxlsb"]),
    excludes=EXCLUDES,
    noarchive=False,
    optimize=2,         # bytecode without docstrings or asserts: a smaller exe that loads faster (nothing reads them)
)

DROP_BINARIES = ("_avif", "_webp", "_imagingft", "_imagingcms", "_imagingmath", "_imagingmorph", "_imagingtk",
                 "_tkinter", "tcl9", "tk9",
                 "libcrypto-3-x64", "libssl-3-x64")      # Qt's own OpenSSL, for its TLS plug-in (left out above)
a.binaries = [t for t in a.binaries if _kept(t[0])
              and not any(x in os.path.basename(t[0]).lower() for x in DROP_BINARIES)]
a.datas = [t for t in a.datas if _kept(t[0])
           and not t[0].replace("\\", "/").startswith(("_tcl_data/", "_tk_data/", "tcl", "tk"))]
a.pure = [t for t in a.pure if not ("ImagePlugin" in t[0] and t[0].startswith("PIL."))      # image formats
          and not t[0].startswith("reportlab.graphics")]

pyz = PYZ(a.pure)

CONTENTS = "TrainPlanningTools-app"        # rstools.install.APP_DIR: the updater renames it by this name


# the console launcher: only the standard library it needs (subprocess, threading, codecs, ctypes)
cli = Analysis(
    [os.path.join(ROOT, "packaging", "cli_launcher.py")],
    pathex=[ROOT],
    excludes=EXCLUDES + ["PySide6", "shiboken6", "openpyxl", "reportlab", "pypdf", "pypdfium2", "pypdfium2_raw", "PIL",
                         "xlrd", "pyxlsb", "rstools", "cwn_compare", "tpt_qt", "email", "http", "urllib", "xml",
                         "ssl", "_ssl", "multiprocessing", "concurrent", "decimal", "_decimal",
                         "compression.zstd", "_zstd"],       # (only the app reads its network data with Zstandard)
    noarchive=False,
    optimize=2,
)
cli_pyz = PYZ(cli.pure)


def _exe(name, code, scripts, console):
    return EXE(
        code,
        scripts,
        [],
        exclude_binaries=True,               # in the folder (COLLECT), not inside each exe
        name=name,
        debug=False,
        strip=False,
        upx=False,
        console=console,
        icon=ICON if os.path.exists(ICON) else None,
        version=VERSION_FILE,
        contents_directory=CONTENTS,
    )


coll = COLLECT(_exe("TrainPlanningTools", pyz, a.scripts, console=False),
               _exe("TrainPlanningTools-cli", cli_pyz, cli.scripts, console=True),
               a.binaries, a.datas, [t for t in cli.binaries + cli.datas if _kept(t[0])],
               strip=False, upx=False, name="TrainPlanningTools")
