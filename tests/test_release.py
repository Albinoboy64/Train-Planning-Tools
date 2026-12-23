"""Release checks that run with the tests: the SBOM lists the pinned runtime packages, the exe bundles no planning
data or personal files, and every place that names the Python version agrees."""
import json
import os
import re
import sys

import pytest

from shared_fixtures import ROOT, read_repo as _read


def test_sbom_check_fails_on_a_missing_or_wrong_pin(tmp_path):
    import check_sbom
    import make_sbom
    bom = make_sbom.build(make_sbom.runtime_pins(), "3.15.3", make_sbom.app_version())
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


SHIPPED_OK = (".png", ".csv", ".json", ".json.gz", ".json.zst", ".ico", ".bas")   # (.bas: the STP macros)
SHIPPED_NAMES = {"THIRD_PARTY_NOTICES.txt", "template.xlsx"}      # licences; the empty TT Comparison template
NEVER = (".xml", ".xls", ".xlsx", ".xlsm", ".xlsb", ".docx", ".doc", ".pdf", ".vpt", ".pif", ".log", ".txt", ".zip")


def test_exe_bundles_no_planning_data_or_personal_files():
    """The spec bundles every tracked non-Python file under rstools/ (packaging/app_data.py): each must be a known
    kind of built-in asset, so a real CWN, XML, print, VPT, settings file or log can never be shipped."""
    import app_data
    spec = _read("packaging", "TrainPlanningTools.spec")
    assert "data_files(ROOT)" in spec                                # what the check below mirrors
    shipped = [os.path.relpath(src, ROOT) for src, _dest in app_data.data_files(ROOT)]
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
    """ruff, mypy, the release workflow and build_windows.bat all target the same Python (3.15)."""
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
    assert target == "3.15"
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
    """The README and CONTRIBUTING name the same Python as the build (3.15), and no other."""
    for name in ("README.md", "CONTRIBUTING.md"):
        said = set(re.findall(r"Python (3\.\d+)", _read(name)))
        assert said == {"3.15"}, (name, said)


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


def _smoke():
    import smoke
    return smoke


def test_both_builds_run_the_one_list_of_smoke_tests():
    """TEST-21 (LOW-80): build_windows.bat runs the built exe exactly as the release workflow does, so a mode
    checked in one is checked in the other: both run packaging/smoke.py (4.37.24; before, each kept its own copy
    of the list)."""
    smoke = _smoke()
    for text in (_read(".github", "workflows", "build-windows.yml"), _read("build_windows.bat")):
        assert re.search(r"python packaging[\\/]smoke\.py dist\\TrainPlanningTools\b", text)
        assert "Run-Exe" not in text and "call :run" not in text
    runs = {tuple(r.args) for r in smoke.RUNS}
    assert len(runs) == len(smoke.RUNS) > 50 and ("selftest", r"smoke\attune.pdf") in runs
    assert ("statspack", "--xml", r"smoke\sp.xml", "--trent", r"smoke\sp.docx", "--days", "MO,TO", "--out", "smoke",
            "--name", "seats", "--capacity-corridor", "Brighton Main Line (East Croydon - Brighton)",
            "--corridor-direction", "reverse", "--between", "06:00-09:00", "--at", "East Croydon",
            "--direction", "both") in runs
    for run in smoke.RUNS:                       # each run checks something: a file, a count or a refusal
        assert run.outs or run.count or run.fails or run.args[0] == "selftest" or "--check" in run.args, run.args
        assert all("$" not in p for p in run.outs), run.args


def test_audit5_a_smoke_refusal_must_exit_with_its_code_say_why_and_save_nothing(tmp_path, monkeypatch):
    """PK-8: a run that must refuse passed on any exit code but 0, so a crash (exit 1, a traceback) counted as the
    usage error it should give; a file it saved was never looked for."""
    import sys
    smoke = _smoke()
    monkeypatch.setattr(smoke, "ROOT", str(tmp_path))
    (tmp_path / "out").mkdir()
    script = ("import sys, os; code, text, save = int(sys.argv[1]), sys.argv[2], sys.argv[3]; print(text); "
              "save and open(os.path.join('out', save), 'w').close(); sys.exit(code)")

    def run(code, text, save=""):
        r = smoke.Run([str(code), text, save, "--out", "out", "--name", "made"], [], "refuses", fails=2,
                      says="cannot be used together")
        return smoke.check_run([sys.executable, "-c", script], r)
    assert run(2, "error: --a and --b cannot be used together") == ""
    assert "exited with 1" in run(1, "Traceback (most recent call last): ModuleNotFoundError")
    assert "exited with 2" in run(2, "error: something else")
    assert "was accepted" in run(0, "Saved")
    assert "saved made.xlsx" in run(2, "error: --a and --b cannot be used together", "made.xlsx")


def test_smoke_runs_wait_for_the_runs_whose_files_they_read():
    """Side by side, a run starts only after the first run (the data folder), the runs that save the files it
    reads, and the last run saving under the same name in the same folder."""
    smoke = _smoke()
    runs = smoke.order_runs([
        smoke.Run(["--original", r"smoke\a.xlsx", "--out", "smoke", "--name", "one"], [r"smoke\one.xlsx"], "one"),
        smoke.Run(["berthing", "--out", "smoke", "--name", "two"], [r"smoke\two.xlsx"], "two"),
        smoke.Run(["--previous", r"smoke\one.xlsx", "--out", "smoke", "--name", "three"], [r"smoke\three.xlsx"], "3"),
        smoke.Run(["berthing", "--out", "smoke", "--name", "two"], [r"smoke\two.xlsx"], "two again"),
        smoke.Run(["stationbook", "--out", r"smoke\books"], [], "books", count=(r"smoke\books", "*.xlsx", "", 2)),
        smoke.Run(["reorder", r"SMOKE\books"], [r"smoke\r.xlsx"], "r"),
    ])
    assert [r.needs for r in runs] == [[], [0], [0], [0, 1], [0], [0, 4]]
    real = smoke.order_runs(smoke.RUNS)          # the real list: every run that reads an earlier output waits for it
    made = {}
    for k, run in enumerate(real):
        for a in run.args:
            if a in made:
                assert made[a] in run.needs, (run.args, a)
        for p in run.outs:
            made[p] = k
    packs = next(r for r in real if "packs" in r.args)            # two stats packs compared: both made first
    assert len(packs.needs) == 3


def test_every_smoke_fixture_command_runs(tmp_path):
    """IMP-29: the smoke tests make their inputs with helpers from the test modules (packaging/smoke.py's
    FIXTURES). Each is run here, so renaming or changing a helper fails the tests (with the command named) instead
    of the exe build after it."""
    import subprocess
    smoke = _smoke()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert len(smoke.FIXTURES) >= 20
    tests = f"import sys; sys.path.insert(0, {os.path.join(root, 'tests')!r}); "   # as smoke.make_inputs does
    (tmp_path / "smoke").mkdir()
    env = {**os.environ, "PYTHONPATH": root + os.pathsep + os.environ.get("PYTHONPATH", "")}
    for cmd in smoke.FIXTURES:
        assert "sys.path" not in cmd, cmd                 # (make_inputs puts tests/ on the path once)
        code = tests + cmd
        done = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True,
                              timeout=300, check=False)
        assert done.returncode == 0, f"{cmd}\n{done.stderr[-2000:]}"
    made = {p.name for p in (tmp_path / "smoke").rglob("*") if p.is_file()}
    for name in ("a.xlsx", "b.xlsx", "sp.xml", "sp.docx", "swb.xml", "attune.pdf", "v1.vpt", "s4plan.xml",
                 "late.xml", "multi.xlsx", "berth.xml", "berth_layout.xlsx", "tlgn.xml", "se.cif"):
        assert name in made, name
    assert (tmp_path / "smoke" / "books").is_dir()


def test_the_build_script_has_windows_line_endings():
    """cmd.exe misreads call :label and goto in a batch file with LF line endings: build_windows.bat ran its smoke
    tests out of order and stopped (4.35.9). .gitattributes checks batch files out with CRLF."""
    with open(os.path.join(ROOT, "build_windows.bat"), "rb") as fh:
        data = fh.read()
    assert data.count(b"\n") == data.count(b"\r\n") > 0
    with open(os.path.join(ROOT, ".gitattributes"), encoding="utf-8") as fh:
        assert "*.bat text eol=crlf" in fh.read()


def test_audit5_the_data_watch_stops_on_a_failed_command_only_after_its_diff():
    """Audit 5 (PK-1): `git diff --quiet` exits 1 exactly when the stations changed, so with PowerShell's stop on a
    failed command set before it, the step ended there and never offered its pull request."""
    step = _read(".github", "workflows", "data-watch-weekly.yml").split("- name: The new station list offered", 1)[1]
    assert step.index("git diff --quiet -- ") < step.index("$PSNativeCommandUseErrorActionPreference = $true")


def test_audit5_only_the_highest_version_is_made_githubs_latest():
    """Audit 5 (PK-4): the updater follows releases/latest, so a late release of a skipped version must not take it."""
    text = _read(".github", "workflows", "build-windows.yml")
    assert text.count("make_latest: ${{ steps.rel.outputs.latest }}") == text.count("softprops/action-gh-release@")
    assert text.count('echo "latest=$latest" >> "$GITHUB_OUTPUT"') == 2


def test_audit5_builds_benchmarks_and_map_checks_hold_the_heavy_run_lock():
    """Audit 5 (PK-2): the build after its tests, the flaky hunt, the speed measurements and the map checks took no
    lock, so they could run beside another project's build."""
    assert 'heavylock.py hold "Windows build" SUITE -- cmd /c "%~f0"' in _read("build_windows.bat")
    for name, kind in (("flaky_hunt", "SUITE"), ("map_pictures", "SUITE"), ("trackmap_check", "SUITE"),
                       ("smoke", "SUITE"), ("qt_timing", "EXCLUSIVE")):
        text = _read("packaging", f"{name}.py")
        assert re.search(rf'run_held\("[^"]+", "{kind}", lambda: main\(sys\.argv\[1:\]\)\)', text), name
    import heavylock
    os.environ[heavylock.HELD] = "1"                    # (a run_tests child: the lock is its parent's)
    try:
        assert heavylock.main(["hold", "probe", "SUITE", "--", sys.executable, "-c", "raise SystemExit(3)"]) == 3
        assert heavylock.main(["hold", "probe"]) == 2
    finally:
        os.environ.pop(heavylock.HELD, None)


def test_the_build_bundles_only_tracked_data_files(tmp_path):
    """The spec ships rstools/'s non-Python files as git tracks them (packaging/app_data.py): a stray real
    workbook or .bak left in a local checkout (git ignores them) is never bundled, and the list is the same as the
    tracked files here."""
    import subprocess

    import app_data
    root = tmp_path / "src"
    (root / "rstools" / "berthing").mkdir(parents=True)
    (root / "rstools" / "berthing" / "layout.json").write_text("{}")
    (root / "rstools" / "berthing" / "code.py").write_text("")
    (root / "rstools" / "Real CWN.xlsx").write_bytes(b"PK real")
    (root / "rstools" / "berthing" / "layout.json.bak").write_text("{}")
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(git[:3] + ["init", "-q"], check=True)
    subprocess.run(git + ["add", "rstools/berthing/layout.json", "rstools/berthing/code.py"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "x"], check=True)
    got = app_data.data_files(str(root))
    assert [(os.path.relpath(src, root).replace(os.sep, "/"), dest) for src, dest in got] == [
        ("rstools/berthing/layout.json", os.path.join("rstools", "berthing"))]
    here = app_data.data_files(ROOT)
    tracked = subprocess.run(["git", "-C", ROOT, "ls-files", "rstools"], capture_output=True, text=True,
                             check=True).stdout.split()
    assert len(here) == len([t for t in tracked if not t.endswith(".py")]) > 20


def test_check_scripts_keep_results_out_of_the_repository_and_the_owners_data(tmp_path, monkeypatch):
    """packaging/checkstore.py, shared by the check scripts: a folder in the repository is refused in any letter
    case, another drive is outside it (no ValueError), and both data folders are set and put back."""
    import checkstore
    assert checkstore.inside_repo(os.path.join(ROOT.upper(), "build", "checks"))
    assert not checkstore.inside_repo(str(tmp_path))
    if os.name == "nt":
        other = "Z:\\x" if not ROOT.upper().startswith("Z:") else "Y:\\x"
        assert not checkstore.inside_repo(other)
    with pytest.raises(SystemExit):
        checkstore.outside_repo(ROOT)
    monkeypatch.setenv("LOCALAPPDATA", "before")
    monkeypatch.delenv("APPDATA", raising=False)
    with checkstore.private_data(str(tmp_path)):
        assert os.environ["LOCALAPPDATA"] == os.environ["APPDATA"] == str(tmp_path)
    assert os.environ["LOCALAPPDATA"] == "before" and "APPDATA" not in os.environ
    checkstore.save({"b": 1, "a": [2]}, str(tmp_path / "r.json.gz"))
    assert checkstore.load(str(tmp_path / "r.json.gz")) == {"a": [2], "b": 1}


def test_one_reader_for_the_version_and_the_latest_release():
    """packaging/release_tag.py reads the version for the workflow's release jobs and the scripts; promote and
    promote-push read other commits' versions with one and the same sed line."""
    import ci_scope
    import make_sbom
    import prepush
    import release_tag
    assert release_tag.version_in('"""x"""\n__version__ = "5.0.1"\n') == "5.0.1"
    assert release_tag.version_in("x = 1\n") == ""
    assert make_sbom.app_version() == release_tag.app_version() and prepush._version is release_tag.version_in
    assert "release_tag" in _read("packaging", "ci_scope.py") and ci_scope._released is not None
    assert release_tag.is_latest("v5.0.10", ["v5.0.9", "v4.60.0", "classic-v3.42.163", "v5.0.10"])
    assert not release_tag.is_latest("v5.0.1", ["v5.0.2", "v5.0.0"])
    assert release_tag.is_latest("v1.0.0", [])
    flow = _read(".github", "workflows", "build-windows.yml")
    assert "__version__\\s" not in flow and flow.count("packaging/release_tag.py version") == 4
    assert flow.count("packaging/release_tag.py latest") == 2 and "sort -uV" not in flow
    seds = re.findall(r"version_of\(\) \{ \w+ show \"\$1:cwn_compare/__init__.py\" \| (.+) \}", flow)
    assert len(seds) == 2 and seds[0] == seds[1], seds


def test_the_zip_size_limit_is_set_once(tmp_path):
    """make_portable.py holds the limit (MAX_MB) and fails a zip over it, for the workflow and build_windows.bat
    alike; after-release reads it from there."""
    import make_portable
    flow = _read(".github", "workflows", "build-windows.yml")
    assert "70 MB" not in flow and "65000000" not in flow and "-gt 70" not in flow
    assert "s/^MAX_MB = ([0-9]+)" in flow and re.search(r"^MAX_MB = \d+ ", _read("packaging", "make_portable.py"), re.M)
    assert "make_portable.py dist\\TrainPlanningTools TrainPlanningTools-portable.zip || goto :failed" in \
        _read("build_windows.bat")
    app = tmp_path / "app"
    for part in make_portable.install.PARTS:
        (app / part).parent.mkdir(parents=True, exist_ok=True)
        (app / part).write_bytes(os.urandom(2000)) if "." in part else (app / part).mkdir(exist_ok=True)
    out = tmp_path / "x.zip"
    assert make_portable.make(str(app), str(out)) < 1
    old = make_portable.MAX_MB
    try:
        make_portable.MAX_MB = 0
        with pytest.raises(SystemExit, match="over 0 MB"):
            make_portable.make(str(app), str(out))
    finally:
        make_portable.MAX_MB = old


def test_audit_exceptions_are_the_same_in_the_workflow_and_prepush_and_lapse_with_their_pin():
    """pip-audit lets an advisory through only as packaging/prepush.py's AUDIT_IGNORED lists it, in both places,
    and only while the package is still pinned at the version it was judged for."""
    import prepush
    flow = _read(".github", "workflows", "build-windows.yml")
    assert sorted(re.findall(r"--ignore-vuln (\S+)", flow)) == sorted(v for v, _pin in prepush.AUDIT_IGNORED)
    pins = {line.split()[0].lower() for line in _read("packaging", "build-requirements.txt").splitlines()
            if "==" in line and not line.startswith("#")}
    for vuln, pin in prepush.AUDIT_IGNORED:
        assert pin in pins, f"{pin} changed: check whether {vuln} still needs ignoring, then update AUDIT_IGNORED"
