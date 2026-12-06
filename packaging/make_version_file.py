"""Write the Windows version resource used by PyInstaller (--version-file).

This puts the product name, description, version and publisher into the exe's
Properties > Details tab and into the information Windows shows about it.

    python packaging/make_version_file.py version_info.txt            the Tk app (cwn_compare.__version__)
    python packaging/make_version_file.py version_info-qt.txt --qt    the Qt 6 preview (tpt_qt.__version__)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cwn_compare import __version__  # noqa: E402

# the template is read as Python by PyInstaller, so text put into it is written as a Python literal (repr)
PUBLISHER = os.environ.get("CWN_PUBLISHER", "GTR Train Planning")


def template(qt: bool = False) -> str:
    if qt:
        from tpt_qt import APP_TITLE
        from tpt_qt import __version__ as version
        description, internal, product = APP_TITLE, "TrainPlanningTools-qt", APP_TITLE
    else:
        version = __version__
        description = "Train Planning Tools - Stock Tools, Stats Pack, Timing Tools and Live View"
        internal, product = "TrainPlanningTools", "Train Planning Tools"
    parts = [int(p) for p in version.replace("-", ".").split(".") if p.isdigit()]
    ver_tuple = tuple((parts + [0, 0, 0, 0])[:4])
    return f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(filevers={ver_tuple}, prodvers={ver_tuple}, mask=0x3f, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('080904B0', [
      StringStruct('CompanyName', {PUBLISHER!r}),
      StringStruct('FileDescription', {description!r}),
      StringStruct('FileVersion', {version!r}),
      StringStruct('InternalName', {internal!r}),
      StringStruct('LegalCopyright', {PUBLISHER!r}),
      StringStruct('OriginalFilename', {internal + '.exe'!r}),
      StringStruct('ProductName', {product!r}),
      StringStruct('ProductVersion', {version!r})])]),
    VarFileInfo([VarStruct('Translation', [2057, 1200])])
  ]
)
"""


TEMPLATE = template()

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--qt"]
    qt = "--qt" in sys.argv[1:]
    out = args[0] if args else ("version_info-qt.txt" if qt else "version_info.txt")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(template(qt))
    print(f"wrote {out}")
