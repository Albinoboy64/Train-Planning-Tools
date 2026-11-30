# Train Planning Tools — Project Rules

## Stack and verification

- **Target runtime:** Python 3.14 on Windows (`pyproject.toml`, `.github/workflows/build-windows.yml`, `build_windows.bat`).
- **Required checks before finishing any task:**
  1. `ruff check .`
  2. `mypy`
  3. `pytest -q tests`

## Security and file-safety invariants

- **Local outputs only:** never write outputs to network or UNC paths (`\\server\share` or mapped network drives). Resolve output folders through `rstools.fsutil.output_folder()` and support the app's portable Downloads behaviour.
- **Formula and XML safety:** all text copied from CWNs, XMLs, train lists, or PDFs must pass through `rstools.fsutil.clean_cell()` and `rstools.fsutil.plain_text()` so strings beginning with `=`, `+`, `-`, or `@` remain text. Strip control characters that could make output files invalid.
- **Archive guards:** validate zipped Office inputs (`.xlsx`, `.xlsm`, `.xlsb`, `.docx`) with `rstools.fsutil.check_office_file()` or `rstools.fsutil.check_zip()` before unpacking.
- **XML guards and size limits:** read Attune XML through `rstools.safexml.check_file()` and the XML parts of Office files through `rstools.safexml.fromstring()`, so a `DOCTYPE` / `ENTITY` declaration or an oversized file is refused before it is parsed. Keep every input size limit in `rstools/limits.py` (overridable in `limits.json`), never as a new literal in a reader.
- **Atomic writes and no overwrites:** never overwrite existing user outputs. Use `unique_stem()` and `atomic_path()` / `write_zip()`.
- **Unique temporary files:** temporary probe and write files must be created securely and uniquely. Never open or overwrite a predictable filename, and always remove it afterwards.
- **Real planning data:** never commit real CWNs, TRENT prints, Attune XML, or other sensitive timetable data. Use synthetic fixtures only. Repository ignore rules must cover relevant Office and XML files in all directories, not only the repository root.

## Architecture and consistency rules

- Keep parsing, matching, calculation, and export logic in `cwn_compare/` and `rstools/`, never in `gui.py` or `gui_tab.py` modules.
- **CLI subcommands (`TrainPlanningTools.py`):**
  - Raise domain errors (for example `RunError`, `ReorderError`, `StatsPackError`, `StationBookError`, `BerthingError`, or `TimetableRunError`) inside helpers rather than calling `sys.exit()` directly.
  - Validate invalid flag combinations up front before reading large input files.
  - Add matching `.exe` smoke tests to both `.github/workflows/build-windows.yml` and `build_windows.bat` for every new subcommand or major mode.
  - Document new subcommands and flags in `README.md`.
- **Live View parity:** expose any new comparison mode in `rstools/live/adapters.py` and `rstools/live/gui_tab.py`, using the same underlying matching engine as the reports.
- **Portable data:** keep user-editable files, settings, rule sets, and `error.log` inside `TrainPlanningTools-data` beside the executable (via `rstools.branding.settings_dir()`), falling back to an app-local or platform-appropriate location when needed.

## Releasing (standing instruction from the owner)

- Every finished change is merged into `main` and built as the app automatically, without asking: commit on the
  `claude/**` working branch and push it. The *Build portable Windows app* workflow builds every pushed branch and,
  after a green build of any branch other than `main`, merges it into `main`, builds `main` and publishes the release.
- A release is made once per version, so each new set of changes bumps `__version__` in `cwn_compare/__init__.py`
  (patch number for fixes and small features) and adds its entry at the top of the README's *Version history*.
- After pushing, check the workflow run; if it fails, fix the cause and push again (never skip tests to get green).
- This holds for a branch pushed from any account (another Claude user on a separate account included): start the
  branch from the latest `main` and bump `__version__` above `main`'s. When `main` has moved on, `promote` checks the
  merge result (ruff, mypy, pytest) before pushing it and refuses a version lower than `main`'s.
- GitHub's own token cannot push changes to `.github/workflows`. Unless the `AUTO_MERGE_TOKEN` secret is set, a change
  to a workflow file is merged into `main` with a pull request (open and merge it) once its branch build is green.

## Maintenance commands

- Rebuild built-in Section 4 rules (writes `rstools/timetable/section4_builtin.json.gz` and `rstools/timetable/section4_builtin.info.json`):
  `python -m rstools.rules SECTION4.pdf [SECTION4.pdf ...]`
- Rebuild the built-in berthing chart layout (keeps sheets, berths, capacities, and notes, but removes train/unit data):
  `python -m rstools.berthing.layout CHART.xlsx`
- Generate app icons:
  `python packaging/make_icon.py`

## Audit follow-up checklist

Before finishing a bugfix or audit pass:

1. For any writable-folder check, use a uniquely named temporary file, and cover it with a synthetic test that places an unrelated file at the probe path and confirms it is left unchanged.
2. Review `.gitignore` for repository-wide coverage of real timetable data, especially `*.xml`, `*.xlsx`, `*.xls*`, `*.docx`, and portable data directories.
3. Test ignore-rule coverage using sample nested XML and Office files, ensuring real planning fixtures stay untracked while synthetic test fixtures remain in `tests/`.
4. Check that the packaged executable and source build use the same pinned dependencies (`packaging/build-requirements.txt`).

## Cleanup and bugfix checklist

When asked for a cleanup, audit, or debloat pass:

1. Check for duplicated helpers across `cwn_compare/` and `rstools/`, especially Attune XML parsing, workbook saving, and path helpers.
2. Remove dead parameters, unreachable branches, and stale references left behind by renamed flags or modes.
3. Verify `pyproject.toml`, `build_windows.bat`, `.github/workflows/build-windows.yml`, `packaging/TrainPlanningTools.spec`, and `README.md` agree on the Python version (checked by `tests/test_release.py`), bundled data files, and packaging steps.
4. Preserve synthetic test coverage for parsing and output behaviour; real CWN, TRENT, or Attune data must not be committed.

## Working alongside the audit (read this if you are the audit instance)

An audit runs in a separate Claude session and keeps its findings in `AUDIT.md` in the repository root (kept in
the repository by the owner's decision until every batch is done, then removed; only the audit session edits it). A feature session ("awesome-mendel", the track map and Live View work, versions 3.42.6 to 3.42.14) has been
changing code at the same time. Before you start, pull the latest `main`, and before you push:

1. Rebase or merge onto the latest `main` and take a `__version__` above `main`'s. Check `git log origin/main` first:
   the feature session releases often, so the number moves.
2. Keep `AUDIT.md` up to date when you audit (commit it with your audit work), and do not remove `tests/test_audit.py`, `packaging/audit-requirements.txt` or
   the audit steps of the workflow. `test_audit` needs new files to be git-tracked: stage them before `pytest`
   (`git add -A` is safe only because `.gitignore` covers planning data in every folder; run `git status --short`
   first and stage by name anything that is not your own source, test or doc file).
3. Check what the feature session changed against the rules above (it is its job to follow them; yours to confirm):
   - `rstools/trackmap/pdfmap.py`: reads the track diagram PDFs (`pypdfium2`, in a helper process through
     `rstools.isolate`). Look at the new `_join_pieces`, `_snap_ends`, `_drop_boxes`, the "pale" yellow-bar handling
     and `FORMAT = 3` (older kept maps are read again from their PDF where it still exists). Check for unbounded
     loops, size limits (`limits.py`) and that nothing is written to the PDF's folder.
   - `rstools/trackmap/running.py` (new): the track network and where a train is between stations. Pure computation.
   - `rstools/trackmap/route.py`, `window.py`, `engine.py`, `scene.py`, `mapnames.py`: routes, compare on the map,
     follow a train, real time (`time.monotonic`), the built-in siding names (`map_names_default.csv`, copied to the
     user's data folder by `ensure_user_names`, which upgrades an older copy without losing the user's own rows).
   - `rstools/trackmap/operators.py` (new, operator colours), `occupancy.py` and `map_names_default.csv`.
   - `rstools/live/model.py`, `adapters.py`, `gui_tab.py` and `routepane.py` (new, the route pane):
     `LiveItem.versions` / `.names` carry the two trains of a comparison so the map compares them with no XML.
     Logic stays out of the `gui_tab.py` files.
   - `rstools/remembered.py`, `rstools/settings_dialog.py`, `cwn_compare/options.py`: the track map's remembered
     XML and place.
4. Run all three checks, with a display for the window tests (Xvfb): `ruff check .`, `mypy`, `pytest -q tests`. New
   tests are `tests/test_running.py` (synthetic data only), `test_route.py` and `test_trackmap.py`. (All of
   3.42.6 to 3.42.14 was re-audited in `AUDIT.md` §2.5.)
5. Real data stays out of the repository. The feature session was given a real Sussex track diagram PDF, a real
   Attune XML and real timetables to test with; none of them is in the repository and none must be added.
6. If something the feature session did conflicts with a finding of yours, change your side only for a real defect and
   say so in your commit message. Do not revert its work to make an audit item pass; fix the cause.

The feature session, for its part, must keep `tests/test_audit.py` passing, run `git add -A` before the tests, bump
the version for every release and not touch `AUDIT.md`.
