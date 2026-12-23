"""Windows' own functions called directly: each has its argument and result types (rstools/winapi.py), so a 64-bit
handle or pointer is never passed as a 32-bit number."""
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _sources():
    names = subprocess.run(["git", "ls-files", "*.py"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    for name in names.split():
        if not name.startswith("tests/"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                yield name, f.read()


def test_no_windows_function_is_called_without_its_types():
    seen, bare = 0, []
    for name, text in _sources():
        code = re.sub(r'"""[\s\S]*?"""|#.*', "", text)
        if "windll" in code:
            bare.append(f"{name}: ctypes.windll (shared with every library in the process): use rstools.winapi")
        for var in set(re.findall(r"\b(\w+) = ctypes\.WinDLL\(", code)):
            for fn in set(re.findall(rf"\b{var}\.([A-Z]\w+)\(", code)):
                seen += 1
                if not re.search(rf"\.{fn}(\.argtypes|[,)])", code):
                    bare.append(f"{name}: {fn} has no argtypes")
    assert seen > 20 and not bare, "\n".join(bare)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_every_function_listed_is_there_with_its_types():
    from rstools import winapi
    for name in winapi.PROTOTYPES:
        fns = vars(winapi.dll(name))
        assert fns and all(fn.argtypes is not None for fn in fns.values()), name
        assert winapi.dll(name) is winapi.dll(name)
    with pytest.raises(AttributeError):
        assert winapi.dll("kernel32").Beep


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_the_calls_give_real_answers(tmp_path):
    from rstools import cores, fsutil, speedcheck, updater
    from rstools.checkpc import excel
    total, free = cores.memory_mb()
    assert total > free > 0
    assert speedcheck.on_battery() in (True, False, None)
    assert fsutil._drive_is_remote(os.path.splitdrive(str(tmp_path))[0]) is False
    assert not excel.running_office(os.getpid())                 # (this is Python, not Excel)
    assert updater._dpapi(updater._dpapi(b"key", encrypt=True), encrypt=False) == b"key"
