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
| TEST-50 | tests | The full suite takes 3 min 51 s (pytest 3 min 35 s with 10 workers). `CLAUDE.md` says it runs in under 2 minutes. Either the suite has slowed down as 16 test files were added, or the note is out of date. Profile it with `--durations` in Phase 5, then speed it up or correct the note. **Phase 5:** the tests' own time adds up to 2,242 s, nearly all window tests (`test_tools` 739 s, `test_lifecycle`, `test_live`, `test_startup` about 200 s each). A window test is 11 times slower in the full run than alone (7.8 s against 86 s), and `test_tools.py` takes the same with 4 or 10 workers: they queue for Windows' drawing. That queue is the whole session's, not one desktop's (two copies of `test_tools.py` on two hidden desktops at once took 142 s, one alone 74 s), so separate desktops cannot help. One audit test waited 60 s for a hung helper it had caught the error of inside the block; it now lets the error out, as the app does (6 s). `CLAUDE.md`'s times are updated to what is measured now | fixed (note) |
| IMP-37 | packaging | `build_windows.bat` needs `python` on PATH to be 3.14. On a PC where Python 3.14 is installed but only the `py` launcher is on PATH (this one), it stops with Windows' "Python was not found" Store message, then its own message. It could fall back to `py -3.14`. Size S Phase 7: it now tries `python`, then `py -3.14`, and gives its own message if neither is 3.14 (checked with only the launcher on PATH, and with neither) | fixed |
| LOW-146 | docs | `docs/superpowers/` holds a plan and a design note written for an AI tool ("For agentic workers: REQUIRED SUB-SKILL..."). Two module docstrings in `rstools/associations` point to the design note. It is the only `docs/` folder, and the project keeps user docs in `rstools/guide.py` and the README. Owner chose to remove it. The guide already explains associations ("Associations and RSIDs"), and the docstrings now point there | fixed (not yet released) |

### Phase 1: rules from `CLAUDE.md`

Checked against every line added since the first audit (10,777 lines). Older code was checked against the same rules
then. Results:

| Rule | Result |
|---|---|
| Backend never loads window code | holds; test gap closed (TEST-51) |
| One reader per thing | one second time reader, in `associations/tracker.py` (LOW-147); fixed |
| Formula safety | holds: every new cell write goes through `clean_cell` |
| XML / zip / CSV guards | holds: associations reads XML through `attune_xml.records`, the tracker through `loader.load_any`, `map_fixes.csv` through `csvfile` |
| Limits in `limits.py` | holds (the new `IMPORT_KEEP_MAX_BYTES` and `UPDATE_MAX_BYTES` are there) |
| Atomic, no-overwrite outputs; unique temp files | holds: `imported._copy` writes a new `temp_path` file opened `xb` and replaces |
| Local outputs, portable data | holds |
| Untrusted readers isolated | holds: every new PDFium call in `trackmap` runs through `isolate.run` / `isolate.helper` |
| CLI rules | holds: `associations` checks flags before reading and raises `AssociationsError`; every subcommand has smoke tests in both the workflow and the `.bat`, and is in the README |
| Live View parity | holds: associations is in `live/adapters.py` |
| Version agreement | holds (`tests/test_release.py`) |

| ID | Area | Finding | Status |
|---|---|---|---|
| TEST-51 | tests | `test_the_backend_never_loads_the_window_code` counts any module that imports tkinter as window code, so a backend module that started importing it would just change sides and still pass. New test `test_only_modules_named_as_window_code_load_tkinter` requires every tkinter importer to be named as window code; `table_editor` added to the list in `CLAUDE.md` | fixed |
| LOW-147 | associations | `tracker._mins` read the tracker's Time column with its own parser and no range check: `05.70` was read as 06:10 and `27.15` as 27:15, both silently. It now uses `clock.typed_secs`, and a live row whose Time is not a time is listed under Tracker issues. On the five real trackers (5,194 times) both readers agree on every time | fixed |
| MED-35 | imported files | Dropping a folder copied up to 500 files directly in it into *Imported files*, of any kind and each up to 4 GB: a Downloads folder dropped by mistake would copy its videos and installers into the data folder. Now only the kinds of file the app reads are copied from a folder; a file chosen or dropped on its own is kept as before. Guide and README updated | fixed |
| LOW-148 | associations | `tracker.write` opens the base tracker with cached values only (`load_any`) and rewrites the day tabs' rows. A base tracker with formulas, data validations or conditional formats would lose them or have them left on the old rows. None of the five real trackers has any, so nothing is lost today | open (no impact now) |
| IMP-38 | imported files | *Imported files* has no overall size limit, no clean-up of copies of files not used for a long time, and no setting to turn it off. Copies of real planning files build up in the data folder (which may be beside the exe on a USB stick). Options: a total cap with the oldest copies removed first, and a *Settings > General* switch. Size M | for owner |
| IMP-39 | track map | A row of the user's `map_fixes.csv` that does not read (bad points, unknown fix) is skipped silently. It could be listed in the error log or the track map's notes. Size S Where to show it (error log or the track map's notes) is the owner's choice | for owner |

### Phase 2: security and file safety

- **Updater** (unchanged since the first audit, read again): HTTPS only; the token goes only to GitHub's API and is
  not sent on through the redirect; size, SHA-256, `MZ` header and Authenticode are checked; a signed copy refuses
  an unsigned update; temp files are unique (`mkstemp`) and removed on failure; the swap puts the old exe back if it
  fails. No new findings.
- **Fuzzing**: a harness (kept outside the repo) ran 24 readers on mutated copies of the tests' synthetic files:
  bytes flipped, cut, repeated or replaced inside the XML parts of Office files, with formula text, huge numbers,
  control characters and odd encodings put in. Each case ran in a worker with a 40 s hang limit. Round 1, 400
  cases each (8,800 in all): 2 hangs and 22 unexpected errors in 6 places, all fixed below, with regression tests
  that fail without the fixes. Round 1 again after the fixes: none.
- **Helper processes** (`isolate.py`, changed since the first audit): LOW-149.
- **Supply chain**: every action pinned to a commit; workflow token read-only by default, write only for the
  release and promote jobs; secrets only in the steps that use them; `pip-audit --strict` on the hash-pinned build
  requirements in every build; Dependabot updates on for pip and actions; CodeQL weekly and on push with no open
  alerts; recent runs green. Dependabot *security alerts* are switched off in the repository settings (IMP-40).
- **Repository hygiene**: no Office, XML, PDF, VPT or CIF file was ever added outside `tests/` apart from the
  built-in data the app ships (default lists, the Section 4 rules, the berthing layout, the timetable template,
  map fixes and names). `.gitignore` ignores `.xml`, `.xlsx`, `.xlsm`, `.xls`, `.docx`, `.vpt`, `.cif`, `.pdf`,
  `.csv` at any depth and the data folder.

| ID | Area | Finding | Status |
|---|---|---|---|
| MED-36 | clock / every XML reader | `clock.unroll` added a day at a time while a time was more than 6 hours behind the one before it. A damaged Attune XML time of 40 digits (fuzz) hung the associations reader for ever; the station book, Stats Pack and others use the same function. It now counts the days in one step; 3,000 random sequences give the same results as before | fixed |
| LOW-149 | helper processes | `isolate.Helper.all` (a track diagram book read a few pages at a time) allowed TIMEOUT x parts before a hung part was reported: a 50-part book would show "reading" for 12.5 hours. It now stops once no part has finished for TIMEOUT (15 min), as a single read does | fixed |
| LOW-150 | Attune XML | A damaged `<coupled position>` ended the station book, berthing and Stats Pack readers in a ValueError (an unexpected error). It now reads as 0 (only the order of coupled units uses it) | fixed |
| LOW-151 | Office files | A part whose compressed data is damaged gave a raw `zlib.error` from `fsutil.check_parts` (the Stats Pack comparison). It is now an `UnsafeFileError` ("is damaged, so it was not opened"), which every reader reports | fixed |
| LOW-152 | timetable | A sheet openpyxl cannot read (an attribute it does not know) gave openpyxl's TypeError from the timetable reader. It is now a TimetableError | fixed |
| LOW-153 | Section 4, TPR | A page PDFium cannot load came out of the helper as PdfiumError. Both readers now say the page could not be read and suggest saving it to a new PDF | fixed |
| TEST-52 | tests | The every-reader tests for empty and cut-off files left out the associations XML and tracker, VPT and CIF readers. Added | fixed |
| LOW-154 | CIF and others | Fuzz round 2 (2,000 cases each, 41,600 in all, no hangs): `'1¹'.isdigit()` is True but `int('1¹')` fails, so a CIF time with a superscript digit ended the reader in a ValueError. 37 of the app's 38 `.isdigit()` checks now use `.isdecimal()` (what `int()` reads; the same for ordinary digits); the one on bytes in the Stats Pack comparison stays, as `bytes.isdigit()` takes only 0-9, and is marked. A test keeps it so | fixed |
| LOW-155 | Attune XML, Office parts | An XML naming an encoding that does not exist (`encoding="utf-9"`) gave a LookupError from the station book, berthing, Stats Pack and associations readers and from the TRENT and train print readers. `attune_xml.walk` and `safexml.fromstring` now raise it as a parse error, which each reader reports in its own words | fixed |
| IMP-40 | repository | Turn on Dependabot security alerts (Settings > Code security). `pip-audit` already checks the pins in every build, so this mostly adds an email when a new advisory appears between builds. Repository setting: owner only | for owner |

### Phase 3: correctness, package by package

Real files, old code against new: each tool was run on the same real files with the code of 3.42.39 (the end of
the first audit, checked out apart) and with the current code, and the outputs compared cell by cell.

| Tool, real files | Result |
|---|---|
| Associations: May 26 baseline tracker, Dec 26 XML and VPT | identical to the earlier run kept in the test files, on all 10 sheets. `dwell_needed` follows the owner's *Short Dwells* note (arrival no later than the through train's departure; nothing when TPS's one minute is enough) |
| Track map: `trackmap_check.py` (7 books, 3 XMLs, 10,056 VPT legs) | no change from the last accepted result (3.42.61) |
| Section 4 check: May 27 SNGX XML, the five 2027 EAS V4 S4 books | 20 of 619 clash rows differ: 5B99BV's time at Battersea Pier Jn is now 05:27 (was 05:04). The XML has it passing there at 05:04 into Victoria and again at 05:27 on its way to Clapham Jn (05:32), so the new time is right; this is `deb10be`'s intended fix |
| Berthing chart: May 27 SNGX XML; blank chart | identical |
| Station book: May 27 SNGX XML, Brighton | identical (see IMP-41) |

Code read since the first audit: `associations/*`, `imported.py`, `console.py`, `isolate.py`, the batch Stop
changes in `cwn_compare/batch.py`, the new CLI command, `vpt.headers`, `live/adapters.associations` (duplicate item keys are numbered by `live/model.py`), the station book's empty-sheet notes, `attune_xml` diagram stops, the new track map modules (`join`, `trim`, `copies`, `fixes`, `mapnames`, `raster`, `direction`, `otherops`, `offmap`, `operators`: settings lists through `csvfile`, user files through `settings_dir` and `write_json`, no file reads of their own) and the Windows calls in `theme.py` (typed prototypes, every failure caught). The track map's behaviour was checked on the real books by `trackmap_check.py` (no change) rather than read line by line. Stats Pack could not be run on real data (no TRENT print in the test files); its changes since 3.42.39 are 18 lines and its synthetic tests pass. No defects beyond those listed.

| ID | Area | Finding | Status |
|---|---|---|---|
| IMP-41 | station book | `stationbook` defaults to `--book-operator TLGN`. On a Southern (SNGX) XML it saves an empty book with a warning naming 214 SNGX trains left out. It could fall back to the operator whose diagrams work the station's trains when the default finds none, or default to *All GTR*. Changes behaviour: owner's choice. Size S | for owner |

### Phase 4: the window

The exe built by `build_windows.bat` (every smoke test and the SBOM check passed) was run on the owner's PC and
driven by hand: the Section 4 check on the May 27 SNGX XML (1.2 s, a clear summary), the user guide (F1, Esc),
Settings, the Light, Dark and High contrast themes, Extra large text (every tab still fits), the Stats Pack and Live
View tabs, and the track map window with the Sussex book, the XML and its VPT (found beside the XML), drawing the
trains standing at Brighton at 08:00. In High contrast, disabled controls are green, as Windows draws them, and the
track map stays white like the printed diagrams.

| ID | Area | Finding | Status |
|---|---|---|---|
| LOW-156 | `build_windows.bat` | A second local build stopped at the smoke tests: the PDF writer (rightly) never overwrites `smoke\p1.pdf` left by the first. The release build starts clean, so only local builds hit it. The smoke folder is now emptied first | fixed |
| LOW-157 | Settings, user guide, error log, licences, berthing locations, updates | Each opened at the top-left corner of the main display, not over the app (on two displays, often on the other one). `theme.place_over` now opens each centred over the main window, kept on its display; the track map window sizes itself to the main window's display | fixed |
| LOW-158 | tooltips | A window opened over a button hides the mouse leaving it, so when the window closed with the mouse elsewhere the button's tip appeared and stayed (seen on *Track map view...* after closing the track map). A tip shown for the mouse now checks the mouse is on its widget | fixed |
| TEST-53 | tests | Coverage (Phase 5, whole suite): 84% of the backend and window code. Lowest backend modules: `trackmap/direction.py` 51% (which way a line runs; checked on the real books by `trackmap_check.py`, but few synthetic tests), `trackmap/lengths.py` 74%, `berthing/chart.py` 75%. `isolate.py` reads 73% only because its code runs in the helper processes, which coverage does not follow. More synthetic tests for `direction.py` would be worth adding. Size S | for owner |
| IMP-42 | user guide | F1 opens the tab's chapter (*Timing Tools*); the guide also has a section for each task (*Section 4 check*). F1 could open the chosen task's section. Needs a task-to-section table kept with the guide. Size S | for owner |

## Ideas (parked improvements)

None yet.
