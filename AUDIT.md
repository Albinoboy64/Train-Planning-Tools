# AUDIT — Train Planning Tools

Read-only audit of the whole repository. The original full audit ran at commit `d584941` (3.42.5). §2.5 adds a re-audit of everything another session shipped since (3.42.6–3.42.14, up to `f2ebc26`), so this file covers `main` at 3.42.14. **Remediation:** Batch 1 (Timing Tools correctness) was fixed in 3.42.15, Batch 2 (Stats Pack correctness, with the Batch 1 follow-ups) in 3.42.16, Batch 3 (Stock Tools and berthing correctness) in 3.42.17, Batch 4 (Live View data safety and parity, with LOW-15 and LOW-57) in 3.42.18, Batch 4b (track map and route pane) in 3.42.19, Batch 0 (the test harness, no change to the app) in 3.42.20, Batch 5 (stopping, closing and temporary files, with LOW-05) in 3.42.21, Batch 6 (file safety and hostile inputs) in 3.42.22, Batches 7 to 9 in 3.42.24 to 3.42.27, Batch 10 (docs and repository hygiene) in 3.42.29, Batch 13 (the owner-reported findings) in 3.42.30, Batch 11 (consolidation) in 3.42.31 (11a) and 3.42.34 (11b), and Batch 12 (large refactors and performance, with LOW-145 and TEST-49) in 3.42.35, and 3.42.32 adds the first run on Windows (§0, two test timing fixes; §2.5.1 brought up to date); the checks with the owner's real files on Windows (§0) found LOW-144, fixed in 3.42.33, and LOW-145, fixed in 3.42.35; their items are marked `[DONE]`, and their line numbers are from before the fix. The coverage manifest and line counts are for the current tree. This file is the only change the audit makes; no other repository file was modified, created or deleted.

## 0. Scope, method & baseline

**Method:**
- Every tracked file from `git ls-files` (195 files) was assigned to one of seven parallel read-only reviews:
  1. Root, packaging, CI & docs
  2. `cwn_compare/`
  3. `rstools/` core, `assets/` & `berthing/`
  4. `live/` & `trackmap/`
  5. `statspack/`
  6. `timetable/`
  7. `tests/`
- Every text file was read in full, including the large GUI modules and `README.md`.
- Binary and compressed files were inspected programmatically (structure, integrity, metadata), never dumped.
- Suspected logic defects were reproduced with synthetic probe scripts kept outside the repository. Part A marks each finding Repro, Read or Unverified.
- Findings were then reconciled across subsystems (§0.2) and renumbered by severity.

**Environment:**
- Linux cloud container.
- Python 3.14.6 virtual environment outside the repo, holding the exact pins from `packaging/build-requirements.txt` (minus the Windows-only exe builder).
- Xvfb for the Tk tests.

`build_windows.bat`, PyInstaller, the exe smoke tests and all Windows-only paths (`ctypes.windll`, `winreg`, `GetDriveTypeW`, DPAPI, monitor enumeration, `msvcrt` locks) were audited statically only.

### 0.1 Baseline results

| Check | Result | Notes |
|---|---|---|
| `ruff check .` | **Pass** | All checks passed |
| `mypy` (project config) | **Pass** | 120 source files at 3.42.5; 125 at 3.42.14 |
| `mypy --check-untyped-defs` (informational) | 188 errors in 18 files | Mostly Optional narrowing in GUI modules → LOW-99 |
| `pytest -q tests` under Xvfb | 3.42.5: **495 passed, 1 skipped**. 3.42.14: **523 passed, 1 skipped**; ruff and mypy (125 files) also pass at 3.42.14 | The skip is the 1366×768-only layout test (MED-30), a headless-screen limitation |
| `pytest` without a display | 463 passed, 33 skipped | 9 GUI tests also "pass" without running (MED-26). This is a Linux/headless limitation; CI runs on `windows-latest` |
| `pytest` with test files in reverse order | 1 failed (`tests/test_live.py::test_live_view_pops_out_and_comes_back`) | Test-isolation defect, not a product defect (MED-28) |
| `python packaging/make_sbom.py` then `python packaging/check_sbom.py` | **Pass** (10 components, every runtime pin present) | `check_sbom.py` alone needs a generated SBOM argument, as in CI |
| Repository pollution by tests | None | `git status --porcelain --ignored` and file mtimes unchanged; about 90 temp folders left in `/tmp` (MED-29) |
| Network during tests | 1 real call to api.github.com | MED-25 |
| CI smoke helper functions | All exist; all 28 fixture files generated | They are imported from test modules (IMP-29) |

**Not run here (Windows-only or out of scope):**
- `build_windows.bat`
- the PyInstaller build and the exe smoke tests
- the `selftest` subcommand of the frozen exe
- code signing
- the updater's self-replacement

**Windows run (3.42.32, on the owner's Windows 11 PC, Python 3.14.6, one 2560 × 1440 display at 100 %):**

| Check | Result | Notes |
|---|---|---|
| `build_windows.bat` end to end | **Pass** | `pip check`, ruff, mypy (127 files), pytest with coverage (82.7 %), PyInstaller, every exe smoke test, `selftest`, SBOM made and checked (14 components) |
| `pytest -q tests` | **789 passed, 2 skipped** | The skips are the two `test_supply_chain.py` tests whose stub commands are shell scripts. The 1366 × 768 layout test passes with Windows fonts. Some runs skip one more test in `test_trackmap.py` (TEST-49) |
| Found and fixed (tests only) | 2 tests assumed Linux timing | `test_display_watcher_only_watches_the_main_window`: on Windows the update after a resize can take longer than the 80 ms rescale wait, so the rescale may already have run; it now accepts "scheduled or done" and still needs exactly one rescale. `test_isolate_run_reports_crash_and_hang`: starting a spawn helper takes ~0.45 s here, over the 0.5 s timeout once coverage is on; the hang is still caught at 0.5 s, the "a new helper still works" check gets a normal timeout |
| IMP-28 (3.42.29): the exe run from a network share | **Pass** | A local test share (`\\localhost\TPT-ShareTest`, mapped as `T:`, `GetDriveTypeW` = network). The built exe run from `T:\` (a comparison and `selftest`) and from the UNC path (a comparison): all exit 0; `TrainPlanningTools-data` was made in the local Downloads folder, nothing was written to the share or to `%LOCALAPPDATA%` |
| LOW-140 (3.42.30): an LTP + STP berthing chart in both file orders | **Pass** | Real SNGX exports (an LTP export and a mixed LTP + STP week, 49 % STP; not from the same timetable). Both orders: cover *May 2027 Berthing Chart* from the LTP export, dates *13/12/26 - 11/12/27* from both files, 27 of 28 sheets identical; the one differing row is the Notes line listing the files in the order given |
| LOW-142 (3.42.30): a stats pack saved again in LibreOffice | **Pass** | A copy of a real pack saved by LibreOffice (`soffice --convert-to xlsx`) writes 57,193 cells `t="n"`. 3.42.29 read 0 of them as numbers (all text); 3.42.32 reads all 57,193 as numbers, the same as the original. Comparing the two packs gives 0 differences both ways (it did in 3.42.29 too, so an identical pair does not show the defect; the number count does) |
| LOW-113 (3.42.19): track joins in the seven real books | **Pass, with one regression found (LOW-144, fixed in 3.42.33)** | Anglia, EM, Kent, LNE, LNW, Sussex, Wessex: 914 pages read by 3.42.18, 3.42.29 and 3.42.32, no errors, 3 to 29 s a book. Of the old-only tracks on the 41 pages that lost over 150 pt, all but four pages' are still covered (within 2 pt) by the new tracks: joined into longer lines, as intended. Lost: LNE 58 and 59 (LOW-144), Wessex 41 (one 194 pt piece), Anglia 159 (three pieces, 97 pt) |
| LOW-141 (3.42.30): label sizes in the real books | **Pass** | Label counts are unchanged; the count of labels sized 10 pt or more changes on 94 pages across six books (sizes now taken the right way on rotated and level pages). One title changes: Wessex 73 loses 'Wessex 71', which only the bug made 11.1 pt (it is 9.6 pt, like the book's other titles: LOW-145) |

The clone is shallow (159 commits), so the history scan for secrets covers only the visible history. It found no tokens, keys or real local paths; the only user-like paths are synthetic strings in `tests/test_tools.py`.

### 0.2 Cross-subsystem synthesis

| Area | Finding |
|---|---|
| `cwn_compare/days.py` vs `rstools/days.py` | **Partial duplication with intentional semantic divergence.** `rstools/days.py` owns the constants. `cwn_compare/model.py` `_day_tokens` re-implements `days_of_code` line for line (same regex). "X" codes mean "the CWN's days except" in `cwn_compare/days.py` `code_days`, but "Mon–Sat except" in `rstools/days.py` and `rstools/timetable/compare.py`. Two further code builders (`cwn_compare/reorder.py`, `rstools/others.py`) give different codes for the same days → IMP-06, LOW-67. |
| `cwn_compare/other_trains.py` vs `rstools/others.py` vs `rstools/berthing/others.py` | **Layered, not copied.** `rstools/others.py` is the shared engine; the other two call it. The only overlap is the one-line "nights == 0 is not a stay" rule. Divergence: ECS headcode classes (`'5','0'` vs `"035"`) → LOW-15. `rstools/berthing/others.py` parses each XML twice → IMP-18. |
| `cwn_compare/workings_berthing.py` vs `rstools/berthing/` | **No duplicated algorithm.** It reuses `stays.build`, `xmlread.read_xml` and `engine.Result`. Only the siding-flow logic is local; it could move to `rstools/berthing/` for layering. MED-04 is local. |
| Attune XML readers | **One safe walker** (`rstools/attune_xml.py`, through `safexml`), but the **train/leg loop is copied three times** (station book, berthing, Stats Pack), and the copies diverge (diagram key → MED-05, untimed legs, empty trains, keys, a second `_unroll`) → IMP-04. |
| CIF | Only `rstools/timetable/cif.py` parses CIF. HIGH-01 therefore spreads to station books, berthing other-operators and platform-workings additions through `rstools/others.py`. |
| Wiring in `TrainPlanningTools.py` | Subcommands match the README (enforced by `tests/test_audit.py`). Remaining gaps: Stats Pack orchestration duplicated with the GUI (IMP-03), late flag validation (MED-22), mixed exit codes (LOW-81), and no visible output from the windowed exe (HIGH-08). The workflow and `build_windows.bat` smoke lists agree on 58 of 60 runs (LOW-80). |
| `rstools/live/adapters.py` | All report comparison modes have a Live equivalent and use the report engines, **except**: the Stats Pack options are ignored (MED-15), pack matching is copied (MED-16), and Stock "batch" (two folders) has no Live mode (IMP-10). Adapters reach into 12 private engine functions (IMP-09). |
| Process pools | `rstools/pools.py` exists, but the `rstools/isolate.py`, `cwn_compare/engine.py` and `cwn_compare/days.py` pools bypass it → MED-08. |
| Layering | `rstools/xlsave.py` imports `cwn_compare.model` (the reverse direction) → IMP-08. |
| Formula safety | Every workbook writer passes `clean_cell`/`plain_text` (verified for every output path traced; one gap at LOW-66). The gap is **CSVs** that the app writes and opens in Excel (MED-12). |

### 0.3 CLAUDE.md & invariant compliance

| Rule (CLAUDE.md / `tests/test_audit.py` / `tests/test_release.py`) | Status |
|---|---|
| Local outputs only, via `output_folder()` | Mostly met. Gaps: Downloads fallback not network-checked (LOW-18); `\\?\Z:` form (LOW-17); track-map coverage ignores the chosen folder (LOW-45) |
| `clean_cell` / `plain_text` on copied text | Met for workbooks except LOW-66 and LOW-14; **not applied to app-written CSVs** (MED-12); lone surrogates pass (LOW-16) |
| Archive guards before unpacking | Met: every Office open traced calls `check_office_file`/`check_zip`. Hardening gaps: entry count and encryption (LOW-29) |
| XML via `safexml`; limits in `rstools/limits.py` | Met for Attune XML and the app's own Office XML reads. openpyxl's own parsing bypasses it (LOW-34); the Stats Pack regex path skips the DOCTYPE check (LOW-61); `isolate.TIMEOUT` and the track-map/TPR page limits are outside `limits.py` or unenforced (MED-31) |
| Atomic writes, no overwrites | Met by every engine writer; Live export confirms an overwrite (LOW-50) |
| Unique temporary files, always removed | Mostly met (random names, `x` mode); `write_json` uses `w` (LOW-33); temp files can be orphaned on close (MED-09) |
| No real planning data committed | **Met.** Fixtures are synthetic; the built-in berthing layout holds no train/unit data; the Section 4 rules are published NR data; `template.xlsx` has no personal metadata |
| `.gitignore` covers Office/XML data at any depth | Met for `xml/xls*/doc*/pdf/cif/vpt/csv/txt/zip`; gaps: `json`, `gz`, OpenDocument and others (LOW-96) |
| No business logic in `gui.py` / `gui_tab.py` | **Partially met:** Stats Pack `_work` (IMP-03), Stock Tools job closures (IMP-01), batch validation (LOW-09) |
| CLI raises domain errors; validates flags up front | Mostly met; MED-22, LOW-09, LOW-81 |
| New subcommands have smoke tests in both build scripts | Met (58/60 identical; LOW-80); several modes have no smoke test in either script (§4, TEST-21) |
| README documents subcommands and flags | Met (test-enforced); some help text is stale (LOW-56) |
| Live View parity | Partially met (MED-15, MED-16) |
| Portable data via `settings_dir()` | Met; see IMP-28 for an exe run from a share |
| Same Python version everywhere (test_release) | **Met** (3.14 / 3.14.6 in pyproject, bat, workflows, README, CONTRIBUTING); `requires-python` and the README aren't tested (LOW-110) |
| Packaged and source builds share pins (audit item 4) | **Not enforced**: `requirements.txt` has lower bounds only (LOW-97) |
| Writable-folder probes use unique names, with an unrelated-file test (audit item 1) | Met for `branding._writable` (tested); no other probe exists |

## 1. Coverage Manifest

Every one of the **195** files from `git ls-files` was read in full (text) or inspected programmatically (binary). *Findings* lists every Part A defect (`HIGH`/`MED`/`LOW`) and Part B upgrade (`IMP`) whose references cite the file; `Clean` means no defect or upgrade cites it. Generated from the finding references, so it cannot drift from Parts A–B.

| # | File | Size | Inspection | Findings |
|---|---|---|---|---|
| 1 | `.github/CODEOWNERS` | 2 lines | read in full | Clean |
| 2 | `.github/ISSUE_TEMPLATE/bug_report.yml` | 47 lines | read in full | LOW-95 |
| 3 | `.github/ISSUE_TEMPLATE/feature_request.yml` | 31 lines | read in full | Clean |
| 4 | `.github/dependabot.yml` | 19 lines | read in full | LOW-97 |
| 5 | `.github/pull_request_template.md` | 19 lines | read in full | Clean |
| 6 | `.github/workflows/build-windows.yml` | 535 lines | read in full | HIGH-08, MED-20, MED-21, MED-23, MED-24, LOW-79, LOW-80, LOW-84, LOW-86, LOW-88, LOW-89 |
| 7 | `.github/workflows/codeql.yml` | 31 lines | read in full | MED-24 |
| 8 | `.gitignore` | 55 lines | read in full | LOW-96, LOW-112 |
| 9 | `AUDIT.md` | — | this report (not audited) | LOW-129 (process) |
| 10 | `CHANGELOG.md` | 727 lines | read in full | LOW-85, LOW-128 |
| 11 | `CLAUDE.md` | 104 lines | read in full | MED-12, MED-15, MED-20, MED-22, LOW-09, LOW-14, LOW-18, LOW-33, LOW-34, LOW-50, LOW-61, LOW-96, LOW-97, LOW-110, LOW-129, IMP-03, IMP-30 |
| 12 | `CONTRIBUTING.md` | 41 lines | read in full | LOW-87, LOW-97 |
| 13 | `LICENSE` | 674 lines | read; GPL-3.0 canonical text (md5 1ebbd3e3…) | LOW-84 |
| 14 | `README.md` | 655 lines | read in full | HIGH-08, LOW-81, LOW-83, LOW-84, LOW-85, LOW-88, LOW-93, LOW-128, IMP-27 |
| 15 | `SECURITY.md` | 11 lines | read in full | Clean |
| 16 | `TrainPlanningTools.py` | 990 lines | read in full | HIGH-08, MED-22, LOW-09, LOW-56, LOW-81, LOW-82, LOW-90, LOW-91, IMP-03, IMP-13 |
| 17 | `build_windows.bat` | 202 lines | read in full | HIGH-08, LOW-80, IMP-29 |
| 18 | `cwn_compare/__init__.py` | 2 lines | read in full | Clean |
| 19 | `cwn_compare/batch.py` | 201 lines | read in full | LOW-09, LOW-10, IMP-23 |
| 20 | `cwn_compare/compare.py` | 601 lines | read in full | HIGH-06, MED-10, LOW-08 |
| 21 | `cwn_compare/days.py` | 253 lines | read in full | MED-08, MED-11, LOW-07 |
| 22 | `cwn_compare/engine.py` | 310 lines | read in full | HIGH-06, MED-08, MED-10, MED-11, LOW-08, IMP-21 |
| 23 | `cwn_compare/gui.py` | 2,976 lines | read in full | MED-08, MED-09, MED-11, MED-25, MED-28, LOW-05, LOW-06, LOW-09, LOW-91, LOW-99, IMP-01, IMP-16, IMP-21, IMP-22 |
| 24 | `cwn_compare/loader.py` | 205 lines | read in full | LOW-01, LOW-02, LOW-13, LOW-34 |
| 25 | `cwn_compare/meta.py` | 76 lines | read in full | MED-11 |
| 26 | `cwn_compare/model.py` | 600 lines | read in full | LOW-03, LOW-04, LOW-15, IMP-06 |
| 27 | `cwn_compare/options.py` | 157 lines | read in full | MED-25 |
| 28 | `cwn_compare/other_trains.py` | 316 lines | read in full | HIGH-01, LOW-15, IMP-18, IMP-21, IMP-22 |
| 29 | `cwn_compare/reorder.py` | 598 lines | read in full | MED-11, LOW-14, IMP-06, IMP-08, IMP-22 |
| 30 | `cwn_compare/report.py` | 214 lines | read in full | Clean |
| 31 | `cwn_compare/sheetrows.py` | 42 lines | read in full | LOW-11 |
| 32 | `cwn_compare/workings_berthing.py` | 605 lines | read in full | MED-04, IMP-18, IMP-22 |
| 33 | `cwn_compare/writer.py` | 467 lines | read in full | HIGH-06, LOW-11, LOW-12 |
| 34 | `cwn_compare/xlsxfix.py` | removed in 3.42.34 | read in full | IMP-21 |
| 35 | `packaging/TrainPlanningTools.ico` | 52,168 B | ICONDIR parsed with struct + PIL: 9 sizes 16-256 px, 32-bpp PNG | Clean |
| 36 | `packaging/TrainPlanningTools.spec` | 153 lines | read in full | HIGH-08, MED-23 |
| 37 | `packaging/audit-requirements.txt` | 4 lines | read in full | LOW-98 |
| 38 | `packaging/build-requirements.txt` | 40 lines | read in full | IMP-26 |
| 39 | `packaging/check_sbom.py` | 53 lines | read in full | Clean |
| 40 | `packaging/logo.png` | 47,065 B | PIL: 512x512 RGBA, opens/verifies | Clean |
| 41 | `packaging/make_icon.py` | 167 lines | read in full | Clean |
| 42 | `packaging/make_sbom.py` | 117 lines | read in full | LOW-92 |
| 43 | `packaging/make_version_file.py` | 41 lines | read in full | LOW-94 |
| 44 | `pyproject.toml` | 37 lines | read in full | LOW-95 |
| 45 | `requirements.txt` | 7 lines | read in full | LOW-97, IMP-26 |
| 46 | `rstools/__init__.py` | 1 lines | read in full | Clean |
| 47 | `rstools/assets/THIRD_PARTY_NOTICES.txt` | 46 lines | read in full | LOW-93 |
| 48 | `rstools/assets/logo.png` | 4,807 B | PIL verify: 64x64 RGBA | Clean |
| 49 | `rstools/assets/logo_16.png` | 808 B | PIL verify: 16x16 RGBA (matches name) | Clean |
| 50 | `rstools/assets/logo_32.png` | 2,099 B | PIL verify: 32x32 RGBA (matches name) | Clean |
| 51 | `rstools/assets/logo_48.png` | 3,586 B | PIL verify: 48x48 RGBA (matches name) | Clean |
| 52 | `rstools/attune_xml.py` | 156 lines | read in full | MED-05, IMP-04 |
| 53 | `rstools/autocomplete.py` | 415 lines | read in full | LOW-99 |
| 54 | `rstools/berthing/__init__.py` | 2 lines | read in full | Clean |
| 55 | `rstools/berthing/auto.py` | 387 lines | read in full | MED-06, IMP-21 |
| 56 | `rstools/berthing/berth_locations_default.csv` | 134 lines | read in full | Clean |
| 57 | `rstools/berthing/chart.py` | 308 lines | read in full | Clean |
| 58 | `rstools/berthing/compare.py` | 247 lines | read in full | Clean |
| 59 | `rstools/berthing/default_layout.json.gz` | 3,967 B | gzip+json: 26 sheets, 131 blocks, layout keys only; no train/unit data | Clean |
| 60 | `rstools/berthing/engine.py` | 513 lines | read in full | MED-06, LOW-35, IMP-21 |
| 61 | `rstools/berthing/layout.py` | 509 lines | read in full | LOW-34 |
| 62 | `rstools/berthing/locations_dialog.py` | 171 lines | read in full | LOW-105, IMP-15 |
| 63 | `rstools/berthing/mapping.py` | 129 lines | read in full | MED-07, IMP-14 |
| 64 | `rstools/berthing/notes.py` | 172 lines | read in full | MED-06 |
| 65 | `rstools/berthing/notes_dialog.py` | 173 lines | read in full | Clean |
| 66 | `rstools/berthing/others.py` | 76 lines | read in full | HIGH-01, IMP-18 |
| 67 | `rstools/berthing/sets.py` | 228 lines | read in full | MED-12, IMP-14 |
| 68 | `rstools/berthing/stays.py` | 186 lines | read in full | MED-05, LOW-21 |
| 69 | `rstools/berthing/writer.py` | 509 lines | read in full | MED-06, IMP-21 |
| 70 | `rstools/berthing/xmlread.py` | 134 lines | read in full | MED-05, IMP-04 |
| 71 | `rstools/branding.py` | 86 lines | read in full | IMP-28 |
| 72 | `rstools/cancel.py` | 45 lines | read in full | Clean |
| 73 | `rstools/clock.py` | 38 lines | read in full | HIGH-01, IMP-04, IMP-07 |
| 74 | `rstools/days.py` | 47 lines | read in full | IMP-06 |
| 75 | `rstools/docexport.py` | 344 lines | read in full | LOW-16, LOW-50 |
| 76 | `rstools/dropping.py` | 106 lines | read in full | LOW-06 |
| 77 | `rstools/errorlog.py` | 209 lines | read in full | LOW-33 |
| 78 | `rstools/errors.py` | 29 lines | read in full | LOW-37 |
| 79 | `rstools/filecache.py` | 63 lines | read in full | LOW-127, IMP-19 |
| 80 | `rstools/fsutil.py` | 332 lines | read in full | MED-09, MED-13, LOW-16, LOW-17, LOW-18, LOW-29, LOW-30, LOW-33, LOW-38 |
| 81 | `rstools/help_text.py` | 291 lines | read in full | LOW-27, IMP-27 |
| 82 | `rstools/icons.py` | 226 lines | read in full | IMP-21 |
| 83 | `rstools/isolate.py` | 45 lines | read in full | MED-08, MED-33 |
| 84 | `rstools/limits.py` | 115 lines | read in full | LOW-29, IMP-33 |
| 85 | `rstools/live/__init__.py` | 0 lines | read in full | Clean |
| 86 | `rstools/live/adapters.py` | 759 lines | read in full | MED-15, MED-16, LOW-39, LOW-53, IMP-09, IMP-36 |
| 87 | `rstools/live/export.py` | 39 lines | read in full | LOW-51 |
| 88 | `rstools/live/gui_tab.py` | 1,564 lines | read in full | HIGH-07, MED-17, MED-18, MED-19, LOW-40, LOW-41, LOW-42, LOW-43, LOW-44, LOW-50, LOW-53, LOW-99, LOW-126, LOW-131, LOW-134, LOW-137, IMP-02 |
| 89 | `rstools/live/model.py` | 80 lines | read in full | MED-17 |
| 90 | `rstools/live/popout.py` | 230 lines | read in full | MED-18, LOW-52, IMP-16 |
| 91 | `rstools/live/progress.py` | 105 lines | read in full | LOW-44 |
| 92 | `rstools/live/routepane.py` | 472 lines | read in full | MED-32, LOW-126, LOW-127, LOW-131, LOW-132, LOW-133, LOW-134, LOW-135, LOW-137, IMP-36 |
| 93 | `rstools/naming.py` | 140 lines | read in full | Clean |
| 94 | `rstools/notify.py` | 92 lines | read in full | IMP-25 |
| 95 | `rstools/others.py` | 193 lines | read in full | HIGH-01, LOW-15, LOW-21, IMP-06 |
| 96 | `rstools/pools.py` | 67 lines | read in full | MED-08 |
| 97 | `rstools/remembered.py` | 40 lines | read in full | LOW-135 |
| 98 | `rstools/rules.py` | 358 lines | read in full | LOW-31, LOW-32 |
| 99 | `rstools/rules_dialog.py` | 189 lines | read in full | LOW-32, LOW-99 |
| 100 | `rstools/safexml.py` | 76 lines | read in full | Clean |
| 101 | `rstools/settings_dialog.py` | 556 lines | read in full | MED-12, LOW-19 |
| 102 | `rstools/stationbook.py` | 994 lines | read in full | HIGH-01, MED-05, LOW-20, LOW-21, LOW-22, LOW-23, IMP-04, IMP-21 |
| 103 | `rstools/statspack/__init__.py` | 0 lines | read in full | Clean |
| 104 | `rstools/statspack/attune.py` | 168 lines | read in full | LOW-63, IMP-04 |
| 105 | `rstools/statspack/compare.py` | 628 lines | read in full | MED-13, MED-16, LOW-61 |
| 106 | `rstools/statspack/depots_default.csv` | 36 lines | read in full | Clean |
| 107 | `rstools/statspack/engine.py` | 610 lines | read in full | HIGH-05, MED-13, MED-22, LOW-56, LOW-57, LOW-63, IMP-20 |
| 108 | `rstools/statspack/fleet.py` | 238 lines | read in full | LOW-59, LOW-60, LOW-130, IMP-14 |
| 109 | `rstools/statspack/fleet_default.csv` | 22 lines | read in full | LOW-57, LOW-130 |
| 110 | `rstools/statspack/groups_default.csv` | 36 lines | read in full | Clean |
| 111 | `rstools/statspack/gui_tab.py` | 1,301 lines | read in full | MED-15, LOW-35, LOW-99, IMP-03, IMP-16 |
| 112 | `rstools/statspack/layout.json` | 1 lines | read in full | Clean |
| 113 | `rstools/statspack/model.py` | 477 lines | read in full | MED-14, LOW-54, LOW-62, IMP-04, IMP-20 |
| 114 | `rstools/statspack/output.py` | 108 lines | read in full | LOW-58 |
| 115 | `rstools/statspack/period.py` | 233 lines | read in full | Clean |
| 116 | `rstools/statspack/report_compare.py` | 127 lines | read in full | LOW-55 |
| 117 | `rstools/statspack/seats.py` | 713 lines | read in full | LOW-58, LOW-64, IMP-14 |
| 118 | `rstools/statspack/service_groups_default.csv` | 63 lines | read in full | Clean |
| 119 | `rstools/statspack/stabling.py` | 120 lines | read in full | MED-12, LOW-35, IMP-14 |
| 120 | `rstools/statspack/stabling_default.csv` | 8 lines | read in full | Clean |
| 121 | `rstools/statspack/stats.py` | 502 lines | read in full | MED-14, LOW-54, LOW-58 |
| 122 | `rstools/statspack/trent.py` | 403 lines | read in full | LOW-56, IMP-20 |
| 123 | `rstools/statspack/trent_names.csv` | 216 lines | read in full | Clean |
| 124 | `rstools/statspack/units.py` | 1,003 lines | read in full | HIGH-05, LOW-55, LOW-58, LOW-65, IMP-03, IMP-14, IMP-18, IMP-20 |
| 125 | `rstools/statspack/xlsxw.py` | 566 lines | read in full | Clean |
| 126 | `rstools/table_editor.py` | 343 lines | read in full | MED-07, MED-12, IMP-14 |
| 127 | `rstools/theme.py` | 947 lines | read in full | IMP-15, IMP-21 |
| 128 | `rstools/timetable/__init__.py` | 0 lines | read in full | Clean |
| 129 | `rstools/timetable/attune_print.py` | 429 lines | read in full | MED-01, IMP-07 |
| 130 | `rstools/timetable/base.py` | 309 lines | read in full | MED-01, MED-12, LOW-67, IMP-18 |
| 131 | `rstools/timetable/cif.py` | 162 lines | read in full | HIGH-01, LOW-75 |
| 132 | `rstools/timetable/compare.py` | 368 lines | read in full | MED-01, LOW-67, IMP-06 |
| 133 | `rstools/timetable/doccompare.py` | 163 lines | read in full | HIGH-02, HIGH-03, MED-02 |
| 134 | `rstools/timetable/engine.py` | 445 lines | read in full | LOW-77, LOW-99 |
| 135 | `rstools/timetable/gui_tab.py` | 802 lines | read in full | LOW-73, LOW-74, LOW-99, IMP-21 |
| 136 | `rstools/timetable/output.py` | 250 lines | read in full | LOW-66, LOW-72, IMP-21 |
| 137 | `rstools/timetable/parse.py` | 321 lines | read in full | IMP-07 |
| 138 | `rstools/timetable/pdfgrid.py` | 257 lines | read in full | LOW-78 |
| 139 | `rstools/timetable/pdfmark.py` | 112 lines | read in full | Clean |
| 140 | `rstools/timetable/prints.py` | 954 lines | read in full | IMP-07, IMP-18 |
| 141 | `rstools/timetable/s4compare.py` | 135 lines | read in full | HIGH-02 |
| 142 | `rstools/timetable/s4lines.py` | 84 lines | read in full | IMP-21 |
| 143 | `rstools/timetable/s4remarks.py` | 314 lines | read in full | HIGH-04, LOW-68 |
| 144 | `rstools/timetable/section4.py` | 938 lines | read in full | MED-03, MED-08, MED-31, LOW-71, IMP-21 |
| 145 | `rstools/timetable/section4_builtin.info.json` | 16 lines | read in full | Clean |
| 146 | `rstools/timetable/section4_builtin.json.gz` | 132,988 B | gzip+json: 5,848 rows / 702 sections, matches info.json; public NR data | LOW-71 |
| 147 | `rstools/timetable/sniff.py` | 48 lines | read in full | LOW-76, IMP-18 |
| 148 | `rstools/timetable/template.xlsx` | 10,562 B | zipfile+openpyxl: 7 sheets, no macros/links/formulas/personal metadata | LOW-72 |
| 149 | `rstools/timetable/tiplocs.csv` | 592 lines | read in full | Clean |
| 150 | `rstools/timetable/tpr.py` | 348 lines | read in full | MED-08, MED-31 |
| 151 | `rstools/timetable/tprcompare.py` | 205 lines | read in full | HIGH-02 |
| 152 | `rstools/timetable/trainlist.py` | 357 lines | read in full | LOW-69, IMP-07 |
| 153 | `rstools/timetable/vpt.py` | 225 lines | read in full | LOW-70 |
| 154 | `rstools/timetable/xlstyle.py` | 103 lines | read in full | LOW-50, IMP-21 |
| 155 | `rstools/trackmap/__init__.py` | 2 lines | read in full | Clean |
| 156 | `rstools/trackmap/engine.py` | 494 lines | read in full | MED-31, LOW-45, LOW-118, IMP-17, IMP-30, IMP-32, IMP-35 |
| 157 | `rstools/trackmap/lengths.py` | 303 lines | read in full | MED-31, IMP-17 |
| 158 | `rstools/trackmap/map_names_default.csv` | 34 lines | read in full | Clean |
| 159 | `rstools/trackmap/mapnames.py` | 190 lines | read in full | LOW-120, LOW-121, LOW-122, IMP-32 |
| 160 | `rstools/trackmap/occupancy.py` | 207 lines | read in full | Clean |
| 161 | `rstools/trackmap/operators.py` | 82 lines | read in full | MED-32, IMP-31, IMP-32 |
| 162 | `rstools/trackmap/pdfmap.py` | 940 lines | read in full | MED-31, MED-33, LOW-113, LOW-114, LOW-115, LOW-116, LOW-118, IMP-17, IMP-33 |
| 163 | `rstools/trackmap/route.py` | 725 lines | read in full | LOW-119, IMP-17, IMP-30, IMP-32, IMP-35 |
| 164 | `rstools/trackmap/running.py` | 300 lines | read in full | LOW-124, LOW-125, IMP-34 |
| 165 | `rstools/trackmap/scene.py` | 1,025 lines | read in full | LOW-46, LOW-122 |
| 166 | `rstools/trackmap/window.py` | 1,638 lines | read in full | MED-08, LOW-45, LOW-46, LOW-47, LOW-48, LOW-49, LOW-52, LOW-99, LOW-116, LOW-117, LOW-119, LOW-123, LOW-124, LOW-125, IMP-16, IMP-17, IMP-30, IMP-32 |
| 167 | `rstools/update_dialog.py` | 188 lines | read in full | LOW-24, LOW-28 |
| 168 | `rstools/updater.py` | 470 lines | read in full | MED-09, LOW-24, LOW-25, LOW-26, LOW-36, IMP-11 |
| 169 | `rstools/widgets.py` | 519 lines | read in full | MED-09, LOW-99, IMP-15, IMP-25 |
| 170 | `rstools/xlsave.py` | 325 lines | read in full | LOW-72, IMP-08 |
| 171 | `rstools/zipw.py` | 106 lines | read in full | MED-09, LOW-16, LOW-38 |
| 172 | `tests/conftest.py` | 20 lines | read in full | MED-25, LOW-108 |
| 173 | `tests/fixtures/synthetic_cwn.xls` | 5,632 B | xlrd: 1 sheet 3x3, synthetic, no summary-info stream (no author) | Clean |
| 174 | `tests/others_fixture.py` | 60 lines | read in full | HIGH-01 |
| 175 | `tests/test_audit.py` | 236 lines | read in full | LOW-104, LOW-112 |
| 176 | `tests/test_berthing.py` | 964 lines | read in full | LOW-111 |
| 177 | `tests/test_compare.py` | 1,054 lines | read in full | MED-29, LOW-106, LOW-109 |
| 178 | `tests/test_hardening.py` | 302 lines | read in full | MED-26, LOW-103 |
| 179 | `tests/test_layout.py` | 55 lines | read in full | Clean |
| 180 | `tests/test_live.py` | 653 lines | read in full | MED-26, MED-28, MED-29 |
| 181 | `tests/test_others.py` | 313 lines | read in full | LOW-111 |
| 182 | `tests/test_outputs.py` | 178 lines | read in full | MED-29 |
| 183 | `tests/test_release.py` | 128 lines | read in full | MED-20, LOW-110 |
| 184 | `tests/test_robustness.py` | 1,009 lines | read in full | MED-27, LOW-100 |
| 185 | `tests/test_route.py` | 343 lines | read in full | MED-32, LOW-136 |
| 186 | `tests/test_running.py` | 236 lines | read in full | MED-33, LOW-136 |
| 187 | `tests/test_stationbook.py` | 344 lines | read in full | MED-29, LOW-109 |
| 188 | `tests/test_statspack.py` | 1,364 lines | read in full | HIGH-05, LOW-106, LOW-107, LOW-109, LOW-111, LOW-136, IMP-20 |
| 189 | `tests/test_timetable.py` | 1,404 lines | read in full | HIGH-02, MED-29, LOW-109 |
| 190 | `tests/test_tools.py` | 1,631 lines | read in full | MED-26, MED-28, MED-29, MED-30, LOW-101, LOW-102, LOW-106, LOW-107, LOW-109, LOW-111 |
| 191 | `tests/test_trackmap.py` | 1,026 lines | read in full | MED-27, LOW-111 |
| 192 | `tests/test_ui.py` | 147 lines | read in full | LOW-105, LOW-111, IMP-01 |
| 193 | `tests/test_wording.py` | 180 lines | read in full | LOW-105 |
| 194 | `tests/test_workings.py` | 411 lines | read in full | LOW-103, LOW-111 |
| 195 | `tests/workings_fixture.py` | 120 lines | read in full | Clean |

**Totals:** 195 files covered, 0 skipped; 44 with no findings.

## 2. Part A — Defects & Risks

How to read this section:
- **Repro** means the defect was reproduced with a synthetic probe script run from the session scratchpad (never from the repository).
- **Read** means it was traced through the code without running it.
- **Unverified** means it needs Windows or a runtime check to confirm, so treat it as a lead.

Each entry lists the file it was found in first. Line numbers in §2.2–§2.4 are from commit `d584941` (3.42.5); §2.5 re-audits the 3.42.6–3.42.14 changes and gives current line numbers for the files they touched.

### 2.1 Critical

**None found.** No defect allows code execution, data exfiltration, overwriting a user's file, or a network write. The security-critical guards held up under hostile probes:
- `rstools/safexml.py` refused DOCTYPE/ENTITY in every encoding tried, after comments and PIs, in lower case, and with billion-laughs and XXE payloads.
- Writes through `rstools/zipw.py` / `rstools/fsutil.py` never overwrite an existing file.
- No workflow `run:` step interpolates attacker-controlled `${{ }}` values.

The highest risk is **silently wrong planning output**, which the High entries below describe.

### 2.2 High

#### HIGH-01 — [DONE] CIF public time `0000` is read as midnight, so every later time shifts by whole days *(Repro)*
- **Done (3.42.15):** `cif._pub` reads a `0000` public time as none and `passenger` follows it; covered by `tests/test_others.py::test_cif_public_time_0000_means_no_public_time`.
- **Follow-up (3.42.16):** a blank LO/LT public time is also no public time; `test_cif_blank_public_time_at_origin_or_destination_is_not_a_passenger_call`.
- **Where:** `rstools/timetable/cif.py:35-41` (`_secs`); `rstools/timetable/cif.py:136-148` (LO/LT/LI public columns); `rstools/timetable/cif.py:100` (`_unroll`). Consumers: `rstools/stationbook.py:140-145`, `rstools/berthing/others.py`, `cwn_compare/other_trains.py`, through `rstools/others.py`.
- **Root cause:** in the CIF spec, a public time of `0000` means "no public time" (working-only stop). `_secs("0000")` returns 0, so the call is marked `passenger=True`. `rstools/clock.py` `unroll` then sees a time more than 6 h earlier than the previous one and adds 24 h. In the probe, an 08:00 arrival became 56:00.
- **Impact:** wrong times and wrong passenger flags in other operators' trains, in station books, berthing "other operators" and the platform-workings additions.
- **Fix:** add a `_pub()` helper that returns `None` for `"0000"` or blank, used for the public columns only, and derive `passenger` from it. Working times are unchanged.
- **Regression risk:** Low. The synthetic CIF in `tests/others_fixture.py:33` uses blank public times, so tests need a new fixture.

#### HIGH-02 — [DONE] Section 4 / TPR document comparison ignores `½` (and `+`/`-`), so half-minute changes are never reported *(Repro)*
- **Done (3.42.15):** `content_tokens` keeps `½` with its number and a leading sign; covered by `tests/test_timetable.py::test_document_text_keeps_half_minutes_times_and_number_boundaries`.
- **Where:** `rstools/timetable/doccompare.py:28-55` (`content_tokens` keeps only `[a-z0-9]+`; `same_text`); `rstools/timetable/doccompare.py:93`; also `rstools/timetable/tprcompare.py:94-95,159` and `rstools/timetable/s4compare.py:108`.
- **Root cause:** the tokeniser drops `½`, so `same_text('2','2½')` is True and `DocItem(fields=[('Headway','2','2½')]).changes == []`.
- **Impact:** changes to TPR headways, SRTs and margins (mostly half-minute values) are reported "same" and never highlighted in the PDFs.
- **Fix:** keep `½` and digit-adjacent `+`/`-` inside number tokens, e.g. `r"[a-z]+|\d+(?:½)?|½|[+-](?=\d)"`; any token with a digit or `½` must match exactly.
- **Regression risk:** Low–Medium. More real differences surface, so update `tests/test_timetable.py:1000-1009`.

#### HIGH-03 — [DONE] The "ignore dates" regex also eats clock-time ranges, hiding time changes *(Repro)*
- **Done (3.42.15):** `_DATE` needs a real day and month, `.` only with a four-digit year, and a year span only for the next year; same test as HIGH-02.
- **Where:** `rstools/timetable/doccompare.py:20-23` (`_DATE` alternatives 1 and 4), used at `rstools/timetable/doccompare.py:31`.
- **Root cause:** `\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}` matches `23.30-06` in `23.30-06.00`, and `\b20\d\d\s*[/-]\s*\d{2,4}\b` matches `2030-0600`.
- **Impact:** "23.30-06.00" vs "23.45-06.00" and "2030-0600" vs "2045-0600" compare equal, in Section 4 remarks and notes and every TPR paragraph and cell. The docstring at `rstools/timetable/doccompare.py:41-42` promises times must match exactly.
- **Fix:** require a real date (day 1–31, month 1–12, `/` separator, or `.` only with a 4-digit year). Restrict the year-span alternative to `20\d\d/\d{2}\b`.
- **Regression risk:** Medium. Keep the existing date-move tests.

#### HIGH-04 — [DONE] Section 4 remark dates without a year are resolved in the wrong year, turning a real clash into "Exempt" *(Repro)*
- **Done (3.42.15):** `_spans` tries the range in each year around the train's dates and exempts only if none overlaps; covered by `tests/test_timetable.py::test_section4_yearless_remark_dates_and_times_in_remarks`.
- **Follow-up (3.42.16):** a yearless `Not` date is matched by day and month for a single-day train; `test_batch1_follow_ups_dates_scope_windows_and_cells`.
- **Where:** `rstools/timetable/s4remarks.py:280-288` (`_resolve` tries `near.year` first); `rstools/timetable/s4remarks.py:296-304` (`_date_outcome`).
- **Root cause:** with a December timetable start, "Possession only 01/01 to 31/01" is placed in January of the start year, before the train runs. The probe train ran 13/12/2026–15/05/2027 and got a verdict of `exempt`.
- **Impact:** a real possession clash moves silently to the Exempt sheet.
- **Fix:** for yearless ranges, test `a.year-1`, `a.year`, `a.year+1` (and `b.year`), and exempt only if none overlaps. Do the same for `not_dates`.
- **Regression risk:** Low.

#### HIGH-05 — [DONE] `UnitWeek.wash_gap` drops stabled days before a wash day, so overdue units show "OK" *(Repro)*
- **Done (3.42.16):** `wash_gap` counts the stabled days before the wash-day reset; covered by `tests/test_statspack.py::test_wash_gap_counts_stabled_days_before_a_wash_day`.
- **Where:** `rstools/statspack/units.py:231-241`. Consumers: `rstools/statspack/units.py:588` (`over_wash_limit`), `rstools/statspack/units.py:642-644`, `rstools/statspack/units.py:963`, `rstools/statspack/engine.py:391-395`.
- **Root cause:** stabled days are added to `run`, which is then reset to 0 on the wash day before `best = max(best, run)`. Example: Mon with no wash, Tue–Thu stabled, Fri washed gives a gap of 1; the correct answer is 4.
- **Impact:** units really overdue for a wash are missing from Washes by Unit, the warnings and the "only overdue units" possible-slot mode.
- **Fix:** add `best = max(best, run)` immediately after the stabled days are added.
- **Regression risk:** Low. `tests/test_statspack.py:930` uses only consecutive days.

#### HIGH-06 — [DONE] Adding a round to platform workings drops every earlier round when the dated tabs are renamed *(Repro)*
- **Done (3.42.17):** `engine.run` re-keys earlier changes to the renamed dated tab (`workings_tab_pairs`) and logs any change whose tab is gone; covered by `tests/test_workings.py::test_a_new_round_keeps_earlier_changes_when_the_dated_tabs_are_renamed` and `::test_an_earlier_change_whose_tab_is_gone_is_named_in_the_log`.
- **Where:** `cwn_compare/engine.py:236-239` (`sm = m_new.sheets.get(c.sheet)`; `continue`); `cwn_compare/compare.py:226-240,260-265` (alias map built but not returned); `cwn_compare/writer.py:105-108`.
- **Root cause:** workings tabs carry their date (`MO 14-12-26` becomes `MO 21-12-26` in the next issue). `compare_models` pairs the renamed tabs, but the carry-forward looks earlier changes up by the old tab key, finds nothing, and drops them without a warning. In the probe, renamed tabs carried 0 earlier changes; unchanged names carried 1.
- **Impact:** a cumulative comparison loses all earlier highlights and its change report history.
- **Fix:** return the alias map from `compare_models`, re-key earlier changes (`c.sheet`, `c.sheet_title`) in `engine.run`, and log any change dropped because its tab is gone.
- **Regression risk:** Low–Medium. Cumulative runs only.

#### HIGH-07 — [DONE] Live View "Load progress" can overwrite the previous comparison's saved ticks *(Read)*
- **Done (3.42.18):** ticks carry the `(task, files)` they belong to (`LiveTab._ticks_for`), set when restored or loaded; `load_progress` is refused during a run, first saves the ticks shown under their own comparison, and saves the loaded ticks only once their comparison is shown; covered by `tests/test_live.py::test_live_load_progress_during_slow_run_keeps_previous_autosave`.
- **Where:** `rstools/live/gui_tab.py:1150-1170` (`load_progress`), `rstools/live/gui_tab.py:1109-1126` (`_autosave_soon` / `_autosave`), `rstools/live/gui_tab.py:838`, `rstools/live/gui_tab.py:753`, `rstools/live/gui_tab.py:834`, `rstools/live/gui_tab.py:935-937`.
- **Root cause:** `load_progress` replaces `self.confirmed` and arms the 0.8 s autosave before `run()` finishes. `_autosave` builds the file id from `self._result_files`, which still belongs to the comparison on screen. If the new run is slow, the loaded ticks are written into the previous comparison's autosave file. If Load progress is pressed during a run, `run()` is a no-op and the loaded ticks are discarded later by `_clear()`.
- **Impact:** checking progress is lost or cross-contaminated between comparisons. This is lost manual work.
- **Fix:** store the comparison identity (mode and files) with the ticks; cancel any pending autosave and clear `items` / `_result_files` before `run()`; refuse Load progress while running. See IMP-05.
- **Regression risk:** Low–Medium.

#### HIGH-08 — [PART] The released exe is windowed, so command-line output, `--help` and errors are invisible *(Read; Windows behaviour well known, not run here)*
- **Done in part (3.42.24):** fix (c): the README's *Command line* section explains `start /wait "" TrainPlanningTools.exe ... > run.txt 2>&1` and the PowerShell `Start-Process -Wait -PassThru` form (as the release smoke test runs it), the exit codes (0 / 1 / 2), and that a `.bat` script waits for a windowed app; not run on Windows from this session. Open: (a) `AttachConsole` or (b) a console twin exe (IMP-12), which needs a Windows test of the GUI path and the helper processes. `tests/test_audit.py::test_every_command_line_flag_is_in_the_readme` keeps the section complete.
- **Where:** `packaging/TrainPlanningTools.spec:150` (`console=False`); `TrainPlanningTools.py:49-52` (stdout/stderr sent to devnull); `TrainPlanningTools.py:955-957`; `README.md:420`; `README.md:579-637` (promises a printed summary, `ERROR:` lines and exit codes).
- **Root cause:** a GUI-subsystem exe has no console. cmd.exe and PowerShell do not wait for it, so `%ERRORLEVEL%` / `$LASTEXITCODE` are not the run's result. The smoke tests only pass because they use `start /wait` (`build_windows.bat:197`) and `Start-Process` + `WaitForExit` (`.github/workflows/build-windows.yml:167-174`), and check output files only.
- **Impact:** anyone scripting the CLI gets no feedback and wrong exit codes.
- **Fix:** either (a) `AttachConsole(-1)` and reopen stdio on `CONOUT$` when argv is non-empty, (b) ship a `console=True` twin exe, or at minimum (c) document `start /wait "" TrainPlanningTools.exe … > out.txt 2>&1`.
- **Regression risk:** Low for (c); Medium for (a), which must not affect the GUI path or the helper processes.

### 2.3 Medium

#### MED-01 — [DONE] Great Northern trains are always "out of scope" in timetable checks *(Repro)*
- **Done (3.42.15):** `GN` added to `GTR_OPERATORS`, with a warning when every reference train is out of scope; covered by `tests/test_timetable.py::test_great_northern_trains_are_in_scope_and_all_out_of_scope_warns`.
- **Follow-up (3.42.16):** when the checked timetable has no GTR operator, its own operators are the scope, with a note; same test.
- **Where:** `rstools/timetable/compare.py:25` (`GTR_OPERATORS = {SN, TL, GX}`); `rstools/timetable/compare.py:159-161,183-185`; GN is produced at `rstools/timetable/attune_print.py:43` and `rstools/timetable/base.py:158`.
- **Root cause and impact:** a GN print train 5 minutes different from the GN timetable is counted out of scope, so the Summary says "No differences".
- **Fix:** add `GN` to the GTR operators (or derive the scope from the base file), and warn when every base train is out of scope.
- **Regression risk:** Low–Medium.

#### MED-02 — [DONE] `same_text` treats "1 2" and "12" as equal *(Repro)*
- **Done (3.42.15):** the joined comparison is allowed only when the number tokens match; same test as HIGH-02.
- **Where:** `rstools/timetable/doccompare.py:44` (`"".join(ta) == "".join(tb)`).
- **Impact:** platform, line and section-number changes such as "Platform 1, 2" vs "Platform 12" are hidden.
- **Fix:** allow the joined comparison only when every differing token is alphabetic, e.g. "Ju ne" vs "June".
- **Regression risk:** Low.

#### MED-03 — [DONE] Section 4 possession windows longer than 48 hours are dropped without a warning *(Repro)*
- **Done (3.42.15):** a window into the next week always adds `WEEK`, and one over `MAX_WINDOW` (4 days) becomes a reader warning; covered by `tests/test_timetable.py::test_section4_window_over_48_hours_is_read`.
- **Follow-up (3.42.16):** a window of more than 4 days within one week is kept and named in a warning; same test.
- **Where:** `rstools/timetable/section4.py:150-153`; consequence at `rstools/timetable/section4.py:447-449`.
- **Impact:** `parse_windows("0100 Sat to 0500 Mon")` returns `[]`, so the whole possession is neither checked nor compared. Whether the 2027 EAS has such windows is unverified.
- **Fix:** when the end day differs from the start day and `end <= start`, always add `WEEK`. Cap at about 4 days, with a warning instead of a silent skip.
- **Regression risk:** Low.

#### MED-04 — [DONE] "Add berthing arrangements" crashes on a berth departure with a blank or `Sdg` platform *(Repro)*
- **Done (3.42.17):** `berth_departures` leaves out (and names as a CHECK line) a departure with no platform number, and platforms sort with `_plat_order`; covered by `tests/test_workings.py::test_a_berth_departure_with_no_platform_number_is_left_out_and_logged`.
- **Where:** `cwn_compare/workings_berthing.py:207` (keyed by `_plat()` = `""`), `cwn_compare/workings_berthing.py:324-344` (`sorted(..., key=int)` raises `ValueError: int('')`); the same sort at `cwn_compare/workings_berthing.py:96`.
- **Impact:** the run ends with "Unexpected error" and no output.
- **Fix:** skip and log departures with no platform (as `cwn_compare/workings_berthing.py:180` already does), and sort with `(not p.isdigit(), int(p) if p.isdigit() else 0, p)`.
- **Regression risk:** Low.

#### MED-05 — [DONE] Attune diagram keys become "BIBI7" when the export's diagram id already names its depot *(Repro)*
- **Done (3.42.17):** `attune_xml.diagram_key` (the station book's rule) names `RawDiagram.key` and the coupled keys, and the station book uses `raw.key`. The Stats Pack keeps depot and number apart and matches the print by number, so it is unchanged; covered by `tests/test_berthing.py::test_an_export_whose_diagram_ids_name_their_depot_links_the_same` and `tests/test_stationbook.py::test_diagram_ids_that_name_their_depot_keep_the_coupled_formation`.
- **Where:** `rstools/attune_xml.py:67,78-81` (`RawDiagram.key = depot + number`), `rstools/attune_xml.py:133` (coupled key, same rule); `rstools/berthing/xmlread.py:77`; `rstools/berthing/stays.py:131`. The station book already handles this case at `rstools/stationbook.py:159-160`.
- **Impact:** for such exports every berthing next-day link misses, so all stays are unlinked with false warnings. Station-book coupled formations show `(?)` (`rstools/stationbook.py:396`).
- **Fix:** move the station book's rule into `RawDiagram.key` and the coupled key (`num if num[:1].isalpha() else depot + num`), and use `raw.key` everywhere.
- **Regression risk:** Medium. This touches Stats Pack, the station book and berthing at once; add a fixture with both id styles.

#### MED-06 — [DONE] Berthing chart with "Show location notes" off also deletes the `TIPLOC` lines, so the chart cannot take a later round *(Repro)*
- **Done (3.42.17):** `notes.strip` keeps the preface rows matching `auto._TIPLOC`; covered by `tests/test_berthing.py::test_a_chart_saved_with_notes_off_keeps_its_tiploc_lines_for_a_later_round`.
- **Where:** `rstools/berthing/notes.py:166-172` (`sh.preface = []`); `rstools/berthing/engine.py:241,249,313,369`; `rstools/berthing/auto.py:183,203`; `rstools/berthing/writer.py:199-201`.
- **Impact:** a TLGN or XML-made chart saved with notes off loses its locations. A later "Add a round of changes" cannot place units on those sheets.
- **Fix:** in `strip`, keep the preface rows that match `auto._TIPLOC`.
- **Regression risk:** Low.

#### MED-07 — [DONE] One stray comma in a settings CSV crashes the reader *(Repro)*
- **Done (3.42.22):** one settings-CSV reader, `rstools/csvfile.py` (surplus fields left out, missing ones blank, either encoding, size limit), used by the table editor, berth list, stabling, fleet and depot lists; the units and map-names readers and the service-group reader skip the `None` key too (IMP-14 in part). `tests/test_hostile.py::test_settings_csv_with_extra_and_short_fields`.
- **Where:** `rstools/table_editor.py:71` and `rstools/berthing/mapping.py:83` (`(v or "").strip()` on DictReader's `None` key, whose value is a list); `rstools/berthing/mapping.py:123-126` only catches `OSError`.
- **Impact:** that Settings page will not open. A stray comma in `berth_locations.csv` makes every berthing chart run fail with "Unexpected error".
- **Fix:** skip the `None` key, join or drop surplus fields, and share one reader (IMP-14).
- **Regression risk:** Low.

#### MED-08 — [DONE] Helper process pools are not tracked, so Stop and errors wait for them and closing the app can hang *(Read; exit behaviour inferred from CPython)*
- **Done (3.42.21):** the CWN engine's original-CWN pool is listed with `pools.tracked` and ended with `pools.stop_now` on a stop or an error (a failed helper read is logged before it is read again here); `cwn_compare/days.py` uses `pools.stoppable`; `rstools/isolate.run` lists its pool, so `stop_all()` ends a PDF read, and no longer raises `AttributeError` in its clean-up when the pool was already shut down (`_processes` is `None`), found by the new test. Covered by `tests/test_lifecycle.py::test_isolate_run_reports_crash_and_hang`, `test_pools_stop_all_kills_helpers` and `test_updated_cwn_error_returns_without_waiting_for_original`. **Also (3.42.23):** the Windows CI run failed `test_pools_stop_all_kills_helpers` once: `stop_now` listed the helpers without the pool's `_shutdown_lock`, which `submit()` holds while it spawns one, so a close during a slow spawn missed that helper (it ran until the read's timeout); it now takes the lock, and `isolate.run` turns the `RuntimeError` of a stop just before `submit()` into `ReaderCrashed`. Covered by `test_stop_now_waits_for_a_helper_being_started` and `test_isolate_run_stopped_before_submit_is_reader_crashed` (both fail on the old code).
- **Where:**
  - `rstools/isolate.py:25-45` (own `ProcessPoolExecutor`, 900 s timeout, not in `rstools/pools.py`), used by `rstools/timetable/tpr.py:110`, `rstools/timetable/section4.py:189` and `rstools/trackmap/window.py:305-319`.
  - `cwn_compare/engine.py:174-195` (`shutdown()` waits for the running original-CWN read even after an error or Stop).
  - `cwn_compare/days.py:215-231` (a new pool for every debounced edit).
  - `cwn_compare/gui.py:1062-1063` (`stop_all()` stops only tracked pools).
- **Impact:** after a failed or stopped compare, the error appears only once the other file finishes loading. Closing the window can leave the process alive until a PDF or CWN read finishes, up to 15 minutes.
- **Fix:** wrap every pool in `rstools.pools.tracked(...)`; on exception or Stop call `pools.stop_now(executor)`; log helper failures (`cwn_compare/engine.py:189-190` swallows them and re-reads in-process).
- **Regression risk:** Low.

#### MED-09 — [DONE] Closing the window mid-save can leave `~tpt*.tmp` files in the user's output folder *(Read)*
- **Done (3.42.21):** `_on_close` waits up to 3 s for the pump's worker threads (`QueuePump.wait`; the timetable tab's runs now start through the pump so they are waited for too); four seconds after start-up `fsutil.remove_stale_temps` deletes files named exactly like `temp_path`'s (`~tpt` + 12 hex + `.tmp`) and over a day old from Downloads and the tabs' output folders (local folders only). Also found by TEST-26: a stop after the comparison CWN was saved left it without its change report while the window said nothing was saved; `save_workbook` now reports its last progress before writing, and the engine ignores a stop once the CWN is saved. Covered by `tests/test_lifecycle.py::test_cancel_mid_run_leaves_no_output_or_temp`, `test_pump_wait_joins_its_threads`, `test_stale_temp_files_are_removed_and_nothing_else`, `test_start_up_tidies_downloads_and_the_output_folders` and `test_closing_the_window_cancels_its_timers_and_waits_for_workers`.
- **Where:** `rstools/widgets.py:244` (`daemon=True` workers); `cwn_compare/gui.py:1042-1077` (`_on_close`); `rstools/zipw.py:74-78`; `rstools/fsutil.py:181-193`. Clean-up exists only for `~tptdl*.part` (`rstools/updater.py:394-399`).
- **Fix:** in `_on_close`, after `stop()`, join running workers with a bounded wait (about 3 s). At start-up, remove `~tpt*.tmp` files older than a day from Downloads and the last output folder.
- **Regression risk:** Low.

#### MED-10 — [DONE] A day-filtered comparison stores only those days' trains as the next round's baseline *(Read; intent unconfirmed)*
- **Done (3.42.17):** decided in Batch 3 without changing what the output shows: a day-filtered run also stores the unfiltered model as `full_baseline`, which `_baseline` uses as the next round's original; `baseline` (the output's own trains, read by Live View and the day picker) is unchanged; covered by `tests/test_compare.py::test_a_round_on_all_days_after_a_day_filtered_round_finds_no_false_new_trains`.
- **Where:** `cwn_compare/engine.py:217-218`, `cwn_compare/engine.py:266` (`"baseline": model_to_dict(m_new)`); `cwn_compare/compare.py:311-312`.
- **Impact:** a later unfiltered round reports every other-day train as "New train".
- **Fix:** store the unfiltered model as the baseline, or warn when the day filters differ between rounds. **Needs an owner decision.**
- **Regression risk:** Medium.

#### MED-11 — [DONE] `is_comparison_output` skips `long_path` and treats a locked file as "not a comparison" *(Read)*
- **Done (3.42.22):** `is_comparison_output` uses `long_path` and raises `LoadError` ("may be open in Excel", or the guard's words) for a file it cannot open; `quiet=True` keeps the drop-sorting callers silent. `tests/test_hostile.py::test_locked_comparison_cwn_is_not_taken_for_an_ordinary_one`.
- **Where:** `cwn_compare/meta.py:34-41`. Callers: `cwn_compare/engine.py:140,149-152`, `cwn_compare/reorder.py:515`, `cwn_compare/days.py:160`, `cwn_compare/gui.py:2297-2298,2314`.
- **Impact:** a file open in Excel gives "The first file is not a comparison CWN", and reorder silently loses rich text on deep paths.
- **Fix:** apply `long_path`, let `PermissionError` / `OSError` raise a `LoadError` ("may be open in Excel").
- **Regression risk:** Low.

#### MED-12 — [DONE] CSVs the app writes and opens in Excel are not protected against formulas *(Repro)*
- **Done (3.42.22):** `csvfile.guard` puts `'` before values starting `= + - @ \t \r` that are not finite numbers (so `-5` is left alone) and `unguard` takes it off on read; used by the table editor, berth sets, stabling, fleet, depots and the learned-TIPLOC list (which also reads with `utf-8-sig` and the size limit). `tests/test_hostile.py::test_csv_values_are_guarded_and_read_back`, `test_formula_like_text_in_every_settings_csv_stays_text`, `test_learned_tiplocs_with_a_byte_order_mark_are_not_added_again`; `tests/test_tools.py::test_table_editor_rows_are_checked_and_kept_as_text` now expects the guard.
- **Where:** `rstools/table_editor.py:49-58` (`to_csv`), `rstools/table_editor.py:291-296` and `rstools/settings_dialog.py:237` ("Open in Excel"), `rstools/berthing/sets.py:214-220`, `rstools/statspack/stabling.py:67-74,104-113` (names learned from the XML `longDesc`), `rstools/timetable/base.py:94-103` (learned TIPLOC names; it also reads with `utf-8` rather than `utf-8-sig`, so a BOM makes it re-append every code on each run).
- **Root cause:** CLAUDE.md's formula-safety rule is applied to workbooks only. These CSVs carry XML-derived text and are opened in Excel from the app.
- **Fix:** on write, prefix `'` to values starting with `= + - @ \t \r` (skip number columns), and strip the prefix on read. In the TIPLOC learner, use `utf-8-sig` and the size limit.
- **Regression risk:** Medium. Number columns with negative values must be left alone.

#### MED-13 — [DONE] Comparing two stats packs silently skips two Thursday (`ThO`) tabs *(Repro)*
- **Done (3.42.16):** one `stats.day_tab` helper names the tabs for the writer and the reader (no trailing space); covered by `tests/test_statspack.py::test_every_day_tab_name_is_read_back_after_it_is_saved`.
- **Where:** `rstools/statspack/engine.py:245` (`f"{DAYS[d]} {n}"[:31]` leaves a trailing space), `rstools/fsutil.py:326` (`sheet_title` strips it), `rstools/statspack/compare.py:553-560` (`_base_name` expects the space), `rstools/statspack/compare.py:416-418`.
- **Impact:** "ThO Vehicle Mileage by Service Code" and "ThO Vehicle Counts at Stops by Peak" are never compared, with no message.
- **Fix:** build tab names in one helper used by both the writer and the reader, and compare after `sheet_title()`.
- **Regression risk:** Low.

#### MED-14 — [DONE] Calling Pattern tabs count a headcode once even when it runs twice in a day *(Repro)*
- **Done (3.42.16):** `calling_patterns` keeps every run of a headcode; covered by `tests/test_statspack.py::test_calling_pattern_counts_every_run_of_a_headcode`.
- **Where:** `rstools/statspack/stats.py:318-320` (`{t.headcode: t}` keeps the last run); `rstools/statspack/model.py:460-462` deliberately splits such runs.
- **Impact:** Calling Pattern totals disagree with Service Miles.
- **Fix:** map each headcode to a list of runs and iterate over all of them.
- **Regression risk:** Low.

#### MED-15 — [DONE] Live View ignores the Stats Pack tab's chosen days, operators, fleets and unit reports *(Read; CLAUDE.md Live View parity)*
- **Done (3.42.18):** `StatsTab.pack_state()` (days, operators, fleets, unit reports, possible, mileage flag) is passed by Live View to `compute(pack=...)`, and `adapters._pack_options` builds the `PackOptions`; one ticked day gives no week totals, as the report; covered by `tests/test_live.py::test_live_parity_counts`.
- **Where:** `rstools/live/adapters.py:479-482` (`stats_plans`), `rstools/live/adapters.py:674-678` (`unit_plans`), `rstools/live/adapters.py:708-711` (`capacity_plans`); compare `rstools/statspack/gui_tab.py:1097-1117`.
- **Impact:** for the same inputs, the Live result differs from the report whenever the user has narrowed the choices.
- **Fix:** add `StatsTab.pack_state()` and build `PackOptions` from it, as capacity already does with `_seat_state()` (`rstools/statspack/gui_tab.py:780-782`).
- **Regression risk:** Medium (two Live tests expect the defaults).

#### MED-16 — [DONE] Live stats-pack matching is a copy of the report's and drops the mileage-rise flags *(Read; parity)*
- **Done (3.42.18):** `rstools.statspack.compare.match_rows()` (with `_keyed`, now also used by `diff_table`) pairs the rows for Live View, and `diff_table`'s `flagged` marks become ISSUE; covered by `test_live_parity_counts` (Live marks as many cells as the report lists differences).
- **Where:** `rstools/live/adapters.py:414-454` vs `rstools/statspack/compare.py:109-116,128-132`.
- **Fix:** expose `match_rows()` from `rstools/statspack/compare.py`, build Live rows from it, and map `flagged` to ISSUE.
- **Regression risk:** Low–Medium.

#### MED-17 — [DONE] Live Next, Previous and F3 do nothing in "check by eye" mode and in the Unchanged and Confirmed filters *(Read)*
- **Done (3.42.18):** `model.step_target()` steps through every listed row when differences are not checked, the filter is not a difference filter (`DIFF_FILTERS`) or no row has a difference; covered by `tests/test_live.py::test_live_step_in_check_by_eye_mode` and `::test_live_window_steps_by_eye_and_has_its_own_stop`.
- **Where:** `rstools/live/gui_tab.py:1288-1301` (`step` stops only on `DIFF_STATES`); `rstools/live/model.py:10,68-70` (`PAIRED` is not a diff state).
- **Fix:** step through every listed row when differences are not being checked or the filter is not a difference filter.
- **Regression risk:** Low.

#### MED-18 — [DONE] The Live pop-out window has no Stop, progress or status; Esc there does not stop a run *(Read)*
- **Done (3.42.18):** a status/progress/Stop strip (`pop_strip`) shows in the popped-out window, fed by the same calls (`_Twin`, `Progress.mirrors`); Esc there stops a run when not full screen; covered by `test_live_window_steps_by_eye_and_has_its_own_stop`.
- **Where:** `rstools/live/gui_tab.py:180-227`; `rstools/live/popout.py:121-124`; `rstools/live/gui_tab.py:1376-1381` (refresh failures shown only on the main window).
- **Fix:** put a slim status, progress and Stop strip in `out_holder`, and make Esc call `stop_run()` when running and not full screen.
- **Regression risk:** Low.

#### MED-19 — [DONE] Changing the Live task within 0.8 s of a tick saves the ticks under the new task's id *(Read)*
- **Done (3.42.18):** the pending save is flushed under `_ticks_for`, not the new task; covered by `tests/test_live.py::test_task_change_within_debounce`.
- **Where:** `rstools/live/gui_tab.py:496-499,538,935-937,1121`.
- **Fix:** flush the pending autosave at the top of `_mode_changed`. HIGH-07's identity fix also removes this.
- **Regression risk:** Low.

#### MED-20 — [DONE] The promote job's concurrency group can silently drop a branch's merge into `main` *(Read; GitHub Actions semantics)*
- **Done (3.42.25):** the promote job has no concurrency group; its merge step merges and checks again whenever `main` moves (up to five times, re-fetching after the checks), and the push uses `--force-with-lease` against the checked `main`. `tests/test_supply_chain.py::test_promote_merges_checks_again_when_main_moves_and_pushes_with_a_lease` runs the step on a local repository with `main` moved during the checks; `test_promote_has_no_concurrency_group_and_keeps_tokens_apart`; `test_release.py` updated.
- **Where:** `.github/workflows/build-windows.yml:439-441`.
- **Root cause:** one job runs and one waits. A newer pending job cancels the waiting one, so with three green branches the middle one shows "cancelled" and is never merged. CLAUDE.md only tells agents to react to failures.
- **Fix:** make promote re-runnable, so each run merges every green branch not yet in main; or drop the group and widen the push-retry loop at `.github/workflows/build-windows.yml:475-514`. Update `tests/test_release.py`, which asserts `for attempt in 1 2`.
- **Regression risk:** Medium.

#### MED-21 — [DONE] The `AUTO_MERGE_TOKEN` PAT is visible while tests and pip installs run in promote *(Read)*
- **Done (3.42.25):** checkout with `persist-credentials: false`; the merge-and-check step gets only GitHub's job token, to fetch, and runs the install and checks in a child without it (`env -u FETCH_TOKEN`); `AUTO_MERGE_TOKEN` is given only to the separate push step. Covered by the two promote tests above (the checks log that they saw no token).
- **Where:** `.github/workflows/build-windows.yml:442-443` (job-level env), `.github/workflows/build-windows.yml:451` (checkout keeps the credentials), `.github/workflows/build-windows.yml:466-474` (pip install and pytest of the merged code).
- **Fix:** scope the token to the push step only, use `persist-credentials: false`, and run `check_merge` with no token.
- **Regression risk:** Low.

#### MED-22 — [DONE] `statspack --old-xml` without `--old-trent` is refused only after the whole new plan is parsed *(Read; CLAUDE.md "validate up front")*
- **Done (3.42.24):** `_statspack_combinations` refuses `--old-xml` without `--old-trent`, and `--old-trent` without `--old-xml` unless `--unit-reports` (the one mode that compares with a TRENT print alone), and a missing `--trent`, as usage errors before any read; the checks stay in the CLI because the window has its own (both boxes). `tests/test_cli.py::test_statspack_original_plan_pair_is_checked_first`, `test_statspack_unit_reports_may_compare_with_a_trent_print_alone`.
- **Where:** `TrainPlanningTools.py:400,406-409,430-432`; validation lives in `rstools/statspack/engine.py:112-119`.
- **Fix:** check the pairing in `_statspack_combinations` before any read, through an `engine.check_inputs()` helper.
- **Regression risk:** Low.

#### MED-23 — [DONE] The CI build step does not stop on failing native commands, so an exe can ship without version or publisher details *(Read)*
- **Done (3.42.25):** the build and smoke-test steps set `$PSNativeCommandUseErrorActionPreference = $true`, and the spec stops when `version_info.txt` (or the built notices) is missing. `test_windows_steps_stop_at_a_failing_command`, `test_the_spec_refuses_a_build_without_the_version_file`.
- **Where:** `.github/workflows/build-windows.yml:139-143` (no `$PSNativeCommandUseErrorActionPreference = $true`, unlike lines 72, 134 and 311); `packaging/TrainPlanningTools.spec:20,152`.
- **Fix:** set the preference in the step, and fail the spec in CI when `version_info.txt` is missing.
- **Regression risk:** Low.

#### MED-24 — [DONE] Actions are pinned by tag, not commit SHA, including a third-party action with write access *(Read)*
- **Done (3.42.25):** every `uses:` in both workflows is a full commit SHA with its version in a comment (the commits the tags in use pointed to). `test_every_action_is_pinned_to_a_commit`.
- **Where:** `.github/workflows/build-windows.yml:28,31,402,448` and the other `uses:` lines (`softprops/action-gh-release@v3` runs with `contents: write`); `.github/workflows/codeql.yml` `uses:` lines.
- **Fix:** pin each action to a full SHA with a version comment. Dependabot still updates them.
- **Regression risk:** Low.

#### MED-25 — [DONE] GUI tests call api.github.com for real *(Repro: 1 call recorded)*
- **Done (3.42.20):** `tests/conftest.py::_private_folders` blocks `urllib.request.urlopen` and `HTTPConnection.connect` for every test; covered by `tests/test_harness.py::test_the_network_is_blocked` (which reached GitHub before).
- **Where:** `cwn_compare/gui.py:244` (`after(3000, _startup_update_check)`), `cwn_compare/options.py:90`; there is no fixture in `tests/conftest.py`.
- **Fix:** add an autouse fixture that makes `rstools.updater.latest_release` and `urlopen` raise.
- **Regression risk:** None.

#### MED-26 — [DONE] Nine GUI tests report "passed" without running when Tk is unavailable *(Repro)*
- **Done (3.42.20):** the nine `except tk.TclError: return` sites now `pytest.skip("no display")`, and `tests/conftest.py` adds shared `tk_root` / `app` fixtures that skip cleanly and close the window; `tests/test_harness.py::test_window_settings_do_not_carry_over` uses `tk_root`.
- **Where:** `tests/test_hardening.py:197-198`, `tests/test_live.py:528-529`, `tests/test_tools.py:381-382,420-421,1175-1176,1434-1435,1496-1497,1539-1540,1614-1615` (`except tk.TclError: return`).
- **Fix:** `pytest.skip("no display")`, through a shared `tk_root` / `app` fixture.
- **Regression risk:** None.

#### MED-27 — [DONE] Assertions that cannot fail hide gaps in the safety guards *(Repro)*
- **Done (3.42.20):** the track-map test asserts the kept maps hold no `.pdf` and nothing is written beside the PDF (`store_dir()`, run from source too); the `.xls` test asserts `data_type == "s"`; the DOCTYPE test now injects the declaration into valid synthetic packages, one case per reader (`tests/test_robustness.py::test_office_parts_with_declarations_are_refused`), and fails for every reader with the guard taken out. It exposed MED-34 (the four openpyxl readers), kept as strict `xfail` until Batch 6. The oversized-archive test no longer excuses `.docx`.
- **Where:**
  - `tests/test_trackmap.py:63-64`: the condition is never true when run from source, so the assert always passes.
  - `tests/test_robustness.py:948`: accepts `data_type == "f"` for the `=cmd|…` fixture cell.
  - `tests/test_robustness.py:815-826` (and `tests/test_robustness.py:759`): the hostile Office packages are so broken that the test passes even with the DOCTYPE guard removed.
- **Fix:** assert the real condition (`== "s"`; no `.pdf` in `store_dir()`), and inject the DOCTYPE into *valid* packages.
- **Regression risk:** Low. They may expose a real loader gap, which is the point.

#### MED-28 — [DONE] An order-dependent test failure, and `after()` jobs not cancelled when the App is destroyed *(Repro)*
- **Done (3.42.20), test side:** Tk keeps one display connection per process, so `tk scaling` set by `test_rescale_waits_for_the_drag_to_end_then_fits_the_window` (and `theme.COMPACT`) carried into the Live View test. `tests/conftest.py` resets `theme.COMPACT` / `theme.CURRENT`, `filecache`, `limits._cache` and `branding._chosen` around every test and gives each new `tk.Tk` the first window's scaling; every test App is closed with `_on_close(ask=False)`; `pytest-randomly` is pinned in `packaging/build-requirements.txt`, so the CI test job runs in a random order (no workflow change). Covered by `tests/test_harness.py::test_window_settings_do_not_carry_over` and two full runs with different seeds. **Done (3.42.21), product side:** `_on_close` cancels every `after` job still waiting (`after info`, cancelled with `after cancel` so each command is still deleted by the widget that made it); `rstools/updater.py` closes its `HTTPError` replies, and `pyproject.toml` makes `ResourceWarning` and unraisable exceptions test failures. Covered by `tests/test_lifecycle.py::test_closing_the_window_cancels_its_timers_and_waits_for_workers` and `tests/test_robustness.py::test_unexpected_release_replies_become_update_errors` (fails on the old updater under the new warning filter).
- **Also (3.42.22), test side:** a random order (seed 777) crashed the run with `Tcl_Panic`: a closed test window was freed by the garbage collector on a track map worker thread. `tests/conftest.py` now collects garbage on the main thread after every test that made a window (the app itself makes one window per process and never frees it).
- **Where:** `tests/test_live.py:437-493` fails when run after `tests/test_tools.py:1008-1061`. Product side: `cwn_compare/gui.py:244` and the other `after()` schedules are not cancelled on `destroy()` ("invalid command name …_tick" on stderr).
- **Fix:** reset theme globals in a fixture, close Apps with `_on_close()`, keep and cancel `after` ids in the App, and add `pytest-randomly` to CI.
- **Regression risk:** Low.

#### MED-29 — [DONE] The test suite leaks about 90 temporary folders per run *(Repro)*
- **Done (3.42.20):** every `tempfile.mkdtemp()` in a test is now `tmp_path`, and `tests/conftest.py` points `tempfile.tempdir` into pytest's own temporary folder, so the two helpers that still call `mkdtemp()` (and the app's own temporary files) leave nothing behind; `tests/test_harness.py::test_each_test_has_its_own_folders`.
- **Where:** 56 `tempfile.mkdtemp()` call sites in `tests/test_compare.py` (18), `tests/test_tools.py` (11), `tests/test_live.py` (10), `tests/test_stationbook.py` (9), `tests/test_timetable.py` (7) and `tests/test_outputs.py:55`.
- **Fix:** use `tmp_path` or `TemporaryDirectory()`.
- **Regression risk:** None.

#### MED-30 — [DONE] The 1366×768 small-screen layout test never runs anywhere *(Repro)*
- **Done (3.42.20):** `tests/test_tools.py::test_every_tab_and_mode_fits_a_small_screen` fakes a 1366 x 768 screen at 96 dpi (`winfo_screenwidth/height`, `window_dpi`, `screen_area`) instead of skipping, so it runs on every display; it fails when the window is cut to 400 px. On Windows (the CI runner) it found LOW-138 and is a strict `xfail` there until Batch 9.
- **Where:** `tests/test_tools.py:1195-1211`.
- **Fix:** fake `winfo_screenwidth/height` and dpi, or run a Linux CI job with `xvfb-run -s "-screen 0 1366x768x24 -dpi 96"`. Verified passing that way.
- **Regression risk:** None.

#### MED-31 — [DONE] Track-diagram and TPR PDFs skip the page-count limit, and the TPR probe runs before the size check *(Read)*
- **Done (3.42.22):** `_add_pdf` checks `PDF_MAX_BYTES` before the TPR probe; `_read_all`, `lengths._lines` and `is_tpr` check `PDF_MAX_PAGES`. `tests/test_hostile.py::test_corrupt_pdfs`, `test_track_map_pdf_size_is_checked_before_it_is_opened` (no encrypted PDF: PDFium cannot write one).
- **Where:** `rstools/trackmap/pdfmap.py:476-487`, `rstools/trackmap/lengths.py:76-119`, `rstools/trackmap/engine.py:416-417`; compare `rstools/timetable/section4.py:217` and `rstools/timetable/tpr.py:140`.
- **Fix:** call `limits.check_pdf(path)` first in `_add_pdf`, and `limits.check_pages` in `_read_all`, `_lines` and `is_tpr`.
- **Regression risk:** Low.

### 2.4 Low

Each row gives the ID, the defect with its location, the fix, and the regression risk (Low unless marked).

#### Stock Tools (`cwn_compare/`)
| ID | Defect & where | Fix | Risk |
|---|---|---|---|
| LOW-01 | [DONE] 3.42.22: the unknown-extension path reports `PermissionError`, `UnsafeFileError` and `TooLargeError` in their own words; `tests/test_hostile.py::test_unknown_extension_says_why_it_was_not_opened`. An unknown extension that cannot be opened (locked, or too large) is reported as "not a recognised Excel file". `cwn_compare/loader.py:100-113,121-124` | Catch `PermissionError` and `LoadError` before the generic fallback | Low |
| LOW-02 | [DONE] 3.42.17: an `.xls` date/time cell copies its xlrd `format_str`; `tests/test_compare.py::test_xls_time_cells_keep_their_number_format`. `.xls` times are written as `h:mm:ss` in the output CWN (number formats are not copied). `cwn_compare/loader.py:146-150,161` | Copy the xlrd `format_str`, or set `hh.mm` for time cells | Low |
| LOW-03 | [DONE] 3.42.17: `time_text` rounds a `datetime.time` to the minute as it does a float; `tests/test_compare.py::test_times_read_the_same_whatever_the_file_type_and_separator`. The same time can read as a different minute by file type: `datetime.time` is truncated, a float is rounded. `cwn_compare/model.py:113-117` | Round both | Low |
| LOW-04 | [DONE] 3.42.17: `time_text` reads a 4-digit `HHMM` time (hours < 24, minutes < 60); same test as LOW-03. Times with no separator (`2359`) are not normalised, so they give false time changes against `23.59` (unverified whether real CWNs use them). `cwn_compare/model.py:63` | Accept `^\d{4}$` in time fields | Low |
| LOW-05 | [DONE] 3.42.21 (with TEST-29): `_start()` stores the task (`_run_task`) for the notices, and a drop while a run is going on is ignored with a status line; `tests/test_lifecycle.py::test_drop_while_running_keeps_task`. The completion notice can name the wrong task: drops and section focus change the mode mid-run. `cwn_compare/gui.py:2708-2716,2254-2285,1210,1223,1468,2127-2131` | Store the task in `_start()`; ignore drops while running | Low |
| LOW-06 | [DONE] 3.42.27: the batch folders are paired and a chosen chart's layout is read on helper threads (`batch_pairs` / `berth_layout` queue items); `_order_dropped` sorts with `dropping._mtime`; `tests/test_polish.py::test_batch_folders_are_paired_on_a_helper_thread`, `test_files_dropped_and_gone_are_ordered_without_an_error`. The drop's zip sniff (`is_comparison_output`) stays (a header read). Blocking file I/O on the Tk thread: batch `pair_files`, the layout read in `_choose_locations`, zip opens and `getmtime` on drop. `cwn_compare/gui.py:2514,1584,2297-2298,2314,2317` | Use `pump.start`; wrap `getmtime` like `rstools/dropping.py:85-89` | Low |
| LOW-07 | [DONE] 3.42.26: a damaged or older comparison output is read as a CWN, and why it could not be read goes to error.log; `tests/test_polish.py::test_comparison_output_days_fall_back_to_reading_the_workbook`. The days of a comparison output do not fall back to an ordinary read, and the reason is swallowed. `cwn_compare/days.py:160-162,181-186,226-227` | Fall back to `load_model`; show the reason | Low |
| LOW-08 | [DONE] 3.42.22: `engine._history` checks the stored rounds and changes (a `RunError` saying the data is damaged); `_baseline` also catches `AttributeError`; `tests/test_hostile.py::test_damaged_meta_gives_a_plain_error`. Damaged hidden `rounds`/`changes` data gives "Unexpected error" instead of `RunError`. `cwn_compare/engine.py:110,163,226`, `cwn_compare/compare.py:70-73` | Validate the meta in `_baseline` | Low |
| LOW-09 | [DONE] 3.42.31: `cwn_compare.batch.check_folders()` raises `BatchError` (one of `rstools.errors.user_errors()`); the window and the CLI both call it (the CLI still exits 2 before reading anything); `tests/test_consolidation.py::test_batch_folders_are_checked_in_one_place`. Batch folder validation is duplicated in the GUI and CLI, with no `BatchError` (CLAUDE.md domain-error rule). `cwn_compare/gui.py:2507-2518`, `TrainPlanningTools.py:135-143`, `cwn_compare/batch.py` | Add `batch.check_folders()` raising `BatchError` | Low |
| LOW-10 | [DONE] 3.42.31: `run_batch` passes `limits.current()` to each `_one`, which calls `limits.use()`; `test_a_batch_helper_uses_the_limits_in_force`. Batch helper processes don't inherit `limits.use()` overrides. `cwn_compare/batch.py:159-161` | Pass `limits.current()` into `_one` | Low |
| LOW-11 | [DONE] 3.42.35: sheetrows.move_ranges moves data validations and conditional formats with their rows (insert_rows and the writer's rebuild); `tests/test_compare.py::test_data_validations_and_conditional_formats_follow_their_rows`. Was: Inserting or removing rows doesn't move data validations or conditional formats (impact unverified). `cwn_compare/writer.py:314-401`, `cwn_compare/sheetrows.py:9-30` | Shift `sqref` with the same `row_map` | Low |
| LOW-12 | [DONE] 3.42.35: a time cell's own number format is kept with the row ('nf') and used when the row is put back; `tests/test_compare.py::test_a_cancelled_trains_times_keep_their_format`. Was: Reinserted cancelled trains copy their style from the row above, so a time may show as a decimal (unverified). `cwn_compare/writer.py:177-179,377-378` | Store the block's own number formats | Low |
| LOW-13 | [DONE] 3.42.35: the fallback reads the file from memory through _load_native with all arguments. Found: openpyxl refuses any path with another extension, so the fallback never worked; `tests/test_hostile.py::test_a_workbook_with_another_extension_is_read_as_asked`. Was: An unknown extension falling back to openpyxl ignores `read_only`, `rich_text` and `progress`. `cwn_compare/loader.py:103` | Call `_load_native(...)` with all arguments | Low |
| LOW-14 | [DONE] 3.42.31: the pop-up's title, message and list, and the cell's own text, go through `clean_cell`; `test_a_varies_pop_up_holds_only_characters_a_workbook_can` (before: the save failed). Text written into data-validation prompts skips `clean_cell` (CLAUDE.md formula rule; values come from openpyxl). `cwn_compare/reorder.py:334-342` | Apply `clean_cell` | None |
| LOW-15 | [DONE] 3.42.18 (owner: classes 0, 3, 5): `cwn_compare.model.is_ecs` uses `rstools.others.EMPTY_CLASSES`; `tests/test_compare.py::test_one_empty_stock_rule_for_cwns_and_other_operators`. Headcode ECS classes differ: `'5','0'` vs `"035"`, so the dedupe can miss (needs a domain decision). `cwn_compare/model.py:105-107`, `rstools/others.py:21`, `cwn_compare/other_trains.py:122,182-187` | Choose one rule, kept in `rstools` | Low–Med |

#### Shared core (`rstools/`)
| ID | Defect & where | Fix | Risk |
|---|---|---|---|
| LOW-16 | [DONE] 3.42.22: `docexport._BAD_XML` and `clean_cell` drop lone surrogates (and U+FFFE/FFFF), `Deflated.write` encodes with `replace`, the PDF title and plain cells are cleaned. Also found: a cell longer than a page made the PDF export fail (`LayoutError`); a PDF cell is now cut at `PDF_CELL_LINES` lines with a note. `tests/test_hostile.py::test_exports_survive_surrogates_and_control_chars` (TEST-37). A lone surrogate in any text crashes the Word export; `clean_cell` keeps surrogates. `rstools/docexport.py:18,25`, `rstools/zipw.py:40`, `rstools/fsutil.py:309-315` | Add `\ud800-\udfff` to both filters | Low |
| LOW-17 | [DONE] 3.42.22: `\\?\` is stripped before the drive check and the `realpath` is tested too; `tests/test_hostile.py::test_network_paths_in_every_spelling`. `is_network_path("\\?\Z:\…")` returns False before the drive-type check; there is no `realpath` (junction to a share). `rstools/fsutil.py:62-69` | Strip `\\?\`; resolve before testing | Low |
| LOW-18 | [DONE] 3.42.22: `~\Downloads` and `~` are used only if local, then `%LOCALAPPDATA%`, then the temp folder; `tests/test_hostile.py::test_downloads_fallbacks_are_never_on_the_network`. The Downloads fallback (`~\Downloads`, `~`) isn't checked for the network, against the CLAUDE.md local-outputs rule. `rstools/fsutil.py:46-52,77-82` | Check the fallbacks; last resort `%LOCALAPPDATA%` | Low |
| LOW-19 | [DONE] 3.42.22: `parse_limit` needs a finite value of at least 1 byte or page; `tests/test_hostile.py::test_parse_limit_hostile_values` (TEST-10). The File limits page crashes on `inf`/`nan`/`1e400`; tiny values silently become the default. `rstools/settings_dialog.py:517-534` | Require `math.isfinite` and a value of at least 1 | Low |
| LOW-20 | [DONE] 3.42.26: `page_header()`: `clean_cell`, '&' doubled, cut to 120 characters (255 with every '&' doubled); `test_station_book_header_month_and_platform_range`. The station book page header has an unescaped `&` and no 255-character cap (Excel rendering unverified). `rstools/stationbook.py:644,775-776` | Use `&&`, `clean_cell` and truncate | Low |
| LOW-21 | [DONE] 3.42.26: one `statspack.model.plan_rank()` (unknown plan: 0) used by the station book, berthing, Stats Pack and others; `others.runs_on` keeps one of two top-plan versions starting at the same time (two at different times are separate trains sharing a headcode); `test_one_plan_rank_and_one_version_per_train`. Plan priority defaults differ (2 vs 0), and two LTP versions can both be returned. `rstools/stationbook.py:332,548`, `rstools/others.py:60-61`, `rstools/berthing/stays.py:79` | One `plan_rank()` helper | Low |
| LOW-22 | [DONE] 3.42.26: a month outside 1-12 gives no name; same test. `timetable_name` raises IndexError for month 13 and gives "Dec" for 00. `rstools/stationbook.py:656-660` | Validate 1–12 | None |
| LOW-23 | [DONE] 3.42.26: `PLATFORM_SPAN_MAX = 200`, a StationBookError raised before the XML is read (and a usage error, exit code 2, in the CLI); `test_station_book_platform_range_is_refused_before_any_read`. The platform range has no cap: `1-999999999` builds a billion strings. `rstools/stationbook.py:669-672` | Cap the span (about 200) | None |
| LOW-24 | [DONE] 3.42.26: `remove_previous_version` also removes an hour-old `.exe.new`; `test_an_old_downloaded_update_is_removed_at_start`. An orphan `TrainPlanningTools.exe.new` (about 25 MB) is left after a cancelled update. `rstools/updater.py:201-202,382-404`, `rstools/update_dialog.py:50-54,133-136` | Remove it at start-up | Low |
| LOW-25 | [DONE] 3.42.26: the script waits with `ping -n 2 127.0.0.1`; `test_the_update_script_waits_without_a_console` (Windows behaviour unverified here). The script-based update fallback may not wait: `timeout` needs a console, but the script runs detached (Unverified, Windows). `rstools/updater.py:297,362-371,379` | Use `ping -n 2 127.0.0.1` | Low |
| LOW-26 | [DONE] 3.42.26: the 'ready' prompt asks to close other open copies first (no mutex). There is no single-instance guard, so an in-place update breaks a second running copy (Read from the docstring). `rstools/updater.py:309-325` | Named mutex, or "close other copies" in the prompt | Low |
| LOW-27 | [DONE] 3.42.26: *Edit corridors...* opens Settings > Corridors; *Chart for:* names a chosen chart's layout; `test_help_texts_match_the_controls`. Two help texts no longer match the controls ("Edit corridors…", "Chart for:"). `rstools/help_text.py:107-108,171-172` | Update the text | None |
| LOW-28 | [DONE] 3.42.26: `getattr(..., None)` in `_download` too; `test_the_update_dialog_copes_with_a_missing_tab`. `UpdateDialog._download` assumes every tab exists. `rstools/update_dialog.py:73-74` (compare line 117) | Use `getattr(..., None)` | None |
| LOW-29 | [DONE] 3.42.22: `ZIP_MAX_ENTRIES` (50,000) and `OFFICE_MAX_BYTES` (1 GB, checked before the directory is read) in `limits.py`; encrypted entries are refused with a message; `tests/test_hostile.py::test_docx_and_list_zip_bombs_refused`, `test_zip_ratio_limit_is_only_over_the_limit` (TEST-03). `check_zip` has no entry-count or encryption check, and parses the whole central directory first. `rstools/fsutil.py:269-306` | Add `ZIP_MAX_ENTRIES` and `OFFICE_MAX_BYTES` to `rstools/limits.py`; refuse encrypted entries | Low |
| LOW-30 | [DONE] 3.42.22: `sheet_title` treats `History` as taken; `tests/test_hostile.py::test_history_is_never_a_sheet_name`. `sheet_title` accepts "History", a name Excel reserves (it then repairs the file). `rstools/fsutil.py:321-332` | Treat it as taken | None |
| LOW-31 | [DONE] 3.42.22: `load_set` reads at most `RULESET_MAX_BYTES` unpacked and checks the types (a damaged entry is left out); `tests/test_hostile.py::test_damaged_rule_sets`, `test_rule_set_gzip_bomb_is_not_unpacked`. A damaged rule set (a list, or non-dict entries) crashes `load_set`; the gzip read has no size cap. `rstools/rules.py:303-337` | Type checks; `RULESET_MAX_BYTES` limit | Low |
| LOW-32 | [DONE] 3.42.26: `rules.stored_name()` used by the prompt and by `add_section4_set`; `test_rule_set_replace_prompt_uses_the_stored_name`. The rule set "Replace?" prompt compares the raw name, while the stored name is `_safe(name)`. `rstools/rules_dialog.py:126-128`, `rstools/rules.py:246` | Compare `_safe(name)` | None |
| LOW-33 | [DONE] 3.42.22: `write_json` and every other `atomic_path` / `atomic_new_path` writer open the temporary name with `x`; the error log is written under a lock. Also found: `atomic_path` removed a file already at its temporary name when the open failed; it now removes only its own. `tests/test_hostile.py::test_write_json_never_writes_over_a_file_at_its_temporary_name`, `test_error_log_entries_from_many_threads_are_all_kept`. `write_json` opens its random temp name with `"w"`, not `"x"` (CLAUDE.md temp rule); error-log rotation isn't locked. `rstools/fsutil.py:245`, `rstools/errorlog.py:35-44` | Use `"x"`; add a `threading.Lock` | None |
| LOW-34 | [DONE] 3.42.22 with MED-34 (`fsutil.check_parts`, no new dependency). Office XML parts read by openpyxl bypass `safexml` (defusedxml absent), against the CLAUDE.md XML rule; this applies to every openpyxl reader. `rstools/berthing/layout.py:141-142`, `cwn_compare/loader.py:80` | Pin `defusedxml`, or pre-scan the parts in `check_office_file` | Low |
| LOW-35 | [DONE] 3.42.26: `errorlog.note_once` in all three places; `test_stabling_learning_failures_go_to_the_error_log`. Stabling learning fails silently in berthing, Stats Pack and the corridor load. `rstools/berthing/engine.py:83-91`, `rstools/statspack/stabling.py:114-115`, `rstools/statspack/gui_tab.py:508-511` | Write to `errorlog` | None |
| LOW-36 | [DONE] 3.42.26: `ASSET_API` prefix required in `latest_release`; `tests/test_robustness.py::test_unexpected_release_replies_become_update_errors`. The update token is sent to an `asset["url"]` whose host isn't checked. `rstools/updater.py:124,145` | Require the `https://api.github.com/repos/{REPO}/releases/assets/` prefix | None |
| LOW-37 | [DONE] 3.42.26: the five classes added; `test_every_domain_error_is_shown_as_written`. `errors.user_errors` omits `ReorderError`, `OtherTrainsError`, `OthersError`, `UpdateError` and `CifError`. `rstools/errors.py:13-29` | Add them | None |
| LOW-38 | [DONE] 3.42.22: `write_zip` raises a `TooLargeError` (an `OSError`) with a plain message, which `save_output` reports; `tests/test_hostile.py::test_an_output_too_large_for_the_format_is_reported`. `write_zip` raises `ValueError("Workbook too large")`, which `save_output` doesn't translate. `rstools/zipw.py:76,85,98`, `rstools/fsutil.py:225-238` | Raise a `TooLargeError` the callers already handle | Low |

#### Live View & Track map
| ID | Defect & where | Fix | Risk |
|---|---|---|---|
| LOW-39 | [DONE] 3.42.18: timetable rows of unticked header/timing differences are `muted`; `tests/test_live.py::test_unticked_timing_rows_are_greyed_in_timetables`. Timing and header rows stay coloured after being unticked (the prints adapter greys them). `rstools/live/adapters.py:271-280` | Use `muted` | Low |
| LOW-40 | [DONE] 3.42.18: `_loaded` sets READY before the early return; `test_live_window_steps_by_eye_and_has_its_own_stop`. The status stays on "Comparing..." after the task is changed mid-run. `rstools/live/gui_tab.py:829-832,957-958` | Set READY before the early return | None |
| LOW-41 | [DONE] 3.42.18: `_size_detail` sizes the detail columns in the Live text and runs in `rescale()`; same test. Detail columns don't follow A−/A+ zoom or the pop-out's DPI. `rstools/live/gui_tab.py:387-392,874-880` | Re-apply widths in `rescale()` | Low |
| LOW-42 | [DONE] 3.42.18: `_f3` uses the `_find_key` check (tab or pop-out shown); same test. F3 does nothing in the pop-out unless the main window shows the Live tab. `rstools/live/gui_tab.py:1283-1286` | Use the `_find_key` check | None |
| LOW-43 | [DONE] 3.42.18: `progress.Saver`, one worker in order; `stop()` waits for it; `tests/test_live.py::test_progress_saves_are_written_in_order_and_bad_files_refused`. Autosave threads can finish out of order (older ticks win); `stop()` doesn't wait. `rstools/live/gui_tab.py:737-743,1123-1124` | One single-worker queue; join on stop | Low |
| LOW-44 | [DONE] 3.42.18: `progress.load` type-checks `changed` and `mode`; same test. A malformed progress file raises TypeError instead of a clear refusal. `rstools/live/progress.py:91-92`, `rstools/live/gui_tab.py:657,1159` | Type-check inside `progress.load` | None |
| LOW-45 | [DONE] 3.42.19: the window passes the chosen output folder to `save_coverage`; `tests/test_trackmap.py::test_trackmap_coverage_folder_and_stale_places`. The track map coverage workbook ignores "Save to folder". `rstools/trackmap/window.py:434`, `rstools/trackmap/engine.py:362` | Pass `opts.output_dir` | None |
| LOW-46 | **FIXED in 3.42.6+ (§2.5).** The highlighted train jumps to another train when the time changes (it is held by list index). `rstools/trackmap/window.py:79,791-795,818-857`, `rstools/trackmap/scene.py:582-648` | Hold a stable identity | Low |
| LOW-47 | [DONE] 3.42.19: `_typing` also covers buttons, tick boxes, radio buttons, sliders and spin boxes; `tests/test_trackmap.py::test_trackmap_playback_and_midnight`. Space and arrow keys act twice when a button, check box or the slider has focus. `rstools/trackmap/window.py:204-215` | Exclude those classes in `_typing` | Low |
| LOW-48 | [DONE] 3.42.19: a places request number drops older answers; only a coverage error re-enables Coverage; `tests/test_trackmap.py::test_trackmap_coverage_folder_and_stale_places`. A stale "places" answer can win; any error re-enables Coverage mid-run. `rstools/trackmap/window.py:351-361,458-459` | Request counter; re-enable only for coverage errors | Low |
| LOW-49 | [DONE] 3.42.19 (track map window): its `after` / `after_idle` jobs are tracked and cancelled on close; `tests/test_trackmap.py::test_trackmap_playback_and_midnight`. `after` jobs aren't cancelled when the track map closes, so TclError dialogs appear. `rstools/trackmap/window.py:99-101,333,859-868` | Cancel them; check `winfo_exists()` | None |
| LOW-50 | [DONE] 3.42.18: `export.export_path` forces `.xlsx`/`.pdf`/`.docx` and `unique_stem`; the dialog no longer confirms an overwrite; `tests/test_live.py::test_live_export_type_name_and_labels_and_repeated_keys`. Live export accepts any typed extension (`.csv` becomes a Word file) and confirms an overwrite (CLAUDE.md no-overwrite rule). `rstools/live/gui_tab.py:894-899`, `rstools/timetable/xlstyle.py:95-103`, `rstools/docexport.py:340` | Force `.xlsx`/`.pdf`/`.docx`; `unique_stem` | Low |
| LOW-51 | [DONE] 3.42.18: `STATE_TEXT[PAIRED]`; same test. The export shows the raw state `paired`. `rstools/live/export.py:9-11` | Add a label | None |
| LOW-52 | [DONE] 3.42.27: `fit_geometry` fits a saved pop-out to the monitor its title bar is on and the default and minimum sizes go through `theme.px`; the track map opens at `initial_geometry()` (1320 x 860 at 100%, cut to the work area); `test_a_saved_pop_out_is_fitted_to_its_monitor`, `test_the_track_map_window_fits_a_small_laptop`. Fixed pixel sizes; the saved pop-out size isn't clamped; the track map is 1320×860 (off a 1366×768 screen). `rstools/live/popout.py:24,51-52,113`, `rstools/trackmap/window.py:67-68,636-639,655,709` | Scale by `dpi_scale`; clamp with `fit_geometry` | Low |
| LOW-53 | [DONE] 3.42.18: `LiveResult` numbers a repeated key (`k#2`); same test. Duplicate item keys silently merge Live items (Unverified). `rstools/live/gui_tab.py:841,975`, `rstools/live/adapters.py:360,367` | De-duplicate in `LiveResult` | Low |

#### Stats Pack
| ID | Defect & where | Fix | Risk |
|---|---|---|---|
| LOW-54 | [DONE] 3.42.16: one `model.wheel_time` helper for the Formation and Unit/Vehicle tabs; `test_wheel_turning_time_is_the_same_on_the_formation_and_unit_tabs`. Wheel-turning time differs between the Formation and Unit tabs. `rstools/statspack/stats.py:196`, `rstools/statspack/model.py:56-60,406-407` | One helper for both | Low |
| LOW-55 | [DONE] 3.42.16: `compare_reports` loops over the reports of both packs; `test_a_report_only_in_the_original_pack_is_compared`. A unit or capacity report present only in the original is dropped from the comparison. `rstools/statspack/report_compare.py:106-115`, `rstools/statspack/units.py:998-999` | Loop over the union of names | Low |
| LOW-56 | [DONE] 3.42.24: the `--trent` help says VehicleLayout29 only and that other layouts are refused; `trent.py`'s docstring says the other layouts are parsed but refused by the stats pack (`engine.py` was already right). Text only. The CLI `--trent` help and the docstrings say VL23/11/05 are read; they are refused. `TrainPlanningTools.py:295-297`, `rstools/statspack/trent.py:1-12,340-341`, `rstools/statspack/engine.py:83-85` | Correct the text (see IMP-20) | None |
| LOW-57 | [DONE] 3.42.18 (owner: `4 377DQ` is not diesel): the row is EMU and `fleet._OLD_VALUES` corrects a copy still holding `D`; `tests/test_statspack.py::test_the_377dq_row_is_not_diesel`. Earlier: 3.42.16: the engine matches Power Type exactly (`DIESEL_POWER`); `4 377DQ` = `D` still waits for the owner's domain check; `test_fuel_check_matches_diesel_power_types_exactly`. **Partly fixed in 3.42.9 (§2.5).** Four class 377 "Q" rows count as diesel, so EMUs appear in the Fuel Check. `rstools/statspack/engine.py:385`, `rstools/statspack/fleet_default.csv` | Exact Power Type match; fix the CSV (domain check) | Low |
| LOW-58 | [DONE] 3.42.16: `model.round_half_up` in the averages, `_round` and the PDF/Word text; `test_averages_round_halves_up_everywhere`. Averages round half-to-even (1/8 gives 0.12), and PDF/Word can differ from xlsx by 0.01. `rstools/statspack/units.py:699-700`, `rstools/statspack/seats.py:597-598`, `rstools/statspack/stats.py:381-382`, `rstools/statspack/output.py:48-49` | A `round_half_up` helper | Low |
| LOW-59 | [DONE] 3.42.26: no 'Class Name' column, no classes, too large or no encoding: a warning and the built-in table; `test_a_fleet_table_without_classes_falls_back_with_a_warning`. An oversized, badly encoded or header-less `fleet.csv` gives an empty fleet with no warning. `rstools/statspack/fleet.py:61-73,107-125` | Warn and fall back to the default | Low |
| LOW-60 | [DONE] 3.42.26: the user's own columns are written after the app's; `test_upgrading_the_fleet_table_keeps_the_users_columns`. Upgrading `fleet.csv` drops the user's extra columns. `rstools/statspack/fleet.py:224-237` | Keep the existing header plus the new columns | Low |
| LOW-61 | [DONE] 3.42.22: `_read_pack` calls `check_parts`, so a sheet read by pattern is checked for a declaration first (the new `sheet` case of `test_office_parts_with_declarations_are_refused`). Stats pack sheets are scanned by regex with no DOCTYPE check (CLAUDE.md XML rule). `rstools/statspack/compare.py:467-527` | Run the safexml head check first | None |
| LOW-62 | [DONE] 3.42.16: `sorted(cands, ...)` instead of an in-place sort; `test_resolving_formations_leaves_the_shared_diagram_lists_in_order`. `_resolve_formations` sorts a shared list in place (results depend on order). `rstools/statspack/model.py:336-339` | Use `sorted(...)` | None |
| LOW-63 | [DONE] 3.42.26: duplicate `.output` / `FleetTable` / `datetime` imports in `statspack/engine.py` and the local `attune_xml` import in `statspack/attune.py` removed (ruff). Redundant and duplicate imports. `rstools/statspack/engine.py:18,22,25,350`, `rstools/statspack/attune.py:15,86` | Tidy them | None |
| LOW-64 | [DONE] 3.42.16: `seats_for_day` picks the formation by `hour_figure`; `test_standing_only_capacity_chooses_the_formation_by_standing_room`. Standing-only capacity reports still pick the formation by seats. `rstools/statspack/seats.py:545,564,377-378` | Use `hour_figure` as the key | Low |
| LOW-65 | [DONE] 3.42.16: the CET note says "more than"; `test_cet_note_says_more_than_the_limit`. The CET note says "3 days"; the rule flags "more than 3". `rstools/statspack/units.py:593,649,668-669` | Reword | None |

#### Timing Tools
| ID | Defect & where | Fix | Risk |
|---|---|---|---|
| LOW-66 | [DONE] 3.42.15: the Summary notes pass through `clean_cell`; `test_timetable_report_notes_with_control_characters_save`. A control character in a warning crashes the timetable report save. `rstools/timetable/output.py:48,96,172-173` | `clean_cell` | None |
| LOW-67 | [DONE] 3.42.15: `MX`/`FX` follow the Mon–Sat-except rule and `DAILY` is read; `test_x_day_codes_follow_one_rule_and_daily_is_read`. "X" day codes are inconsistent (MX/FX weekdays only; ThX/WX/TX include Saturday); "Daily" is unreadable. `rstools/timetable/compare.py:37-65`, `rstools/timetable/base.py:251` | One rule; add DAILY | Low |
| LOW-68 | [DONE] 3.42.15: `_real` drops impossible day/month pairs, so the remark falls back to CHECK; `test_section4_yearless_remark_dates_and_times_in_remarks`. Times in remarks are read as dates ("Not before 23.30"). `rstools/timetable/s4remarks.py:32,149-155,308-313` | Validate day and month; fall back to CHECK | Low |
| LOW-69 | [DONE] 3.42.26: a UTF-16 byte order mark is detected and `csv.Sniffer` picks comma, semicolon or tab; `test_train_list_csvs_in_other_layouts`. Train list CSVs: comma only, no UTF-16. `rstools/timetable/trainlist.py:113-125` | BOM detection plus `csv.Sniffer` | Low |
| LOW-70 | [DONE] 3.42.26: `vpt._num()` / `_distance()` raise PrintError; `test_a_damaged_vpt_number_is_a_plain_error`. Damaged or space-padded VPT numerics raise a bare ValueError. `rstools/timetable/vpt.py:130-137,173-181,195,221` | A `_num()` helper raising `PrintError` | Low |
| LOW-71 | [DONE] 3.42.26: `_night` matches misspelt words, and `night_of()` takes the night from the first window where the text is not one kind (applied when a stored set is read, so the built-in set is right without a rebuild from the PDFs; a rebuild gives the same); `test_section4_nights_are_read_tolerantly_and_from_the_windows`, `test_the_built_in_section4_rules_have_only_known_nights`. Five built-in Section 4 rows have garbled "night" values. `rstools/timetable/section4.py:454-464`, `rstools/timetable/section4_builtin.json.gz` | Tolerant match, then rebuild with `python -m rstools.rules` | Low |
| LOW-72 | [DONE] 3.42.26: title, subject, description, keywords and category cleared; `test_timetable_report_has_none_of_the_templates_properties`. The template's title, subject and description are copied into every report. `rstools/timetable/output.py:40`, `rstools/timetable/template.xlsx`, `rstools/xlsave.py:289` | Reset the properties | None |
| LOW-73 | [DONE] 3.42.27: `dropping.expand_folders` takes a dropped folder's own files (200 at most, no subfolders, no `~$` files); `test_a_dropped_folder_gives_the_files_in_it`. Dropped folders are discarded with a misleading hint. `rstools/timetable/gui_tab.py:247` | Expand one level, or say why | None |
| LOW-74 | [DONE] 3.42.27: kept in the tab's settings too (saved comparisons already had it); `test_highlight_pdfs_is_remembered`. "Highlight PDFs" isn't remembered, though other options are. `rstools/timetable/gui_tab.py:519-548` | Save `hl_var` | None |
| LOW-75 | [DONE] 3.42.26: `Plan.warnings` counts the schedules left out; shown by the station book, logged by Other trains and the Section 4 check; `test_cif_says_how_many_schedules_were_left_out`. CIF keeps one schedule per UID and days; mid-year changes are collapsed silently. `rstools/timetable/cif.py:91,104-106,127` | Warn with a count | Low |
| LOW-76 | [DONE] 3.42.26: OUT_/RTN_ sheets are needed; `test_a_workbook_with_a_notes_sheet_is_not_a_network_rail_timetable`. A workbook with a "Notes" sheet is sniffed as an NR timetable. `rstools/timetable/sniff.py:44` | Also require OUT_/RTN_ sheets | Low |
| LOW-77 | [DONE] 3.42.26: 'Seven comparisons (MODES)'; `test_timetable_engine_docstring_counts_its_modes`. The docstring says "Three comparisons"; there are seven. `rstools/timetable/engine.py:3` | Update | None |
| LOW-78 | [DONE] 3.42.26: decoded as `utf-16-le` with 'replace'; `test_pdf_text_outside_the_bmp_is_joined`. PDFium text outside the BMP becomes lone surrogates (Unverified). `rstools/timetable/pdfgrid.py:80-87` | Decode as `utf-16-le` with "replace" | Low |

#### Entry point, CI, packaging and docs
| ID | Defect & where | Fix | Risk |
|---|---|---|---|
| LOW-79 | [DONE] 3.42.25: a pushed `v*` tag must equal `v` + `__version__` (`test_a_pushed_tag_must_name_the_version_being_built` runs the step). A pushed `v*` tag is released without checking it matches `__version__`. `.github/workflows/build-windows.yml:5-6,346-347` | Use the same check as dispatch | Low |
| LOW-80 | [DONE] 3.42.24: `build_windows.bat` now runs the berthing chart with `--issue Smoke` and the merged station book with `--merge-xml`, as the workflow does (no workflow change); `tests/test_release.py::test_smoke_lists_match` (TEST-21) compares every exe run of the two files. Smoke-test drift: `--merge-xml` vs `--merge`, and `--issue Smoke` in the workflow only. `.github/workflows/build-windows.yml:221,236`, `build_windows.bat:35,51` | Make both lists identical; add a parity test | None |
| LOW-81 | [DONE] 3.42.24: every option mistake goes through `ap.error` (exit code 2, before any read): `reorder`'s `--merge-*` checks, `statspack`'s `--between` / `--at` / `--direction`, corridor or group names and `--days`, `berthing --colour` and `--chart` without `--original` / `--updated`, `timetable --s4-check`'s files, and a missing or repeated batch folder; the README states the three codes once. `tests/test_cli.py::test_option_mistakes_are_usage_errors` and the updated tests in `test_tools.py`, `test_robustness.py`, `test_hardening.py`, `test_timetable.py`, `test_audit.py`. Refused options exit 2 or 1 depending on the check; the README contradicts itself. `TrainPlanningTools.py:271-284,444-446,520-535,601-605,808-824`, `README.md:420,637` | Send flag errors through `ap.error` | Low |
| LOW-82 | [DONE] 3.42.24: `main` ends any unexpected exception with `_fail`, which shows a user error or a file problem as it is and otherwise writes the traceback to `error.log` (`errorlog.describe`) and says where; the broad handlers of the CWN comparison, batch, timetable and Section 4 runs use it too. `tests/test_cli.py::test_an_unexpected_error_in_a_run_goes_in_error_log`, `test_an_unexpected_error_outside_a_run_goes_in_error_log`, `test_an_explained_error_is_shown_as_it_is_and_not_logged`, `test_a_locked_file_is_a_file_problem_not_unexpected`. Unexpected CLI exceptions never reach `error.log` (and stderr is devnull, HIGH-08). `TrainPlanningTools.py:158-162,627-629` | Top-level handler that logs and exits 1 | Low |
| LOW-83 | **FIXED in 3.42.6+ (§2.5).** The README says "the last ten versions" but lists 11. `README.md:500` | Fix the count, or move 3.39.0 to the CHANGELOG | None |
| LOW-84 | [DONE] 3.42.29: the README links to `LICENSE`, the third-party notices, the CHANGELOG and the logo by their full GitHub address, so they work in the portable zip; `tests/test_hygiene.py::test_readme_links_work_in_the_portable_zip`. README relative links break in the portable zip (`LICENSE` is shipped as `LICENSE.txt`). `README.md:1,491,495,500,577`, `.github/workflows/build-windows.yml:300-304` | Absolute URLs at package time | None |
| LOW-85 | [DONE] 3.42.29: section links are `README.md#...` (each checked against the README's headings) and every version heading has a blank line before it; `test_changelog_links_point_at_the_readme_and_headings_stand_alone`. CHANGELOG anchors point at README sections; a missing blank line merges the 3.28.2 heading into a list. `CHANGELOG.md:110,151,162-163,405` | Prefix with `README.md#`; add the blank line | None |
| LOW-86 | [DONE] 3.42.25: the `.pfx` gets a unique name and is removed in `finally`; the verify result is checked (`test_the_signing_certificate_never_stays_on_the_runner`). The signing step leaves the `.pfx` on disk if signing fails. `.github/workflows/build-windows.yml:152-160` | `try/finally` | None |
| LOW-87 | [DONE] 3.42.29: CONTRIBUTING says promote merges any green branch but Dependabot's, and that protecting `main` must not require a pull request or review unless promote's token can bypass it; `test_contributing_and_comments_match_the_workflow`. CONTRIBUTING disagrees with the workflow (`claude/**` only; advice to protect `main` would break promote). `CONTRIBUTING.md:31,35,37` | Align the text | None |
| LOW-88 | [DONE] 3.42.25: the release-notes lookahead also stops at `Earlier versions` and the end of the file (`test_release_notes_are_this_versions_entry_only` runs the step on a synthetic README). Release notes for the oldest README entry include the "Earlier versions…" line. `.github/workflows/build-windows.yml:380`, `README.md:577` | Extend the lookahead | None |
| LOW-89 | [DONE] 3.42.25: documented at the build job's concurrency group: the replaced version's changes are in the newer release, and its own release can be made with a manual run (`release_tag` and `sha`). A queued `main` release can be cancelled by a newer one, leaving an untagged version. `.github/workflows/build-windows.yml:104-108` | Document it, or tag missing versions | Low |
| LOW-90 | [DONE] 3.42.24: one validator, `_check_s4_files`, for `section4` and `timetable --s4-check` (exists, Section 4 documents are PDFs, `--vpt` a VPT, `--other-vpt` VPTs or `.pdf` / `.docx` / `.docm` prints, named in the message). `tests/test_cli.py::test_section4_documents_must_be_pdfs_in_both_forms`, `test_an_other_operators_word_print_may_be_docm`. `timetable --s4-check` validates less than `section4`; `.docm` is accepted but the message says `.pdf/.docx`. `TrainPlanningTools.py:652-688` | One shared validator | Low |
| LOW-91 | [DONE] 3.42.24: `--flag-miles` test simplified, `--sheets` parsed once, one `close_splash` (`rstools.branding`, used by the CLI and `gui.py`), `workings-berthing --xml` takes `nargs="+"`. `tests/test_cli.py::test_one_close_splash`, `test_option_mistakes_are_usage_errors` (`--xml` with no file). Dead and duplicated CLI code: `flag_miles` test always true, `--sheets` parsed 3×, `close_splash` duplicated, `--xml nargs="*"`. `TrainPlanningTools.py:197,211,223,487,839,932-940`, `cwn_compare/gui.py:2949-2956` | Tidy | None |
| LOW-92 | [DONE] 3.42.25: `make_sbom.native_parts()` adds Tcl/Tk, tkdnd, PDFium and the bootloader; Python's version is `platform.python_version()`; `check_sbom` requires them (`test_sbom_lists_the_native_parts`). The SBOM leaves out Tcl/Tk, tkdnd, PDFium and the bootloader, and takes the Python version from the workflow file. `packaging/make_sbom.py:63-67,82-87` | Add the components; use `platform.python_version()` | Low |
| LOW-93 | [DONE] 3.42.25: `packaging/make_notices.py` appends every bundled package's licence files (and Python's and Tcl/Tk's where present) at build time; the spec bundles that file and refuses a build without it (`test_the_notices_carry_every_bundled_packages_licence_text`). THIRD_PARTY_NOTICES gives licence names and links, not the notice texts MIT/BSD/HPND require. `rstools/assets/THIRD_PARTY_NOTICES.txt:5-6`, `README.md:495` | Gather the licence texts at build time | Low |
| LOW-94 | [DONE] 3.42.25: values go into the template with `repr()` (`test_the_version_file_keeps_any_publisher_name_as_text`). The publisher name goes into a Python-literal template unescaped. `packaging/make_version_file.py:12,24,28` | `repr()` | None |
| LOW-95 | [DONE] 3.42.29: the coverage comment gives today's measurement (82 %, Python 3.14, at 3.42.29) and the issue template's placeholder points to *Help > About*; `test_contributing_and_comments_match_the_workflow`. Stale comment ("Python 3.12") in `pyproject.toml:35`; the issue-template version placeholder is old. `.github/ISSUE_TEMPLATE/bug_report.yml` | Update | None |
| LOW-96 | [DONE] 3.42.29: `.json`, `.gz`, OpenDocument, `.rtf`, `.ppt*`, `.7z`, `.rar`, `.msg`, `.eml` and `.tsv` are ignored in any folder and letter case, with the four built-in `.json` / `.json.gz` files kept (`test_gitignore_covers_planning_data_in_any_letter_case`, `test_every_built_in_data_file_is_in_the_repository`). `.gitignore` gaps: `*.json` (Live progress files), `*.gz`/`*.cif.gz`, `.ods/.odt/.rtf/.ppt*/.7z/.msg/.eml/.tsv`. `.gitignore` | Add patterns, with negations for the built-in `.json.gz` and `.json` | Low |
| LOW-97 | [DONE] 3.42.25: Dependabot's `/` pip entry is removed (it now updates `/packaging` only, grouped); `test_codeql_and_dependabot`. The minimums are tested by the new `lowest` job (IMP-26), which found openpyxl 3.1.2 leaving files open: the minimum is now 3.1.3. Dependabot's `/` ecosystem bumps the `requirements.txt` minimums, contrary to CONTRIBUTING; `requirements.txt` has no upper bounds and isn't tied to the pins (CLAUDE.md audit item 4). `.github/dependabot.yml`, `requirements.txt`, `CONTRIBUTING.md:41` | Ignore or align; add a test (TEST-20) | Low |
| LOW-98 | [DONE] 3.42.25: `audit-requirements.txt` pins pip-audit's whole tree (resolved for Python 3.14 on Linux) with hashes, installed with `--require-hashes` (`test_every_pin_is_hash_checked`). `audit-requirements.txt` pins pip-audit but not its dependency tree. `packaging/audit-requirements.txt` | Pin the whole tree with hashes | None |
| LOW-99 | [DONE] 3.42.35: check_untyped_defs is on for the whole app; the 21 window modules still failing (220 errors) are listed as exceptions in pyproject.toml, to come off one by one; `tests/test_hygiene.py::test_mypy_checks_every_function_body_outside_the_window_modules`. Was: `mypy --check-untyped-defs` reports 188 errors in 18 files, mostly Optional narrowing in GUI code; none checked was a live bug (e.g. `rstools/timetable/engine.py:363-375` is an inference false positive). `cwn_compare/gui.py`, `rstools/live/gui_tab.py`, `rstools/statspack/gui_tab.py`, `rstools/timetable/gui_tab.py`, `rstools/rules_dialog.py`, `rstools/trackmap/window.py`, `rstools/widgets.py`, `rstools/autocomplete.py` | Annotate gradually; enable the flag per module | None |

#### Test-suite hygiene
| ID | Defect & where | Fix | Risk |
|---|---|---|---|
| LOW-100 | [DONE] 3.42.20: the test patches `downloads_dir` for the folder it expects and checks the HOME fallback through the real function (`real_downloads_dir` fixture) off Windows only; every other test gets a temporary Downloads folder. `tests/test_robustness.py::test_download_target_uses_the_real_downloads_folder`. The download-target test depends on the platform (Windows ignores HOME). `tests/test_robustness.py:348-360` | Monkeypatch `downloads_dir` | None |
| LOW-101 | [DONE] 3.42.20: the test now drives `rstools.safexml.fromstring` and `check_file` (billion laughs and XXE, refused as declarations, no secret in the message). `tests/test_tools.py::test_xml_entity_attacks_are_refused`. One test tests the standard library's ElementTree, not the app. `tests/test_tools.py:210-223` | Point it at `safexml` or delete it | None |
| LOW-102 | [DONE] 3.42.20: `os.listdir(directory) == ["t.xlsx"]`. `tests/test_tools.py::test_zip_round_trip`. Stale temp-file assertion (`path + ".tmp"`; temp names are now `~tpt<hex>.tmp`). `tests/test_tools.py:22` | `os.listdir == ["t.xlsx"]` | None |
| LOW-103 | [DONE] 3.42.20: the `base64 and zlib` assert and the redundant `shown[0] in (...)` removed; `signature_state` of an empty file must be `"none"`; the yellow-platform check asserts a highlighted cell was found. Assertions that cannot fail. `tests/test_hardening.py:47,84`, `tests/test_workings.py:95-96,313` | Assert the specific state | None |
| LOW-104 | [DONE] 3.42.20: each refused flag combination also asserts its own `error:` message. `tests/test_audit.py::test_cli_refuses_flags_that_do_not_go_together`. Flag-refusal tests check the exit code only. `tests/test_audit.py:159-164` | Also assert the message | None |
| LOW-105 | [DONE] 3.42.20: the wording scan includes `gui*.py`; the message-box scans use every module that imports tkinter (19 now, `locations_dialog.py` included). `tests/test_ui.py`, `tests/test_wording.py`. The static wording and message-box scans skip `gui*.py` and use a fixed file list (missing `rstools/berthing/locations_dialog.py`). `tests/test_wording.py:99`, `tests/test_ui.py:14-17` | Glob modules that import tkinter | Low |
| LOW-106 | [DONE] 3.42.20: the three `__main__` runners and the two debug prints removed. `__main__` runners in the middle of modules, and print noise. `tests/test_compare.py:96,206,424`, `tests/test_statspack.py:816`, `tests/test_tools.py:43` | Remove | None |
| LOW-107 | [DONE] 3.42.20: the error-log and stats-pack name tests freeze the date (`errorlog.datetime`, `naming.today`). Midnight races (`date.today()` called twice). `tests/test_tools.py:646-652`, `tests/test_statspack.py:322-323` | Freeze the date | None |
| LOW-108 | [DONE] 3.42.20: `tests/conftest.py::_private_folders` is function-scoped: data folder, HOME / USERPROFILE, Downloads and `tempfile.tempdir` per test, caches reset. `tests/test_harness.py::test_each_test_has_its_own_folders`. One data folder for the whole session; Downloads, HOME and module caches aren't isolated. `tests/conftest.py:8-20` | Function-scoped fixture; reset caches | Low |
| LOW-109 | [DONE] 3.42.20: bare `open(...).read()/.write()` in the tests are `Path.read_text/read_bytes/write_*`, the logo images are opened with `with`; the suite runs with `-W error::ResourceWarning` apart from the updater's `HTTPError` (MED-28, Batch 5). Unclosed file handles. `tests/test_compare.py:1049`, `tests/test_stationbook.py:230-247`, `tests/test_tools.py:161-171`, `tests/test_timetable.py:1269,1340`, `tests/test_statspack.py:703-767` | Use `with` / `write_text` | None |
| LOW-110 | [DONE] 3.42.20 (TEST-20): README and CONTRIBUTING name only Python 3.14, and every `requirements.txt` range admits its build pin. `requires-python` is left out: `pyproject.toml` has no `[project]` table (tooling only), and adding one would make the folder an installable package. `tests/test_release.py::test_readme_python_version`, `test_requirements_ranges_match_build_pins`. Release checks are narrower than CLAUDE.md says (no README Python version, no `requires-python`, no requirements ranges). `tests/test_release.py:95-116` | Extend (TEST-20) | None |
| LOW-111 | [DONE] 3.42.20: the polling loops use `tests/waiting.py::wait_until` (window events, monotonic clock, one place); the only fixed wait left measures the track-map play rate over one second on `time.monotonic`. Sleep and wall-clock waits. `tests/test_ui.py:134`, `tests/test_tools.py:934-937,1039-1047,1084-1087`, `tests/test_others.py:266-270`, `tests/test_berthing.py:825-828`, `tests/test_statspack.py:1190-1204`, `tests/test_workings.py:307-310`, `tests/test_trackmap.py:221-228` | Wait on events | None |
| LOW-112 | [DONE] 3.42.20 and 3.42.29 (the `.json` / `.gz` samples, with LOW-96): `.xls`, `.xlsb`, `.doc` / `.DOC` and a deep `.Xml` added (ignored), and the shipped `section4_builtin.json.gz` / `.info.json` and `map_names_default.csv` checked as tracked. `.json` / `.gz` samples go with the `.gitignore` change itself (LOW-96, TEST-41, Batch 10). `tests/test_audit.py::test_gitignore_covers_planning_data_in_any_letter_case`. The `.gitignore` test samples no `.xls/.xlsb/.doc/.json/.gz`. `tests/test_audit.py:204-214` | Extend the sample list | None |

### 2.5 Changes in 3.42.6 – 3.42.14 (re-audit of `d584941..f2ebc26`)

Another session shipped 10 commits after the original audit: a track map with routes, following a train, comparing two versions, real-time playback and siding names, plus a Live View route pane and right-click menu, 31 files in all. Every new file and every changed hunk was re-audited read-only against the CLAUDE.md rules, including its new "Working alongside the audit" checklist. **Line numbers in §2.2–§2.4 are from 3.42.5.** For files changed in this range, the table below gives the 3.42.14 line numbers. Checks at 3.42.14: ruff passes, mypy passes (125 files), and pytest gives **523 passed, 1 skipped**.

#### 2.5.1 Status of earlier findings in the changed files

| ID | Status at 3.42.14 | Evidence |
|---|---|---|
| HIGH-07 | [DONE] 3.42.18 (Batch 4); was: still open (code untouched) | `rstools/live/gui_tab.py:1325-1345` (`load_progress`; autosave armed at 1342 before `run()` at 1344), `rstools/live/gui_tab.py:1284-1303`, `rstools/live/gui_tab.py:926-930` |
| MED-08 | [DONE] 3.42.21 (Batch 5); was: still open, wider reach | Opening the track map now re-reads every outdated kept map in an `rstools/isolate.py` helper: `rstools/trackmap/window.py:122,299-309`, `rstools/trackmap/engine.py:452-494`, `rstools/trackmap/pdfmap.py:642` |
| MED-12 | [DONE] 3.42.22 (Batch 6); was: still open, extended | A new "Track map names" CSV page has "Open in Excel" (`rstools/settings_dialog.py:257-267`); see LOW-121 |
| MED-15 / MED-16 | [DONE] 3.42.18 (Batch 4); was: still open | `rstools/live/adapters.py:483,678,712`; matching copy at `rstools/live/adapters.py:415-455` |
| MED-17 | [DONE] 3.42.18 (Batch 4); was: still open, more exposed | `rstools/live/gui_tab.py:1465-1478`; the new right-click "Next/Previous difference" (`rstools/live/gui_tab.py:776-777`) calls it too |
| MED-18 | [DONE] 3.42.18 (Batch 4); was: still open | `rstools/live/popout.py:216-218` |
| MED-19 | [DONE] 3.42.18 (Batch 4); was: still open | `rstools/live/gui_tab.py:514-556,1108-1110,1298` |
| MED-25 / MED-28 | [DONE] 3.42.20 (Batch 0; MED-28's product side 3.42.21, Batch 5); was: still open, more exposed | Two new `g.App()` tests with no network guard, closed with `destroy()`: `tests/test_route.py:176,236`, `tests/test_running.py:190,210` |
| MED-27 | [DONE] 3.42.20 (Batch 0); was: still open | `tests/test_trackmap.py:63-64` |
| MED-31 | [DONE] 3.42.22 (Batch 6); was: still open | No page check in `rstools/trackmap/pdfmap.py:608-619`; `is_tpr` still runs before the size check (`rstools/trackmap/engine.py:488`); the size is checked only after the read (`rstools/trackmap/pdfmap.py:636-639`) |
| LOW-39 … LOW-44, LOW-50, LOW-53 | [DONE] 3.42.18 (Batch 4); was: still open | The cited Live code is unchanged; new lines: LOW-40 `rstools/live/gui_tab.py:945,1004-1005`, LOW-41 `rstools/live/gui_tab.py:403-408`, LOW-42 `rstools/live/gui_tab.py:1460-1463`, LOW-43 `rstools/live/gui_tab.py:1300-1301`, LOW-50 `rstools/live/gui_tab.py:1063-1090`, LOW-53 `rstools/live/gui_tab.py:1014,1150` |
| LOW-45 | [DONE] 3.42.19 (Batch 4b); was: still open | `rstools/trackmap/window.py:507` |
| **LOW-46** | **Fixed** (3.42.6+) | The picked train is held by `_pick_key` (`rstools/trackmap/window.py:84,756-758,1017-1025`) |
| LOW-47 | [DONE] 3.42.19 (Batch 4b); was: still open | `rstools/trackmap/window.py:265-267`; new check boxes at 190 and 221 are affected; combined with LOW-117 it doubles the play speed |
| LOW-48 | [DONE] 3.42.19 (Batch 4b); was: still open | `rstools/trackmap/window.py:393-420,532,564-576,1216,1224` |
| LOW-49 | [DONE] 3.42.19 (Batch 4b, the track map window's jobs); was: mitigated, not cancelled | Ticks now check `winfo_exists`; `_xml_job`, `after_idle(_draw)`, the play tick, `_hint` and `_check_outdated` are still not cancelled (`rstools/trackmap/window.py:120-122,385,789,1626,1628-1638`) |
| LOW-52 / IMP-16 | [DONE] 3.42.27 (Batch 9b; IMP-16 in part, the rest open); was: still open | `rstools/trackmap/window.py:71-72,166,168,196,214,764,800,912` |
| **LOW-57** | [DONE] 3.42.18 (owner decision: `4 377DQ` is not diesel); was: partly fixed (3.42.9) | The 377Q rows are now EMU (`rstools/statspack/fleet_default.csv`) and user copies are upgraded (`rstools/statspack/fleet.py:153-154`). The engine still matches by prefix (`rstools/statspack/engine.py:385`), and `4 377DQ` stays `D` (domain check needed) |
| LOW-60 | [DONE] 3.42.26 (Batch 9a); was: still open, hits every user | `rstools/statspack/fleet.py:232-238`; triggered on every first load by LOW-130 |
| **LOW-83** | **Fixed** | The README lists exactly ten versions |
| LOW-84 / LOW-85 | [DONE] 3.42.29 (Batch 10); was: still open | `README.md:504`; `CHANGELOG.md:186,227,239` |
| LOW-88 | Changed (resolved in the README) | The README's "Earlier versions" line was removed; the line now sits wrongly in the CHANGELOG (LOW-128) |
| LOW-96 | [DONE] 3.42.29 (Batch 10); was: still open, more important | The new CLAUDE.md step "`git add -A` before `pytest`" can stage `*.json`/`*.gz` real data (LOW-129) |
| LOW-109 / LOW-111 | [DONE] 3.42.20 (see the rows above); was: still open, slightly extended | `tests/test_statspack.py:1363`; polling sleeps at `tests/test_route.py:97-103`, `tests/test_running.py:93-99` |
| IMP-17 | [DONE] 3.42.35 (Batch 12); was: still open, partly worse | See MED-33 and LOW-116; `<Configure>` still not debounced (`rstools/trackmap/window.py:248`); no "+1" past midnight (`rstools/trackmap/engine.py:346-349`, `rstools/trackmap/route.py:158-160`) |
| HIGH-08, LOW-79 … LOW-82, LOW-86 … LOW-98 | Not touched | No change to `TrainPlanningTools.py`, the workflows, `build_windows.bat` or `packaging/`; no new CLI flag |

**Rule checks that passed for the new code:**
- **Threads:** no Tk call from a worker thread; every `work()` only does `q.put`.
- **Outputs:** the only new output, the coverage workbook, uses `clean_cell` + `plain_text` + `unique_stem` + `save_output`.
- **PDFs:** `import_map` writes only to `settings_dir()/trackmaps` (never to the PDF's folder), and PDFium runs only in the helper process.
- **Attune XML:** read through `attune_xml.walk` / `safexml`.
- **Real time:** uses `time.monotonic`.
- **Data:** the new fixtures are synthetic; `rstools/trackmap/map_names_default.csv` holds only published siding labels, TIPLOCs and page references, with no timetable data.

#### MED-32 — [DONE] The Live route pane fails with a Tk error for any train whose operator cannot be told *(Repro)*
- **Done (3.42.19):** the operator label is filled and shown only when there is an operator (else `grid_remove()`); covered by `tests/test_route.py::test_route_pane_edge_cases` (a train with no unit diagram).
- **Where:** `rstools/live/routepane.py:242` (`background=colour(self.op, "")`); `rstools/trackmap/operators.py` returns `""` when there is no operator.
- **Root cause:** Tk refuses an empty colour (`TclError: unknown color name ""`). It happens for trains with no unit diagram, non-GTR stock, or a fleet code that is neither SNGX nor TLGN. The error is raised in the `after()` poll, so the user gets an "Unexpected error" box and the pane is left half-drawn.
- **Fix:** set the operator label only when there is an operator; otherwise `grid_remove()` it.
- **Regression risk:** None. The existing test uses fleet `377/4` (`tests/test_route.py:36`), so it misses the case.

#### MED-33 — [DONE] `_join_pieces` in the track-map reader is O(S²·T), so big diagram books can hit the 900 s helper timeout *(Repro, scaling)*
- **Done (3.42.19):** grids of the lines' ends, the lines' stretches and the pieces' ends, with a heap of pieces still to try, keep the plain search's order exactly (checked against it on 700 random synthetic pages) and the far-end distance is worked out once per line; `tests/test_trackmap.py::test_join_pieces_speed` (1,000 pieces × 300 lines in about 0.15 s, against over two minutes before).
- **Where:** `rstools/trackmap/pdfmap.py:459-493` (`extend()` rescans every segment after each join; `branch()` recomputes `min()` inside its loop).
- **Impact:** synthetic timings: 400 pieces × 200 lines takes 2.8 s per page, growing quadratically. A page drawn as about 1,000 short filled pieces would take about 30 s, so a whole book can fail with "took too long" (`rstools/isolate.py` TIMEOUT). Real books were not measured.
- **Fix:** put the segment end points in a 3 pt grid with a work queue of open ends, and hoist the per-track distance out of the inner loop, keeping the order in which candidates are tried (`tests/test_running.py:230`).
- **Regression risk:** Low.

#### MED-34 — [DONE] Excel files with a DOCTYPE in a part are opened by the four openpyxl-based readers *(Repro, found in Batch 0)*
- **Done (3.42.22):** `fsutil.check_parts` (called by `check_office_file`, the Stats Pack reader and the TRENT / train print readers) reads the first 64 KB of every `.xml` / `.rels` / `.vml` part through `safexml.check_head` before anything is unpacked; the xfail marks are gone and the test also puts the declaration in a second part. `tests/test_robustness.py::test_office_parts_with_declarations_are_refused`.
- **Where:** `cwn_compare/loader.py` (`load_any`), `rstools/timetable/parse.py` (`read_timetable`), `rstools/timetable/trainlist.py` (`read_train_list`), `rstools/berthing/layout.py` (`read_chart`): they pass the workbook to `openpyxl.load_workbook` after `check_office_file`, which checks sizes only. The Stats Pack reader and the TRENT / train print readers parse their parts through `rstools.safexml.fromstring` and already refuse it.
- **Impact:** CLAUDE.md requires every Office XML part to go through `safexml`. Python 3.14's expat bounds entity expansion and does not fetch external entities, so this is a rule breach and defence in depth rather than a known exploit; a crafted CWN opens instead of being refused.
- **Fix:** in `check_office_file` (or a shared `check_office_parts`), read the head of each `.xml` / `.rels` part (`HEAD_BYTES`) and run `safexml`'s declaration check, raising `UnsafeXMLError`, before openpyxl unpacks it.
- **Test:** `tests/test_robustness.py::test_office_parts_with_declarations_are_refused` (its four openpyxl cases are strict `xfail` until fixed: remove the marks).
- **Regression risk:** Low. Real Office parts never carry a declaration.

#### 2.5.2 New Low findings

| ID | Defect & where | Fix | Risk |
|---|---|---|---|
| LOW-113 | [DONE] 3.42.19: an end running alongside the nearest line (within ~10°) is not snapped, and a line never has both ends snapped on to the same line; `tests/test_trackmap.py::test_snap_ends_keeps_parallel_siding`. `_snap_ends` pulls a siding drawn within 4.5 pt of a parallel running line onto it: both ends are snapped and the road vanishes (Repro). `rstools/trackmap/pdfmap.py:496-516` | Snap only free ends that are not parallel to the target; never move both ends onto the same line | Medium |
| LOW-114 | [DONE] 3.42.19: boxes are capped at `BOX_MAX` = 50 pt and 8 strokes (not 30 pt: the shipped synthetic signal box is 40 × 25 pt); `tests/test_trackmap.py::test_drop_boxes_keeps_siding_loop`. `_drop_boxes` has no size cap, so a loop of siding strokes and every siding inside it is dropped as a "signal box" (Repro). `rstools/trackmap/pdfmap.py:523-552` | Cap at symbol size (≤ 30 pt, ≤ 8 strokes) | Low |
| LOW-115 | [DONE] 3.42.19: a strong yellow (red and green high and close, blue low) is 'pale'; `tests/test_trackmap.py::test_thick_kind_yellow`. Saturated yellow thick strokes, e.g. (255,242,0), are classified as running lines (Unverified on real books). `rstools/trackmap/pdfmap.py:141-151` | Treat a yellow hue as pale | Low |
| LOW-116 | [DONE] 3.42.19: a `.info.json` note beside each kept map (format, PDF, stamp) answers `map_source`; `_LOADED` is an LRU of `KEEP_LOADED` = 6; `tests/test_trackmap.py::test_kept_map_format_is_read_from_its_note_and_few_maps_stay_in_memory`. `outdated_maps()` fully loads and tidies every kept map at each window open, just to read its format, and fills the unbounded `_LOADED` cache. `rstools/trackmap/pdfmap.py:679,693-728`, `rstools/trackmap/window.py:299-309,369-370` | A small sidecar info file; LRU cache | Low |
| LOW-117 | [DONE] 3.42.19: `_tick_job` is kept and cancelled before a new play loop; `tests/test_trackmap.py::test_trackmap_playback_and_midnight`. Pause then Play within 100 ms starts a second play loop, so playback runs at double speed (Repro: 18 ticks/s instead of 10). `rstools/trackmap/window.py:1604-1626` | Keep and cancel `_tick_job` | None |
| LOW-118 | [DONE] 3.42.19: `import_map` wraps write errors as `TrackMapError`; `refresh_outdated` catches per map and remembers failures by PDF time and size (`refresh_failed.json`); `tests/test_trackmap.py::test_refresh_outdated_carries_on_and_remembers_failures`. `refresh_outdated` stops at the first raw `OSError`, and re-reads failing PDFs at every window open (up to 900 s each). `rstools/trackmap/engine.py:452-467`, `rstools/trackmap/pdfmap.py:653-657` | Wrap the write as `TrackMapError`; catch per map; remember failures by PDF mtime | Low |
| LOW-119 | [DONE] 3.42.19: `running_now` returns `(route, day, t)` and `route.follow_when` picks the day; `tests/test_route.py::test_following_a_train_just_after_midnight_shows_the_night_before`. Following a train just after midnight shows the next night instead of the previous one (`running_now` returns `t + DAY` without moving the day). `rstools/trackmap/route.py:420-431`, `rstools/trackmap/window.py:1218-1223,1242` | Return `(route, day, t)`; set the day back by one | Low |
| LOW-120 | [DONE] 3.42.19: `trackmap_names_seen.json` records the built-in rows already offered, so a deleted row is not re-added; a `-` label switches a row off; `tests/test_trackmap.py::test_mapnames_user_rows`. A built-in siding-name row cannot be removed: `_upgrade` re-adds it and `names()` merges the defaults first (Repro). `rstools/trackmap/mapnames.py:48-56,92-96` | A `-` label means "off"; upgrade only rows that are new since the last upgrade | Low |
| LOW-121 | [DONE] 3.42.19: surplus fields are joined back on to the Notes; the upgrade writes through `table_editor.write_csv` (formula guard); `tests/test_trackmap.py::test_mapnames_user_rows`. Upgrading the siding-names copy cuts Notes at an unquoted comma, and has no formula guard (MED-12 pattern) (Repro). `rstools/trackmap/mapnames.py:60-64,112` | Join surplus fields; use the shared CSV writer (IMP-14) | Low |
| LOW-122 | [DONE] 3.42.19: `matches` must be a list; `tests/test_trackmap.py::test_mapnames_user_rows`. A malformed `trackmap_matches.json` (`{"matches": 5}`) raises TypeError, which breaks every map view until the file is deleted (Repro). `rstools/trackmap/mapnames.py:147`, `rstools/trackmap/scene.py:565-566` | Type-check `matches` | None |
| LOW-123 | [DONE] 3.42.19: the pick keeps its page and is cancelled by `_show` or a page mismatch; `tests/test_trackmap.py::test_trackmap_playback_and_midnight`. "Pick its track" stays armed when the page changes, and saves the pick to the wrong page. `rstools/trackmap/window.py:587-614,1094-1130` | Store the page key; cancel on page change | None |
| LOW-124 | [DONE] 3.42.19: non-finite points are dropped and points clipped to the page ± 50 pt; the view's graph is made in the view worker; `tests/test_trackmap.py::test_track_network_skips_bad_points_and_keeps_its_page`. Non-finite or very long coordinates crash or stall `TrackGraph` on the Tk thread (Repro: `inf` gives ValueError; a 30,000 pt line takes 2.75 s). `rstools/trackmap/running.py:33-51`, `rstools/trackmap/window.py:1344-1352` | Drop non-finite points; clip to the page; build the graph in the worker | Low |
| LOW-125 | [DONE] 3.42.19: the cache keeps `(page, graph)` and checks `is`; `tests/test_trackmap.py::test_track_network_skips_bad_points_and_keeps_its_page`. The track network cache is keyed by `id(page)` without keeping the page, so a reused id could draw on another page's tracks (Unverified). `rstools/trackmap/running.py:286-293`, `rstools/trackmap/window.py:104,1345` | Keep `(page, graph)`, or use a `WeakKeyDictionary` | None |
| LOW-126 | [DONE] 3.42.19: `show_item`'s early return restarts the Real time tick; `tests/test_route.py::test_route_pane_edge_cases`. Route pane "Real time" stops after "Train route" is unticked and ticked again (Repro). `rstools/live/routepane.py:163-164,465-472`, `rstools/live/gui_tab.py:732-735` | Restart the tick in the early-return branch | None |
| LOW-127 | [DONE] 3.42.19: `show_item` waits `LOOKUP_MS` = 250 ms and only the last pick is read; `tests/test_route.py::test_route_pane_edge_cases`. Quick selection changes each start a full Attune XML parse in parallel (Repro: 5 selections give 5 full reads). `rstools/live/routepane.py:174-191`, `rstools/filecache.py` | Debounce `show_item`, or use one worker per pane | Low |
| LOW-128 | [DONE] 3.42.29: the line is gone; the README's history starts with a pointer to the CHANGELOG, keeps exactly ten versions (3.42.19 and older are in the CHANGELOG) and shares none with it; `test_changelog_has_no_pointer_line`. A stray, self-linking "Earlier versions" line in the CHANGELOG, and the README no longer links to the CHANGELOG. `CHANGELOG.md:16`, `README.md:554` | Delete it; add a pointer before the first history entry | None |
| LOW-129 | [DONE] 3.42.29: CLAUDE.md lists what 3.42.6–3.42.14 really changed (adds `routepane.py`, `operators.py`, `occupancy.py`, `remembered.py`, `settings_dialog.py`, `options.py`; drops `autocomplete.py`, `widgets.py`, the two tab `gui_tab.py` files and `test_wording.py`, which did not change), and the `git add` step says to check `git status` first; LOW-96 is closed. The new CLAUDE.md section lists files that didn't change in the range, and its "`git add -A` before tests" step can stage real data while LOW-96 is open. The process conflict (CLAUDE.md said `AUDIT.md` stays out of the repository, but `promote` merged it) is **resolved**: the owner decided to keep `AUDIT.md` in the repository, and CLAUDE.md now says so. `CLAUDE.md:72-104` | Restrict `git add`; close LOW-96; correct the file list | None |
| LOW-130 | [DONE] 3.42.29: a cell is filled only when the default differs from it, so an unchanged copy is not written again; `tests/test_hygiene.py::test_fleet_csv_not_rewritten_and_keeps_columns`. `fleet.csv` is rewritten on every first load (the default's own value "Unknown" triggers the fill rule), so LOW-60 drops the user's extra columns every session (Repro). `rstools/statspack/fleet.py:224-227`, `rstools/statspack/fleet_default.csv` | Skip the fill when the default value is blank or "Unknown" | None |
| LOW-131 | [DONE] 3.42.19: the list menu and the route table menu are made once and refilled; the route menu releases its grab in `finally`; `tests/test_route.py::test_route_pane_edge_cases`. Right-click menus are never destroyed, and the route table's menu never releases its grab. `rstools/live/gui_tab.py:751`, `rstools/live/routepane.py:416-420` | Build each menu once; `grab_release` in `finally` | None |
| LOW-132 | [DONE] 3.42.19: `RoutePane.rescale()` (called from `LiveTab.rescale`) sizes columns and the strip with `px()` × zoom; `LiveText` / `AppBold` named fonts; `tests/test_route.py::test_route_pane_edge_cases`. The route pane ignores display scaling and A−/A+ zoom (fixed widths, fonts and strip height). `rstools/live/routepane.py:16-17,61,93,356` | `px()`, named fonts, re-apply in `rescale()` | Low |
| LOW-133 | [DONE] 3.42.19: Return, Shift+F10 and the menu key on the table; Left / Right / Home on the focusable strip; `tests/test_route.py::test_route_pane_edge_cases`. Route pane rows and the strip are mouse-only (no Return, Shift+F10 or menu key). `rstools/live/routepane.py:96,110-111` | Add the key bindings | None |
| LOW-134 | [DONE] 3.42.19: `LiveTab.task_xml_files()` / `task_xmls()`; the route pane no longer imports `gui_tab` privates; `tests/test_route.py::test_live_view_right_click_and_route_pane`. The "task's own XML" lookup is written twice, and `routepane` imports private names from `gui_tab` (cleanup rule 1). `rstools/live/gui_tab.py:812-822`, `rstools/live/routepane.py:127-141` | One `LiveTab.task_xmls()` | None |
| LOW-135 | [DONE] 3.42.19: `trackmap_xml` and `trackmap_place` are in `OPTION_FIELDS`; `tests/test_route.py::test_clear_options_clears_trackmap_xml`. "Clear remembered inputs" keeps `trackmap_xml`, which the route pane and the right-click "track map" now fall back to. `rstools/remembered.py:14-20`, `rstools/live/routepane.py:138` | Add the `trackmap_*` fields to `OPTION_FIELDS` | None |
| LOW-136 | [DONE] 3.42.19: `test_route.py` asserts the one exact platform text and re-reads the info after the action; the Stats Pack fleet test uses `with`. No weak check was found at `tests/test_running.py:67` as it now stands. Weak assertions in the new tests: a check made before the action, an either-or formula assertion, and an unclosed handle. `tests/test_route.py:251,335-338`, `tests/test_running.py:67`, `tests/test_statspack.py:1363` | Re-read after the action; assert one exact value; use `with` | None |
| LOW-137 | [DONE] 3.42.19 (part): the dead `t` is dropped from the route pane's queue. The clipboard keeps the raw text (design note: not a file; `test_live_view_right_click_and_route_pane` asserts it). Dead value passed through the route-pane queue, and "Copy the differences" leaves a leading `=` on the clipboard (clipboard, not a file: design note). `rstools/live/routepane.py:181,184,208,226`, `rstools/live/gui_tab.py:867-870` | Drop the dead value; optionally prefix the label | None |
| LOW-138 | [DONE] 3.42.27: compact layout: *Edit corridors...* moved beside the corridor direction, the built-in groups note becomes the box's tooltip, and Live View's two lists show 4 rows; measured under Linux fonts Seats 520 to 482 px and Live View 514 to 476 px (about 550 and 543 with Windows fonts, of 565). The strict Windows `xfail` is removed, so `test_every_tab_and_mode_fits_a_small_screen` checks it on the Windows runner. *(Repro, found in Batch 0)* On Windows (Segoe UI at 96 dpi, the CI runner), Stats Pack's *Seats* mode needs 593 px where a 1366 x 768 screen leaves 565, and the Live View tab also overflows, so both need a scrollbar on such a laptop (under Linux fonts there are 53 px to spare). `rstools/statspack/gui_tab.py` (seats mode), `rstools/live/gui_tab.py`; `tests/test_tools.py::test_every_tab_and_mode_fits_a_small_screen` is a strict `xfail` on Windows until fixed. | Hide or fold a tip / option row in compact mode for these two; check on a real 1366 x 768 laptop | Low |
| LOW-139 | [DONE] 3.42.30: an unlinked stay that went through a standing-only diagram keeps its nights (to the missing diagram's day, or the night after the last standing day when no note follows); one with no standing day is one night as before, and both still count as unlinked; `tests/test_owner_findings.py::test_a_stay_through_a_standing_day_keeps_its_nights`. *(Owner report, after 3.42.27)* A stay that runs through a diagram in which the unit only stands loses its nights when the following working cannot be followed: `nights` is counted for the standing hop, but if the next note is missing (`m is None`) or names a diagram not in the XML (`nxt is None`) the stay is written with `nights=1` and no departure, so the standing days' *Berth* cells are left off the chart. `rstools/berthing/stays.py` `build()` (the next-day loop and the `depart is None or nxt is None` branch) | Keep `min(max(nights, 1), 7)` for the unlinked stay (still counted as unlinked) | Low |
| LOW-140 | [DONE] 3.42.30: `engine._ltp()` (the export with the smallest share of STP diagrams, then the earliest start) names the chart, picks the notes timetable and the output name; `engine._span()` gives the cover's dates from every file; `test_an_ltp_and_stp_chart_is_named_from_the_ltp_export_in_either_order`. *(Owner report, after 3.42.27)* With an LTP + STP chart the cover's timetable name (`auto.timetable_name` is the start month), its dates and the location-notes timetable come from whichever XML was given last (`xmls[-1]`, `starts[-1]`): an STP export starting in February names the chart *February 2027* and applies February's notes, and the order of the files decides it. `rstools/berthing/engine.py` (`first = xmls[-1]` in make and update, `xmls[-1].start/end` for a blank chart, `_location_notes`, `_timetable`) | Take the timetable from the LTP export (lowest `plan_rank`, else the earliest start) and the dates from the whole range the files cover | Low |
| LOW-141 | [DONE] 3.42.30: the loop's variable is `split`, so `turned` stays the parameter; `test_track_map_label_sizes_on_level_and_turned_pages` (fails before the fix on both pages). *(Owner report, after 3.42.27)* `_labels()` reassigns its parameter `turned` inside the loop (the 'two labels side by side' split), and the nested `flush()` reads it for the character size: on a rotated page (`turned=True`, a strip-diagram book) sizes come from heights after the first split, and on a normal page a label flushed for that split gets its size from widths. The size picks the map's title (`size >= 10`). `rstools/trackmap/pdfmap.py` `_labels()` (the `turned = spaced and level ...` line; `flush()`) | Rename the loop's variable (e.g. `split`) and keep the parameter | Low |
| LOW-142 | [DONE] 3.42.30: the fast path takes `t in (b"", b"n")`; `test_a_stats_pack_sheet_of_t_n_cells_reads_numbers`. *(Owner report, after 3.42.27, Repro)* The Stats Pack comparison's fast cell reader tests `t == b""` only, so a number written `t="n"` (openpyxl, LibreOffice) is read as text: `<c r="A3" t="n"><v>5</v></c>` gives `'5'`, without `t` gives `5`. A pack saved again in LibreOffice then compares its figures as text (flag-miles, differences). The slow path already takes `t in (None, b"n")`. `rstools/statspack/compare.py` `_sheet_cells` (fast path) | `t in (b"", b"n")` | Low–Med |
| LOW-143 | [DONE] 3.42.30: `section4._in_window()` takes `start <= s < end` for a one-minute transit and the open test otherwise; `test_a_zero_length_transit_at_a_windows_start_is_a_clash`. *(Owner report, after 3.42.27)* A train whose times at both ends of a possession's section are equal (`lo == hi`: a one-place section, or both ends in the same minute) is not reported when that time is exactly the window's start: `s < w.end + k and e > w.start + k` is false for `s == e == w.start`, though the train is there when the possession begins (at `w.end` it is rightly not reported). `rstools/timetable/section4.py` (the clash test in the check loop) | For `s == e` use `w.start + k <= s < w.end + k`; keep the open test otherwise | Low |
| LOW-144 | [DONE] 3.42.33: strong-yellow strokes are kept aside (`_strong_yellow`, not pastel) and, once the page's tracks and the joined curve pieces are read, `_yellow_lines` adds as a running line each one lying mostly (half or more, measured 6 pt in from its ends) away from them, longest first; `test_a_yellow_line_with_nothing_under_it_is_a_running_line` (fails on 3.42.32): a lone yellow line and a yellow crossover are kept, bars over a blue and over a yellow line and an outline along two lines are not. On the seven real books only LNE 58 (+3 tracks: both lone lines and a crossover) and 59 (+2), Wessex 41 (+1, the 194 pt piece) and Anglia 151 and 159 (+1, +2 short pieces) change; Sussex, Kent, EM and LNW read as in 3.42.32 (the EM book's yellow outline along two lines stays out; 3.42.18 read it as a line). Left: the lower half (about 20 pt) of one diagonal of the Moorgate platform crossover, whose upper half is drawn as track circuit pieces the page already has. *(Found with the owner's real books on Windows, 3.42.32, Repro)* LOW-115's rule (3.42.19: a strong yellow thick stroke is a 'pale' No TCODS bar) drops real running lines in the LNE book, whose Moorgate branch is drawn in yellow: page 58 reads 25 tracks instead of 32 and loses 4 lines (1,450 pt; strokes (246, 225, 17), 4,250 pt in all, 'running' in 3.42.18), page 59 loses 2 (262 pt; (246, 225, 17) and (255, 241, 1)). The track map cannot show or follow a train there. In the other six books every strong-yellow piece the rule removed lies over another line (all old-only tracks still covered within 2 pt), so the rule is right there. `rstools/trackmap/pdfmap.py` `_thick_kind` (the `min(r, g) >= 180 ...` line) and the page-wide `pale` fallback in `read_page_layout` | Decide per line, not per page: keep a strong-yellow line as running where no other track lies under it; a synthetic page with a yellow line alone and one over a grey line; re-check the seven books | Medium |
| LOW-145 | [DONE] 3.42.35: pdfmap.page_title takes a 'Name N' label naming the book itself (the first word of its PDF's name) when no label is 10 pt; kept maps get their titles when loaded. The seven real books: Wessex from 1 to 117 titled pages, the other six unchanged; `tests/test_trackmap.py` (two tests). Was: *(Found with the owner's real books, 3.42.32)* The page title needs a label of 10 pt or more; the Wessex book's titles ('Wessex 73') are 8.9 – 9.6 pt, so 123 of its 124 pages have none and show as 'Page N' (Anglia, EM and LNW have no title on any page, LNE on one). 3.42.29 found 'Wessex 71' on page 73 only through the LOW-141 size bug (11.1 pt there; 9.6 pt measured correctly). Cosmetic: the title names the page in the list and is kept out of the place labels. `rstools/trackmap/pdfmap.py` (the `title = next(...)` line, `lb["size"] >= 10`) | Take the largest 'Name N' label on the page whatever its size, or a size relative to the page's other labels | Low |

## 3. Part B — Proactive UI, UX, Architecture & Capability Upgrades

| ID | Upgrade | User impact | Effort | Implementation notes |
|---|---|---|---|---|
| IMP-01 | [DONE] 3.42.35: gui.py (3,029 lines) is the App class (189) made of mixins that keep every name: gui_shell, gui_saved, gui_dialogs, gui_base (shared attributes, for type checking), stock_tab, stock_berth, stock_book; no-Tk stock_specs, stock_jobs (the work() bodies, _poll a {kind: handler} table) and stock_drop (pure routing). Kept as mixins of App rather than a StockToolsTab frame, so App.running / App.q keep their meaning for the other tabs and tests. No behaviour change: every moved method's AST identical, 16,060 synthetic drops identical on the old and new window, 98 screen captures (every tab, task, theme, the Live pop-out) identical; `tests/test_stock_tab.py`. **Split `cwn_compare/gui.py`** (2,976 lines; `App._build` is 341 lines at 1112-1452; `_poll` is 168 lines at 2779-2946) | Fewer regressions; Stock Tools logic testable without Tk | Large | Six mechanical steps, each covered by `tests/test_ui.py`. (1) `gui_shell.py`: window, DPI, menu, status bar, close. (2) `gui_saved.py`: saved settings mixin. (3) `gui_dialogs.py`: error log, licences, about, shortcuts, updates. (4) `stock_tab.py`: a `StockToolsTab(ttk.Frame)` like the other tabs, ending the double meaning of `App.running`/`App.q`. (5) `stock_jobs.py`: no-Tk job functions holding the `work()` closure bodies, with `_poll` becoming a `{kind: handler}` table. (6) `stock_drop.py`: pure drop routing. Boundaries: jobs import no tkinter; tabs import no engine internals. |
| IMP-02 | [DONE] 3.42.35 (the remaining steps; step 3 was 3.42.18): LiveTab (710 lines) with mixins tab_layout, tab_map, tab_review and tab_base; no-window specs, listing (visible / ticks / progress) and watch (stamps, settled). No behaviour change: ASTs identical, 36,000 list and 3,000 watch cases identical to the old bodies, screen captures identical; `tests/test_live_split.py`. The track map's follow decisions (IMP-30) stay in window.py. **Split `rstools/live/gui_tab.py`** (1,387 lines; `_build` 134-379) | Maintainability; fixes HIGH-07, MED-17, MED-19, LOW-43 by construction | Medium | `live/specs.py` (constants, re-exported), `live/listing.py` (pure `visible()`/`step_target()`), `live/session.py` (`ProgressSession` with identity and snapshot), split the build into mixins, `live/watch.py` (file-watch state machine). Keep `LiveTab` at about 500 lines. |
| IMP-03 | [DONE] 3.42.35: engine.run_task is the one run for the window (_work) and the command line; their differences resolved one way (days the TRENT print lacks: an error in both; a pack with no diagrams: an error in both; the CLI prints the summary). units.py split into units_model, units_report and units_fuel (moved exactly, every name still in units); `tests/test_statspack.py::test_one_run_for_the_window_and_the_command_line`. **Move Stats Pack run orchestration out of `rstools/statspack/gui_tab.py`** (`_work` 1162-1235 duplicates `TrainPlanningTools.py:399-438`, with different empty-day handling) | One behaviour for GUI and CLI; CLAUDE.md compliance | Medium | `engine.run_task(mode, files, opts, …)`, `engine.inspect_inputs()`, `engine.validate()`, shared by the CLI's `_statspack_combinations`. Then split `rstools/statspack/units.py` (`follow_units` 372-551) into follow, reports and fuel modules, with re-exports. |
| IMP-04 | [PART] 3.42.35: one rule for times past midnight (clock.unroll with public times that never move the day; unroll_calls used by the station book, CIF, F3 print readers and the stats pack, whose own copy is gone) and one pick of a day's diagrams (statspack.model.on_day, also the station book's). Found and fixed: a public 23:59 for a train working at 00:00:30 put the rest of the train a day later in the station book, CIF and F3 print readers (no train in the owner's four real XMLs; the stats pack's times identical for all 17,015 of their trains). Still open: one train / leg reader for the three tools; `tests/test_clock.py`. **One Attune train/leg reader.** The loop is copied in `rstools/stationbook.py:147-204`, `rstools/berthing/xmlread.py:60-123` and `rstools/statspack/attune.py:85-155`, and the copies diverge: diagram key (MED-05), untimed legs, empty trains, train keys; plus a second `_unroll` (`rstools/statspack/attune.py:158-171` vs `rstools/clock.py:23-38`) | Consistent results across tools | Large | Add a `read_trains()` to `rstools/attune_xml.py` beside `UnitDiagramParser`, with flags for the documented differences. Move `day_diagrams` (`rstools/stationbook.py:540-550` vs `rstools/statspack/model.py`). |
| IMP-05 | [DONE] 3.42.18 as part of HIGH-07 (`_ticks_for`), without the IMP-02 split. **Progress identity in Live View**: ticks carry `(mode, files)` | Removes the whole class of lost-tick bugs | Small | Part of IMP-02 step 3. |
| IMP-06 | [DONE] 3.42.34: one tokenizer (`split_code`) and both meanings of 'X' as named functions (`days_of_code`: Monday to Saturday; `code_within` / `code_in_cover`: the CWN's own days) in `rstools/days.py`, used by `cwn_compare.model`, `cwn_compare.days`, `reorder`, `rstools.others` and `timetable.compare` (which now reads 'Tu' / 'Sa' like the others; otherwise identical over 14,563 codes and every pair of day sets); `tests/test_days.py`. **One day-code module.** There are five tokenisers or code builders: `cwn_compare/model.py:70-72,127-135`, `rstools/days.py:12-35`, `rstools/timetable/compare.py:37-67`, `cwn_compare/reorder.py:95-106,185-186`, `rstools/others.py:180-193`. Mon–Fri in a 7-day CWN gives `SSuX` from one and `MTWThFO` from another | Consistent day codes; fixes LOW-67 | Medium | Keep the two documented X meanings (relative to the CWN's days vs Mon–Sat) as named functions over one tokenizer in `rstools/days.py`. |
| IMP-07 | [DONE] 3.42.34: every time reader in `rstools/clock.py`, one per source with its rules side by side (`xml_secs`, `cif_secs`, `print_secs`, `plain_hhmm`, `plain_secs`, `cell_hhmm`, `typed_secs`); the old names read through them (identical over 15,477 inputs); `tests/test_clock.py`. **One time parser** in `rstools/clock.py`, replacing `rstools/timetable/parse.py` `norm_time`, `rstools/timetable/trainlist.py`, `rstools/timetable/prints.py`, `rstools/timetable/attune_print.py`, and the cif/attune `_secs` | Fewer inconsistencies (e.g. LOW-03, LOW-04) | Medium | — |
| IMP-08 | [DONE] 3.42.31: `cell_text` and `MARKER` live in `rstools/cells.py` (`cwn_compare.model` re-exports them; `reorder.py` uses the one `MARKER`), so `rstools/xlsave.py` no longer imports `cwn_compare`; `test_rstools_workbook_helpers_do_not_import_cwn_compare`. **Reverse a layering violation**: `rstools/xlsave.py:172` imports `cwn_compare.model.cell_text` | Clean dependency direction | Small | Move `cell_text` and `MARKER` (duplicated at `cwn_compare/reorder.py:118`) to `rstools/cells.py`. |
| IMP-09 | [DONE] 3.42.34: the 14 private engine functions Live View used have public names (`baseline_model`, `compare_pair`, `train_ident`, `plan_of`, `keyed_rows`, `key_columns`, `norm_value`, `show_value`, `plan_info`, `tables_by_key`, `unit_report_list`, `seats_list`); `tests/test_live.py::test_live_view_uses_only_public_engine_functions` (AST). **Public engine entry points for Live View.** `rstools/live/adapters.py` imports 12 private `_x` functions from the engines | Refactors can't silently break Live | Medium | Expose `baseline`, `compare_pair`, `tables_by_key`, `unit_report_list`, `seats_list`, etc. |
| IMP-10 | [DONE] 3.42.18: `tests/test_live.py::test_every_comparison_task_has_a_live_view_task`; batch is listed as by design (README). **Live parity guard**: a test mapping every comparison task in each tab to a `MODE_GROUPS` key or an allow-list | Stops parity drift (MED-15/16) | Small | Today only Stock "batch" (two folders) lacks a Live mode; document it as by design or add a folder-pair picker. |
| IMP-11 | [PART] 3.42.25: once the running exe is signed, the updater refuses an unsigned download (`updater.running_exe_signed`, `test_a_signed_copy_accepts_only_signed_updates`). Signing the releases needs a certificate (an owner action); a pinned signer stays open. **Update authenticity.** The SHA-256 comes from the same GitHub API response, and unsigned exes are accepted (`rstools/updater.py:244-259`) | Account or repo compromise would otherwise mean code on every PC | Medium | Sign releases (Authenticode, or minisign with a pinned key); refuse "none" once signing is in place. |
| IMP-12 | **Console-capable CLI** (see HIGH-08) | Usable scripting | Medium | Either `AttachConsole`, or a `TrainPlanningTools-cli.exe` twin sharing the PYZ. |
| IMP-13 | [DONE] 3.42.24: every command imports its engine only after its arguments are checked (`STATSPACK_OUTPUTS` mirrors `engine.OUTPUTS`, checked by a test). `tests/test_cli.py::test_help_loads_no_engine`, `test_statspack_output_choices_match_the_engine`. **Faster CLI start**: parse arguments before importing engines (`TrainPlanningTools.py:56-57,288-291`) | Instant `--help` and flag errors | Small | Lazy imports after `parse_args`. |
| IMP-14 | [DONE] 3.42.34: `csvfile.raw` is the one encoding fallback and size check (under `csvfile.read`); the corridor groups, depot list and track map names use it (a guarded value comes back as written, a spaced heading is matched, a groups file csv cannot read gives the built-in groups); the train list reader keeps its own (input files, UTF-16 too); `tests/test_hostile.py::test_every_settings_list_is_read_by_one_reader`. **One settings-CSV module** (reader and writer). There are five fallback-encoding loops (`rstools/statspack/fleet.py:58-73`, `rstools/statspack/stabling.py:38-53`, `rstools/statspack/units.py:48-57,149-161`, `rstools/statspack/seats.py:200-213`), plus `rstools/table_editor.py` / `rstools/berthing/mapping.py` / `rstools/berthing/sets.py` | Fixes MED-07 and MED-12 once | Small | `rstools.fsutil.read_settings_csv(path, limit_name)` / `write_settings_csv()`. |
| IMP-15 | [PART] 3.42.27: tooltips show on keyboard focus (not after a click), and the berthing locations dialog is modal (`grab_set`, retried until it is shown); `test_tooltips_show_for_the_keyboard_not_after_a_click`, `test_the_locations_dialog_is_modal`. Still open: focusable caption labels, a state mark in Live detail rows (the first cell is read by the code and tests, so it needs its own column), '(too long)' and Esc to close in the track map (Esc already cancels a pick). **Keyboard and accessibility pass** | Accessibility; power users | Medium | Show tooltips on `<FocusIn>` (`rstools/widgets.py:129-132`); make caption labels focusable (`rstools/theme.py:903-921`); add a state glyph column (`~ + - !`) to Live detail rows (colour is the only cue today); add "(too long)" to over-length trains in the track map; Esc in the track map; `grab_set()` on modal dialogs (`rstools/berthing/locations_dialog.py`). |
| IMP-16 | [PART] 3.42.27: the Live pop-out's default and minimum sizes and the track map's opening and minimum sizes go through `theme.px` (with LOW-52); `cwn_compare/gui.py` paddings and the Stats Pack wraplengths still fixed. **DPI-safe sizes**: route pixel paddings and minsizes through `theme.px` | Clean layout at 125–200% | Small | `cwn_compare/gui.py:1136,1167`; `rstools/statspack/gui_tab.py:122-123` and its wraplengths; `rstools/live/popout.py:24,113`; `rstools/trackmap/window.py:67-68,636-639`. |
| IMP-17 | [DONE] 3.42.35: <Configure> debounced (50 ms); the side list written only when it changes; '01:10 +1' past midnight (engine.clock_day, map and route pane); the PDF opened once in _read_all; the duplicate-line check through a grid (_SameLines); the lengths file through _read_capped (_LOADED was bounded in 3.42.19). The seven real books: every page's layout identical, read 10-40% faster; `tests/test_trackmap.py` (three tests). **Track map rendering** | Smoother play and drag | Medium | Debounce `<Configure>` (`rstools/trackmap/window.py:197`); update the side list only when the train set changes; open the PDF once in `_read_all` (`rstools/trackmap/pdfmap.py:476-487`); bucket the O(n²) dedupe (`rstools/trackmap/pdfmap.py:355-403`); LRU-bound `_LOADED` (`rstools/trackmap/pdfmap.py:547`); size-check `rstools/trackmap/lengths.py:216-225`; show "01:00 +1" past midnight (`rstools/trackmap/engine.py:281-284`). |
| IMP-18 | [PART] 3.42.35: base._Index for build_base (1,500 x 2,800: 0.24 s, was 1.39 s; identical in 60 random cases), other operators' rows inserted a block at a time and their ends worked out once (identical workbooks), follow_units indexed by fleet with each place pair worked out once (identical in 40 random weeks), Section 4 sniffing reads page 1 from the file. Left open: one PDFium pool across files (MED-08 lifecycle), the workings read once (no cheap workbook copy), the berthing chart's other XML read once (IMP-04's reader); four tests. **Faster engines** | Large files | Medium | Insert other operators' rows in one rebuild, not one `insert_rows` per row (`cwn_compare/other_trains.py:303-310`); don't load the workbook twice (`cwn_compare/workings_berthing.py:544-574`); compute `ends` once (`cwn_compare/other_trains.py:109,113`); index base trains (`rstools/timetable/base.py` build_base: 1,500×2,800 trains took 4.7 s); reuse one PDFium pool (`rstools/timetable/prints.py:294-325`); sniff page 1 without loading the whole PDF (`rstools/timetable/sniff.py`); index the `follow_units` inference (`rstools/statspack/units.py:452-489`); parse the other operators' XML once (`rstools/berthing/others.py:24`). |
| IMP-19 | [DONE] 3.42.35: filecache keeps at most 8 results and only as many as come from 1 GB of files (WEIGHT, the newest always kept); `tests/test_hardening.py::test_the_file_cache_is_bounded_by_the_size_of_its_files`. **Memory-weighted file cache** (`rstools/filecache.py:12`: 8 entries of 400 MB XMLs can hold several GB) | Avoids memory blow-ups on long sessions | Small | Weight entries by file size. |
| IMP-20 | [DONE] 3.42.35 (owner decision): the VL23 / 11 / 05 layouts are recognised and refused by name, no longer read; their row reader, name conversion, TLGN next / previous links and the 4-character headcode matching (about 190 lines) are gone. Synthetic stats packs identical to the last of 2,006,166 cells; the statspack tests rewritten for refusal. **Remove unreachable TRENT layouts** (VL23/11/05: about 250 lines across `rstools/statspack/trent.py`, `rstools/statspack/model.py`, `rstools/statspack/units.py`, `rstools/statspack/engine.py:135-136`, plus tests at `tests/test_statspack.py:794-839`) | Debloat | Medium | Or re-enable them; decide first. |
| IMP-21 | [DONE] 3.42.34: `colour_name` (options), `theme.rgb`, the berthing sheet name through `sheet_title`, one `Result`, Section 4 `_date`, `s4lines.blocked_direction` (a reversible line is both directions in the line check too), `section4.natural_key` (12A and 12B no longer sort as equal), `_split_older_newer`, `print_setup` (timetable comparison, station book), `fsutil.split_paths`; `cwn_compare/xlsxfix.py` retired. Kept on purpose: the `plain_text` passes after `clean_cell` (CLAUDE.md asks for both); `tests/test_shared_helpers.py`. **Small duplicate clean-ups** | Less to maintain | Small | `_colour_word`/`_colour_name` (`cwn_compare/engine.py:94-97`, `cwn_compare/gui.py:2695-2698`); two `Result` types (`cwn_compare/other_trains.py:37-42`, `rstools/berthing/engine.py:27-31`); retire the `cwn_compare/xlsxfix.py` shim (7 internal imports); `_rgb` in `rstools/icons.py` and `rstools/theme.py`; `sheet_name` in `rstools/berthing/auto.py` vs `fsutil.sheet_title`; Section 4 date helpers (`rstools/timetable/section4.py:753-775`); blocked-direction logic twice (`rstools/timetable/section4.py:90-97` vs `rstools/timetable/s4lines.py:40-45`); `_num_key` ×2; drop-split blocks in `rstools/timetable/gui_tab.py:297-342`; page set-up (`rstools/timetable/output.py:175-181` vs `rstools/timetable/xlstyle.py:82-92`); redundant `plain_text` passes (`rstools/stationbook.py:646`, `rstools/berthing/writer.py`); `gui_tab._split` vs `engine.split_paths` (Stats Pack). |
| IMP-22 | [DONE] 3.42.34: `rstools.berthing.engine.default_name` and `default_stem` in `workings_berthing`, `other_trains` and `reorder`, used by the engines and the window's hint; found and fixed: the hint for an LTP + STP chart left out ' STP'; `tests/test_shared_helpers.py`. **One output-naming function** so GUI hints match the real names (`cwn_compare/gui.py:2028-2077` vs `cwn_compare/workings_berthing.py:596`, `cwn_compare/other_trains.py:269-270`, `cwn_compare/reorder.py`) | Hints can't drift | Small | `rstools.naming.default_output_name(mode, files, opts)`. |
| IMP-23 | [DONE] 3.42.35: run_batch takes progress(); helpers send their pair's progress on a queue and the batch waits at most 0.25 s at a time; Stop (progress raising Cancelled) ends the pairs being compared at once and keeps those done ('batch_stopped'); `tests/test_tools.py::test_batch_reports_progress_and_stops_inside_a_pair`, `test_a_stopped_batch_says_what_was_kept`. **Batch progress and Stop inside a pair** (`cwn_compare/batch.py:194-196`; Stop is checked only between pairs) | Responsive long batches | Medium | Forward progress from `_one` through a Manager queue. |
| IMP-24 | [DONE] 3.42.24: `allow_abbrev=False` for every command (`_parser`); other names `stationbook --title-operator` and `--others`, `berthing --chart-operator`, `--others` for `section4` / `timetable --other-vpt`; the old names still work and the README lists both. `tests/test_cli.py::test_other_names_of_the_operator_and_others_options`, `test_option_mistakes_are_usage_errors`. **CLI consistency**: aliases for `--operator` (title in stationbook, chart type in berthing) and for `--other`/`--others`/`--other-vpt`/`--merge`/`--merge-xml`; `allow_abbrev=False` | Less confusion | Medium | Deprecate gradually. |
| IMP-25 | [DONE] 3.42.27: notices stack above the ones still showing; a queue handler that fails says so (once a minute at most) with where error.log is; `test_notices_stack_instead_of_covering_each_other`, `test_a_failing_queue_handler_is_said_once_a_minute`. **Notices**: offset stacked notices (`rstools/notify.py:70-72`); show "Something went wrong — see error.log" when a QueuePump handler fails (`rstools/widgets.py:282-292`) | Visible failures | Small | — |
| IMP-26 | [DONE] 3.42.25: `--require-hashes` for every install (hashes from `packaging/pins.py hash`; `pins.py select` installs part of the file); a `lowest` job runs the tests with `requirements.txt`'s minimums and `build` needs it; Dependabot groups minor and patch updates; CodeQL runs on pushes to `main` only (and pull requests, weekly). **Supply chain**: `--require-hashes` for `packaging/build-requirements.txt`, a CI job installing the lowest versions in `requirements.txt`, Dependabot grouping, CodeQL on push to `main` only | Reproducible, tamper-evident builds | Medium | — |
| IMP-27 | [DONE] 3.42.29 and 3.42.35: the walkthroughs (32 sections) are rstools/guide.py, shown by guide_window (Help > User guide, F1 at the tab's chapter, a Find box); the README keeps the setup, the command line and the version history, each moved heading a pointer (143 KB to 44 KB); `tests/test_hygiene.py::test_the_readme_points_to_the_guide_in_the_app`, `tests/test_ui.py::test_f1_opens_the_guide_of_the_tab_shown`. Was: 3.42.29: the version history keeps ten versions (README 160 KB to 146 KB) and links the CHANGELOG by its full address (LOW-84); moving the UI walkthroughs into in-app help is left for Batch 12. **README slimming** (still about 132 KB; e.g. the Track map prose at `README.md:460-487`) | Easier to read | Medium | Keep setup, the CLI reference and the version history; move UI walkthroughs into `rstools/help_text.py` and in-app help; link the CHANGELOG with absolute URLs (LOW-84). |
| IMP-28 | [DONE] 3.42.29 (owner decision): an exe on a network share keeps `TrainPlanningTools-data` in the local Downloads folder (`%LOCALAPPDATA%` when Downloads is on a share too); the README says so; `tests/test_hygiene.py::test_exe_on_a_share_keeps_its_data_in_downloads`. **Portable data on a share**: `rstools/branding.py` puts `TrainPlanningTools-data` (error log with paths, settings, token blob) beside an exe run from a network share | Privacy | Small | Prefer `%LOCALAPPDATA%` when the exe folder is a network path. **Owner decision.** |
| IMP-29 | [DONE] 3.42.29, differently: the helpers stay where they are, and `tests/test_release.py::test_every_smoke_fixture_command_runs` runs every fixture command of the workflow and `build_windows.bat` (against the real `tests` folder) and checks the files they make, so a renamed helper fails the test job, naming the command, before the exe is built. **Move the smoke-test fixture helpers into `tests/fixtures_lib.py`.** CI and `build_windows.bat` import whole test modules, so renaming a test helper breaks the release build | Robust release builds | Small | Keep re-exports. |

| IMP-30 | [PART] 3.42.19: the follow day and time choice is `route.follow_when` (with LOW-119); `_extra`, `_elsewhere`, `_ghost_trains`, `_runs` and the coverage counts are still in `window.py`: left open after Batch 12 (3.42.35's IMP-02 split the Live tab, not the track map window). **Move the track-map follow and compare decisions out of `rstools/trackmap/window.py`** (1,638 lines) into `rstools/trackmap/route.py` / `rstools/trackmap/engine.py` as a `FollowSession`. Candidates: the day/time choice in `follow()`, `_extra`, `_elsewhere`'s platform folding (duplicates `scene._base_plat`), `_ghost_trains`, `_runs` and the coverage counts | Testable without Tk; fixes LOW-119 in one place; CLAUDE.md logic rule | Medium | Same mixin approach as IMP-02. |
| IMP-31 | [DONE] 3.42.34: a 'GTR Brand' column in the fleet data (filled from the built-in table, users' copies upgraded); the track map takes a type's brand from it first, then the built-in table, depot and TOC code as before; `tests/test_route.py::test_a_unit_types_brand_comes_from_the_fleet_data`. Was: Deferred to Batch 11: the fleet CSV's operator column holds TOC codes (SNGX, TLGN), not the four GTR brands, so this needs a new column and an upgrade of users' copies. Move the GTR fleet/depot → operator tables out of code (`rstools/trackmap/operators.py:14-17`) into the fleet settings CSV, whose operator column already exists | New operators and units without a release | Small | — |
| IMP-32 | [DONE] 3.42.19: `errorlog.note_once` logs each help failure once a session (operators, TIPLOC list, TPR check, a train not placed); the mapnames one went with LOW-121; `tests/test_trackmap.py::test_help_failures_are_logged_once`. Log the new silent excepts: `rstools/trackmap/mapnames.py:65-66`, `rstools/trackmap/operators.py:45`, `rstools/trackmap/route.py:237`, `rstools/trackmap/window.py:1351`, `rstools/trackmap/engine.py:489` | Failures can be diagnosed | Small | `errorlog.write`. |
| IMP-33 | [DONE] 3.42.19: `TRACKMAP_MAX_BYTES` (2 GB, Settings > File limits, README) and a capped unpacked read in `_read_capped`; `tests/test_trackmap.py::test_kept_map_format_is_read_from_its_note_and_few_maps_stay_in_memory`. A `TRACKMAP_MAX_BYTES` limit in `rstools/limits.py`, with a capped decompressed read of kept maps (`rstools/trackmap/pdfmap.py:717` checks only the compressed size against `PDF_MAX_BYTES`) | Hostile-input hygiene | Small | — |
| IMP-34 | [DONE] 3.42.19: A* bounded by the existing cut-off, and `_paths` capped at `PATHS_KEPT`; `tests/test_trackmap.py::test_track_network_skips_bad_points_and_keeps_its_page`. `TrackGraph._search` (`rstools/trackmap/running.py`): A* with the existing cut-off as its bound, and a capped `_paths` cache | Smoother following on big pages | Small | — |
| IMP-35 | [DONE] 3.42.19: the window asks before reading older maps again (`engine.can_refresh`); the `clean_cell as plain_text` alias is gone; `tests/test_trackmap.py::test_the_window_asks_before_reading_older_maps_again`. Ask before re-reading outdated maps on window open (`rstools/trackmap/engine.py:452-467`), or do it only after an upgrade; rename `clean_cell as plain_text` (`rstools/trackmap/route.py:329`) | No surprise CPU or helper use (MED-08); clarity | Small | — |
| IMP-36 | [DONE] 3.42.19 (part): debounce (LOW-127), one menu per widget (LOW-131), `live_route_live` saved at once. Not done: train-list items have no timing points, so `LiveItem.versions` cannot draw them. Debounce the route-pane lookup, keep one `tk.Menu` per widget, give `LiveItem.versions` to the train-list adapter (`rstools/live/adapters.py:401-410`), and persist `live_route_live` at once (`rstools/live/routepane.py:423`) | Fewer "Choose the two XMLs" prompts; lower CPU | Small | Pairs with LOW-127, LOW-131. |

## 4. Part C — Missing Tests & Hostile Edge-Case Fixtures

Every fixture is synthetic and built inside `tmp_path`; nothing real is committed. "Closes" names the Part A item each test guards.

### 4.1 Corrupt, hostile and locked inputs
| ID | Test | Fixture and assertion | Closes |
|---|---|---|---|
| TEST-01 | [DONE] `tests/test_robustness.py::test_office_parts_with_declarations_are_refused` (main part and a second part, every zip reader). `test_office_part_with_doctype_in_a_valid_package_is_refused` | Build a valid xlsx/docx/xlsb/chart/pack/train list, then prepend `<!DOCTYPE x [<!ENTITY e "boom">]>` to one part. Assert the reader's own error with "declaration" and no expansion; drop the docx exemption. | MED-27, LOW-34, LOW-61 |
| TEST-02 | [DONE] `tests/test_hostile.py::test_utf16_attune_xml_files_are_read` (already read correctly; now covered). `test_utf16_attune_xml_files_are_read` | Re-encode `test_stationbook.write_xml` as UTF-16 LE/BE, with and without BOM. `read_plan`, `parse_attune_xml` and `read_xml` must return the same trains as the UTF-8 file. | IMP-04 |
| TEST-03 | [DONE] `tests/test_hostile.py`. `test_docx_and_list_zip_bombs_refused` | 600 KB of zeros as `word/document.xml`, with the limits scaled down; plus a 100k-entry zip, an encrypted entry, and a ratio exactly at the limit. | LOW-29 |
| TEST-04 | [DONE] `tests/test_hostile.py`. `test_settings_csv_with_extra_and_short_fields` | `A,B\n1,2,3\n`, a short row, cp1252, a BOM; for `table_editor.read_csv` and `mapping.load`. | MED-07 |
| TEST-05 | [PART] `xlwt` is not available to write a CWN-shaped `.xls`; covered in pieces by `tests/test_robustness.py::test_xls_workbook_is_read_with_values_and_formatting` (`data_type == "s"` on load) and `tests/test_compare.py::test_copied_text_never_becomes_a_formula` (no `<f>` in the output). `test_xls_formula_text_never_becomes_a_formula_end_to_end` | Compare `tests/fixtures/synthetic_cwn.xls` against a copy; assert no `<f>` and `data_type == "s"`. | MED-27 |
| TEST-06 | [PART] the CSV part in `tests/test_hostile.py` (MED-12); the injection into every input and every writer is still open. `test_formula_like_text_in_every_input_stays_text` | Inject `= + - @` strings into Attune names and ids, TRENT, CIF, VPT, F3, train lists and TPR text; run every writer, including those missing from test_outputs (workings-berthing, other-trains, berthing generate/blank/round, seats, mileage, unit pdf/docx, coverage). Also CSV round trips. | MED-12 |
| TEST-07 | [DONE] `tests/test_hostile.py::test_locked_output_is_reported_plainly` (four engines, `move_new` raising `PermissionError`; no Windows-only `msvcrt.locking` variant) and the `is_comparison_output` / unknown-extension tests. `test_locked_output_is_reported_plainly` | Monkeypatch `os.replace` to raise `PermissionError(13)` for each engine. Assert an "open in Excel" message, no temp file, and the target unchanged; add a Windows-only `msvcrt.locking` variant. Include `is_comparison_output` on a locked file. | MED-11, LOW-01 |
| TEST-08 | [DONE] `tests/test_hostile.py` (no encrypted PDF). `test_corrupt_pdfs` | `%PDF` plus junk, zero pages, encrypted, and more than `PDF_MAX_PAGES` for track maps and TPRs (limit lowered through `limits.json`). | MED-31 |
| TEST-09 | [DONE] `tests/test_hostile.py`. `test_damaged_meta_and_rule_sets` | `rounds=[{}]`, `changes=[1]`, rule set `[]` / `{"possessions":[1]}`, a gzip bomb, a malformed Live progress file. | LOW-08, LOW-31, LOW-44 |
| TEST-10 | [DONE] `tests/test_hostile.py`. `test_parse_limit_hostile_values` | `inf`, `nan`, `1e400`, `0.0000001`, `-1`, `1,024`. | LOW-19 |

### 4.2 Domain logic regressions
| ID | Test | Assertion | Closes |
|---|---|---|---|
| TEST-11 | [DONE] `tests/test_others.py::test_cif_public_time_0000_means_no_public_time`. CIF with `0000` public times on LO/LI/LT | Times monotonic within one day; `passenger` False | HIGH-01 |
| TEST-12 | [DONE] `tests/test_timetable.py::test_document_text_keeps_half_minutes_times_and_number_boundaries`. `same_text` / `DocItem.changes` table | "2" vs "2½", "½" vs "", "1 2" vs "12", "23.30-06.00" vs "23.45-06.00", "2030-0600" vs "2045-0600" all differ; a TPR cell "3" → "3½" is CHANGED | HIGH-02, HIGH-03, MED-02 |
| TEST-13 | [DONE] `tests/test_timetable.py::test_section4_yearless_remark_dates_and_times_in_remarks`. `s4remarks._date_outcome` with a December-start train and a January-only range; "Not before 23.30" | Clash stands / CHECK | HIGH-04, LOW-68 |
| TEST-14 | [DONE] `tests/test_timetable.py::test_section4_window_over_48_hours_is_read`. `parse_windows("0100 Sat to 0500 Mon")` | One window of about 52 h | MED-03 |
| TEST-15 | [DONE] `tests/test_statspack.py::test_wash_gap_counts_stabled_days_before_a_wash_day`. `wash_gap` with stabled days before a wash day | 4 | HIGH-05 |
| TEST-16 | [DONE] `tests/test_workings.py::test_a_new_round_keeps_earlier_changes_when_the_dated_tabs_are_renamed`. Cumulative run with renamed dated workings tabs | `carried > 0` | HIGH-06 |
| TEST-17 | [DONE] 3.42.15–17: GN print vs timetable (`test_great_northern_trains_are_in_scope_and_all_out_of_scope_warns`), ThO tab names and a repeated headcode (3.42.16); a blank/`Sdg` berth platform, a `BI7` diagram id and a TLGN chart with notes off (3.42.17, the MED-04/05/06 tests above). Berth departure with a blank or `Sdg` platform; GN print vs GN timetable; a `ThO` pack round trip; a repeated headcode in Calling Pattern; an export with a `BI7` diagram id; a TLGN chart with notes off, read back | No crash; differences found; all tabs recognised; counts match Service Miles; links resolve; TIPLOCs kept | MED-04, MED-01, MED-13, MED-14, MED-05, MED-06 |
| TEST-18 | [DONE] `tests/test_compare.py::test_a_round_on_all_days_after_a_day_filtered_round_finds_no_false_new_trains`. Day-filtered round followed by an unfiltered round | No spurious "New train" (after the owner decides) | MED-10 |

### 4.3 Frozen-path and packaging resolution
| ID | Test | Assertion |
|---|---|---|
| TEST-19 | [DONE] 3.42.35: `tests/test_release.py::test_bundled_assets_resolve_when_frozen` (runs the spec's own _app_data; 11 module data paths; a planted unshipped path fails it). `test_bundled_assets_resolve_when_frozen` | With `sys.frozen=True` and `sys._MEIPASS` set to a temporary copy laid out the way the spec's `_app_data` lays it out, reload `cwn_compare.gui`; every `DEFAULT_*`/`BUILT_IN_*` path, `rstools/timetable/template.xlsx`, `rstools/timetable/tiplocs.csv` and the logos must exist. Also assert the spec walk covers each such path. |
| TEST-20 | [DONE] 3.42.20 (LOW-110; LOW-97's Dependabot side done in 3.42.25). `test_requirements_ranges_match_build_pins`, `test_readme_python_version`, `test_requires_python` | Each pin satisfies its `requirements.txt` range; README and pyproject say 3.14. Closes LOW-97, LOW-110. |
| TEST-21 | [DONE] `tests/test_release.py::test_smoke_lists_match` (fails on the old `build_windows.bat`). `test_smoke_lists_match` | The set of exe runs in the workflow equals that in `build_windows.bat`. Closes LOW-80. |
| TEST-22 | [DONE] 3.42.25: `tests/test_supply_chain.py` (the steps are run where they can be: release notes, the release tag, promote on a local repository). Workflow hygiene | Every `uses:` is a 40-hex SHA; every pwsh step calling python or pyinstaller sets `$PSNativeCommandUseErrorActionPreference`; the tag-push path checks the version; the release-notes regex never includes "Earlier versions". Closes MED-24, MED-23, LOW-79, LOW-88. |
| TEST-23 | [DONE] `tests/test_cli.py` (46 tests, 31 fail on the old CLI). CLI contract | `statspack --old-xml` without `--old-trent` exits 2 before any read; every flag refusal exits 2 with its message; a monkeypatched `RuntimeError` writes `error.log`; a UNC `--out` is refused for every subcommand. Closes MED-22, LOW-81, LOW-82. |

### 4.4 Multi-monitor, DPI and window clamping
| ID | Test | Assertion |
|---|---|---|
| TEST-24 | [DONE] 3.42.27: `tests/test_polish.py::test_a_saved_pop_out_is_fitted_to_its_monitor`. `fit_geometry` clamps a saved 3840×2000 pop-out onto a 1920×1080 monitor, and onto a monitor that has been removed | Window fully visible (LOW-52) |
| TEST-25 | [DONE] 3.42.27: the small-screen test fakes 1366 x 768 at 96 dpi (Batch 0) and runs on Windows again (LOW-138); `test_the_track_map_window_fits_a_small_laptop` checks the track map at 100% and 150%. Fake `winfo_screenwidth/height` = 1366×768 at 96 dpi and 144 dpi | The small-screen layout test runs everywhere (MED-30); the track map's initial geometry fits |

### 4.5 Cancellation, re-entrancy and lifecycle
| ID | Test | Assertion |
|---|---|---|
| TEST-26 | [DONE] `tests/test_lifecycle.py` (Stats Pack through `compare_plans`; a stop at every progress step). `test_cancel_mid_run_leaves_no_output_or_temp` (cwn engine, Stats Pack `write_pack`, timetable `run`, berthing generate) | The callback raises `Cancelled` on its 2nd call; the output folder holds only the inputs, with no `~tpt*.tmp` |
| TEST-27 | [DONE] `tests/test_lifecycle.py`. `test_isolate_run_reports_crash_and_hang` / `test_pools_stop_all_kills_helpers` | `os._exit(3)` gives ReaderCrashed; a timeout gives ReaderCrashed; ValueError propagates; after `stop_all()` no helper is alive (MED-08) |
| TEST-28 | [DONE] `tests/test_lifecycle.py`. `test_updated_cwn_error_returns_without_waiting_for_original` | A slow fake `load_model`; the error arrives in under 1 s (MED-08) |
| TEST-29 | [DONE] `tests/test_lifecycle.py`. `test_run_twice_while_running_is_ignored`; `test_drop_while_running_keeps_task` | One output; task name unchanged (LOW-05) |
| TEST-30 | [DONE] both tests in `tests/test_live.py`. `test_live_load_progress_during_slow_run_keeps_previous_autosave`; `test_task_change_within_debounce` | The previous autosave file is byte-identical (HIGH-07, MED-19) |
| TEST-31 | [DONE] `tests/test_lifecycle.py::test_closing_the_live_popout_mid_load`, `test_closing_the_app_mid_live_load_drops_the_result`; the track map part is `tests/test_trackmap.py::test_trackmap_playback_and_midnight` (3.42.19). `test_closing_the_live_popout_mid_load`; `test_trackmap_close_with_pending_after` | No TclError on stderr; the result is dropped (LOW-49) |
| TEST-32 | [DONE] `tests/test_live.py::test_live_step_in_check_by_eye_mode`. `test_live_step_in_check_by_eye_mode` | Next/Prev visit PAIRED and SAME rows (MED-17) |

### 4.6 Output-file invariants
| ID | Test | Assertion |
|---|---|---|
| TEST-33 | [DONE] 3.42.35: `tests/test_outputs.py` (every_output run twice into one folder). `test_every_writer_never_overwrites_an_existing_output` | Pre-create every default output name with `b"sentinel"`; the sentinel is unchanged and the result is named "… (2)". Include Live export (LOW-50). |
| TEST-34 | [DONE] 3.42.35: `tests/test_outputs.py` (each run a fresh data folder: a first stats pack run rightly lists the stabling places it adds to the settings; the hash-seed check runs both sides in fresh processes, as state earlier tests leave in the test process differed once). `test_outputs_are_deterministic` | Run each engine twice, and once with `PYTHONHASHSEED=1` through a subprocess; cell values are identical (ignoring date stamps). |
| TEST-35 | [DONE] 3.42.35: `tests/test_outputs.py` (CWN headcodes, platforms, '0510', a put-back time; stats pack miles and departure formats). `test_output_cell_types` | Headcode, platform and diagram columns are `str` ("0510" stays "0510"); miles and counts are numeric; times use the expected number format (LOW-02). |
| TEST-36 | [DONE] `tests/test_live.py::test_live_parity_counts` (`sp_plans`, narrowed days and fleets, mileage flag). `test_live_parity_counts` | For `sp_plans`, `sp_packs`, `print_tt`, `list_tt` (not yet run through `compute()`) and for narrowed Stats options, the number of non-same Live items equals the report's difference count (MED-15, MED-16, IMP-10). |
| TEST-37 | [DONE] `tests/test_hostile.py`. `test_exports_survive_surrogates_and_control_chars` | `\ud800`, `\x0b`, `\x0c`, `\ufffe` and a 1 MB cell in docx, PDF and xlsx exports (LOW-16, LOW-66). |

### 4.7 Suite infrastructure
| ID | Change |
|---|---|
| TEST-38 | [DONE] 3.42.20: `tests/conftest.py`, `tests/test_harness.py`. `tests/conftest.py`: autouse network block (MED-25); a function-scoped data folder; patch `downloads_dir`, HOME and USERPROFILE; reset `filecache`, `limits`, `branding._chosen` and theme globals; shared `tk_root`/`app` fixtures that skip cleanly and close with `_on_close()` (MED-26, MED-28, LOW-108). |
| TEST-39 | [DONE] 3.42.20: `tmp_path` everywhere, `tempfile.tempdir` redirected, `pytest-randomly==3.16.0` in the build pins. Replace all `tempfile.mkdtemp()` with `tmp_path` (MED-29); add `pytest-randomly` to CI. |
| TEST-40 | [DONE] `tests/test_hostile.py::test_readers_use_the_guards` (checked against a planted file breaking each rule). `test_readers_use_the_guards` (AST): `load_workbook`/`ZipFile` appear only in modules that call `check_office_file`/`check_zip`; `ET.fromstring`/`ET.parse`/`iterparse` only in `rstools/safexml.py`; no numeric size literal beside `getsize` outside `rstools/limits.py`. |
| TEST-41 | [DONE] 3.42.29 (with more formats). Extend the `.gitignore` sample list: `x.cif.gz`, `deep/progress.json`, `a.xls`, `b.XLSB`, `c.doc` (LOW-96, LOW-112). |

### 4.8 Added for 3.42.6 – 3.42.14
| ID | Test | Assertion |
|---|---|---|
| TEST-42 | [DONE] 3.42.19: all four in `tests/test_trackmap.py`. `test_join_pieces_speed`, `test_snap_ends_keeps_parallel_siding`, `test_drop_boxes_keeps_siding_loop`, `test_thick_kind_yellow` | 1,000 pieces × 300 lines in under 1 s; a siding 4 pt beside a running line keeps its ends while a crossover 3 pt short still joins; a 100×40 pt loop is kept and a 10×8 pt box dropped; (255,242,0) is not "running" (MED-33, LOW-113 … LOW-115) |
| TEST-43 | [PART] 3.42.19: `test_refresh_outdated_carries_on_and_remembers_failures` (LOW-118). The `PDF_MAX_PAGES` part goes with MED-31 (Batch 6). `test_trackmap_pdf_limits_and_folder` | A PDF over `PDF_MAX_PAGES` is refused before any page or `is_tpr` read; the PDF's folder is unchanged after an import; `refresh_outdated` carries on after an `OSError` and doesn't re-read an unchanged failing PDF (MED-31, LOW-118) |
| TEST-44 | [DONE] 3.42.19: `tests/test_trackmap.py::test_mapnames_user_rows`. `test_mapnames_user_rows` | A deleted or `-` built-in row stays off; an unquoted comma in Notes survives; cp1252 and BOM copies keep their rows; `{"matches": 5}` and `[1,2]` give no matches (LOW-120 … LOW-122) |
| TEST-45 | [DONE] 3.42.19: `tests/test_trackmap.py::test_trackmap_playback_and_midnight` with `test_track_network_skips_bad_points_and_keeps_its_page` and `tests/test_route.py::test_following_a_train_just_after_midnight_shows_the_night_before`. `test_trackmap_playback_and_midnight` | Pause+Play within 100 ms keeps 10 ticks/s; following a 23:50 train at 00:30 shows the previous day at 24:30; a page change cancels "Pick its track"; `inf` points are skipped (LOW-117, LOW-119, LOW-123, LOW-124) |
| TEST-46 | [DONE] 3.42.19: `tests/test_route.py::test_route_pane_edge_cases`. `test_route_pane_edge_cases` | A route with no units or fleets draws without error; Real time resumes after untick/retick; quick selections cause one XML read; the pane works popped out and stops cleanly on close (MED-32, LOW-126, LOW-127) |
| TEST-47 | [DONE] 3.42.19 (`test_clear_options_clears_trackmap_xml`) and 3.42.29 (the other two, in `tests/test_hygiene.py`). `test_fleet_csv_not_rewritten_and_keeps_columns`; `test_clear_options_clears_trackmap_xml`; `test_changelog_has_no_pointer_line` | An unchanged default copy isn't rewritten and extra columns survive an upgrade; `trackmap_xml` is cleared; the README history count matches its claim (LOW-60, LOW-130, LOW-135, LOW-128, LOW-83) |
| TEST-48 | [DONE] 3.42.30, `tests/test_owner_findings.py` (every test fails on 3.42.29). Synthetic cases for LOW-139 … LOW-143 | A standing-hop stay whose next diagram is missing keeps its nights; an LTP + STP chart gives the same cover and notes timetable with the STP file given first or last; a rotated page and a side-by-side label keep the right sizes; a sheet of `t="n"` cells reads numbers; a zero-length transit at `w.start` is a clash and at `w.end` is not |
| TEST-49 | [PART] 3.42.35: tests/conftest.py's start_tk tries a Tk start again when Tcl could not read its own library (listed at the end of the run) and fails a test whose window cannot start where there is a display, so nothing skips as 'no display'. The cause was not found: a diagnostic plugin over this batch's runs saw Python read the same file, a bare Tcl start and a second window succeed at that moment; never seen outside pytest (600 windows in loops with PDFium, helpers, four processes, changing environment); `tests/test_harness.py::test_a_window_that_cannot_start_where_there_is_a_display_fails_its_test`. Was: open (found on Windows at 3.42.32). In about one run of `tests/test_trackmap.py` in two, one test (a different one each time) is skipped as "no display": `tk.Tk()` raises `TclError` because Tcl cannot read its own library files (`init.tcl`, `ttk/clamTheme.tcl`, `ttk/sizegrip.tcl`: "no such file or directory" or "No error"; once `invalid command name "tcl_findLibrary"`), although the files are there. Only the main thread is alive at the time, and 300 roots made in a loop outside the suite never fail; seen mostly in `test_trackmap.py`, and in `test_tools.py`, `test_live.py`, `test_route.py`, `test_running.py` and `test_wording.py` (about one full run in two skips one or two tests) (perhaps the PDF helper processes, or Defender scanning). | Find the cause; a GUI test should fail, not skip, when a display exists but Tk cannot start (a skip hides the lost coverage) |

## 5. Part D — Phased Remediation Plan

Each batch is small, self-contained and shippable as one patch version, following the CLAUDE.md release rules (bump `__version__`, add a README history entry, ruff, mypy, pytest). Within a batch, write the Part C tests first so each fix is shown to work. Order: wrong-output defects first, then data loss, then safety and robustness, then infrastructure, then refactors.

| Batch | Theme | Contents | Depends on | Risk |
|---|---|---|---|---|
| **0** | [DONE] 3.42.20 (MED-28's product side with Batch 5, LOW-112's `.json`/`.gz` part with LOW-96; found MED-34, Batch 6, and LOW-138, Batch 9): Test harness first (no product change) | TEST-38, TEST-39; MED-25, MED-26, MED-27, MED-28 (test side), MED-29, MED-30; LOW-100 … LOW-112 | — | None; makes later batches trustworthy |
| **1** | [DONE] 3.42.15: Timing Tools correctness | HIGH-01, HIGH-02, HIGH-03, HIGH-04, MED-01, MED-02, MED-03; LOW-66, LOW-67, LOW-68; tests TEST-11 … TEST-14 | 0 | Low–Med: more real differences reported; release notes should say so |
| **2** | [DONE] 3.42.16 (LOW-57 partly: owner decision): Stats Pack correctness, plus the Batch 1 follow-ups | HIGH-05, MED-13, MED-14; LOW-54, LOW-55, LOW-57 (after a domain check), LOW-58, LOW-62, LOW-64, LOW-65; TEST-15, TEST-17 (parts) | 0 | Low: some figures change |
| **3** | [DONE] 3.42.17 (LOW-15 open: owner decision): Stock Tools & berthing correctness | HIGH-06, MED-04, MED-05, MED-06, MED-10 (after the owner decides); LOW-02, LOW-03, LOW-04, LOW-15 (after a decision); TEST-16 … TEST-18 | 0 | Medium: MED-05 spans three tools |
| **4** | [DONE] 3.42.18 (with LOW-15 and LOW-57 after the owner's decisions): Live View data safety & parity | HIGH-07, MED-19, LOW-43, LOW-44 (via IMP-05 / IMP-02 step 3); MED-15, MED-16, MED-17, MED-18; LOW-39 … LOW-42, LOW-50, LOW-51, LOW-53; IMP-10; TEST-30, TEST-32, TEST-36 | 0, 2 | Medium |
| **4b** | [DONE] 3.42.19 (IMP-30 and IMP-36 in part, IMP-31 deferred to Batch 11, TEST-43's page-limit part with MED-31): Track map & route pane (3.42.6 – 3.42.14) | MED-32, MED-33; LOW-113 … LOW-127, LOW-131 … LOW-137; LOW-45, LOW-47, LOW-48, LOW-49; IMP-30 … IMP-36; TEST-42 … TEST-46 | 0, 5 (MED-08 helpers) | Low–Med: LOW-113 changes how track joins are read, so test on real books locally |
| **5** | [DONE] 3.42.21 (with LOW-05 from Batch 9, for TEST-29): Lifecycle, cancellation & temp files | MED-08, MED-09, MED-28 (product side: cancel `after` jobs); LOW-49; TEST-26 … TEST-29, TEST-31 | 0 | Low |
| **6** | [DONE] 3.42.22 (TEST-05 and TEST-06 in part; found and fixed: `atomic_path` removing a file already at its temporary name, a long cell failing the PDF export, and the TRENT / train print readers not checking a Word file's other parts): File safety & hostile inputs | MED-07, MED-11, MED-12, MED-31, MED-34; LOW-01, LOW-08, LOW-16, LOW-17, LOW-18, LOW-19, LOW-29, LOW-30, LOW-31, LOW-33, LOW-34, LOW-38, LOW-61; TEST-01 … TEST-10, TEST-37, TEST-40 | 0 | Low–Med (MED-12 must leave number columns alone) |
| **7** | [DONE] 3.42.24 (HIGH-08 in part: the documentation fix, IMP-12 open; LOW-79 moved to Batch 8): CLI & packaging | HIGH-08 (start with the documentation fix, then IMP-12), MED-22; LOW-56, LOW-79 … LOW-82, LOW-90, LOW-91; IMP-13, IMP-24; TEST-21, TEST-23 | 0 | Low (docs) to Medium (AttachConsole) |
| **8** | [DONE] 3.42.25 (IMP-11 in part: needs a signing certificate): CI & supply chain | **Workflow files: these need a pull request unless `AUTO_MERGE_TOKEN` is set (CLAUDE.md).** MED-20, MED-21, MED-23, MED-24; LOW-79 (moved from Batch 7), LOW-86, LOW-88, LOW-89, LOW-92, LOW-93, LOW-94, LOW-97, LOW-98; IMP-11, IMP-26; TEST-20, TEST-22 | — | Medium (the promote logic) |
| **9** | [DONE] 3.42.26 (9a, the items without a window) and 3.42.27 (9b, the window and layout items and the wash-gap option; IMP-15 and IMP-16 in part): Small UX & polish | LOW-138 (found in Batch 0), LOW-05 (done in 3.42.21), LOW-06, LOW-07, LOW-20 … LOW-28, LOW-32, LOW-35, LOW-36, LOW-37, LOW-45 … LOW-48, LOW-52, LOW-59, LOW-60, LOW-63, LOW-69 … LOW-78; IMP-15, IMP-16, IMP-25; TEST-24, TEST-25 | 0 | Low |
| **10** | [DONE] 3.42.29 (IMP-27 in part: the README walkthroughs move with Batch 12; IMP-29 done with a test instead of a move): Docs & repo hygiene | LOW-84, LOW-128, LOW-129, LOW-130, TEST-47, LOW-85, LOW-87, LOW-95, LOW-96; IMP-27, IMP-28 (decision), IMP-29; TEST-41 | — | None |
| **11** | [DONE] 3.42.31 (11a: LOW-09, LOW-10, LOW-14, IMP-08) and 3.42.34 (11b: IMP-06, IMP-07, IMP-09, IMP-14, IMP-21, IMP-22, IMP-31): Consolidation (no behaviour change) | IMP-06, IMP-07, IMP-08, IMP-09, IMP-14, IMP-21, IMP-22; LOW-09, LOW-10, LOW-14 | 1–6 (fixes land first, so they aren't merged into copies) | Low–Med |
| **12** | [DONE] 3.42.35 (one release, the owner's decision; IMP-04, IMP-18 and TEST-49 in part, with LOW-145 and TEST-49): Large refactors & performance | IMP-01, IMP-02 (remaining steps), IMP-03, IMP-04, IMP-17, IMP-18, IMP-19, IMP-20 (after a decision), IMP-23; LOW-11, LOW-12, LOW-13, LOW-99; TEST-19, TEST-33, TEST-34, TEST-35 | 0, 11 | Medium; one module per patch |
| **13** | [DONE] 3.42.30: Owner-reported findings (after 3.42.27) | LOW-139, LOW-140, LOW-141, LOW-142, LOW-143; TEST-48 | 0 | Low (LOW-140 changes a cover's wording) |

**Decisions from the owner** (all given; each is applied in its batch):
- MED-10: keep as done in 3.42.17 (the output's trains, and all trains stored for the next round).
- LOW-15: empty stock is classes 0, 3 and 5 (done in 3.42.18).
- LOW-57: `4 377DQ` is not a diesel (done in 3.42.18).
- Wash gap across the week boundary: add an option to carry the days without a wash over from one week to the next (Batch 9). **[DONE] 3.42.27:** *Washes: carry over the week* (`--wash-carry`, off by default, whole-week reports): `UnitWeek.carry` takes the week as repeating; `test_wash_gap_can_carry_over_the_week`, `test_wash_carry_needs_whole_week_unit_reports`.
- HIGH-08: no command-line users, so whatever is easiest: the documentation fix only, no console exe (Batch 7).
- IMP-20: drop the VL23 / VL11 / VL05 TRENT layouts if they add nothing over VL29 (Batch 12).
- IMP-28: when the exe runs from a share, keep the portable data in Downloads on the local machine (Batch 10).
- `AUDIT.md`: kept in the repository until every batch is done, then removed (CLAUDE.md updated).
- Checked and not defects (owner report, after 3.42.27): Live View keeping the new file times after a failed refresh (`rstools/live/gui_tab.py`, the `error` item) is deliberate, so a file saved broken is not re-read on every poll (the status line says it will try again when the file is saved; an unreadable file's `None` time still differs later); `rstools/berthing/compare.py` `diff()` keying `heads` by the raw sheet name cannot miss, as the lookup goes through `names[norm(...)]`, which always holds a raw name of one of the two charts.
