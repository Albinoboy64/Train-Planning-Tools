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

from shared_fixtures import ROOT, read_repo as _read

WORKFLOW = os.path.join(ROOT, ".github", "workflows", "build-windows.yml")
CODEQL = os.path.join(ROOT, ".github", "workflows", "codeql.yml")
LOWEST = os.path.join(ROOT, ".github", "workflows", "lowest.yml")
TSR_WEEKLY = os.path.join(ROOT, ".github", "workflows", "tsr-weekly.yml")
SIGNALLING_WEEKLY = os.path.join(ROOT, ".github", "workflows", "signalling-weekly.yml")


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
    for path in (WORKFLOW, CODEQL, LOWEST, TSR_WEEKLY, SIGNALLING_WEEKLY):
        with open(path, encoding="utf-8") as fh:
            uses = re.findall(r"uses:\s*(\S+)(.*)$", fh.read(), re.M)
        assert uses, path
        for ref, rest in uses:
            if ref == "./.github/workflows/lowest.yml":             # this repository's own workflow, not an action
                continue
            assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref), (path, ref)
            assert re.fullmatch(r"\s+# v\d+(\.\d+)*", rest), (path, ref, rest)


def test_the_weekly_speed_restrictions_job_never_makes_a_release_of_the_app():
    """tsr-weekly.yml starts from Thursday (GitHub has started scheduled jobs up to 17 hours late) and its runs hand
    on to each other until one listens at 06:00 UTC on Friday; it takes the account only from the repository's
    secrets (in the environment, never on a command line), and publishes on the tsr-weekly pre-release, never marked
    latest, so the updater (releases/latest) never takes it; it may write the repository's releases, nothing more."""
    text = _read(".github", "workflows", "tsr-weekly.yml")
    starts = re.findall(r'- cron: "(\d+) (\d+) \* \* ([45])"', text)
    assert len(starts) >= 6 and len(starts) == text.count("- cron:")      # (GitHub may skip one: asked again)
    assert min(int(h) for _, h, day in starts if day == "4") <= 4        # (Thursday morning, a day ahead)
    assert all(int(h) * 60 + int(m) < 5 * 60 + 30 for m, h, day in starts if day == "5")
    assert int(re.search(r"timeout-minutes: (\d+)", text).group(1)) <= 360 and "--until 07:50" in text
    assert "tsr_weekly.py --plan" in text and 'gh workflow run tsr-weekly.yml --repo "$REPO" --ref main' in text
    assert "actions: write" in text and 'sleep "$WAIT"' in text           # (the wait never pasted into the script)
    assert "NR_FEED_PASSWORD: ${{ secrets.NR_FEED_PASSWORD }}" in text
    for line in (ln for ln in text.splitlines() if "secrets." in ln):    # (only ever set as the step's environment)
        assert re.fullmatch(r"\s+NR_FEED_\w+: \$\{\{ secrets\.NR_FEED_\w+ \}\}", line), line
    assert "--prerelease --latest=false" in text and "gh release upload tsr-weekly" in text
    assert "permissions:\n  contents: read" in text and "contents: write" in text
    assert "persist-credentials: false" in text


def test_the_weekly_signalling_job_publishes_meanings_learned_never_a_release_of_the_app():
    """signalling-weekly.yml takes the account only from the repository's secrets (in the environment, never on a
    command line), builds on last week's file, and publishes on the signalling-weekly pre-release, never marked
    latest; it may write the repository's releases, nothing more, and never uploads what it heard."""
    text = _read(".github", "workflows", "signalling-weekly.yml")
    assert re.search(r'- cron: "\d+ [\d,]+ \* \* \d"', text)
    for line in (ln for ln in text.splitlines() if "secrets." in ln):
        assert re.fullmatch(r"\s+NR_FEED_\w+: \$\{\{ secrets\.NR_FEED_\w+ \}\}", line), line
    assert "--prerelease --latest=false" in text and "gh release download signalling-weekly" in text
    uploads = re.findall(r"gh release upload (.*)", text)
    assert uploads == ['signalling-weekly "$RUNNER_TEMP/signalling.json.gz" --repo "$REPO" --clobber',
                       'signalling-weekly "$DATED" --repo "$REPO" --clobber']        # (the dated copy, for going back)
    assert re.findall(r"gh release delete-asset (\S+)", text) == ["signalling-weekly"]
    assert "permissions:\n  contents: read" in text and "contents: write" in text
    assert "persist-credentials: false" in text and "td-recordings" not in text


def test_the_daily_feed_health_job_keeps_only_what_kinds_were_seen():
    """feed-health.yml takes the account only from the repository's secrets, keeps what it saw only on its own
    pre-release (never marked latest), and may write that release and the issues, nothing more."""
    text = _read(".github", "workflows", "feed-health.yml")
    assert re.search(r'- cron: "\d+ \d+ \* \* \*"', text)
    for line in (ln for ln in text.splitlines() if "secrets." in ln):
        assert re.fullmatch(r"\s+NR_FEED_\w+: \$\{\{ secrets\.NR_FEED_\w+ \}\}", line), line
    assert re.findall(r"gh release upload (.*)", text) == ['feed-health "$RUNNER_TEMP/seen/seen.json" --repo "$REPO" '
                                                           '--clobber']
    assert "--prerelease --latest=false" in text and "persist-credentials: false" in text
    assert "permissions:\n  contents: read" in text and "issues: write" in text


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
    every = {"reuse", "build", "lint", "typecheck", "test", "coverage", "audit", "lowest"}
    for name, also in (("release", set()), ("promote", {"prose"})):
        got = re.search(r"    needs: \[([^\]]*)\]", jobs[name])
        assert got and {n.strip() for n in got.group(1).split(",")} == every | also, name
    assert "softprops/action-gh-release" not in jobs["build"] and "contents: write" not in jobs["build"]
    assert "group: ${{ github.ref == 'refs/heads/main' && 'release-main'" in jobs["release"]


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
    proc = subprocess.run([_bash(), "-c", script], cwd=cwd, env=full, capture_output=True, text=True, timeout=120,
                          check=False)
    outputs = dict(line.split("=", 1) for line in out.read_text().splitlines() if "=" in line)
    return proc, outputs


@needs_bash
def test_a_pushed_tag_must_name_the_version_being_built(tmp_path):
    """LOW-79: a pushed v* tag is released only when it is the version in cwn_compare/__init__.py."""
    script = _run_block(_step("release", "Work out the release tag"))
    (tmp_path / "repo" / "cwn_compare").mkdir(parents=True)
    (tmp_path / "repo" / "cwn_compare" / "__init__.py").write_text('__version__ = "1.2.3"\n')
    (tmp_path / "repo" / "packaging").mkdir()                     # the step reads the version with release_tag.py
    shutil.copy(os.path.join(ROOT, "packaging", "release_tag.py"), tmp_path / "repo" / "packaging")
    cwd = str(tmp_path / "repo")
    proc, out = _run_step(tmp_path, script, cwd, {"GITHUB_REF": "refs/tags/v9.9.9", "GITHUB_REF_NAME": "v9.9.9",
                                                  "GITHUB_EVENT_NAME": "push", "INPUT_TAG": ""})
    assert proc.returncode == 1 and "does not match the version being built (1.2.3)" in proc.stdout
    assert "tag" not in out
    proc, out = _run_step(tmp_path, script, cwd, {"GITHUB_REF": "refs/tags/v1.2.3", "GITHUB_REF_NAME": "v1.2.3",
                                                  "GITHUB_EVENT_NAME": "push", "INPUT_TAG": ""})
    assert proc.returncode == 0 and out["tag"] == "v1.2.3", proc.stdout + proc.stderr


# --------------------------------------------------------------------------- promote, run on a local repository
def _git(cwd, *args):
    """git as the workflow's steps see it (`_run_step`): without the system config. Git for Windows sets
    core.autocrlf there, so files committed with it looked changed to a step without it and the merge's checkout
    refused to run (audit 4: why the promote tests were skipped on Windows)."""
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1")
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env=env).stdout.strip()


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


def _stubs(tmp_path, origin, move_main_once=False, fail_checks=False):
    """pip, ruff and mypy that do nothing, and `python packaging/run_tests.py` (the workflow's tests) that, when asked,
    pushes another commit to origin's main the first time it runs, as if another branch were merged while the checks
    ran, or fails. Each check run is logged with whether the fetch token and the step's outputs file could be seen.
    Paths are written with forward slashes so Git's bash on Windows reads them as they are."""
    folder = tmp_path / "stubs"
    folder.mkdir()
    log = tmp_path / "checks.log"
    mover = tmp_path / "mover"
    if move_main_once:
        _git(tmp_path, "clone", "-q", str(origin), str(mover))
        _git(mover, "config", "user.name", "t")
        _git(mover, "config", "user.email", "t@example.invalid")
    for name in ("pip", "ruff", "mypy"):
        (folder / name).write_text("#!/bin/sh\nexit 0\n", newline="\n")
        (folder / name).chmod(0o755)
    moved, mover_dir = (tmp_path / "moved").as_posix(), mover.as_posix()
    move = (f'if [ ! -f "{moved}" ]; then touch "{moved}"; cd "{mover_dir}" && '
            f'echo more > other.txt && git add -A && git commit -q -m other && git push -q origin HEAD:main; fi'
            if move_main_once else ":")
    (folder / "python").write_text(textwrap.dedent(f"""\
        #!/bin/sh
        if [ "$1" = "-m" ] && [ "$2" = "pip" ]; then exit 0; fi
        if [ "$1" = "packaging/pins.py" ]; then exit 0; fi
        if [ "$1" = "packaging/run_tests.py" ]; then
          echo "check token=${{FETCH_TOKEN:-none}} outputs=${{GITHUB_OUTPUT:-none}}" >> "{log.as_posix()}"
          {move}
          exit {1 if fail_checks else 0}
        fi
        exec "{sys.executable.replace(os.sep, "/")}" "$@"
        """), newline="\n")
    (folder / "python").chmod(0o755)
    return str(folder), log


def _promote(tmp_path, origin, work, tested, branch="claude/x", move_main_once=False, fail_checks=False,
             python_ready="true"):
    stubs, log = _stubs(tmp_path, origin, move_main_once, fail_checks)
    merge = _run_block(_step("promote", "Merge the tested commit"))
    env = {"GITHUB_SHA": tested, "GITHUB_REF_NAME": branch, "FETCH_TOKEN": "fetch-secret", "PATH_FIRST": stubs,
           "PYTHON_READY": python_ready}
    proc, out = _run_step(tmp_path, merge, str(work), env)
    return proc, out, log


def _push(tmp_path, work, out, tested, branch="claude/x", **change):
    """promote-push's push step, given promote's outputs (as GitHub passes them between the jobs)."""
    push = _run_block(_step("promote-push", "Push the checked commit to main"))
    env = {"PUSH_TOKEN": "push-secret", "TARGET": out["target"], "MAIN_SHA": out["main_sha"],
           "STAMP": out["stamp"], "GITHUB_SHA": tested, "GITHUB_REF_NAME": branch}
    return _run_step(tmp_path, push, str(work), dict(env, **change))


@needs_bash
def test_promote_merges_checks_again_when_main_moves_and_pushes_with_a_lease(tmp_path):
    """MED-20 / MED-21: a branch made from an older main is merged and checked; when main moves during the checks
    (another branch merged first), it is merged and checked again on the new main rather than dropped. The checks
    never see the fetch token or the outputs file. Audit 4: promote-push, a job of its own, makes the merge again
    from main and the tested commit, pushes it only when it is the very commit promote checked, and only if main is
    still the commit that was checked. Runs on Windows too (Git's bash)."""
    origin, work = _repo(tmp_path)
    base = _git(work, "rev-parse", "HEAD")
    _commit(work, "1.0.0", "b.txt", "main moved on\n")           # the version line: only the branch changes it
    _git(work, "push", "-q", "origin", "HEAD:main")
    _git(work, "checkout", "-q", "-b", "claude/x", base)
    tested = _commit(work, "1.0.2", "c.txt", "the branch\n")

    proc, out, log = _promote(tmp_path, origin, work, tested, move_main_once=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "main moved while this ran" in proc.stdout
    assert log.read_text().splitlines() == ["check token=none outputs=none"] * 2   # checked twice, no token
    main_now = _git(origin, "rev-parse", "main")
    assert out["main_sha"] == main_now and out["target"] != main_now and out["stamp"].isdigit()
    assert _git(work, "merge-base", "--is-ancestor", tested, out["target"]) == ""
    assert _git(work, "show", f"{out['target']}:other.txt") == "more"      # the commit that moved main is kept
    assert _git(work, "rev-list", "--parents", "-n", "1", out["target"]).split()[1:] == [main_now, tested]

    # a forged or mistaken commit (here: the same merge with another date) is never pushed
    proc, _ = _push(tmp_path, work, dict(out, stamp=str(int(out["stamp"]) + 1)), tested)
    assert proc.returncode == 1 and "is not the one made here" in proc.stdout
    proc, _ = _push(tmp_path, work, dict(out, target="not-a-commit"), tested)
    assert proc.returncode == 1 and "no commit to push" in proc.stdout
    assert _git(origin, "rev-parse", "main") == main_now

    proc, pushed = _push(tmp_path, work, out, tested)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert _git(origin, "rev-parse", "main") == out["target"]
    assert pushed["tag"] == "v1.0.2" and pushed["moved"] == "true" and pushed["sha"] == out["target"]

    # main moved again between the check and the push: nothing is pushed and main is left as it is
    _git(work, "checkout", "-q", out["target"])
    newer = _commit(work, "1.0.3", "d.txt", "later\n")
    proc, _ = _push(tmp_path, work, dict(out, main_sha=main_now, target=newer), newer)
    assert proc.returncode == 1 and "main moved after the merge was checked" in proc.stdout
    assert _git(origin, "rev-parse", "main") == out["target"]


@needs_bash
def test_promote_refuses_a_merge_that_fails_its_checks(tmp_path):
    """Audit 4: the check was called after '!', where bash ignores `set -e`, so a merge whose checks failed was taken
    as passed and pushed. Now it is refused and nothing is given to promote-push."""
    origin, work = _repo(tmp_path)
    base = _git(work, "rev-parse", "HEAD")
    _commit(work, "1.0.0", "b.txt", "main moved on\n")
    _git(work, "push", "-q", "origin", "HEAD:main")
    _git(work, "checkout", "-q", "-b", "claude/x", base)
    tested = _commit(work, "1.0.2", "c.txt", "the branch\n")
    proc, out, log = _promote(tmp_path, origin, work, tested, fail_checks=True)
    assert proc.returncode == 1 and "fail the checks above" in proc.stdout, proc.stdout + proc.stderr
    assert "target" not in out and log.read_text().splitlines() == ["check token=none outputs=none"]


@needs_bash
def test_promote_refuses_a_version_going_backwards_and_skips_checks_for_a_fast_forward(tmp_path):
    origin, work = _repo(tmp_path)
    ahead = _commit(work, "1.0.1", "b.txt", "two\n")                 # main is behind the branch: no checks needed
    proc, out, log = _promote(tmp_path, origin, work, ahead)
    assert proc.returncode == 0 and out["target"] == ahead and not log.exists(), proc.stdout + proc.stderr
    proc, pushed = _push(tmp_path, work, out, ahead)                 # a fast-forward is pushed as it was tested
    assert proc.returncode == 0 and pushed["sha"] == ahead, proc.stdout + proc.stderr
    assert _git(origin, "rev-parse", "main") == ahead
    back = _commit(work, "1.0.0", "c.txt", "takes the version back\n")
    shutil.rmtree(tmp_path / "stubs")
    proc, out, _ = _promote(tmp_path, origin, work, back, branch="old")
    assert proc.returncode == 1 and "back to 1.0.0" in proc.stdout and "target" not in out


@needs_bash
def test_promote_sets_up_python_only_when_the_merge_needs_checking(tmp_path):
    """4.37.22: a fast-forward (main not moved since the branch was made) needs no checks, so promote skips setting
    up Python (about 50 s); the versions are compared in bash. If main moves while it runs and a merge then needs
    checking, it stops and asks for a re-run rather than checking with the wrong Python."""
    job = _jobs(_read(".github", "workflows", "build-windows.yml"))["promote"]
    setup = next(st for st in _steps(job) if "actions/setup-python@" in st)
    assert "if: steps.need.outputs.checks == 'true'" in setup
    assert "PYTHON_READY: ${{ steps.need.outputs.checks }}" in job
    need = _run_block(_step("promote", "Does the merge need checking?"))
    origin, work = _repo(tmp_path)
    base = _git(work, "rev-parse", "HEAD")
    ahead = _commit(work, "1.0.10", "b.txt", "two\n")             # (1.0.10 is above 1.0.9: compared by number)
    _git(work, "fetch", "-q", "origin")
    proc, out = _run_step(tmp_path, need, str(work), {"GITHUB_SHA": ahead})
    assert proc.returncode == 0 and out["checks"] == "false", proc.stdout + proc.stderr
    _git(work, "checkout", "-q", base)
    (work / "c.txt").write_text("elsewhere\n")                   # main moves on (its version unchanged, 1.0.0)
    _git(work, "add", "-A")
    _git(work, "commit", "-q", "-m", "elsewhere")
    other = _git(work, "rev-parse", "HEAD")
    _git(work, "push", "-q", "origin", "HEAD:main")
    _git(work, "fetch", "-q", "origin")
    proc, out = _run_step(tmp_path, need, str(work), {"GITHUB_SHA": ahead})
    assert proc.returncode == 0 and out["checks"] == "true", proc.stdout + proc.stderr
    assert other != ahead
    proc, out, log = _promote(tmp_path, origin, work, ahead, python_ready="false")
    assert proc.returncode == 1 and "Re-run this job" in proc.stdout and "target" not in out
    assert not log.exists()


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
                "RUNS": "41", "BUILT": "true", "FILES": "1"}  # the build and every check passed
        proc, out = _run_step(tmp_path, script, str(tmp_path), dict(base, **env))
        assert proc.returncode == 0, proc.stdout + proc.stderr
        return out.get("run", "")

    assert reuse() == "41"                                       # promote fast-forwarded main to a built commit
    assert reuse(GITHUB_REF="refs/heads/claude/x") == ""         # a branch's own run: in full
    assert reuse(GITHUB_EVENT_NAME="workflow_dispatch") == ""
    assert reuse(RUNS="") == ""                                  # a merge commit no branch built
    assert reuse(BUILT="false") == ""                            # a build or check failed (audit finding F)
    assert reuse(BUILT="") == ""                                 # GitHub's API did not answer
    # the jobs it needs: every test shard by its matrix name (stage 2: it looked for one job called "test", so after
    # the split into two shards it never matched and main built everything again), the coverage floor, and nothing
    # failed or cancelled
    filt = _step("reuse", "Find a green branch build")
    for need in ('startswith("test (")', '.name == "coverage"', '.name == "audit"', ') == 5',
                 '.conclusion == "failure" or .conclusion == "cancelled"'):
        assert need in filt, need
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
        for check in ("lint", "build", "typecheck", "test", "coverage", "audit"):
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
    assert '"$built" == "true"' in jobs["reuse"]                                                    # finding F
    assert ci_scope.decide(None) == (False, True)               # not known: everything
    assert ci_scope.decide([]) == (False, True)
    assert ci_scope.decide(["CLAUDE.md"]) == (True, False)
    assert ci_scope.decide(["README.md", "CHANGELOG.md", "CHANGELOG-3.md", "COMMANDS.md", "CLAUDE.md"]) == (True, False)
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
    """MED-20 / MED-21 in the jobs' text: no group (a waiting run would be replaced and its branch never merged),
    no stored credentials. Audit 4: the write token is in a job of its own (promote-push), which runs only after
    promote passed and runs no code of the repository; promote, which runs the merged code's checks, may only read.
    Only SHAs and the merge's date pass between them, never files."""
    jobs = _jobs(_read(".github", "workflows", "build-windows.yml"))
    check, push = jobs["promote"], jobs["promote-push"]
    for job in (check, push):
        assert "concurrency:" not in job and "persist-credentials: false" in job
    assert "    permissions:\n      contents: read" in check
    assert "secrets.AUTO_MERGE_TOKEN" not in check and "contents: write" not in check and "actions: write" not in check
    assert "upload-artifact" not in check and "download-artifact" not in push
    assert re.findall(r"^      (\w+): \$\{\{ steps\.merge\.outputs\.(\w+) \}\}(?:\s+#.*)?$", check, re.M) == [
        ("target", "target"), ("main_sha", "main_sha"), ("stamp", "stamp")]
    merge = _step("promote", "Merge the tested commit")
    assert "env -u FETCH_TOKEN -u GITHUB_OUTPUT bash -c" in merge and "for attempt in 1 2 3 4 5" in merge
    assert "check \"$installed\" || return 1" in merge                 # a failed check is never taken as passed

    # '!cancelled()' first: with no status function GitHub adds success(), which skips this job whenever a job up
    # the chain was skipped (lowest and prose are, on most runs), so main was never pushed (4.35.61's first run)
    assert ("    needs: promote\n    if: \"!cancelled() && needs.promote.result == 'success' "
            "&& needs.promote.outputs.target != ''\"\n" in push)
    for name, job in jobs.items():
        needs = re.search(r"^    needs: (.+)$", job, re.M)
        cond = re.search(r"^    if: (.+)$", job, re.M)
        if needs and "promote" in needs.group(1) and cond:
            assert "!cancelled()" in cond.group(1) or "always()" in cond.group(1), name
    assert "contents: write" in push and "actions: write" in push and "runs-on: ubuntu-latest" in push
    with_pat = [s for s in _steps(push) if "secrets.AUTO_MERGE_TOKEN ||" in s]
    assert len(with_pat) == 1 and with_pat[0].startswith("      - name: Push the checked commit")
    assert push.count("secrets.AUTO_MERGE_TOKEN") == 2          # that step, and the HAS_AUTO_MERGE_TOKEN flag
    assert "setup-python" not in push and not re.search(r"\bpip\b", push) and "run_tests" not in push
    for step in _steps(push):
        assert not re.search(r"\bpython\b", _run_block(step)), step[:80]     # no code of the repository runs
    assert "git -c core.hooksPath=/dev/null" in with_pat[0]
    assert "--force-with-lease=\"refs/heads/main:$MAIN_SHA\"" in with_pat[0]
    assert 'if [[ "$expected" != "$TARGET" ]]' in with_pat[0]
    # the merge commit is made the same way in both jobs, so its SHA can be compared
    made = re.compile(r'GIT_AUTHOR_DATE="\$(?:stamp|STAMP) \+0000" GIT_COMMITTER_DATE="\$(?:stamp|STAMP) \+0000"')
    assert made.search(merge) and made.search(with_pat[0])
    for step in (merge, with_pat[0]):
        assert "merge-tree --write-tree --no-messages" in step and "commit-tree --no-gpg-sign" in step
        assert '-m "Merge $GITHUB_REF_NAME into main (build passed)"' in step


def test_audit5_run_files_are_not_kept_for_months_and_a_clash_names_its_files():
    for name in ("build-windows.yml", "flaky-weekly.yml"):
        text = _read(".github", "workflows", name)
        assert text.count("actions/upload-artifact@") == text.count("retention-days:"), name
    merge = _jobs(_read(".github", "workflows", "build-windows.yml"))["promote"]
    assert "--name-only" in merge and "(in: ${clash:-not known})" in merge


def test_the_builds_pip_cache_is_keyed_on_the_pins_only():
    """Audit 4: the build's pip cache key held the spec, so any spec edit threw away the PyInstaller compiled with its
    own bootloader. It is keyed on build-requirements.txt and a fixed file of its own (kept apart from the checks'
    cache, which is keyed on build-requirements.txt alone)."""
    jobs = _jobs(_read(".github", "workflows", "build-windows.yml"))
    steps = _steps(jobs["build"])
    setup = next(i for i, s in enumerate(steps) if "actions/setup-python@" in s)
    paths = re.search(r"cache-dependency-path: \|\n((?:            \S.*\n)+)", steps[setup])
    assert paths and paths.group(1).split() == ["packaging/build-requirements.txt", "build/pip-cache-key.txt"]
    named = [s for s in steps[:setup] if "build/pip-cache-key.txt" in s]
    assert len(named) == 1 and '-Value "pyinstaller with its own bootloader"' in _run_block(named[0])
    for name in ("lint", "test", "audit", "promote"):
        assert "pip-cache-key" not in jobs[name] and ".spec" not in jobs[name], name


# --------------------------------------------------------------------------- pins, SBOM, version file, updater
def test_every_pin_is_hash_checked():
    """IMP-26 / LOW-98: every build and audit package is pinned with sha256 hashes (installed with
    --require-hashes), and pip-audit's whole dependency tree is pinned, not only pip-audit."""
    import pins
    build, audit = pins.read(pins.BUILD), pins.read(pins.AUDIT)
    for pin in build + audit:
        assert pin.hashes, pin.name
    names = {pins.norm(p.name) for p in audit}
    assert {"pip-audit", "pip-api", "cyclonedx-python-lib", "requests", "packaging", "pip"} <= names
    wf = "".join(_read(".github", "workflows", n) for n in os.listdir(os.path.join(ROOT, ".github", "workflows"))
                 if n.endswith(".yml")) + _read("build_windows.bat") + _read("packaging", "prepush.py")
    installs = re.findall(r"pip install[^\n]*", wf)
    assert installs and all("--require-hashes" in i or "lowest.txt" in i for i in installs), installs
    assert "pip==" not in wf and '"pip", "install", "pip' not in wf      # pip itself: pins.py install-pip, hashed
    pip = {(p.version, p.hashes) for p in build + audit if pins.norm(p.name) == "pip"}
    assert len(pip) == 1, pip                                    # the same pip, with the same hashes, in both files
    assert sum("lowest.txt" in i for i in installs) == 1          # the one install of the oldest allowed versions


def test_qt_is_pinned_with_the_app_and_tk_is_gone():
    """Owner's decision (2026-12-06, the window since 4.0): PySide6-Essentials and shiboken6 are the app's packages,
    pytest-qt a test tool, all in build-requirements.txt; Tk's drag and drop (tkinterdnd2) is gone."""
    import pins
    build = {pins.norm(p.name): p for p in pins.read(pins.BUILD)}
    assert build["pyside6-essentials"].section == "# the app" and build["shiboken6"].section == "# the app"
    assert build["pytest-qt"].section == "# tests and checks"
    assert build["pyside6-essentials"].version == build["shiboken6"].version
    assert "tkinterdnd2" not in build
    assert not os.path.exists(os.path.join(ROOT, "packaging", "qt-requirements.txt"))
    req = _read("requirements.txt")
    assert "PySide6-Essentials>=" in req and "tkinterdnd2" not in req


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
    """LOW-92: PDFium and the PyInstaller bootloader are in the SBOM (Qt's libraries come inside PySide6-Essentials,
    listed with the packages), and Python's version is the one the build runs on."""
    import platform
    import check_sbom
    import make_sbom
    bom = make_sbom.build(make_sbom.runtime_pins(), make_sbom.python_version(), make_sbom.app_version(),
                          make_sbom.native_parts())
    names = {c["name"]: c for c in bom["components"]}
    assert not names.keys() & {"tcl-tk", "tkdnd", "tkinterdnd2", "pytest-qt"}
    assert {"PySide6-Essentials", "shiboken6"} <= names.keys()
    for name in ("pdfium", "pyinstaller-bootloader"):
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
    assert text.startswith("Qt and Qt for Python")                   # Qt's LGPL terms first
    assert _read("rstools", "assets", "THIRD_PARTY_NOTICES.txt").rstrip() in text
    assert "GNU LESSER GENERAL PUBLIC LICENSE" in text and "GNU GENERAL PUBLIC LICENSE" in text
    assert "https://download.qt.io/official_releases/QtForPython/" in text
    for name, version in make_sbom.runtime_pins():
        assert f"\n{name} {version}: " in text, name
    assert "Permission is hereby granted" in text                     # an MIT text, in full
    assert "Redistribution and use in source and binary forms" in text   # a BSD text, in full
    spec = _read("packaging", "TrainPlanningTools.spec")
    assert 'NOTICES if os.path.basename(src) == "THIRD_PARTY_NOTICES.txt"' in spec and "make_notices.py" in spec
    for build in (_read(".github", "workflows", "build-windows.yml"), _read("build_windows.bat")):
        assert build.index("make_notices.py") < build.index("pyinstaller --noconfirm")


def test_the_notices_refuse_a_package_without_a_licence(monkeypatch):
    import pytest as _pytest
    import make_notices
    real = make_notices.package_texts
    monkeypatch.setattr(make_notices, "package_texts",
                        lambda name: [] if name == "pypdf" else real(name) if name == "pyxlsb" else [("LICENSE", "x")])
    with _pytest.raises(ValueError, match="no licence file found for: pypdf"):
        make_notices.build(bootloader=False)


def test_prepush_runs_what_the_workflow_runs():
    """packaging/prepush.py (4.37.26) runs the checks the workflow runs for a change of each kind, with the same
    arguments, so a push GitHub would fail is found here first. Each check's own exit code decides its result."""
    import prepush
    jobs = _jobs(_read(".github", "workflows", "build-windows.yml"))
    names = lambda checks: [c.name for c in checks]
    prose = prepush.plan(prose=True, lowest=False, py="py")
    assert names(prose) == ["ruff", "prose tests"]
    assert " ".join(prose[1].argv[1:]) in jobs["prose"].replace("\n          ", " ")     # the same files, in order
    code = prepush.plan(prose=False, lowest=False, py="py")
    assert names(code) == ["ruff", "mypy", "tests with coverage", "smoke tests from source", "pip-audit"]
    assert code[0].argv[1:] == ["-m", "ruff", "check", "."] and "run: ruff check ." in jobs["lint"]
    assert code[1].argv[1:] == ["-m", "mypy"] and "run: mypy" in jobs["typecheck"]
    tests = code[2]
    assert tests.suite and "-q" in tests.argv and "tests" in tests.argv and "--cov" in tests.argv
    assert f"--cov-fail-under={prepush.coverage_floor()}" in tests.argv                  # pyproject's floor
    assert ["-n", "8"] == tests.argv[tests.argv.index("-n"):tests.argv.index("-n") + 2]  # half the PC
    smoke = code[3]                                                # the exe's smoke list, from the source
    assert smoke.argv[1:3] == [os.path.join("packaging", "smoke.py"), "--source"] and "smoke.py" in jobs["build"]
    audit = code[4]
    assert " ".join(audit.argv[3:]).replace("packaging\\", "packaging/") in jobs["audit"]
    assert names(prepush.plan(prose=False, lowest=True, py="py"))[-1] == "oldest versions"
    lowest = _read(".github", "workflows", "lowest.yml")
    assert f"--only {prepush.LOWEST_TOOLS}" in lowest.replace("`\n            ", "")
    for check in code + prose:                                     # run directly, never through a shell or a pipe
        assert "|" not in check.argv
    assert "shell=True" not in _read("packaging", "prepush.py")


def test_prepush_checks_the_macros_in_excel_when_they_change(tmp_path, monkeypatch):
    """(5.0.44) GitHub has no Excel, and two of the workbook's buttons could not run in it from 5.0.0 to 5.0.39."""
    import prepush
    monkeypatch.setattr(prepush, "LOGS", str(tmp_path))
    assert prepush.macros_changed(["README.md", "rstools/stpmacro/vba/Front.bas"]) and prepush.macros_changed(None)
    assert not prepush.macros_changed(["README.md", "rstools/rsid.py"])
    names = [c.name for c in prepush.plan(prose=False, lowest=False, py="py", macros=True)]
    assert "macros in Excel" in names and names != [c.name for c in prepush.plan(prose=False, lowest=False, py="py")]
    code = "import sys; print('Excel could not be started here.'); sys.exit(2)"
    got = prepush.run([prepush.Check("cannot", [sys.executable, "-c", code], cannot=2),
                       prepush.Check("bad", [sys.executable, "-c", code])])
    assert got["cannot"][0] == "not run: Excel could not be started here."
    assert got["bad"][0].startswith("failed (exit code 2")


def test_prepush_reports_failed_and_missing_checks_and_runs_one_suite_at_a_time(tmp_path, monkeypatch):
    import prepush
    monkeypatch.setattr(prepush, "LOGS", str(tmp_path))
    py = sys.executable
    order = tmp_path / "order.txt"
    note = f"import time; open(r'{order}', 'a').write('%s'); time.sleep(0.3)"
    checks = [prepush.Check("ok", [py, "-c", "pass"]),
              prepush.Check("bad", [py, "-c", "import sys; print('broken'); sys.exit(3)"]),
              prepush.Check("gone", ["no-such-program"], missing="no .venv-audit"),
              prepush.Check("suite a", [py, "-c", note % "a"], suite=True),
              prepush.Check("suite b", [py, "-c", note % "b"], suite=True)]
    got = prepush.run(checks)
    assert got["ok"][0] == "passed"
    assert got["bad"][0].startswith("failed (exit code 3")
    assert got["gone"][0] == "not run: no .venv-audit"
    assert "broken" in (tmp_path / "bad.log").read_text()
    assert order.read_text() == "ab"                                   # b started after a ended
    assert prepush.version_note("4.37.26", "4.37.25") == (False, "Version 4.37.26, above main's 4.37.25.")
    assert prepush.version_note("4.37.9", "4.37.25")[0] is True        # compared as numbers, not text
    assert prepush.version_note("4.37.25", "4.37.25")[0] is False
    assert "not released" in prepush.version_note("4.37.25", "4.37.25")[1]


def test_prepush_says_when_libreoffice_ended_and_a_macros_run_was_made_again(tmp_path, monkeypatch):
    import prepush
    monkeypatch.setattr(prepush, "LOGS", str(tmp_path))
    said = "LibreOffice ended (exit code 0xC0000005) in the middle of A.B, so the run was made again."
    got = prepush.run([prepush.Check("again", [sys.executable, "-c", f"print({said!r})"]),
                       prepush.Check("clean", [sys.executable, "-c", "print('1 passed')"])])
    assert got["clean"][0] == "passed"
    assert got["again"][0].startswith("passed, but LibreOffice ended part way in a macro's run")


def test_prepush_shows_a_log_on_another_drive_whole(monkeypatch):
    """GitHub's runner keeps the repository on D: and temporary files on C:, where relpath raises (4.37.26)."""
    import prepush

    def other_drive(path, start=None):
        raise ValueError("path is on mount 'C:', start on mount 'D:'")
    inside = os.path.join(prepush.ROOT, "build", "prepush", "ruff.log")
    assert prepush.shown_path(inside) == os.path.join("build", "prepush", "ruff.log")
    monkeypatch.setattr(prepush.os.path, "relpath", other_drive)
    assert prepush.shown_path(r"C:\Temp\bad.log") == r"C:\Temp\bad.log"


@pytest.mark.skipif(sys.platform != "win32", reason="a Windows named mutex")
def test_the_heavy_run_lock_is_held_by_one_run_at_a_time(tmp_path, monkeypatch):
    """packaging/heavylock.py (4.37.27): one heavy run at a time across the PC, its holder named in the status file,
    which goes when it is released; a run started by the holder does not wait on it."""
    import threading
    import uuid
    import heavylock
    for name in ("GITHUB_ACTIONS", heavylock.HELD):
        monkeypatch.delenv(name, raising=False)
    status = tmp_path / "heavy-run.json"
    monkeypatch.setenv("CLAUDE_HEAVY_RUN_STATUS", str(status))
    name = f"Local\\TPT-test-{uuid.uuid4().hex}"           # never the real lock
    took, go = threading.Event(), threading.Event()

    def other():
        lock = heavylock.HeavyRun("someone's build", "BUILD", name)
        lock.take()
        took.set()
        go.wait(30)
        lock.release()
    t = threading.Thread(target=other)
    t.start()
    assert took.wait(30)
    assert "Train Planning Tools: someone's build (BUILD, for 0 min)" == heavylock.holder()
    monkeypatch.delenv(heavylock.HELD)                       # (set for the holder's children: this test is not one)
    mine = heavylock.HeavyRun("prepush checks", "SUITE", name)
    assert not mine.take(wait=False)
    go.set()
    t.join(30)
    assert not status.exists()                               # released: the status file gone
    assert mine.take(wait=False) and os.environ[heavylock.HELD] == "1" and status.exists()
    child = heavylock.HeavyRun("its suite", "SUITE", name)
    assert child.take(wait=False) and child.skipped          # (a child of the holder skips the lock)
    mine.release()
    assert heavylock.HELD not in os.environ and not status.exists()


def test_only_a_full_run_takes_the_lock_and_a_busy_pc_runs_the_changed_codes_tests():
    import prepush
    import run_tests
    assert run_tests.full_run([]) and run_tests.full_run(["-q", "tests", "-n", "8", "--cov"])
    assert not run_tests.full_run(["-q", "tests/test_crew_prints.py"])
    assert not run_tests.full_run(["tests/test_crew_prints.py::test_times_past_midnight_and_the_day_codes"])
    light = prepush.light_tests(["rstools/crew/compendium.py", "tests/test_crew_prints.py", "README.md",
                                 "rstools/statspack/consists.py"])
    assert light is not None and {"tests/test_consists.py", "tests/test_crew_prints.py"} <= set(light.argv)
    assert "tests" not in light.argv and len([a for a in light.argv if a.startswith("tests/")]) < 100
    assert prepush.light_tests(["README.md"]) is None
    assert prepush.light_tests(["tests/conftest.py"]) is None        # (the set-up: every test, left to GitHub)


def test_changed_picks_the_tests_that_cover_a_change():
    """run_tests.py --changed (stage 2): the test files changed, those importing the changed code (through the app's
    imports made on import, and its direct importers inside functions), those naming a changed file."""
    import changed_tests as ct
    assert ct.module_of("rstools/statspack/merges.py") == "rstools.statspack.merges"
    assert ct.module_of("rstools/statspack/__init__.py") == "rstools.statspack"
    assert ct.module_of("packaging/output_check.py") == "output_check" and ct.module_of("README.md") is None
    merges = ct.tests_for(["rstools/statspack/merges.py"])
    assert {"tests/test_merges.py", "tests/test_daymerge.py", "tests/test_statspack.py"} <= set(merges)
    assert len(merges) < len(ct._test_files()) // 2
    assert "tests/test_output_check.py" in ct.tests_for(["packaging/output_check.py"])
    assert ct.tests_for(["README.md", "CONTRIBUTING.md"]) == []
    for read in (".github/workflows/build-windows.yml", "rstools/assets/THIRD_PARTY_NOTICES.txt"):   # (audit 5)
        assert "tests/test_release.py" in ct.tests_for([read]) or "tests/test_credits.py" in ct.tests_for([read])
    for whole in ("tests/conftest.py", "pyproject.toml", "packaging/build-requirements.txt", "somewhere/else.bin"):
        assert ct.tests_for([whole]) is None, whole
    assert "tests/test_network.py" in ct.tests_for(["rstools/network/tracks.json.zst"])     # (data beside code)


def test_shard_times_are_saved_from_the_runners_files(tmp_path):
    import json

    import run_tests
    a, b, out = tmp_path / "a.json", tmp_path / "b.json", tmp_path / "times.json"
    a.write_text(json.dumps({"tests/test_merges.py": 3.04, "tests/test_gone.py": 9.0}), encoding="utf-8")
    b.write_text(json.dumps({"tests/test_merges.py": 1.0, "tests/test_cli.py": 12.0}), encoding="utf-8")
    got = run_tests.save_times([str(a), str(b)], str(out))
    assert got == {"tests/test_cli.py": 12.0, "tests/test_merges.py": 3.0}
    assert json.loads(out.read_text(encoding="utf-8")) == got
    assert run_tests.shard(1, 2, ["tests/test_cli.py", "tests/test_merges.py"], got) == ["tests/test_cli.py"]


def test_the_pre_push_hook_runs_the_quick_checks_and_leaves_another_hook_alone(tmp_path, monkeypatch):
    """prepush.py --hook (stage 1 of the plan to 5.0) writes a pre-push hook that runs --quick (ruff, mypy, untracked
    files, the version); a different hook already there is kept."""
    import prepush
    hooks = tmp_path / "hooks"
    monkeypatch.setattr(prepush, "_git", lambda *a: str(hooks))
    assert prepush.install_hook() == 0
    text = (hooks / "pre-push").read_text(encoding="utf-8")
    assert text == prepush.HOOK and "prepush.py\" --quick" in text and "\r" not in text
    assert prepush.install_hook() == 0                                  # (the same hook again: fine)
    (hooks / "pre-push").write_text("#!/bin/sh\necho mine\n", encoding="utf-8")
    assert prepush.install_hook() == 1
    assert (hooks / "pre-push").read_text(encoding="utf-8") == "#!/bin/sh\necho mine\n"


def test_each_files_time_and_the_slowest_tests_come_from_the_reports():
    """tests/conftest.py's per-file times (what each GitHub shard saves for test_times.json) and the slowest tests
    in the run's summary, from the reports pytest -n's workers send back."""
    from types import SimpleNamespace as R

    import conftest
    stats = {"passed": [R(nodeid="tests/test_a.py::one", when="setup", duration=0.5),
                        R(nodeid="tests/test_a.py::one", when="call", duration=2.0),
                        R(nodeid="tests/test_a.py::two", when="call", duration=1.25),
                        R(nodeid="tests/test_b.py::three", when="call", duration=4.0)],
             "warnings": [R(message="not a test")]}
    assert conftest.file_times(stats) == {"tests/test_a.py": 3.8, "tests/test_b.py": 4.0}
    assert conftest.slowest(stats, 2) == [(4.0, "tests/test_b.py::three"), (2.0, "tests/test_a.py::one")]


def test_audit5_the_flaky_hunt_takes_every_file_that_drives_the_window():
    import flaky_hunt as fh
    got = fh.window_tests()
    assert {"tests/test_qt_shell.py", "tests/test_overhaul_sidebyside.py", "tests/test_choices_stock.py",
            "tests/test_choices_timing.py"} <= set(got) and "tests/test_clock.py" not in got and len(got) > 30


def test_the_flaky_hunt_tells_flaky_from_broken(tmp_path):
    """packaging/flaky_hunt.py (stage 2): a test that failed in some rounds but not all is flaky, one that failed in
    every round is broken, a skip is not a failure."""
    import flaky_hunt as fh

    def round_file(n, failing):
        cases = "".join(f'<testcase classname="tests.test_qt_x" name="{t}">'
                        + ('<failure message="x"/>' if t in failing else "")
                        + ('<skipped/>' if t == "skips" else "") + "</testcase>"
                        for t in ("steady", "wobbly", "broken", "skips"))
        (tmp_path / f"round-{n}.xml").write_text(f"<testsuites><testsuite>{cases}</testsuite></testsuites>",
                                                 encoding="utf-8")
    round_file(1, {"broken"})
    round_file(2, {"broken", "wobbly"})
    round_file(3, {"broken"})
    flaky, broken, rounds = fh.report(str(tmp_path))
    assert rounds == 3
    assert flaky == [("tests.test_qt_x::wobbly", 1, 3)] and broken == ["tests.test_qt_x::broken"]
    text = fh.words(flaky, broken, rounds)
    assert "failed in 1 of 3 rounds" in text and "every round" in text
    assert fh.words([], [], 5).endswith("Every test passed in every round.\n")
    assert all(f.startswith("tests/test_") for f in fh.window_tests()) and len(fh.window_tests()) >= 10
    flow = _read(".github", "workflows", "flaky-weekly.yml")
    assert "flaky_hunt.py run 5" in flow and "issues: write" in flow and "--issues" in flow


def test_audit5_the_flaky_hunt_fails_when_a_round_never_ran(tmp_path, monkeypatch, capsys):
    """Audit 5 (PK-7): a round that wrote no results counted as a clean one, and no rounds at all said every test
    passed."""
    import flaky_hunt
    monkeypatch.setattr(flaky_hunt.subprocess, "call", lambda argv, cwd=None: 3)
    assert flaky_hunt.main(["run", "2", str(tmp_path), "tests/test_x.py"]) == 1
    assert "round 1, 2 ended without running the tests" in capsys.readouterr().out
    assert flaky_hunt.main(["report", str(tmp_path)]) == 1
