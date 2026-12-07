"""CI and supply chain (audit Batch 8): the release workflow's steps are run here on synthetic inputs where they can
be (the release notes, the release tag, the promote merge and push against a local repository), and its other rules
are checked in the workflow text. Also the hash-pinned requirements, the SBOM's native parts, the version resource
and the updater's rule for signed copies."""
from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import sys
import textwrap

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "packaging"))
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "build-windows.yml")
CODEQL = os.path.join(ROOT, ".github", "workflows", "codeql.yml")
LOWEST = os.path.join(ROOT, ".github", "workflows", "lowest.yml")


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def _jobs(text):
    """{job name: its text} of a workflow."""
    body = text[text.index("\njobs:\n"):]
    starts = [(m.group(1), m.start()) for m in re.finditer(r"^  ([A-Za-z][\w-]*):\s*$", body, re.M)]
    return {name: body[s:(starts[i + 1][1] if i + 1 < len(starts) else len(body))]
            for i, (name, s) in enumerate(starts)}


def _steps(job):
    """Each step of a job's text, as text."""
    parts = re.split(r"^      - ", job[job.index("    steps:"):], flags=re.M)[1:]
    return ["      - " + p for p in parts]


def _run_block(step):
    """The run: | script of a step, dedented ('' if it has none)."""
    m = re.search(r"^        run: \|\n((?:          .*\n|\s*\n)+)", step + "\n", re.M)
    if m:
        return textwrap.dedent(m.group(1))
    m = re.search(r"^        run: (.+)$", step, re.M)
    return m.group(1) + "\n" if m else ""


def _step(job, name_start):
    return next(s for s in _steps(_jobs(_read(".github", "workflows", "build-windows.yml"))[job])
                if s.startswith("      - name: " + name_start))


# --------------------------------------------------------------------------- the workflow text
def test_every_action_is_pinned_to_a_commit():
    """MED-24: every `uses:` names a full commit SHA, with the version it is in a comment (Dependabot keeps both)."""
    for path in (WORKFLOW, CODEQL, LOWEST):
        with open(path, encoding="utf-8") as fh:
            uses = re.findall(r"uses:\s*(\S+)(.*)$", fh.read(), re.M)
        assert uses, path
        for ref, rest in uses:
            if ref == "./.github/workflows/lowest.yml":             # this repository's own workflow, not an action
                continue
            assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref), (path, ref)
            assert re.fullmatch(r"\s+# v\d+(\.\d+)*", rest), (path, ref, rest)


def test_windows_steps_stop_at_a_failing_command():
    """MED-23: every PowerShell step that runs python or pyinstaller more than once stops at the first one that
    fails, so an exe can never be built or shipped after a failed step (such as the version file)."""
    checked = 0
    jobs = dict(_jobs(_read(".github", "workflows", "build-windows.yml")))
    jobs.update({"lowest.yml " + k: v for k, v in _jobs(_read(".github", "workflows", "lowest.yml")).items()})
    for name, job in jobs.items():
        if "runs-on: windows" not in job or re.search(r"defaults:\s*\n\s*run:\s*\n\s*shell: bash", job):
            continue
        for step in _steps(job):
            if re.search(r"^        shell: (bash|python)", step, re.M):
                continue
            script = _run_block(step)
            commands = [ln for ln in script.splitlines() if re.match(r"\s*(python|pyinstaller|pip)\b", ln)]
            if len(commands) > 1 or any("pyinstaller" in c for c in commands):
                checked += 1
                assert script.lstrip().startswith("$PSNativeCommandUseErrorActionPreference = $true"), (name, step[:80])
    assert checked >= 4


def test_the_spec_refuses_a_build_without_the_version_file():
    spec = _read("packaging", "TrainPlanningTools.spec")
    assert "if not os.path.isfile(VERSION_FILE):" in spec and "raise SystemExit" in spec
    assert "version=VERSION_FILE," in spec


def test_the_signing_certificate_never_stays_on_the_runner():
    """LOW-86: the .pfx is written to a unique name and removed in a finally block, so a failed signing (or a
    failed check of it) cannot leave it on disk."""
    step = _step("build", "Sign both exes")
    script = _run_block(step)
    assert "NewGuid()" in script
    body, final = script.split("} finally {")
    assert "WriteAllBytes($pfx" in body and "sign /fd SHA256" in body and "verify /pa" in body
    assert "Remove-Item $pfx" in final and "Remove-Item" not in body
    assert "TrainPlanningTools-cli.exe" in body          # the updater checks both exes' signatures


def test_the_oldest_allowed_versions_are_tested():
    """IMP-26: a job installs requirements.txt's minimums exactly (>= read as ==) and runs the tests, and the exe is
    released or merged only when it passes. Since 3.42.155 it is a workflow of its own (lowest.yml), run by the build
    when requirements.txt or pyproject.toml changed (packaging/ci_scope.py) and every Monday on main."""
    jobs = _jobs(_read(".github", "workflows", "build-windows.yml"))
    lowest = _read(".github", "workflows", "lowest.yml")
    job = _jobs(lowest)["lowest"]
    script = _run_block(next(s for s in _steps(job) if s.startswith("      - name: Install the oldest versions")))
    assert "-replace '>=', '=='" in script and "requirements.txt" in script
    assert "python packaging/run_tests.py --visible -q tests" in job
    assert "workflow_call:" in lowest and re.search(r'schedule:\s*\n\s*- cron: "[\d* ]+ 1"', lowest)
    assert "ref: ${{ inputs.ref || '' }}" in job
    assert "uses: ./.github/workflows/lowest.yml" in jobs["lowest"]
    assert "needs.reuse.outputs.lowest != 'false'" in jobs["lowest"]           # left out only when told to
    assert re.search(r"needs: \[[^\]]*\blowest\b", jobs["release"])
    assert re.search(r"needs: \[[^\]]*\blowest\b", jobs["promote"])
    for line in _read("requirements.txt").splitlines():
        assert not line.strip() or re.fullmatch(r"[A-Za-z0-9_.-]+>=[\d.]+", line.strip()), line   # only minimums


def test_the_exe_is_built_alongside_the_checks_and_released_only_after_all_of_them():
    """The build waits for no check (the slowest path is the tests, not tests then build); what it makes is released
    (release) or merged into main (promote) only when the build and every check and test have passed."""
    jobs = _jobs(_read(".github", "workflows", "build-windows.yml"))
    assert ("    needs: reuse\n    if: needs.reuse.outputs.run == '' && needs.reuse.outputs.prose != 'true'\n"
            in jobs["build"])
    every = {"reuse", "build", "lint", "typecheck", "test", "audit", "lowest"}
    for name, also in (("release", set()), ("promote", {"prose"})):
        got = re.search(r"    needs: \[([^\]]*)\]", jobs[name])
        assert got and {n.strip() for n in got.group(1).split(",")} == every | also, name
    assert "softprops/action-gh-release" not in jobs["build"] and "contents: write" not in jobs["build"]
    assert "group: ${{ github.ref == 'refs/heads/tk-classic' && 'release-classic'" in jobs["release"]
    assert "github.ref != 'refs/heads/tk-classic'" in jobs["promote"]       # Classic never reaches main


def test_codeql_and_dependabot():
    """IMP-26 / LOW-97: CodeQL runs on main (and pull requests and the weekly run), not on every branch;
    Dependabot updates the hash-pinned packages and the Actions in groups, and leaves requirements.txt alone."""
    codeql = _read(".github", "workflows", "codeql.yml")
    assert re.search(r"push:\s*\n\s*branches: \[main\]", codeql) and "pull_request:" in codeql
    bot = _read(".github", "dependabot.yml")
    entries = re.split(r"^  - ", bot, flags=re.M)[1:]
    pip = [e for e in entries if "package-ecosystem: pip" in e]
    assert [re.search(r'directory: "([^"]+)"', e).group(1) for e in pip] == ["/packaging"]
    assert all("groups:" in e and 'patterns: ["*"]' in e for e in entries) and len(entries) == 2


# --------------------------------------------------------------------------- the release notes and tag steps, run
def test_release_notes_are_this_versions_entry_only(tmp_path):
    """LOW-88: the release notes step, run on a synthetic README, gives the version's own entry: never the
    'Earlier versions' line after the oldest entry, and the last entry of a README with nothing after it."""
    assert "python packaging/release_notes.py" in _step("release", "Release notes")
    assert "python3 packaging/release_notes.py" in _step("release-reused", "Release notes")
    script = _read("packaging", "release_notes.py")
    readme = ("# App\n\n## Version history\n\n**1.0.2** - newest\n* the newest change\n\n**1.0.1** - middle\n"
              "* the middle change\n\n**1.0.0** - oldest\n* the oldest change\n\n"
              "Earlier versions are in CHANGELOG.md.\n\n## Licence\n\nMIT\n")
    import zipfile
    with zipfile.ZipFile(tmp_path / "TrainPlanningTools-portable.zip", "w") as z:
        z.writestr("Train Planning Tools/TrainPlanningTools.exe", b"MZ synthetic")

    def notes(tag, text):
        (tmp_path / "README.md").write_text(text, encoding="utf-8")
        subprocess.run([sys.executable, "-c", script], cwd=tmp_path, env=dict(os.environ, TAG=tag), check=True)
        return (tmp_path / "release_notes.md").read_text(encoding="utf-8").split("## What's new in")[1]

    assert "the middle change" in notes("v1.0.1", readme) and "oldest" not in notes("v1.0.1", readme)
    oldest = notes("v1.0.0", readme)
    assert "the oldest change" in oldest and "Earlier versions" not in oldest and "Licence" not in oldest
    last = notes("v1.0.0", readme.split("\nEarlier versions")[0])            # the last thing in the file
    assert "the oldest change" in last and "See the README" not in last


def _bash():
    """A bash to run the workflow's bash steps with (Git's on Windows, never WSL's), or None."""
    found = shutil.which("bash")
    if sys.platform.startswith("win"):
        git = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Git", "bin", "bash.exe")
        found = git if os.path.isfile(git) else None
    if not found or not shutil.which("git"):
        return None
    return found


needs_bash = pytest.mark.skipif(_bash() is None, reason="needs bash and git")


def _python_on_path(tmp_path):
    """A folder with `python` (this test's interpreter) for the workflow's scripts to find."""
    folder = tmp_path / "bin"
    folder.mkdir(exist_ok=True)
    if sys.platform.startswith("win"):
        (folder / "python.bat").write_text(f'@"{sys.executable}" %*\n')
    # bash finds a script with no extension (on Windows too, where it never runs a .bat by its bare name and would
    # otherwise find the Microsoft Store's python alias when that comes first on PATH)
    (folder / "python").write_text(f'#!/bin/sh\nexec "{sys.executable.replace(os.sep, "/")}" "$@"\n')
    (folder / "python").chmod(0o755)
    return str(folder)


def _run_step(tmp_path, script, cwd, env):
    out = tmp_path / f"out-{len(list(tmp_path.iterdir()))}.txt"
    out.write_text("")
    path = env.pop("PATH_FIRST", "") + os.pathsep + _python_on_path(tmp_path) + os.pathsep + os.environ["PATH"]
    full = dict(os.environ, GITHUB_OUTPUT=str(out), PATH=path, GIT_CONFIG_NOSYSTEM="1",
                GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
                GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid", **env)
    proc = subprocess.run([_bash(), "-c", script], cwd=cwd, env=full, capture_output=True, text=True, timeout=120)
    outputs = dict(line.split("=", 1) for line in out.read_text().splitlines() if "=" in line)
    return proc, outputs


@needs_bash
def test_a_pushed_tag_must_name_the_version_being_built(tmp_path):
    """LOW-79: a pushed classic-v* tag (tk-classic) is released only when it is the version in
    cwn_compare/__init__.py, and a push to tk-classic releases its version as a Classic release."""
    script = _run_block(_step("release", "Work out the release tag"))
    (tmp_path / "repo" / "cwn_compare").mkdir(parents=True)
    (tmp_path / "repo" / "cwn_compare" / "__init__.py").write_text('__version__ = "1.2.3"\n')
    cwd = str(tmp_path / "repo")
    proc, out = _run_step(tmp_path, script, cwd, {"GITHUB_REF": "refs/tags/classic-v9.9.9",
                                                  "GITHUB_REF_NAME": "classic-v9.9.9",
                                                  "GITHUB_EVENT_NAME": "push", "INPUT_TAG": ""})
    assert proc.returncode == 1 and "does not match the version being built (1.2.3)" in proc.stdout
    assert "tag" not in out
    proc, out = _run_step(tmp_path, script, cwd, {"GITHUB_REF": "refs/tags/classic-v1.2.3",
                                                  "GITHUB_REF_NAME": "classic-v1.2.3",
                                                  "GITHUB_EVENT_NAME": "push", "INPUT_TAG": ""})
    assert proc.returncode == 0 and out["tag"] == "classic-v1.2.3", proc.stdout + proc.stderr
    release = _jobs(_read(".github", "workflows", "build-windows.yml"))["release"]
    assert "make_latest: \"false\"" in release and "TrainPlanningTools-classic-portable.zip" in release


# --------------------------------------------------------------------------- promote, run on a local repository
def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path):
    """A bare 'origin' with main at version 1.0.0, and a clone of it."""
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(work))
    _git(work, "config", "user.name", "t")
    _git(work, "config", "user.email", "t@example.invalid")
    (work / "cwn_compare").mkdir()
    _commit(work, "1.0.0", "a.txt", "one\n")
    _git(work, "push", "-q", "origin", "HEAD:main")
    return origin, work


def _commit(work, version, name, text):
    (work / "cwn_compare" / "__init__.py").write_text(f'__version__ = "{version}"\n')
    (work / name).write_text(text)
    _git(work, "add", "-A")
    _git(work, "commit", "-q", "-m", f"{version} {name}")
    return _git(work, "rev-parse", "HEAD")


def _stubs(tmp_path, origin, move_main_once=False):
    """pip, ruff and mypy that do nothing, and `python -m pytest` that (when asked) pushes another commit to
    origin's main the first time it runs, as if another branch were merged while the checks ran. Each check run is
    logged with whether the fetch token could be seen."""
    folder = tmp_path / "stubs"
    folder.mkdir()
    log = tmp_path / "checks.log"
    mover = tmp_path / "mover"
    if move_main_once:
        _git(tmp_path, "clone", "-q", str(origin), str(mover))
        _git(mover, "config", "user.name", "t")
        _git(mover, "config", "user.email", "t@example.invalid")
    for name in ("pip", "ruff", "mypy"):
        (folder / name).write_text("#!/bin/sh\nexit 0\n")
        (folder / name).chmod(0o755)
    move = (f'if [ ! -f "{tmp_path}/moved" ]; then touch "{tmp_path}/moved"; cd "{mover}" && '
            f'echo more > other.txt && git add -A && git commit -q -m other && git push -q origin HEAD:main; fi'
            if move_main_once else ":")
    (folder / "python").write_text(textwrap.dedent(f"""\
        #!/bin/sh
        if [ "$1" = "-m" ] && [ "$2" = "pip" ]; then exit 0; fi
        if [ "$1" = "-m" ] && [ "$2" = "pytest" ]; then
          echo "check token=${{FETCH_TOKEN:-none}}" >> "{log}"
          {move}
          exit 0
        fi
        exec "{sys.executable}" "$@"
        """))
    (folder / "python").chmod(0o755)
    return str(folder), log


def _promote(tmp_path, origin, work, tested, branch="claude/x", move_main_once=False):
    stubs, log = _stubs(tmp_path, origin, move_main_once)
    merge = _run_block(_step("promote", "Merge the tested commit"))
    env = {"GITHUB_SHA": tested, "GITHUB_REF_NAME": branch, "FETCH_TOKEN": "fetch-secret", "PATH_FIRST": stubs}
    proc, out = _run_step(tmp_path, merge, str(work), env)
    return proc, out, log


skip_windows = pytest.mark.skipif(sys.platform.startswith("win"), reason="the stub commands are shell scripts")


@needs_bash
@skip_windows
def test_promote_merges_checks_again_when_main_moves_and_pushes_with_a_lease(tmp_path):
    """MED-20 / MED-21: a branch made from an older main is merged and checked; when main moves during the checks
    (another branch merged first), it is merged and checked again on the new main rather than dropped. The checks
    never see the fetch token, and the push step pushes only if main is still the commit that was checked."""
    origin, work = _repo(tmp_path)
    base = _git(work, "rev-parse", "HEAD")
    _commit(work, "1.0.0", "b.txt", "main moved on\n")           # the version line: only the branch changes it
    _git(work, "push", "-q", "origin", "HEAD:main")
    _git(work, "checkout", "-q", "-b", "claude/x", base)
    tested = _commit(work, "1.0.2", "c.txt", "the branch\n")

    proc, out, log = _promote(tmp_path, origin, work, tested, move_main_once=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "main moved while this ran" in proc.stdout
    assert log.read_text().splitlines() == ["check token=none", "check token=none"]   # checked twice, no token
    main_now = _git(origin, "rev-parse", "main")
    assert out["main_sha"] == main_now and out["target"] != main_now
    assert _git(work, "merge-base", "--is-ancestor", tested, out["target"]) == ""
    assert _git(work, "show", f"{out['target']}:other.txt") == "more"      # the commit that moved main is kept

    push = _run_block(_step("promote", "Push the checked commit to main"))
    env = {"PUSH_TOKEN": "push-secret", "TARGET": out["target"], "MAIN_SHA": out["main_sha"]}
    proc, pushed = _run_step(tmp_path, push, str(work), dict(env))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert _git(origin, "rev-parse", "main") == out["target"]
    assert pushed["tag"] == "v1.0.2" and pushed["moved"] == "true" and pushed["sha"] == out["target"]

    # main moved again between the check and the push: the lease refuses it and main is left as it is
    stale = dict(env, MAIN_SHA=main_now)
    _git(work, "checkout", "-q", out["target"])
    newer = _commit(work, "1.0.3", "d.txt", "later\n")
    proc, _ = _run_step(tmp_path, push, str(work), dict(stale, TARGET=newer))
    assert proc.returncode == 1 and "refused the push" in proc.stdout
    assert _git(origin, "rev-parse", "main") == out["target"]


@needs_bash
@skip_windows
def test_promote_refuses_a_version_going_backwards_and_skips_checks_for_a_fast_forward(tmp_path):
    origin, work = _repo(tmp_path)
    ahead = _commit(work, "1.0.1", "b.txt", "two\n")                 # main is behind the branch: no checks needed
    proc, out, log = _promote(tmp_path, origin, work, ahead)
    assert proc.returncode == 0 and out["target"] == ahead and not log.exists(), proc.stdout + proc.stderr
    _git(work, "push", "-q", "origin", "HEAD:main")
    back = _commit(work, "1.0.0", "c.txt", "takes the version back\n")
    shutil.rmtree(tmp_path / "stubs")
    proc, out, _ = _promote(tmp_path, origin, work, back, branch="old")
    assert proc.returncode == 1 and "back to 1.0.0" in proc.stdout and "target" not in out


@needs_bash
def test_main_reuses_only_a_green_branch_build_of_the_same_commit(tmp_path):
    """A push to main is not checked and built again only when a branch run built this very commit and its files
    are still there; any other push (a branch, a merge commit no branch built, a failed or expired build) runs in
    full."""
    script = _run_block(_step("reuse", "Find a green branch build"))
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    (stubs / "gh").write_text('#!/bin/sh\ncase "$*" in\n  *"/runs?head_sha="*) echo "$RUNS" ;;\n'
                              '  *"/jobs?"*) echo "$BUILT" ;;\n  *"/artifacts?"*) echo "$FILES" ;;\nesac\n')
    (stubs / "gh").chmod(0o755)

    def reuse(**env):
        base = {"PATH_FIRST": str(stubs), "GITHUB_EVENT_NAME": "push", "GITHUB_REF": "refs/heads/main",
                "GITHUB_SHA": "abc", "GITHUB_RUN_ID": "9", "GITHUB_REPOSITORY": "o/r", "GH_TOKEN": "t",
                "RUNS": "41", "BUILT": "5", "FILES": "1"}     # the build and its four checks passed
        proc, out = _run_step(tmp_path, script, str(tmp_path), dict(base, **env))
        assert proc.returncode == 0, proc.stdout + proc.stderr
        return out.get("run", "")

    assert reuse() == "41"                                       # promote fast-forwarded main to a built commit
    assert reuse(GITHUB_REF="refs/heads/claude/x") == ""         # a branch's own run: in full
    assert reuse(GITHUB_EVENT_NAME="workflow_dispatch") == ""
    assert reuse(RUNS="") == ""                                  # a merge commit no branch built
    assert reuse(BUILT="0") == ""                                # its build failed or was cancelled
    assert reuse(BUILT="4") == ""                                # built, but a check failed (audit finding F)
    assert reuse(FILES="0") == ""                                # its files have expired
    job = _jobs(_read(".github", "workflows", "build-windows.yml"))
    assert "    needs: reuse\n    if: needs.reuse.outputs.run == ''\n" in job["lint"]
    for name in ("typecheck", "test", "audit"):
        assert ("    needs: reuse\n    if: needs.reuse.outputs.run == '' && needs.reuse.outputs.prose != 'true'\n"
                in job[name]), name
    assert "needs.reuse.outputs.run == '' && needs.reuse.outputs.prose != 'true'" in job["lowest"]
    assert "if: needs.reuse.outputs.run != ''" in job["release-reused"]
    assert "sha256sum --strict -c" in job["release-reused"]      # the files are the ones that build listed


def test_release_and_promote_never_count_a_skipped_check_as_passed():
    """3.42.155: some checks are left out of some runs (prose only; the oldest-versions tests), so release and promote
    run with !cancelled() and name each result they need: success, or for lowest 'skipped' only when ci_scope said it
    was not needed. A prose-only push is merged after lint and the prose tests, and never released."""
    jobs = _jobs(_read(".github", "workflows", "build-windows.yml"))
    for name in ("release", "promote"):
        cond = jobs[name][jobs[name].index("if: >-"):jobs[name].index("runs-on:")]
        assert "!cancelled()" in cond and "always()" not in cond
        for check in ("lint", "build", "typecheck", "test", "audit"):
            assert f"needs.{check}.result == 'success'" in cond, (name, check)
        assert ("needs.lowest.result == 'success' || (needs.lowest.result == 'skipped' && needs.reuse.outputs.lowest "
                "== 'false')") in cond
        assert "failure" not in cond                            # named successes, not 'no failure'
    release = jobs["release"][:jobs["release"].index("runs-on:")]
    assert "prose" not in release.split("if: >-")[1]           # nothing built: never released
    promote = jobs["promote"][:jobs["promote"].index("runs-on:")]
    assert "needs.reuse.outputs.prose == 'true' && needs.lint.result == 'success' && needs.prose.result == 'success'" \
        in promote and "needs.reuse.outputs.prose != 'true' && needs.lint.result" in promote
    prose = jobs["prose"]
    assert "if: needs.reuse.outputs.run == '' && needs.reuse.outputs.prose == 'true'" in prose
    assert "tests/test_release.py tests/test_audit.py" in prose
    reuse = jobs["reuse"]
    assert "run: python3 packaging/ci_scope.py" in reuse and "fetch-depth: 0" in reuse
    assert "prose: ${{ steps.scope.outputs.prose }}" in reuse and "lowest: ${{ steps.scope.outputs.lowest }}" in reuse


def test_ci_scope_decides_prose_only_and_the_oldest_versions_run():
    import ci_scope
    # the script, the workflows and the tests are never prose, whatever PROSE holds (audit finding A)
    for path in ("packaging/ci_scope.py", ".github/workflows/build-windows.yml", "tests/test_x.py"):
        assert path not in ci_scope.PROSE and ci_scope.decide([path])[0] is False
    jobs = _jobs(_read(".github", "workflows", "build-windows.yml"))
    prose = jobs["prose"]
    for tests in ("test_release.py", "test_audit.py", "test_hygiene.py", "test_supply_chain.py"):   # finding C
        assert f"tests/{tests}" in prose, tests
    assert "--no-renames" in _read("packaging", "ci_scope.py")                                      # finding B
    assert '"$built" == "5"' in jobs["reuse"]                                                       # finding F
    assert ci_scope.decide(None) == (False, True)               # not known: everything
    assert ci_scope.decide([]) == (False, True)
    assert ci_scope.decide(["CLAUDE.md"]) == (True, False)
    assert ci_scope.decide(["README.md", "CHANGELOG.md", "packaging/qt-preview-notes.md"]) == (True, False)
    assert ci_scope.decide(["README.md", "cwn_compare/__init__.py"]) == (False, False)
    assert ci_scope.decide(["docs/notes.md"]) == (False, False)          # only the files named are prose
    assert ci_scope.decide(["requirements.txt"]) == (False, True)
    assert ci_scope.decide(["pyproject.toml", "rstools/x.py"]) == (False, True)
    assert ci_scope.changed("workflow_dispatch", "refs/heads/main", "abc", "") is None
    assert ci_scope.changed("push", "refs/tags/v1", "abc", "") is None
    assert ci_scope.changed("push", "refs/heads/main", "0" * 40, "") is None
    assert ci_scope.changed("push", "refs/heads/x", "abc", "deadbeef") is None   # promote's run of a merge commit


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_ci_scope_compares_a_branch_with_main_and_main_with_its_last_commit(tmp_path):
    import ci_scope

    def git(*args, cwd=tmp_path / "work"):
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    git("clone", "-q", str(origin), str(tmp_path / "work"), cwd=tmp_path)
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "t")
    (tmp_path / "work" / "app.py").write_text("x = 1\n")
    git("add", ".")
    git("commit", "-qm", "one")
    git("push", "-q", "origin", "HEAD:main")
    first = git("rev-parse", "HEAD")
    git("checkout", "-qb", "claude/x")
    (tmp_path / "work" / "README.md").write_text("notes\n")
    git("add", ".")
    git("commit", "-qm", "notes")
    work = str(tmp_path / "work")
    assert ci_scope.changed("push", "refs/heads/claude/x", "", "", cwd=work) == ["README.md"]
    (tmp_path / "work" / "app.py").write_text("x = 2\n")
    git("commit", "-qam", "code")
    assert sorted(ci_scope.changed("push", "refs/heads/claude/x", "", "", cwd=work)) == ["README.md", "app.py"]
    # main: nothing released for this version yet (no cwn_compare, no tag here): in full, so a failed release is made
    assert ci_scope.changed("push", "refs/heads/main", first, "", cwd=work) is None          # (audit finding D)
    os.makedirs(tmp_path / "work" / "cwn_compare")
    (tmp_path / "work" / "cwn_compare" / "__init__.py").write_text('__version__ = "9.9.9"\n')
    git("add", ".")
    git("commit", "-qm", "version")
    git("tag", "v9.9.9")                                        # released: a main push is compared with its last
    assert sorted(ci_scope.changed("push", "refs/heads/main", first, "", cwd=work) or []) == [
        "README.md", "app.py", "cwn_compare/__init__.py"]
    assert ci_scope.changed("push", "refs/heads/main", "1" * 40, "", cwd=work) is None   # a base not there
    # a rename is its old path deleted and its new one added: code renamed to a .md name is not prose (finding B)
    git("mv", "app.py", "SECURITY.md")
    git("commit", "-qm", "renamed")
    assert sorted(ci_scope.changed("push", "refs/heads/claude/x", "", "", cwd=work) or []) == [
        "README.md", "SECURITY.md", "app.py", "cwn_compare/__init__.py"]


def test_promote_has_no_concurrency_group_and_keeps_tokens_apart():
    """MED-20 / MED-21 in the job's text: no group (a waiting run would be replaced and its branch never merged),
    no stored credentials, AUTO_MERGE_TOKEN only in the push step."""
    job = _jobs(_read(".github", "workflows", "build-windows.yml"))["promote"]
    assert "concurrency:" not in job and "persist-credentials: false" in job
    steps = _steps(job)
    with_pat = [s for s in steps if "secrets.AUTO_MERGE_TOKEN ||" in s]
    assert len(with_pat) == 1 and with_pat[0].startswith("      - name: Push the checked commit")
    assert job.count("secrets.AUTO_MERGE_TOKEN") == 2          # that step, and the HAS_AUTO_MERGE_TOKEN flag
    merge = _step("promote", "Merge the tested commit")
    assert "env -u FETCH_TOKEN bash -c" in merge and "for attempt in 1 2 3 4 5" in merge
    assert "--force-with-lease=\"refs/heads/main:$MAIN_SHA\"" in with_pat[0]


# --------------------------------------------------------------------------- pins, SBOM, version file, updater
def test_every_pin_is_hash_checked():
    """IMP-26 / LOW-98: every build and audit package is pinned with sha256 hashes (installed with
    --require-hashes), and pip-audit's whole dependency tree is pinned, not only pip-audit."""
    import pins
    build, audit, qt = pins.read(pins.BUILD), pins.read(pins.AUDIT), pins.read(pins.QT)
    for pin in build + audit + qt:
        assert pin.hashes, pin.name
    names = {pins.norm(p.name) for p in audit}
    assert {"pip-audit", "pip-api", "cyclonedx-python-lib", "requests", "packaging", "pip"} <= names
    wf = (_read(".github", "workflows", "build-windows.yml") + _read(".github", "workflows", "lowest.yml")
          + _read("build_windows.bat"))
    installs = re.findall(r"pip install[^\n]*", wf)
    assert installs and all("--require-hashes" in i or "pip==" in i or "lowest.txt" in i for i in installs), installs
    assert sum("lowest.txt" in i for i in installs) == 1          # the one install of the oldest allowed versions


def test_the_qt_pins_are_the_approved_three_and_installed_after_the_build_pins():
    """Owner's decision (2026-12-06): PySide6-Essentials 6.12.1, shiboken6 6.12.1 and pytest-qt 4.5.0, nothing else;
    pytest-qt's own dependencies are the build file's pins (pip check proves it), so they install with --no-deps.
    The checks install them; the job with the oldest allowed versions does not (its Qt tests skip), and the dependency
    audit covers them."""
    import pins
    qt = {pins.norm(p.name): p.version for p in pins.read(pins.QT)}
    assert qt == {"pyside6-essentials": "6.12.1", "shiboken6": "6.12.1", "pytest-qt": "4.5.0"}
    assert not set(qt) & {pins.norm(p.name) for p in pins.read(pins.BUILD)}
    jobs = _jobs(_read(".github", "workflows", "build-windows.yml"))
    want = "--require-hashes --no-deps -r packaging/qt-requirements.txt"
    for name in ("test", "typecheck"):
        assert want in jobs[name] and "packaging/qt-requirements.txt" in jobs[name].split("cache-dependency-path")[1]
        assert jobs[name].index("build-requirements.txt") < jobs[name].index(want)
    assert want in jobs["promote"]
    assert "qt-requirements" not in jobs["lowest"]
    assert "-r packaging/qt-requirements.txt" in jobs["audit"]


def test_pins_select_and_render(tmp_path):
    import pins
    req = tmp_path / "req.txt"
    req.write_text("# the app\nfoo==1.0 \\\n    --hash=sha256:" + "a" * 64 + "\n\n# tools\nBar_baz==2.0\n")
    got = pins.read(str(req))
    assert [(p.section, p.name, p.version, len(p.hashes)) for p in got] == [
        ("# the app", "foo", "1.0", 1), ("# tools", "Bar_baz", "2.0", 0)]
    assert [p.name for p in pins.select(got, only=["bar-baz"])] == ["Bar_baz"]
    assert [p.name for p in pins.select(got, without=["foo"])] == ["Bar_baz"]
    with pytest.raises(ValueError, match="not pinned: nope"):
        pins.select(got, only=["nope"])
    new = pins.render(req.read_text(), {"foo": ["b" * 64, "c" * 64], "bar-baz": ["d" * 64]})
    req.write_text(new)
    again = pins.read(str(req))
    assert [p.hashes for p in again] == [("b" * 64, "c" * 64), ("d" * 64,)] and "# tools" in new
    for bad in ("foo>=1\n", "foo==1 --hash=md5:abc\n"):
        req.write_text(bad)
        with pytest.raises(ValueError):
            pins.read(str(req))


def test_sbom_lists_the_native_parts():
    """LOW-92: Tcl/Tk, tkdnd, PDFium and the PyInstaller bootloader are in the SBOM, and Python's version is the
    one the build runs on."""
    import platform
    import check_sbom
    import make_sbom
    bom = make_sbom.build(make_sbom.runtime_pins(), make_sbom.python_version(), make_sbom.app_version(),
                          make_sbom.native_parts())
    names = {c["name"]: c for c in bom["components"]}
    for name in ("tcl-tk", "tkdnd", "pdfium", "pyinstaller-bootloader"):
        assert names[name]["version"] and names[name]["purl"].endswith("@" + names[name]["version"]), name
    assert names["python"]["version"] == platform.python_version()
    assert names["pyinstaller-bootloader"]["version"] == make_sbom.bootloader_version()
    assert check_sbom.problems(bom) == []
    del bom["components"][1]
    assert any("is not in the SBOM with a version" in p for p in check_sbom.problems(bom))


def test_the_version_file_keeps_any_publisher_name_as_text(tmp_path):
    """LOW-94: a publisher name with quotes or backslashes is written as a Python literal, so the version
    resource PyInstaller reads stays valid and says exactly that name."""
    name = "O'Brien \\ \"Rail\" Planning"
    out = tmp_path / "version_info.txt"
    subprocess.run([sys.executable, os.path.join(ROOT, "packaging", "make_version_file.py"), str(out)],
                   env=dict(os.environ, CWN_PUBLISHER=name), check=True, capture_output=True)
    tree = ast.parse(out.read_text(encoding="utf-8"))
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert strings.count(name) == 2                          # CompanyName and LegalCopyright


def test_a_signed_copy_accepts_only_signed_updates(tmp_path, monkeypatch):
    """IMP-11 (in part): once the running exe is signed, an unsigned download is refused, so a release made
    without the signing certificate cannot replace it. An unsigned copy still accepts the checksummed download."""
    import hashlib
    from rstools import updater
    from test_install import app_zip
    from test_robustness import Stream, _release, serve
    from rstools import install
    body = app_zip()
    rel = _release(asset_size=len(body), digest="sha256:" + hashlib.sha256(body).hexdigest())
    exe = str(tmp_path / "TrainPlanningTools.exe")
    monkeypatch.setattr(updater, "running_exe", lambda: exe)
    state = {"exe": "good", "download": "none"}
    monkeypatch.setattr(updater, "signature_state", lambda p: state["exe" if p == exe else "download"])
    dest = str(tmp_path / "TrainPlanningTools-update")                 # unpacked beside the app
    serve(monkeypatch, Stream([body]))
    with pytest.raises(updater.UpdateError, match="signed but the download is not"):
        updater.download(rel, dest)
    assert not os.path.exists(dest) and os.listdir(tmp_path) == []
    state["download"] = "good"
    serve(monkeypatch, Stream([body]))
    assert updater.download(rel, dest) == dest
    install.remove(dest)
    state.update(exe="none", download="none")
    serve(monkeypatch, Stream([body]))
    assert updater.download(rel, dest) == dest


def test_the_notices_carry_every_bundled_packages_licence_text(tmp_path):
    """LOW-93: the notices built into the exe give the summary and then each bundled package's own licence text
    (MIT, BSD and HPND ask for the text, not a link); a pinned package with no licence file stops the build."""
    import importlib.util
    import make_notices
    import make_sbom
    have_pyinstaller = importlib.util.find_spec("PyInstaller") is not None
    out = tmp_path / "notices" / "THIRD_PARTY_NOTICES.txt"
    if have_pyinstaller:
        assert make_notices.main([str(out)]) == 0
        text = out.read_text(encoding="utf-8")
        assert "PyInstaller (the bootloader)" in text
    else:
        text = make_notices.build(bootloader=False)
    assert text.startswith(_read("rstools", "assets", "THIRD_PARTY_NOTICES.txt").rstrip())
    for name, version in make_sbom.runtime_pins():
        assert f"\n{name} {version}: " in text, name
    assert "Permission is hereby granted" in text                     # an MIT text, in full
    assert "Redistribution and use in source and binary forms" in text   # a BSD text, in full
    spec = _read("packaging", "TrainPlanningTools.spec")
    assert 'NOTICES if name == "THIRD_PARTY_NOTICES.txt"' in spec and "make_notices.py" in spec
    for build in (_read(".github", "workflows", "build-windows.yml"), _read("build_windows.bat")):
        assert build.index("make_notices.py") < build.index("pyinstaller --noconfirm")


def test_the_notices_refuse_a_package_without_a_licence(monkeypatch):
    import pytest as _pytest
    import make_notices
    monkeypatch.setattr(make_notices, "package_texts", lambda name: [] if name == "pypdf" else [("LICENSE", "x")])
    with _pytest.raises(ValueError, match="no licence file found for: pypdf"):
        make_notices.build(bootloader=False)


def test_the_qt_preview_is_built_apart_and_never_released():
    """Owner's decision (2026-12-06): each branch build makes a Qt 6 preview download of its own; releases and
    promote stay the Tk app's (nothing waits for the preview), the Tk exe holds no Qt, and the preview is smoke-tested,
    size-checked and has its own SBOM and notices."""
    jobs = _jobs(_read(".github", "workflows", "build-windows.yml"))
    preview = jobs["preview"]
    assert "needs: reuse" in preview and "refs/heads/main" in preview and "github.event_name == 'push'" in preview
    for name in ("release", "promote", "release-reused"):
        assert "preview" not in jobs[name].split("steps:")[0], name
    for step in ("make_version_file.py version_info-qt.txt --qt",
                 "make_notices.py build/notices-qt/THIRD_PARTY_NOTICES.txt --qt",
                 "pyinstaller --noconfirm packaging/TrainPlanningTools-qt.spec", "'--selftest'",
                 "make_portable.py --qt", "make_sbom.py --qt", "check_sbom.py --qt",
                 "path: TrainPlanningTools-qt-preview.zip", "name: TrainPlanningTools-qt-sbom"):
        assert step in preview, step
    upload = preview[preview.index("path: TrainPlanningTools-qt-preview.zip"):]
    assert upload.splitlines()[1].strip() == "archive: false"     # the download is the zip itself, not a zip in a zip
    assert preview.index("--selftest") < preview.index("upload-artifact")
    assert "TrainPlanningTools-qt" not in jobs["release"] + jobs["release-reused"]
    assert "Check no part of the Qt window reached the Tk app" in jobs["build"]
    tk = _read("packaging", "TrainPlanningTools.spec")
    excludes = tk[tk.index("EXCLUDES = ["):tk.index("\n]", tk.index("EXCLUDES = ["))]
    for name in ("tpt_qt", "PySide6", "shiboken6"):
        assert f'"{name}"' in excludes, name
    qt = _read("packaging", "TrainPlanningTools-qt.spec")
    assert '"tkinter"' in qt and '"tkinterdnd2"' in qt and "pyside6/qml/" in qt and "opengl32sw" in qt


def test_the_preview_sbom_and_notices(tmp_path):
    """The preview's SBOM lists the backend's runtime packages its spec bundles (not Tk's drag and drop), the two Qt
    packages (not pytest-qt), Python, PDFium and the bootloader; its notices start with Qt's LGPL terms and carry the
    LGPL and GPL version 3 texts in full."""
    pytest.importorskip("PySide6")
    import check_sbom
    import make_notices
    import make_sbom
    bom = make_sbom.build(make_sbom.preview_pins(), make_sbom.python_version(), make_sbom.app_version(qt=True),
                          make_sbom.native_parts(qt=True), app=make_sbom.QT_APP)
    names = {c["name"] for c in bom["components"]}
    assert {"PySide6-Essentials", "shiboken6", "openpyxl", "pdfium", "python"} <= names
    assert not names & {"tkinterdnd2", "pytest-qt", "tcl-tk", "tkdnd"}
    assert check_sbom.problems(bom, qt=True) == []
    assert check_sbom.problems(bom)                                   # not a Tk SBOM
    text = make_notices.build(bootloader=False, qt=True)
    assert text.startswith("Train Planning Tools Qt 6 (preview)")
    assert "GNU LESSER GENERAL PUBLIC LICENSE" in text and "GNU GENERAL PUBLIC LICENSE" in text
    assert "https://download.qt.io/official_releases/QtForPython/" in text
    assert "\nPySide6-Essentials 6.12.1: " in text
