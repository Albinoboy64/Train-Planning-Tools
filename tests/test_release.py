"""Release checks that run with the tests: the SBOM lists the pinned runtime packages, the exe bundles no planning
data or personal files, and every place that names the Python version agrees."""
from pathlib import Path
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "packaging"))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def test_sbom_lists_every_pinned_runtime_package(tmp_path):
    import check_sbom
    import make_sbom
    pins = make_sbom.runtime_pins()
    names = {n for n, _v in pins}
    assert {"openpyxl", "pypdf", "pypdfium2", "reportlab", "tkinterdnd2"} <= names
    assert not names & {"pytest", "ruff", "mypy", "pyinstaller", "pytest-cov", "coverage"}    # not shipped
    out = str(tmp_path / "sbom.cdx.json")
    assert make_sbom.main([out]) == 0
    bom = json.loads(Path(out).read_text(encoding="utf-8"))
    assert bom["bomFormat"] == "CycloneDX" and bom["specVersion"] == "1.6"
    assert bom["metadata"]["component"]["version"] == make_sbom.app_version()
    for name, ver in pins:
        purl = f"pkg:pypi/{make_sbom.purl_name(name)}@{ver}"
        assert any(c["name"] == name and c["version"] == ver and c["purl"] == purl for c in bom["components"]), name
    python = next(c for c in bom["components"] if c["name"] == "python")
    assert python["version"] == make_sbom.python_version()
    assert check_sbom.main([out]) == 0
    assert check_sbom.problems(bom) == []


def test_sbom_check_fails_on_a_missing_or_wrong_pin(tmp_path):
    import check_sbom
    import make_sbom
    bom = make_sbom.build(make_sbom.runtime_pins(), "3.14.10", make_sbom.app_version())
    wrong = json.loads(json.dumps(bom))
    c = next(c for c in wrong["components"] if c["name"] == "openpyxl")
    c["version"] = "0.0.1"
    assert any("openpyxl" in p for p in check_sbom.problems(wrong))
    missing = json.loads(json.dumps(bom))
    missing["components"] = [c for c in missing["components"] if c["name"] != "pypdf"]
    assert any("pypdf" in p for p in check_sbom.problems(missing))
    other = json.loads(json.dumps(bom))
    other["metadata"]["component"]["version"] = "0.0"
    assert check_sbom.problems(other)
    path = tmp_path / "bad.json"
    path.write_text("{not json")
    assert check_sbom.main([str(path)]) == 1


def test_sbom_refuses_an_unpinned_runtime_package(tmp_path):
    import pytest
    import make_sbom
    req = tmp_path / "req.txt"
    req.write_text("# the app\nopenpyxl>=3\n# tests and checks\npytest==9\n")
    with pytest.raises(ValueError, match="not pinned"):
        make_sbom.runtime_pins(str(req))
    req.write_text("# tests and checks\npytest==9\n")
    with pytest.raises(ValueError, match="No"):
        make_sbom.runtime_pins(str(req))


SHIPPED_OK = (".png", ".csv", ".json", ".json.gz", ".ico")
SHIPPED_NAMES = {"THIRD_PARTY_NOTICES.txt", "template.xlsx"}      # licences; the empty TT Comparison template
NEVER = (".xml", ".xls", ".xlsx", ".xlsm", ".xlsb", ".docx", ".doc", ".pdf", ".vpt", ".pif", ".log", ".txt", ".zip")


def test_exe_bundles_no_planning_data_or_personal_files():
    """The spec bundles every non-Python file under rstools/: each must be a known kind of built-in asset, so a
    real CWN, XML, print, VPT, settings file or log left in the source tree can never be shipped."""
    spec = _read("packaging", "TrainPlanningTools.spec")
    assert 'os.walk(os.path.join(ROOT, "rstools"))' in spec        # what the check below mirrors
    shipped = []
    for folder, _dirs, files in os.walk(os.path.join(ROOT, "rstools")):
        if "__pycache__" in folder:
            continue
        shipped += [os.path.relpath(os.path.join(folder, n), ROOT) for n in files if not n.endswith((".py", ".pyc"))]
    assert shipped
    for rel in shipped:
        name = os.path.basename(rel)
        assert "TrainPlanningTools-data" not in rel and not name.lower().startswith(("settings", "error")), rel
        if name in SHIPPED_NAMES:
            continue
        assert name.lower().endswith(SHIPPED_OK) and not name.lower().endswith(NEVER), rel
    datas = re.findall(r"datas=([^\n]+)", spec)
    assert datas and "TrainPlanningTools-data" not in spec and "settings_dir" not in spec


def test_python_version_is_the_same_everywhere():
    """ruff, mypy, the release workflow and build_windows.bat all target the same Python (3.14)."""
    py = _read("pyproject.toml")
    wf = _read(".github", "workflows", "build-windows.yml")
    bat = _read("build_windows.bat")
    ruff = re.search(r'target-version\s*=\s*"py(\d)(\d+)"', py)
    mypy = re.search(r'python_version\s*=\s*"(\d+\.\d+)"', py)
    pins = set(re.findall(r'python-version:\s*"(\d+\.\d+)(?:\.\d+)?"', wf))
    bat_ver = re.search(r"sys\.version_info\[:2\] == \((\d+), (\d+)\)", bat)
    launcher = set(re.findall(r"py -(\d+\.\d+)", bat))          # IMP-37: the py launcher when python is not on PATH
    assert ruff and mypy and pins and bat_ver and launcher
    target = f"{ruff.group(1)}.{ruff.group(2)}"
    assert target == "3.14"
    assert mypy.group(1) == target and pins == {target} and f"{bat_ver.group(1)}.{bat_ver.group(2)}" == target
    assert launcher == {target}


def test_audit_and_build_pins_are_separate():
    import pins
    build = {p.name for p in pins.read(pins.BUILD)}           # read() refuses anything not pinned as name==version
    audit = {p.name for p in pins.read(pins.AUDIT)}
    assert "pip-audit" not in build and "pip-audit" in audit


def test_promote_checks_the_merge_and_skips_dependabot():
    """Any account's branch is merged into main after a green build; a merge commit is checked before it is pushed."""
    wf = _read(".github", "workflows", "build-windows.yml")
    job = wf[wf.index("\n  promote:"):]
    cond = job[job.index("if: >-"):job.index("runs-on:")]
    assert "refs/heads/main" in cond and "dependabot[bot]" in cond
    assert "claude/" not in cond                            # every branch, from any account, not only claude/**
    assert "ruff check . && mypy && python packaging/run_tests.py --visible -q tests" in job
    assert job.index("check_merge") < job.index('remote push --force-with-lease')
    assert "back to" in job and "for attempt in 1 2 3 4 5" in job


def test_readme_python_version():
    """The README and CONTRIBUTING name the same Python as the build (3.14), and no other."""
    for name in ("README.md", "CONTRIBUTING.md"):
        said = set(re.findall(r"Python (3\.\d+)", _read(name)))
        assert said == {"3.14"}, (name, said)


def test_requirements_ranges_match_build_pins():
    """Every package needed to run from source is pinned for the build, at a version its requirements.txt range
    allows (so the exe and a source run use compatible packages)."""
    from packaging.specifiers import SpecifierSet
    from packaging.version import Version
    import pins as pinfile
    pins = {pinfile.norm(p.name): Version(p.version) for p in pinfile.read(pinfile.BUILD)}
    for line in _read("requirements.txt").splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)\s*(.*)$", line)
        assert m, line
        name, spec = m.group(1).lower().replace("_", "-").replace(".", "-"), m.group(2)
        assert name in pins, f"{name} is not pinned in build-requirements.txt"
        assert pins[name] in SpecifierSet(spec), (name, str(pins[name]), spec)


def _workflow_runs(text: str) -> set:
    """Every run of the exe in the workflow's smoke test: the argument lists of Run-Exe @(...) and Smoke @(...)."""
    runs = set()
    for m in re.finditer(r"\b(?:Run-Exe|Smoke) @\(", text):
        args, i = [], m.end()
        while text[i] != ")":
            if text[i] == "'":
                end = text.index("'", i + 1)
                args.append(text[i + 1:end].strip('"'))
                i = end
            i += 1
        runs.add(tuple(args))
    return runs


def _bat_runs(text: str) -> set:
    """Every run of the exe in build_windows.bat: `call :run ARGS` and `start /wait "" dist\\...exe ARGS`."""
    runs = set()
    for line in text.splitlines():
        m = (re.match(r"\s*call :run (.+?)\s*\|\|", line)
             or re.match(r'\s*start /wait "" dist\\TrainPlanningTools\\TrainPlanningTools\.exe (.+)$', line))
        if m and m.group(1).strip() != "%*":
            runs.add(tuple(a.strip('"') for a in re.findall(r'"[^"]*"|\S+', m.group(1))))
    return runs


def test_smoke_lists_match():
    """TEST-21 (LOW-80): build_windows.bat runs the built exe exactly as the release workflow does, so a mode
    checked in one is checked in the other."""
    workflow = _workflow_runs(_read(".github", "workflows", "build-windows.yml"))
    bat = _bat_runs(_read("build_windows.bat"))
    assert len(workflow) > 50 and ("selftest", r"smoke\attune.pdf") in workflow
    assert ("statspack", "--xml", r"smoke\sp.xml", "--trent", r"smoke\sp.docx", "--days", "MO,TO", "--out", "smoke",
            "--name", "seats", "--capacity-corridor", "Brighton Main Line (East Croydon - Brighton)",
            "--corridor-direction", "reverse", "--between", "06:00-09:00", "--at", "East Croydon",
            "--direction", "both") in workflow
    assert sorted(workflow - bat) == [] and sorted(bat - workflow) == []


def _fixture_commands(text: str) -> list:
    """The `python -c "..."` lines that make the smoke tests' synthetic inputs from the test modules' helpers."""
    return re.findall(r'python -c "(import sys[^"]*sys\.path\.insert\(0, ?\'tests\'\)[^"]*)"', text)


def test_every_smoke_fixture_command_runs(tmp_path):
    """IMP-29: the release build and build_windows.bat make their smoke-test inputs with helpers from the test
    modules. Each of those commands is run here, so renaming or changing a helper fails the tests (with the
    command named) instead of the exe build after it."""
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cmds = dict.fromkeys(_fixture_commands(_read(".github", "workflows", "build-windows.yml"))
                         + _fixture_commands(_read("build_windows.bat")))
    assert len(cmds) >= 20
    tests = f"sys.path.insert(0, {os.path.join(root, 'tests')!r})"          # no symlink: the Windows runner
    (tmp_path / "smoke").mkdir()
    env = {**os.environ, "PYTHONPATH": root + os.pathsep + os.environ.get("PYTHONPATH", "")}
    for cmd in cmds:
        code = re.sub(r"sys\.path\.insert\(0, ?'tests'\)", lambda _m: tests, cmd)
        done = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True,
                              timeout=300)
        assert done.returncode == 0, f"{cmd}\n{done.stderr[-2000:]}"
    made = {p.name for p in (tmp_path / "smoke").rglob("*") if p.is_file()}
    for name in ("a.xlsx", "b.xlsx", "sp.xml", "sp.docx", "swb.xml", "attune.pdf", "v1.vpt", "s4plan.xml",
                 "late.xml", "multi.xlsx", "berth.xml", "berth_layout.xlsx", "tlgn.xml", "se.cif"):
        assert name in made, name


def _spec_app_data(root):
    """The spec's own _app_data() (the data files the exe ships), run without PyInstaller."""
    import ast
    spec = Path(root, "packaging", "TrainPlanningTools.spec").read_text(encoding="utf-8")
    fn = next(n for n in ast.parse(spec).body if isinstance(n, ast.FunctionDef) and n.name == "_app_data")
    notices = os.path.join(root, "rstools", "assets", "THIRD_PARTY_NOTICES.txt")   # (the build makes its own)
    scope = {"os": os, "ROOT": root, "NOTICES": notices}
    exec(compile(ast.Module([fn], []), "spec", "exec"), scope)
    return scope["_app_data"]()


def _data_paths():
    """Every module-level data path the app's modules name: (module, constant, path)."""
    import importlib
    import pkgutil
    out = []
    for pkg in ("cwn_compare", "rstools"):
        for mod in pkgutil.walk_packages([os.path.join(ROOT, pkg)], prefix=pkg + "."):
            if mod.name.endswith(("gui_tab", "window", "routepane", "popout")):
                continue                                         # (windows: the same constants as their modules)
            try:
                m = importlib.import_module(mod.name)
            except ImportError:
                continue
            for name, value in vars(m).items():
                if (name.isupper() and isinstance(value, str) and os.path.isabs(value)
                        and os.path.splitext(value)[1] and os.path.abspath(value).startswith(ROOT)):
                    out.append((mod.name, name, os.path.abspath(value)))
    return out


def test_bundled_assets_resolve_when_frozen(tmp_path, monkeypatch):
    """TEST-19: every data file the code names (DEFAULT_*, TIPLOCS, TEMPLATE...) exists and is one the spec ships,
    at the same place under the exe's folder; and with sys.frozen / sys._MEIPASS set to a copy laid out as the spec
    lays it out, the window's logos and licences are found there."""
    import importlib
    import shutil
    import sys
    shipped = _spec_app_data(ROOT)
    where = {os.path.abspath(src): dest for src, dest in shipped}
    paths = _data_paths()
    assert len(paths) >= 9, paths
    for module, name, path in paths:
        assert os.path.isfile(path), (module, name, path)
        assert path in where, f"{module}.{name} ({os.path.relpath(path, ROOT)}) is not shipped by the spec"
        assert where[path] == os.path.relpath(os.path.dirname(path), ROOT)      # at the same place as the module
    for extra in ("template.xlsx", "tiplocs.csv"):
        assert os.path.join(ROOT, "rstools", "timetable", extra) in where
    meipass = tmp_path / "_MEI"
    for src, dest in shipped:
        os.makedirs(meipass / dest, exist_ok=True)
        shutil.copy(src, meipass / dest / os.path.basename(src))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass), raising=False)
    from cwn_compare import gui_shell
    try:
        importlib.reload(gui_shell)
        assert gui_shell.ASSETS == os.path.join(str(meipass), "rstools", "assets")
        for name in ("logo.png", "logo_48.png", "logo_32.png", "logo_16.png", "THIRD_PARTY_NOTICES.txt"):
            assert os.path.isfile(os.path.join(gui_shell.ASSETS, name)), name
    finally:
        monkeypatch.undo()
        importlib.reload(gui_shell)


def test_the_audit_exception_lapses_with_the_pin_it_was_judged_for():
    """pip-audit lets one advisory through (Pillow's ImageMath, which the app does not ship), only while Pillow is
    pinned at the version it was judged for."""
    flow = _read(".github", "workflows", "build-windows.yml")
    assert re.findall(r"--ignore-vuln (\S+)", flow) == ["CVE-2026-137940"]
    assert "pillow==13.0.0 " in _read("packaging", "build-requirements.txt"), "check whether it still needs ignoring"
    assert '"PIL._imagingmath"' in _read("packaging", "TrainPlanningTools.spec")
