# Audit 2 (from 3.42.94)

Second full audit, started 2026-12-03 on branch `claude/audit-2`. The first audit ended at 3.42.39 (commit
`46830fb`). When this one ends, open items move to the README's *Known issues* and this file is removed.

IDs carry on from the first audit: `HIGH-` / `MED-` / `LOW-` for defects by severity, `TEST-` for tests and CI, `IMP-`
for improvements. Each finding gives the area, where it is, how to reproduce it and its status.

## Phase 0: baseline

| | |
|---|---|
| Version | 3.42.94 (`d9be9a5`) |
| Python / Tcl/Tk | 3.14.10 / 9.0.4 |
| Runtime pins | openpyxl 3.1.5, et-xmlfile 2.0.0, xlrd 2.0.2, pyxlsb 1.0.10, tkinterdnd2 0.7.0, reportlab 5.1.3, charset-normalizer 3.5.3, pillow 13.0.0, pypdf 7.2.0, pypdfium2 5.15.2 |
| Tools | ruff 0.17.6, mypy 2.4.1, pytest 9.2.0 (+ xdist 3.8.0, randomly 5.1.0, cov 7.1.0), PyInstaller 6.22.3 |
| Machine | Ryzen 7 7800X3D, 8 cores / 16 threads, 32 GB |
| `ruff check .` | pass, 0.1 s |
| `mypy` | pass, 165 files, 3.6 s (warm cache) |
| `python packaging/run_tests.py` | 1,124 passed, 2 skipped, 3 run alone; 3 min 51 s in all (10 workers). No TEST-49 retries |
| Build (`build_windows.bat` steps, using the existing venv) | pass in 111 s: every exe smoke test, `selftest`, SBOM 14 components, SBOM check |
| Exe size | local build 22.2 MB. Release: 3.42.39 21.6 MB, 3.42.94 23.1 MB (+7%) |

The build used the current `.venv`, which already holds the exact pinned versions, instead of recreating it. That
avoided downloading every package again (needs the owner's approval). The tests had already been run, so the build
skipped its own coverage test run.

### Change map since the first audit (`46830fb..d9be9a5`)

209 commits, 116 files, +16,475 / -1,033 lines.

| Area | Files | Lines | Review |
|---|---|---|---|
| `rstools/trackmap` | 21 | +6,345 / -455 | line by line (8 new modules, `map_fixes.csv`) |
| `rstools/associations` | 5 | +1,387 (new) | line by line |
| `rstools` shared | 18 | +1,368 / -138 | line by line: `theme.py` +485, `guide.py` +233, `imported.py` (new), `isolate.py` +89, `console.py` (new), `widgets.py` +102, `settings_dialog.py` |
| `packaging` | 7 | +923 / -126 | line by line: `run_tests.py`, `trackmap_check.py`, `ui_snapshots.py`, `release_notes.py` (all new) |
| `cwn_compare` | 10 | +327 / -78 | line by line: `batch.py`, `gui.py`, `gui_shell.py` |
| `rstools/timetable` | 3 | +192 / -16 | line by line: `gui_tab.py`, `vpt.py`, `section4.py` |
| `.github` workflow | 1 | +199 / -50 | line by line |
| `rstools/live` | 8 | +105 / -22 | line by line (`adapters.py`) |
| `TrainPlanningTools.py` | 1 | +35 / -3 | line by line |
| `rstools/berthing`, `rstools/statspack` | 4 | +18 / -16 | rules and regression |
| Everything else unchanged | | | rules and regression |

The updater (`rstools/updater.py`) dates from 3.11.1, was covered by the first audit and has not changed. It still
gets a security regression check in Phase 2.

## Findings

| ID | Area | Finding | Status |
|---|---|---|---|
| TEST-50 | tests | The full suite takes 3 min 51 s (pytest 3 min 35 s with 10 workers). `CLAUDE.md` says it runs in under 2 minutes. Either the suite has slowed down as 16 test files were added, or the note is out of date. Profile it with `--durations` in Phase 5, then speed it up or correct the note | open |
| IMP-37 | packaging | `build_windows.bat` needs `python` on PATH to be 3.14. On a PC where Python 3.14 is installed but only the `py` launcher is on PATH (this one), it stops with Windows' "Python was not found" Store message, then its own message. It could fall back to `py -3.14`. Size S | proposed |
| LOW-146 | docs | `docs/superpowers/` holds a plan and a design note written for an AI tool ("For agentic workers: REQUIRED SUB-SKILL..."). Two module docstrings in `rstools/associations` point to the design note. It is the only `docs/` folder, and the project keeps user docs in `rstools/guide.py` and the README. Owner chose to remove it. The guide already explains associations ("Associations and RSIDs"), and the docstrings now point there | fixed (not yet released) |

## Ideas (parked improvements)

None yet.
