"""Batch 10 of the audit (AUDIT.md Part D): docs and repository hygiene. Synthetic data only."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name: str) -> str:
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return fh.read()


# ------------------------------------------------------------------ LOW-130 (TEST-47): fleet.csv left alone
def test_fleet_csv_not_rewritten_and_keeps_columns(tmp_path, monkeypatch):
    """An unchanged copy of the built-in fleet table is not saved again on every first load (the default's own
    "Unknown" no longer counts as a cell to fill), and a user's extra column survives an upgrade."""
    import csv
    from rstools.statspack import fleet
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    path = tmp_path / "TrainPlanningTools" / "fleet.csv"
    path.parent.mkdir(parents=True, exist_ok=True)

    def load():
        monkeypatch.setattr(fleet, "_CHECKED", [])
        monkeypatch.setattr(fleet, "_LOADED", {})
        fleet.FleetTable.load()
    load()                                                   # the first run writes the built-in table
    assert path.exists()
    os.utime(path, (1_000_000, 1_000_000))
    load()
    assert os.path.getmtime(path) == 1_000_000               # nothing to change: not written again

    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    hdr = [*rows[0].keys(), "My notes"]
    for r in rows:
        r["My notes"] = "mine" if r["Class Name"] == "377/4" else ""
    del rows[-1]                                             # a missing class makes the upgrade write the file
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, hdr)
        w.writeheader()
        w.writerows(rows)
    load()
    with open(path, encoding="utf-8-sig", newline="") as fh:
        after = list(csv.DictReader(fh))
    assert len(after) == len(rows) + 1
    assert next(r for r in after if r["Class Name"] == "377/4")["My notes"] == "mine"


# ------------------------------------------------------------------ IMP-28: an exe on a network share
def test_exe_on_a_share_keeps_its_data_in_downloads(tmp_path, monkeypatch):
    """Owner decision: an exe run from a network share keeps TrainPlanningTools-data in the local Downloads
    folder, never on the share; with Downloads on a share too, %LOCALAPPDATA% is used."""
    from rstools import branding, fsutil
    share, downloads, appdata = tmp_path / "share", tmp_path / "Downloads", tmp_path / "appdata"
    for d in (share, downloads, appdata):
        d.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(appdata))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(share / "TrainPlanningTools.exe"))
    monkeypatch.setattr(fsutil, "downloads_dir", lambda: str(downloads))
    networked = {str(share)}
    monkeypatch.setattr(fsutil, "is_network_path", lambda p: os.path.abspath(p) in networked)

    branding._chosen.clear()
    assert branding.settings_dir() == str(downloads / branding.PORTABLE_FOLDER)
    assert not (share / branding.PORTABLE_FOLDER).exists()

    networked.add(str(downloads))
    branding._chosen.clear()
    assert branding.settings_dir() == str(appdata / branding.FOLDER)

    networked.clear()                                        # a local exe keeps its data beside itself
    branding._chosen.clear()
    assert branding.settings_dir() == str(share / branding.PORTABLE_FOLDER)
    branding._chosen.clear()


# ------------------------------------------------------------------ LOW-83, LOW-128 (TEST-47): version history
def test_changelog_has_no_pointer_line():
    """The CHANGELOG no longer links to itself; the README points to it before its first entry and keeps the
    number of versions it says it keeps."""
    changelog, readme = _read("CHANGELOG.md"), _read("README.md")
    assert "](CHANGELOG.md)" not in changelog
    history = readme.split("\n## Version history\n", 1)[1].split("\n## ", 1)[0]
    pointer, first = history.index("CHANGELOG.md"), history.index("\n**")
    assert pointer < first
    assert "last ten versions" in history[:first]
    assert len(re.findall(r"^\*\*\d+\.\d+\.\d+\*\*", history, re.M)) == 10
    # no version is in both, and the CHANGELOG starts where the README stops
    def versions(t):
        return re.findall(r"^\*\*(\d+\.\d+\.\d+)\*\*", t, re.M)
    assert not set(versions(history)) & set(versions(changelog))
    last = tuple(int(x) for x in versions(history)[-1].split("."))
    assert tuple(int(x) for x in versions(changelog)[0].split(".")) < last


# ------------------------------------------------------------------ LOW-84, LOW-85: links that work
def _headings_anchors(text: str) -> set:
    return {re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-") for h in re.findall(r"^#+ (.*)$", text, re.M)}


def test_readme_links_work_in_the_portable_zip():
    """The README is shipped in the portable zip without the repository's files (LICENSE goes in as
    LICENSE.txt), so it links to them by their full address; links within the README still use anchors that
    exist."""
    readme = _read("README.md")
    targets = re.findall(r"\]\(([^)\s]+)\)", readme) + re.findall(r'<img src="([^"]+)"', readme)
    relative = [t for t in targets if not t.startswith(("http://", "https://", "#", "mailto:"))]
    assert relative == []
    anchors = _headings_anchors(readme)
    assert [a for a in re.findall(r"\]\(#([^)]+)\)", readme) if a not in anchors] == []


def test_changelog_links_point_at_the_readme_and_headings_stand_alone():
    """The CHANGELOG's section links name README.md (they are README sections), and every version heading
    starts its own paragraph (the 3.28.2 heading had run into the list above it)."""
    changelog, anchors = _read("CHANGELOG.md"), _headings_anchors(_read("README.md"))
    assert "](#" not in changelog
    assert [a for a in re.findall(r"\]\(README\.md#([^)]+)\)", changelog) if a not in anchors] == []
    assert re.findall(r"[^\n]\n\*\*\d+\.\d+\.\d+\*\*", changelog) == []


# ------------------------------------------------------------------ LOW-87, LOW-95: text that matches the build
def test_contributing_and_comments_match_the_workflow():
    contributing = _read("CONTRIBUTING.md")
    assert "green `claude/**` branch" not in contributing          # promote merges any branch but main
    assert "bypass" in contributing                                  # protecting main must not stop promote
    assert "Python 3.12" not in _read("pyproject.toml")
    assert "3.27.7" not in _read(os.path.join(".github", "ISSUE_TEMPLATE", "bug_report.yml"))


def test_mypy_checks_every_function_body_outside_the_window_modules():
    """LOW-99: mypy's check_untyped_defs is on; the only modules let off are window modules (they use tkinter),
    listed by name, so nothing else can be added to the list unnoticed."""
    import tomllib
    from pathlib import Path
    cfg = tomllib.loads(Path(ROOT, "pyproject.toml").read_text(encoding="utf-8"))["tool"]["mypy"]
    assert cfg["check_untyped_defs"] is True
    let_off = [m for o in cfg.get("overrides", []) if o.get("check_untyped_defs") is False for m in o["module"]]
    for module in let_off:
        path = Path(ROOT, *module.split(".")).with_suffix(".py")
        assert path.is_file(), module
        assert "tkinter" in path.read_text(encoding="utf-8"), f"{module} is not window code"


def test_the_readme_points_to_the_guide_in_the_app():
    """IMP-27: the README keeps the setup, the command line and the version history; each tab's walkthrough is in
    the app (rstools.guide), and every pointer the README leaves names a chapter and section that are there."""
    import re
    from rstools import guide
    readme = _read("README.md")
    assert len(readme.encode("utf-8")) < 70_000
    for heading in ("## Running it (no admin rights needed)", "## Version history", "## Command line (optional)"):
        assert heading in readme
    pointers = re.findall(r"In the app: \*Help > User guide > ([^*]+?)\*\.", readme)
    assert len(pointers) >= 30
    have = {(c, s) for c, sections in guide.GUIDE for s, _p in sections} | {(c,) for c in guide.chapter_titles()}
    for p in pointers:
        assert tuple(p.split(" > ", 1)) in have, p
    assert set(guide.TAB_CHAPTERS.values()) <= set(guide.chapter_titles())
    assert all(paras for _c, sections in guide.GUIDE for _s, paras in sections)
