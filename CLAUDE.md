# Train Planning Tools: project rules

## Stack and verification

- **Target runtime:** Python 3.15 on Windows (`pyproject.toml`, `.github/workflows/build-windows.yml`, `build_windows.bat`).
- **Required checks before finishing any task that changes code:**
  1. `ruff check .`
  2. `mypy` (every function body is checked, window modules included; there is no exception list)
  3. `python packaging/run_tests.py` (the whole suite in parallel, on a hidden desktop so no test window shows on the
     owner's screen; any pytest arguments may follow). Stage new files with `git add` first: `tests/test_audit.py`
     checks tracked files.
- **Before every push: `python packaging/prepush.py`** (4.37.26). It runs what GitHub's build runs for the change
  (as `packaging/ci_scope.py` decides: prose only, or code with the oldest-versions tests when `requirements.txt` or
  `pyproject.toml` changed): ruff, mypy, the suite with coverage and its floor (`-n 8`, half the PC), pip-audit,
  side by side, each to its own log in `build/prepush`, each judged by its own exit code. It also refuses untracked
  files and a version below `main`'s. pip-audit and the oldest-versions tests need `.venv-audit` and `.venv-lowest`
  (`prepush.py --setup` makes them, downloading from PyPI); without them it ends with exit code 2, *not every check
  ran*. Since stage 1 it also runs the exe's smoke list from the source (`packaging/smoke.py --source`, about
  20 s); the exe build and the smoke tests on the exe are still `build_windows.bat`'s. `prepush.py --quick`
  (untracked files, the version, ruff and mypy, about 3 s) is what the git pre-push hook runs: install it once per
  clone with `prepush.py --hook`.
- **The PC's heavy run lock** (4.37.27, `packaging/heavylock.py`; the design is in `Desktop\Claude\Heavy run
  lock.md`): a full `run_tests.py` run and `prepush.py` take the Windows mutex `Local\Claude-HeavyRun` shared with
  the owner's other projects, and test runs go at below-normal priority. When it is taken, `prepush.py` leaves the
  full suite to GitHub and runs the changed code's tests (`--wait` waits). GitHub's runners never take it.
- **Tests never fail on time alone** (4.37.26): a speed figure is measured and reported
  (`record_property("timing", text)`, printed at the end of the run and in GitHub's run summary by
  `tests/conftest.py`), never checked against a limit, as a busy PC slows every test. A guard against a runaway
  search (a ReDoS, a quadratic join) may keep a wall-clock limit when it is at least 50 times what the code takes
  and the fault it catches takes minutes.
- **A test run sets only `LOCALAPPDATA` and `APPDATA`** away from the owner's data, never `TPT_DATA_DIR`: it wins over
  both, so every test shared one data folder and tests failed that were right. Since 5.0.30 `tests/conftest.py`,
  `run_tests.run_hidden(home=...)` and `checkstore.private_data` take it out of the environment, but don't rely on
  that. A script run from source outside the tests sets all three.
- **A failed test's full text is kept in `build/test-failures.log`** with the run's date and order (5.0.30), however
  the run's output was cut down on screen: read it before running an occasional failure again.
- **Run the full suite only when it is useful** (about 3 minutes with `run_tests.py` as of 5.0.26: about 3,230 tests,
  the window tests included, on the owner's 8-core Ryzen 7 7800X3D; 2¼ minutes for 2,323 tests at 4.37.20, and 3.5
  to 6 minutes before 4.37.18). If the window tests show as skipped (about 600 fewer tests), the `.venv` has no Qt:
  install the pinned packages as in *Working locally* below.
  - No code changed (only notes, the README, `CHANGELOG.md`, `CLAUDE.md`, comments or other prose): no checks are
    needed, apart from `pytest -q tests/test_release.py tests/test_audit.py` when the README's version history,
    the version number or the set of tracked files changed.
  - While working on a change, run the test files for the code you touched (`python packaging/run_tests.py
    tests/test_x.py`, or `pytest -q tests/test_x.py` for one quick file), not the whole suite after every commit.
  - Run the full suite once, before pushing a set of code changes. If the branch build will run it anyway and the
    only change since a green local run is prose or a version bump, the targeted tests above are enough.
  - `run_tests.py` makes one parallel run (one worker per logical core, at most 10, `MOST_WORKERS`) on its private
    desktop. A test that passes alone but fails only in the parallel run is a real fault to find, not one to rerun.
    A test still running after 5 minutes is stuck: `tests/conftest.py` prints its stack and ends its worker, so it
    fails instead of holding the run (`TPT_STUCK_AFTER` sets the limit, for checking that). Five seconds before,
    `tests/stuck_report.py` prints the main thread's native stack, the windows Windows marks as not responding and
    the clipboard's owner: a test stuck inside the window's own event handling shows nothing above it in Python's
    stack. Don't lower `TPT_STUCK_AFTER` while other window work runs: a busy screen makes a window test several
    times slower, so it looks stuck when it isn't. Tests copy to a clipboard of their own
    (`conftest._private_clipboard`, its own `MonkeyPatch`): Windows has one clipboard per session, the private
    desktop included. Each test waits for the window's helper threads (`tpt_qt.workers.wait`) before the next.
  - Start-up builds only the page shown (`MainWindow.page`), and loads no tool readers (station book, Stats Pack,
    berthing, XML, zipfile), no web code (urllib, http, email) and no `traceback`
    (`tests/test_hygiene.py::test_the_qt_window_opens_without_readers_web_code_or_traceback`; use
    `errorlog.format_exc()`).
- **The workflow's tests run on two runners side by side** (4.37.22): `run_tests.py --shard K/2` gives each half
  the test files by time (`packaging/test_times.json`, seconds per file); the `coverage` job combines both halves'
  data and checks the floor. A new test file without a time counts as the median. Refresh the times when the suite
  changes a lot (stage 2 of the plan to 5.0): each shard saves its files' times (`TPT_TEST_TIMES`), the coverage
  job's summary shows each shard's share, and `gh run download RUN -p coverage-data-*` then `python
  packaging/run_tests.py --save-times A.json B.json` writes `test_times.json` (locally, set `TPT_TEST_TIMES=out.json`
  for a full run). Each run's summary also lists the slowest tests. Coverage 7.18 on Python 3.15 already uses
  sys.monitoring (sysmon) by default: nothing to switch on. `main`'s build reuses the branch's checked exe when the
  branch run passed every job (the reuse job's filter counts the `test (K)` shards; 4.38.0's main build was a
  needless 8-minute rebuild because it looked for a job named `test`).
- **Only the tests a change touches** (stage 2): `python packaging/run_tests.py --changed` runs the test files that
  import a changed module, directly or through the app's import-time imports, or name the changed file
  (`packaging/changed_tests.py`); a change to conftest, the requirements, `pyproject.toml` or `run_tests.py` runs
  everything, and prose runs nothing. `prepush.py` uses the same pick when the heavy run lock is taken.
- **Flaky window tests** (stage 2): `.github/workflows/flaky-weekly.yml` runs every file that drives the window five times in random
  order every Wednesday and opens a *Flaky test* issue for any test that fails only sometimes
  (`packaging/flaky_hunt.py run N OUT` / `report OUT`, which also runs locally).
- **The sample files and Help > Check this PC...** (stage 2): `rstools/checkpc/samples.json.zst` holds made-up
  inputs and runs (the smoke list less what needs `dist\` or must fail, plus the berthing chart with every option
  on) and `expected.json.zst` each output's fingerprint (`rstools.outputread.fingerprint`: the content read as
  `output_check.py` reads it, today, the version and the work folder masked, a PDF's text with its line breaks and
  spaces taken out). After any change to what a tool writes, run `python packaging/make_samples.py` (about 15 s;
  `--new-inputs` remakes the inputs from `smoke.FIXTURES`) and commit both files: `smoke.py` runs `check-pc
  --samples-only` with the built exe and fails on any difference. `check-pc` / Help > Check this PC... also opens
  the outputs in Excel and Word (`rstools/checkpc/excel.py`, Windows PowerShell automation, attended only), times
  start-up, a save and the map, tries the network addresses and sums up the error log, in a report with no names
  or paths. `TPT_DATA_DIR` gives one run its own data folder.
- **Finding what is slow**: Python 3.15's sampling profiler needs no change to the code: `python -m profiling.sampling
  run --pstats --sort tottime -l 20 SCRIPT.py` (or `--flamegraph -o out.html`; `attach PID` for a running app).
  It showed in 4.37.25 that the line-speed fit has no single hot spot (so its result is shipped,
  `rstools/network/fitted.py`). `PYTHON_JIT=1` was tried then and made the fit slower; making every import lazy
  ends the process in shiboken, so `rstools/lazyload.py` makes only the app's own imports lazy, and
  `TPT_LAZY_IMPORTS=1 python packaging/run_tests.py` runs the suite that way (it passed in 4.37.25).
- **Pictures of the window** for checking a change to its look: `python packaging/qt_snapshots.py OUT [--label
  before] [--quick | --theme contrast]` (OUT outside the repo) takes every tool page, Settings page and small window
  in light, dark and high contrast at 100% and 150% (`--quick`: light at 100% only; `--theme`: one theme), each
  set in a process of its own on a private desktop with its own settings folder. The track map's drawing (Qt Quick)
  is saved apart (`-map.png`). Take two sets with `--label before` / `--label after`, then `qt_snapshots.py compare A
  B` lists the pictures that differ and the share of pixels changed (5.0.30): two sets of the same code give the
  same pixels, as each picture waits for a page's delayed checks and Qt's animations and leaves the keyboard's ring
  out.
- **Fixed pictures of the network map** (stage 1 of the plan to 5.0), the baseline for a change to how the map draws:
  `python packaging/map_pictures.py OUT [--label baseline] [--xml PLAN.xml]` (OUT outside the repo; the owner's set
  is `%LOCALAPPDATA%\TrainPlanningTools-checks\map-pictures\baseline`) takes 36 pictures of the network view (eight
  places at fixed coordinates and zooms, light and dark, details on and off, and the South East with each layer that
  colours the lines) and 10 more with an Attune XML's trains at 08:00, 1600 x 1000 at a device pixel ratio of 1, each theme in its own process on a private desktop with its
  own settings folder (about 45 s in all). Qt's and Python's hash seeds are fixed (`QT_HASH_SEED`: unfixed, the
  text's glyphs moved in Qt's atlas and 1 pixel in 10,000 changed run to run), so two runs give identical pixels.
  `map_pictures.py compare A B [--threshold 0.0001]` lists the pictures that differ and the share of pixels changed.
- **The folder app** (3.42.143; Qt since 4.0.0): `packaging/TrainPlanningTools.spec` builds
  `dist/TrainPlanningTools/` (`TrainPlanningTools.exe`, the window, `TrainPlanningTools-cli.exe`, the console exe:
  since 4.37.21 a 1.4 MB launcher, `packaging/cli_launcher.py`, built from its own small Analysis, that runs
  `TrainPlanningTools.exe` with the same arguments and `TPT_CLI_PIPE=1`, passes on its output through pipes and its
  exit code, and holds it in a Windows job so Ctrl+C ends it and its helpers; it saved 7.3 MB of the zip), and their
  contents folder `TrainPlanningTools-app`; the Python code stays packed inside each
  exe, so nothing in the folder is kept open and it can be renamed while the app runs). Qt's DLLs stay loose in
  `TrainPlanningTools-app/PySide6` (the LGPL lets them be replaced); the spec's `EXCLUDES` and `DROP` leave out what
  the window does not use (every QML module, Designer, the virtual keyboard, opengl32sw, Qt PDF, 3D, translations).
  `packaging/make_portable.py` zips it reproducibly as `TrainPlanningTools-portable.zip` (one folder,
  *Train Planning Tools*), which the updater downloads, unpacks beside the app (`TrainPlanningTools-update`) and
  puts in place by renaming (`rstools/install.py`: each part becomes `.old`, undone if a rename fails; a script does
  it after the app ends if Windows refuses; `install.clean` removes what an update left). A release has three files:
  the zip, the SBOM, SHA256SUMS. The licence and notices are inside `TrainPlanningTools-app`. `make_portable.py` fails a
  release zip over 70 MB (`MAX_MB`, so the workflow and `build_windows.bat` both check it; raised from 60 MB for the background map and Great Britain's detail, the owner's choice on
  2026-12-07; the aim is still to keep it small). Upgrade code for 3.42.x copies and the 4.0 preview was removed in
  4.37.20 (the owner's choice, 15 Dec 2026: no such copies are in use).
- **The Windows shell** (3.42.147-148): `rstools/taskbar.py` (ITaskbarList3: progress), `rstools/winshell.py`
  (the window subclassed: the taskbar preview's Stop button, Windows notifications from a notification-area icon, no
  registry) and `rstools/jumplist.py` (Recent outputs on the taskbar button), all through ctypes, used by
  `tpt_qt/winhost.py`. A window procedure must never call back into Qt from inside Windows' message handling; it
  makes Windows calls only and hands work to the window through a queue. Tests change APPDATA and USERPROFILE: a jump
  list needs their Recent folder made first. Menus are tested as they are made (a function that returns the QMenu,
  as `SideTab.list_menu_for`), never shown: a shown menu waits for a click.
- **Updates** put the new folder in place by renaming (`rstools/install.py`); where Windows refuses, a script does
  it after the app ends (`updater._install_with_script`): each part remembers what it did, so a try again never
  moves one twice, and giving up puts the old version back. `tests/test_robustness.py` runs the real script with a
  file held open. An update waits while another copy runs from the same folder (`install.others_running`).
- **Packaging checks** (run by `build_windows.bat` and the workflow): `python packaging/make_sbom.py <out>.cdx.json`
  then `python packaging/check_sbom.py <out>.cdx.json`. The SBOM must list every runtime pin in
  `packaging/build-requirements.txt`'s `# the app` section (PySide6-Essentials and shiboken6 among them) at exactly
  its version, plus Python, PDFium and the PyInstaller bootloader. Add a new runtime dependency to
  `build-requirements.txt`, and any new native library to `make_sbom.py` and the `NATIVE` list in `check_sbom.py`.
  The notices (`make_notices.py`) start with Qt's LGPL terms and carry its full text.
## Security and file-safety invariants

- **Local outputs only:** never write outputs to network or UNC paths (`\\server\share` or mapped network drives). Resolve output folders through `rstools.fsutil.output_folder()` and support the app's portable Downloads behaviour.
- **Formula and XML safety:** all text copied from CWNs, XMLs, train lists, or PDFs must pass through `rstools.fsutil.clean_cell()` and `rstools.fsutil.plain_text()` so strings beginning with `=`, `+`, `-`, or `@` remain text. Strip control characters that could make output files invalid. `clean_cell()` also cuts text longer than an Excel cell holds (32,767 characters) with a note, since Excel calls such a file damaged.
- **Archive guards:** validate zipped Office inputs (`.xlsx`, `.xlsm`, `.xlsb`, `.docx`) with `rstools.fsutil.check_office_file()` or `rstools.fsutil.check_zip()` before unpacking.
- **XML guards and size limits:** read Attune XML through `rstools.safexml.check_file()` and the XML parts of Office files through `rstools.safexml.fromstring()`, so a `DOCTYPE` / `ENTITY` declaration or an oversized file is refused before it is parsed. Keep every input size limit in `rstools/limits.py` (overridable in `limits.json`), never as a new literal in a reader.
- **Atomic writes and no overwrites:** never overwrite existing user outputs. Use `unique_stem()` and `atomic_path()` / `write_zip()`. These flush the finished temporary file to the disk (`flush_to_disk()`) before it takes its name, so a power cut just after a save can't leave a damaged output; a new way of saving must do the same.
- **Unique temporary files:** temporary probe and write files must be created securely and uniquely. Never open or overwrite a predictable filename, and always remove it afterwards.
- **Sectional Appendix:** planners add Network Rail's Sectional Appendix PDFs themselves
  (`rstools/network/appendix.py`, kept in the settings folder as `appendix.json.gz`). Never commit, ship or bundle
  the PDFs or anything read from them: the releases are public. Table A's pages are scans, read with Windows' own
  text recognition through ctypes (`rstools/winocr.py`, in helper processes); the tests draw their own pages.
- **Real planning data:** never commit real CWNs, TRENT prints, Attune XML, or other sensitive timetable data. Use synthetic fixtures only. Repository ignore rules must cover relevant Office and XML files in all directories, not only the repository root.

## Architecture and consistency rules

- **Window code and backend are separate.** Parsing, matching, calculating and writing outputs live in backend
  modules (`cwn_compare/`, `rstools/`) that never import `tpt_qt`, PySide6 or shiboken6, not even inside a function
  (`tests/test_hygiene.py::test_the_backend_never_imports_the_window`); nothing imports tkinter
  (`test_no_module_loads_tk`). `TrainPlanningTools.py` imports the window only to open it and in its selftest
  (`test_the_command_line_loads_qt_only_to_open_the_window`). When the window needs a decision (what a task shows,
  its checks, its words), put it in a backend module and call it from the window: the shared rules modules are
  `cwn_compare/stock_state.py`, `stock_checks.py`, `stock_drop.py`, `rstools/statspack/choices.py`,
  `rstools/timetable/choices.py`, `rstools/sidebyside/choices.py` and `routeview.py`, and the track map's
  `rstools/trackmap/spacing.py` (trains kept apart), `signs.py` (signals, points, crossings), and its
  `rstools/trackmap/style.py`, `playclock.py`, `panel.py` (the hover card too), `session.py`, `picking.py`,
  `follow.py`, `find.py`, and the network view's `rstools/network/model.py` and `paths.py` (the way along the
  rails; drawn by `tpt_qt/trackmap/network.py`), and Live's `rstools/livefeed/onmap.py` (where a real train is drawn,
  its lateness colour and card).
- **Live** (4.9.0, `rstools/livefeed/`): a STOMP client of the app's own (`stomp.py`) for Network Rail's TD and TRUST
  feeds, with each planner's own account (`account.py`: the password kept with `updater.protect`, never logged or put
  in an address). It connects only while Live is on; the tests use a fake feed on a local port (`tests/test_livefeed.py`
  `FakeFeed`), never the real one. Real times are kept by day in the settings folder (`model.keep`), never shipped.
- **The track map page is split into parts** (stage 13 of the plan to 5.0): `tpt_qt/trackmap/window.py` keeps
  `MapPage`'s set-up (`__init__`, `_build`: mypy sees only the attributes a class's own methods set) and the
  methods that call `super()`; `unitdraw`, `liveview`, `netmenus`, `playback`, `datalayers`, `mapfiles` and
  `export` hold the rest as plain functions (`def name(self: MapPage, ...)`) set on the class (`name =
  _part.name`), so callers and tests are unchanged; `common.py` holds the timings and helpers they share. An
  attribute first set in a part is declared in `MapPage`'s class body. A test patches a Qt class itself
  (`PySide6.QtWidgets.QMessageBox.question`), not through a module that may no longer import it.
- **Windows that open and close leave nothing behind, and can open again.** A window closed with
  `WA_DeleteOnClose` is gone though Python still holds it: check `widgets.alive(win)` before asking it anything (the
  walk-through test found Settings could not be opened twice). Timers run only while there is work, and helper
  threads report through `workers.SignalQueue` (a queued signal: the window reads the queue only when something is
  in it, so an idle window uses no CPU). `tests/test_qt_walkthrough.py` opens every tool, task, menu action and
  window, and fails on any error, window left open or control without a screen-reader name.
- **The look is one stylesheet** (`tpt_qt/theme.py`): spacing and type tokens (`GAP`, `CARD_PAD`, `PAGE_PAD`...)
  and a stylesheet built from the shared palettes (`rstools/palette.py`) on Qt's windows11 style, styling only what
  that style leaves plain, by object name or a `role` property: cards (`QGroupBox`), the side navigation
  (`role="nav"`), the primary button (`role="primary"`, one per page), pills, quiet text buttons (`role="quiet"`),
  notes (`role="note"` / `"warn"`), the action bar and result bar. In high contrast every colour is a palette role,
  so Windows' own high contrast colours (or the app's white-on-black palette when chosen in the app) are followed.
  Icons are glyphs of Windows' Segoe Fluent Icons / MDL2 font (`tpt_qt/icons.py`): no image files. A page is
  `widgets.page_header`, cards (`widgets.card`, `note`) and `widgets.ActionBar` (run, Stop, progress, status, the
  Open button with its menu, Details for the log, and the result bar in place of a message box after a run).
- **One reader or rule per thing; do not add a second copy:**
  - Attune XML trains, legs and unit diagrams: `rstools/attune_xml.py` (`records`, `UnitDiagramParser`), used by the
    station book, berthing chart and Stats Pack.
  - Times: `rstools/clock.py`, one reader per source (`xml_secs`, `cif_secs`, `print_secs`, `plain_secs`,
    `cell_hhmm`, `typed_secs`, `report_secs`). Times past midnight are continued only with `clock.unroll` /
    `unroll_calls`, where only working times move the day and public times never do; `clock.roll_on` holds the
    six-hour rule itself, for a reader such as TRENT's that moves times one by one.
  - TRENT crew diagram prints (Word): `rstools/crew/prints.py`; relief points and their TIPLOCs:
    `rstools/crew/reliefs.py`; crew diagram compendiums, read into the data folder's `crew_rules` lists (never
    shipped; the tests use made-up prints and compendiums): `rstools/crew/compendium.py` (4.37.27).
  - Comparing two timetables train by train (added, removed, renumbered, retimed, rerouted, turned short,
    platforms, calls, formation, unit type): `rstools/trainchange.py` (4.37.28), used by the date splits report's
    Train changes, crew and other tabs (`rstools/berthing/splitcrew.py`, `splitother.py`), the change summary
    and the delay check. Two whole timetables' trains are paired with `trainchange.matched` (5.0.55: identical journeys
    first, then under another headcode, then the nearest), used by the two below.
  - An Attune XML against Network Rail's SCHEDULE on one date: `rstools/schedulecheck.py` (5.0.55), reading the file with
    `rstools/livefeed/schedule.py` (`day_records`, `made_on`, `full_path`). Live keeps the whole national file, dated the
    day it was fetched: nothing in it for earlier dates, and no VSTP trains. It always says the date compared and how
    many trains had a schedule, so silence is never read as agreement.
  - What changed in a station working book since an earlier timetable: `rstools/bookchanges.py` (5.0.55), an option of the
    book. Only the cells the book shows are compared, day by day, never on a day one of the files lacks.
  - The trains planned to pass each speed restriction: `rstools/restrictions.py` (5.0.56; `runs_of` gives the route
    mileage a train covers without a gap). At first it went by a restriction's two location names. Since
    5.0.71 `tsr.parse` keeps the feed's mileages and the map draws by them (`tsr.placed`: on a route by the named
    locations whose own mileage there is near the restriction's; else by the names, said on the card). A saved file
    keeps them under `miles`, apart from the rows and row by row (5.0.73: a TSRID can come twice): a version before
    5.0.71 drops a route group whose rows have a field it does not know, so a new field of a restriction goes there
    too. `merge` and `parse` never raise, whatever the file holds. Since 5.0.75 the report matches by them too
    (`restrictions.by_mileage`: the route a named location is on whose mileage there is nearest; the way from Up on
    that route, else the order of the two locations; where neither tells it, by the names as before), and the map
    draws a restriction placed by its names dashed. Since 5.0.81 it gives the most a train would lose
    (`restrictions.time_lost`: the restriction's length at its speed against TPS's line speed, with slowing and
    getting back to speed), only where the mileages and the line speed are both held, and blank otherwise.
  - Where trains wait at signals, from TD recordings: `rstools/livefeed/waits.py` (5.0.56). Time in a berth against its
    usual time, never the signal's aspect (few are known). Under `ENOUGH_DAYS` days the report itself says so.
  - Real running of chosen trains against an Attune XML (HSP and Live's TRUST records matched to its trains, the
    measures On Time, T3, T15, PPM and CaSL, minutes lost by section): `rstools/livefeed/delays.py` (4.37.30), the
    engine later stages build on; between two stations with no XML it reads HSP through
    `rstools/livefeed/stations.py` (5.0.49: once the running check, `running.py`). HSP's answers are kept in the settings folder's `hsp-cache`.
  - Where a plan is fragile (unit turnarounds, connections, platform use, delays replayed through unit diagrams and
    crew reliefs, each comparing a new plan): `rstools/robust.py` with its report `rstools/robustreport.py` (4.45.0,
    stage 8), built on that engine and the crowding check's plan reader (`crowding.read_plan`).
  - Highlight only what changed (a changed cell's changed words bold in a darker shade of its colour, no fill):
    `rstools/richmark.py` (4.37.31), used by the CWN comparison and the split CWN; the berthing chart's marks
    are built with its `rich`, and the Stats Pack's `xlsxw.WORDS` marks use the same shade (`layout.text_shade`).
    Hover notes in a workbook: `rstools.timetable.xlstyle.hover_note`.
  - Day versions that could merge: the merge check (`rstools/statspack/merges.py`, 4.37.29; on Stock Tools since 5.0.8), weekdays
    only; trains and diagrams compare as `rstools/timetable/daymerge` compares them (`signature`, `differs`,
    `groups_of` for the near misses, `read_vpt` for a VPT's details, `code_free` for day codes in notes). Timing
    Tools' own day merge task was retired in stage 1 of the plan to 5.0 (the owner: no weekend merges; its VPT
    details and near misses moved into the merge check). A crew turn version's work:
    `rstools.crew.reliefs.turn_print` (the `crew_turns` list). Since 5.0.88 (the owner): a next-day number that differs
    holds a merge until it is the same (`held`), so it is on *Diagram merges* and *Nearly the same*; a diagram between major
    depots (`units.DEPOT_ROADS`) with no next-day number is marked *Depot to depot*; and each version's timetable
    period is named (`merges.Periods`: the planner's names, else `splitcause.period_names`). Its suggested numbering is the
    Timetable editor's (`merges.suggest_numbers` calls `xmledit.fewest.work_out`, 5.0.93), so the two always agree: never a
    second search. The merges after it are found by running the check again on the diagrams as renumbered.
    One next-day number can lead to another train on another day, which needs a diagram each (the owner, 5.0.94): every
    merge asks `xmledit/nexttrain.py`, by the dates each version runs. An STP week does not count against LTP diagrams.
    A merge also needs each day's next day kept and no date added (`versions.leads_the_same`, `merges._can_be_one`), the
    unit at one place in its train, and one version of each train, or a train merge that makes them one (5.0.95).
  - Crew turn versions compared (stage 13b, 4.58.0; the date splits report's *Crew turn splits* tab, with its
    crew tabs; in the merge check in 4.57.0 only, the owner moved it): `rstools/crew/turnsplits.py`. The
    `crew_turns` list keeps each version's work as JSON (`Work`, `work_of`, `version_of`); rows read before 4.57.0
    have none and are counted, not compared. Line day codes, unit types and unit diagram numbers are not crew work;
    notes and the link are (the owner, 17 Dec 2026). Any change in who works it stops a merge (the owner: "any
    change of who's driving it"): the link, grade and reliefs are crew work, and a depot or turn is its own turn.
  - An Attune VPT changed and saved as a copy: `rstools/vptedit` (5.0.90, the Timetable editor), written by
    `timetable/vptwrite.save_records`, which changes only the fields named; the RSID check's filled-in copy goes through it
    too. What repeats a value is changed with it (`Timetable._one`, `_settle`): a train ID is in three fields, its dates are on its
    changes en route, and a path's closing record holds its time in field 11 with 0 in 9. Each action is all or nothing.
    Which trains go in the copy is `vptedit/choose.py` (5.0.91): whole trains only, never with their dates or days cut down.
    What the VPT and XML sides share (typed details, undo, choices, the workbook) is `vptedit/doc.py`.
  - An Attune XML's unit diagrams changed and saved as a copy: `rstools/xmledit` (5.0.91, the Timetable editor's other side).
    `blocks.py` changes a diagram's text in place, so all else stays byte for byte; `model.Diagrams.commit` makes one action,
    then `_follow` keeps the coupled lists (each version sharing a move and a date is named once) and the next-day notes
    in step; a saved copy is read back. `versions.py` splits, merges (by the merge check's fingerprint) and renumbers,
    `nextday.py` plays each date through `berthing/nextday`, and `checks.py` lists what does not fit.
    `fewest.py` (5.0.92) renumbers and merges into the fewest: a search with a fixed seed, so the same each time, over
    whole numbers swapped on the days they run, never merging across a VPT train split or where the next day would change. Check
    a change to it on real files: each date's work and next-day links the same before and after, and undo the same text.
  - An RSID for a train that has none: `rstools/rsid.py` (`fill`, `suggest`, `_versions`; 5.0.91). All of a train's day and date
    versions share a number (a Sunday range's matching one on Sundays), and a number need only be free on the days run. An
    earlier timetable's numbers win even where it gave a train's versions different ones. A train that stands for another
    (`_kin`: STP change, Q path, one in place of a cancelled train) takes its number, and is no clash with it (5.0.95).
  - Day codes: `rstools/days.py`. Settings CSV lists: `rstools/csvfile.py`. Sheet titles, output names and path lists:
    `rstools/fsutil.py` and each engine's `default_name` / `default_stem`.
  - A day's unit diagrams: `rstools.statspack.model.on_day`. The STP or draft version wins over LTP, and the first of
    equals is kept.
  - The Stats Pack runs through one engine (`rstools/statspack/engine.py`) for both the window and the command line.
- Run heavy or untrusted readers (PDFium, PDF parsing) in a helper process through `rstools.isolate`, with limits in
  `rstools/limits.py`.
- **Outputs are deterministic:** the same inputs give byte-identical files apart from stored timestamps
  (`tests/test_outputs.py`). Writers keep data validations and conditional formats with their rows.
- **User guide:** the walkthroughs live in `rstools/guide.py` (Help > User guide, F1 opens the current tab's
  section). The README keeps setup, the list of commands, *Known issues*, the licences, the developer notes and the
  version history, and lists the guide's chapters a line each. Document a new feature in the guide, and a new
  subcommand or flag in `COMMANDS.md` (see *CLI subcommands*). Since 5.0.34 the chapters follow the order of the
  work and no section runs much over 600 words; every task and Settings page has its own section for F1
  (`TASK_SECTIONS`, `SETTINGS_SECTIONS`); command lines are kept to the appendix, which uses the examples in
  `rstools/commands/base.py`, apart from jobs the window does not have; the search is `rstools/guidesearch.py`.
- **Known issues:** the README's *Known issues* lists what is open now (since 5.0.0 only the live feed's unencrypted login, which the app
  cannot change; the owner's choice, Q-028). Items the owner closed
  to come back to later (signing, screen readers on the map, high contrast beyond Windows 11, older Windows 10's
  title bar, the berthing comparison's *L* marker, what was not checked on screen or on real files, and one audit
  suggestion; re-checked against the Qt window in stage 13) are kept under *Parked for later* at the end of `CHANGELOG.md`; don't work
  on them unless the owner asks. Update the right list when you fix, add or park one.
- **CLI subcommands** (`rstools/commands/`, a module for each area: `cwn`, `stationbook`, `statspack`, `timetable`,
  `berthing`, `changes`, `crew`, `live`, `system`, with `base` for what they share; `TrainPlanningTools.py` is the
  entry point: it names each command's function in `_runners` and keeps the window and the selftest. A test that
  reads the commands' code reads `shared_fixtures.command_line_sources()`):
  - Raise domain errors (for example `RunError`, `ReorderError`, `StatsPackError`, `StationBookError`, `BerthingError`, or `TimetableRunError`) inside helpers rather than calling `sys.exit()` directly.
  - Validate invalid flag combinations up front before reading large input files.
  - Add an `.exe` smoke test (a `Run` in `packaging/smoke.py`, its inputs in `FIXTURES`) for every new subcommand or
    major mode. Both the workflow and `build_windows.bat` run that one list, side by side (4.37.24: 99 s one by
    one, now about 25 s on the runner): a run waits for the runs whose files it reads, so name each input path
    exactly as the run that saves it does.
  - Document new subcommands and flags in `COMMANDS.md` (5.0.28), and a new subcommand's line in the README's list
    (`tests/test_audit.py` checks both).
  - Call a Windows function through `rstools/winapi.py`, which holds each one's argument and result types (5.0.28;
    `tests/test_winapi.py` refuses `ctypes.windll` and a call without types).
- **Side by side parity** (the page planners call *Side by side*; its code is `sidebyside`, but its
  settings, its key in Saved settings and menus are still `live`, so nobody's settings are lost): it holds the tasks that
  compare two files or sets, and the checks watched as a file is corrected; a task that only lists or measures stays on
  its tool's own page (the owner's choice, 5.0.49: seven were taken out, `retired.FROM_SIDE_BY_SIDE`). Expose any new
  comparing task in `rstools/sidebyside/adapters.py` and `tpt_qt/sidebyside/tab.py`, using the same underlying matching engine as the
  reports, and give it a guide section and a `("Side by side", mode)` entry in `guide.TASK_SECTIONS`.
- **A task taken into another is carried over quietly** (5.0.48, the owner's choice of 25 Dec 2026): `rstools/retired.py`
  maps the old task's key to the one that does its work now, for saved settings and the task last used; its old
  command line still works for now and says on stderr which one to use (`timetable --base-prints`, `running`). Where the old task's choices had keys of their own they are read into the
  new one's (`choices._from_running`, 5.0.49). *Split a CWN by date* is the *Own tabs* layout of combining periods
  (5.0.50): its engine is still `cwn_compare/datesplit.py`, its boxes and layout are put across by
  `retired.carried_over`, and `stock_state.task_key` gives the layout its own files on the Timetable line. A second name of
  an option is taken out instead. `tests/test_carry_over.py` loads the files 5.0.47 wrote
  (`tests/settings_5_0_47.py`): a setting may go only when that test says so.
- **One output folder:** every save (tool runs, the track map's reports and exports, Side by side's export and
  progress, the error log's export) starts from `opts.save_folder(own)`: the page's own folder, else Settings >
  General's `output_root` (blank = Downloads, through `fsutil.output_folder`). Never a second default folder.
- **One list of other operators' files:** `opts.other_files` is shared by every box that takes them (berthing,
  platform workings, other operators' trains, station book, Section 4 check, track map, Side by side); a page reads
  and writes that list, never a copy of its own.
- **Portable data:** keep user-editable files, settings, rule sets, and `error.log` inside `TrainPlanningTools-data` beside the executable (via `rstools.branding.settings_dir()`), falling back to an app-local or platform-appropriate location when needed.

## Words (window text, messages and outputs)

Decisions made in 3.17.1, 3.37.0, 3.38.8 and the UI audit of 3.42.97; agreed by the owner on 2026-12-03. Follow
them in new text; `CHANGELOG.md` has the detail.

- UK English. Railway terms as the industry writes them: CWN, TRENT, Attune, VPT, TIPLOC, SNGX / TLGN, Section 4,
  berthing chart, outberth (one word).
- Sentence case for buttons, tabs, menus and headings (*Open berth list in Excel*); names keep their capitals.
- One name for each thing, the same everywhere: *Saved settings* (once *Load/Save*), *Back to built-in* (every
  reset), *Highlight colour*, *Swap the two files*, *Locations on this chart...*. Renaming one means renaming it
  everywhere, the guide and the README included. Agreed for 5.0.34:
  - *turnaround* (the verb is *turns round*), *station working book*, *Open in Excel*; *TRENT unit print* and *TRENT
    crew print* in the window (reports keep *TRENT print*).
  - *Location* for anything with a TIPLOC, the track map included; *station* only where it is about passengers.
  - *Original* and *Updated* for two versions of the same thing; *Earlier* and *New* for one timetable and the next.
  - *Details* for the log in the window (*the log* on the command line); *Live trains* for the feature, *Live
    records* for the running kept on the PC.
- One wording for each situation, from `rstools/fsutil.py`, never typed again: `no_file`, `no_folder`,
  `DATES_WRONG_WAY`, `open_elsewhere`, `damaged`. Dates in the window are dd/mm/yyyy.
- A task starts with what it does (*Compare...*, *Check...*, *Create...*, *Add...*), and its run button says the
  same. The task name is the same on its own tab and in Side by side, and Side by side's run button uses the tool
  page's own words (`rstools.sidebyside.choices.run_text`).
- *Side by side* is the tool once called Live View (renamed in 4.37); *Live trains* (the track map's real trains)
  keeps its name. Settings' *Accounts and keys* page was *Live data*. Log lines start *Warning:*, *Error:* or *Note:*.
- Counts in words with the right plural (`naming.plural`: *1 train*, *2 trains*, never *train(s)*); a run summary
  leaves out counts of 0 (`naming.nonzero`).
- Output name hints show the parts in square brackets: *[operator] [timetable] Station Working Book – [station]*.
- A dash between words is an en dash ( – ), in names, messages, labels and outputs alike; a hyphen stays only in
  window title bars (Windows' own convention), ranges such as *07:00-10:00*, minus signs and text copied from
  inputs. Code that recognises a name or words this app wrote reads an older version's ' - ' as well
  (`naming.same_dash`); `tests/test_en_dash_names.py` guards it.
- Messages say what happened, then what to do next, in plain words: no "successfully", no exclamation marks, no
  blame, no internal names (setting keys, exception types). A file named in a sentence reads as words
  (`naming.plain_file_name`).
- "..." ends a button or menu item that opens a window or asks for more. "e.g." is fine in hints and tooltips.
- Tooltips are one or two sentences. Fuller help goes in the user guide (`rstools/guide.py`), which F1 opens at the
  task's section.
- Text written into output files (CWNs, reports, charts, books) changes only when the owner asks: planners compare
  outputs, and an output changed by wording alone shows up as a difference. The owner asked for one round of output
  wording in 4.35.9: proper plurals for the "(s)" ones, *Consolidated Timetable Comparison*, dd/mm/yyyy in the late
  running report, *None identified* on every empty table (a Stats Pack tab keeps *None*: its comparison reads the
  tabs back) and *Created* for the date made.

## Releasing (standing instruction from the owner)

- Every finished change is merged into `main` and built as the app automatically, without asking: commit on the
  `claude/**` working branch and push it. The *Build portable Windows app* workflow builds every pushed branch and,
  after a green build of any branch other than `main`, merges it into `main`, builds `main` and publishes the release.
- A release is made once per version, so each new set of changes bumps `__version__` in `cwn_compare/__init__.py`
  (patch number for fixes and small features) and adds its entry at the top of the README's *Version history*,
  moving the oldest of its four entries to the top of `CHANGELOG.md`'s *Train Planning Tools 4.x*
  (`tests/test_hygiene.py` checks both, and that the README stays under 70,000 bytes). Versions before 4.0.0 are in `CHANGELOG-3.md`.
- **Push once per request, not once per item** (the owner's choice: a push takes about 8 minutes from push to
  download as of 5.0.0: the branch build, with the exe built while the two test shards run, then promote, and
  `main`'s run reusing the branch's exe). For a request with several items, work through them locally with one
  commit per meaningful change (related small items together; the owner's choice, 18 Dec 2026, as the global rule),
  each checked with ruff, mypy and the tests for the code it touches. Then run the full suite once
  (`python packaging/run_tests.py`, never plain `pytest -q tests`),
  bump the version once, write one *Version history* entry covering every item, and push at the end. Run
  `build_windows.bat` locally first when the packaging, the workflow smoke tests or the exe's start-up changed.
  Don't wait on GitHub between items.
- **What a push runs** (the owner's choice, 2026-12-06; `packaging/ci_scope.py` decides, in the `reuse` job): a push
  that changes only prose (README, CHANGELOG, CHANGELOG-3, COMMANDS, CLAUDE.md, CONTRIBUTING, SECURITY; nothing under `.github/`, the pull
  request template included, counts as prose) runs lint and the release, audit, hygiene and supply-chain tests only
  (about 2 minutes), is merged, and is never released. The tests with the oldest versions `requirements.txt` allows
  (`.github/workflows/lowest.yml`, the slowest job) run only when `requirements.txt` or `pyproject.toml` changed, on
  any run that is not a plain push, and every Monday on `main`; without them the branch run's checks finish about 2 minutes sooner.
  `release` and `promote` name every result they need, so a skipped check never counts as passed.
- After pushing, check the workflow run; if it fails, fix the cause and push again (never skip tests to get green).
- Write a commit message to a file and use `git commit -F <file>` (or `-m` from Bash). Piping it to `git commit -F -`
  from PowerShell once failed in another of the owner's apps, and the wrong commit went out.
- This holds for a branch pushed from any account (another Claude user on a separate account included): start the
  branch from the latest `main` and bump `__version__` above `main`'s. When `main` has moved on, `promote` checks the
  merge result (ruff, mypy, pytest) before pushing it and refuses a version lower than `main`'s.
- **Undoing a bad release** (the updater never goes back a version, so a release is never deleted or moved back):
  1. From the latest `main`, on a new `claude/**` branch, `git revert` the release's commits (the merge, or each
     commit, newest first), keeping any fix that is not at fault.
  2. Bump `__version__` one patch above `main`'s and write a *Version history* entry that says what was taken back
     and why (*4.38.1 – takes back 4.38.0's ... , which ...*).
  3. `packaging/prepush.py --wait`, push, and watch the release as usual. Copies update to the patch as they would
     to any release; nothing else is needed on the owner's or the planners' PCs.
  4. Keep the faulty release on GitHub (its notes can say *Replaced by 4.38.1*): deleting it would not take it off
     the PCs that have it, and the updater would offer nothing in its place until the patch is out.
- GitHub's own token cannot push changes to `.github/workflows`. Unless the `AUTO_MERGE_TOKEN` secret is set, a change
  to a workflow file is merged into `main` with a pull request (open and merge it) once its branch build is green.

## The window (Qt 6) and Train Planning Tools Classic (the owner's decisions, 2026-12-06 and 2026-12-07)

- **Since 4.0.0 the window is Qt 6 (PySide6, `tpt_qt/`)** on `main`, released as Train Planning Tools. The Tk window
  is **Train Planning Tools Classic** on the `tk-classic` branch, released on its own (tags `classic-v<version>`,
  files `TrainPlanningTools-classic-portable.zip`, never GitHub's latest release); its updater offers only Classic
  releases, and `main`'s updater never takes a `classic-v` release.
- **Classic is frozen at 3.42.165** (the owner's decision, 28 Dec 2026): no more fixes are carried over to it, nothing
  is pushed to `tk-classic`, and no session tests, builds or checks it. Its releases, tags and branch stay as they
  are; `main` keeps only the two tests that stop its updater taking a `classic-v` release. Don't offer a fix for
  Classic unless the owner asks.
- **The two never touch each other automatically.** Nothing (no workflow, script or session) merges, cherry-picks or
  copies changes between `main` and `tk-classic`, in either direction, without the owner's confirmation in chat for
  that change. A fix made on one line is offered to the owner for the other, never brought across unasked.
- PySide6-Essentials, shiboken6 and pytest-qt are approved (pinned in `packaging/build-requirements.txt`); any other
  new dependency needs the owner's approval first.
- **Working locally:** a worktree's own `.venv` (Python 3.15.3 here and in the builds, since 4.37.23): `python -m venv .venv`, then
  `.venv\Scripts\python.exe -m pip install --require-hashes --no-deps -r packaging\build-requirements.txt`. Run
  commands from PowerShell with that venv's Python (`python` in Git Bash is the Microsoft Store stub). Run the window
  with `python -m tpt_qt` (or `python TrainPlanningTools.py`); `--selftest` opens it with every tool, draws a map
  scene and starts a helper process.
- **Window tests** are `tests/test_qt_*.py` (each starts with `pytest.importorskip("PySide6")`). They use Qt's
  normal Windows platform on `run_tests.py`'s private desktop, Direct3D 11 on WARP and Qt Quick's basic render loop
  (`tests/conftest.py`). Take a picture only after the window's first frame (`qtbot.waitSignal(view.frameSwapped)`,
  connected queued). Scene-graph code keeps a Python reference to every node, geometry, material and attribute set it
  hands Qt: PySide frees what Python lets go of, and a freed one ends the process. Each Qt tab keeps its parity
  test: its files the same, cell for cell, as the engine's given the same choices.
- **The map is drawn with Qt Quick's scene graph from Python** (`tpt_qt/trackmap/scene.py`): a page of 15,000 strokes
  builds in 11 ms and pans, zooms and plays at 144 fps on the RTX 4070 and on WARP alike, with 0.1 to 0.3 ms of
  Python per frame. Trains are nodes that are only moved, never rebuilt. What sits over the map (the overview and zoom buttons, the hover card) is
  drawn inside its Qt Quick scene (`tpt_qt/trackmap/hud.py`, QQuickPaintedItems): a widget cannot sit over the
  map's window. The map item tells the page what happened through signals (viewChanged, settled, clicked,
  hovered, left, filesDropped) and moves with QVariantAnimations (zoom, coast, fly_to).
- **The built app loads Qt plug-ins only from its own folder** (`tpt_qt.app.own_plugins_only`: `QT_PLUGIN_PATH` and
  the like are ignored) and loads no QML.
- **Settings** are one `settings.json` (`cwn_compare/options.py`; the window's place is `window_state`, Qt's
  saveGeometry), `statspack.json` and `timetable.json`.
- `python packaging/qt_timing.py start|idle|map|size` measures the built app (start-up, idle CPU and memory, the
  map's frame rate, the zip's size).

## Maintenance commands

- Rebuild built-in Section 4 rules (writes `rstools/timetable/section4_builtin.json.gz` and `rstools/timetable/section4_builtin.info.json`):
  `python -m rstools.rules SECTION4.pdf [SECTION4.pdf ...]`
- Rebuild the built-in berthing chart layout (keeps sheets, berths, capacities, and notes, but removes train/unit data):
  `python -m rstools.berthing.layout CHART.xlsx`
- Rebuild the network view's station places (writes `rstools/network/stations.json.zst`, from the Department for
  Transport's NaPTAN rail stops, area 910; OGL v3, credited in the notices; then change its date in
  `rstools/network/datadates.py`, which Help > About shows, as for every other map data set):
  `python -m rstools.network.stations NAPTAN-910.csv`
- Rebuild the network view's railway lines, route mileages, points, buffer stops and mileposts in one go (stage 7 of
  the plan to 5.0; writes `tracks.json.zst`, `mileage.json.zst` and `infra.json.zst` in `rstools/network`, and moves
  the review list's rows onto the new tracks, listing any it cannot place): `python -m rstools.network.trackmodel
  FOLDER_OR_ZIP [--report]`, from Network Rail's track model shapefiles (NWR_TrackCentreLines, NWR_TrackNodes,
  NWR_ELRs, NWR_Waymarks, in British National Grid; OGL v3, credited in the notices; read by the app's own reader,
  `rstools/network/shapefile.py`). `--report` only says what would change (track km by direction, third-party track,
  ELRs, mileposts, points, ends). Each track keeps its ELR, track ID (first digit the direction: 1 Up, 2 Down, 3 both
  ways; 9999 none), the share a third party owns (drawn faint from `tracks.THIRD_PARTY_FAINT`, 50%) and its mileage
  (the graph's `info`, one row an edge). It prints the commands to run after it, in order; change the track model's line in
  `rstools/network/datadates.py` only if its date is not the extract's (Help > About reads that from the tracks).
  Check the result with the real plans before shipping it.
- The map data watcher (stage 7): `.github/workflows/data-watch-weekly.yml` runs `python packaging/data_watch.py
  check --write --issues` every Monday: NaPTAN's stations fetched and, when changed, offered as a pull request (made
  with GitHub's own token, so it builds nothing: push it on a `claude/` branch to release it); one *Map data to
  refresh* issue lists the data sets older than `datadates.REFRESH_AFTER` (the track model, TPS and BPLAN need the
  owner's Rail Data Marketplace sign-in). Run it locally with `--naptan FILE.csv` to skip the download.
- Each line's Up (`rstools/network/updown.py`, stage 7): learned from TPS's signals when TPS is refitted (kept in
  `tps.json.zst` as `up`); a signal on a track of the other direction is moved to the nearest of its own, and Live
  puts a train between timing points on a track of its way first. Lines whose signals do not agree clearly are left
  as they come.
- Rebuild the network view's OpenStreetMap layer (writes `rstools/network/osm.json.zst`: signals, level crossings,
  electrified lines, platforms, tunnels and bridges, from Geofabrik's England, Scotland and Wales extracts (no
  Great Britain file since 2026; about 2.2 GB together, read side by side), read by the module's own PBF reader;
  ODbL, credited in the notices; rebuild it after `tracks.json.zst` or `review.json.zst`): `python -m
  rstools.network.osm england-latest.osm.pbf scotland-latest.osm.pbf wales-latest.osm.pbf` (details away from every
  track drawn are left out, the platforms left are lined up with the tracks drawn (`platfit`), and tunnels, bridges,
  signals and level crossings are put on them (`onrails`: OpenStreetMap maps them along its own tracks, up to 30 m
  off, where each looked like another track); `python -m rstools.network.osm --tidy` makes those checks on the
  shipped file without the PBF; after a rebuild, run it until it says *Nothing to change*, two or three
  runs, as lining up a platform can move its neighbour). The tracks drawn are Network
  Rail's only, the ones trains follow: OpenStreetMap's own tracks (`rails`) were taken out in 4.37.5 (the owner's
  choice: copies beside Network Rail's and stubs to nowhere).
- The network view's reviewed tracks (`rstools/network/review.json.zst`, the owner's choices of 13 Dec 2026 from a
  review of every stretch nothing else on the map backs up): Network Rail's tracks hidden (lifted, now tram lines, in
  France) or drawn faint (out of use, heritage), each by its two ends.
- Rebuild the network view's zoomed-out railway (writes `rstools/network/overview.json.zst`: the shipped tracks less
  those hidden, tracks side by side as one line, and short gaps between facing track ends joined; about 5 seconds)
  after `tracks.json.zst` or `review.json.zst` changes: `python -m rstools.network.overview` (it says how many of the
  review list's tracks are no longer found; those need the review again)
- Rebuild the network view's list of details off the tracks (writes `rstools/network/detail_off.json.zst`: the
  shipped details not near a track drawn, with a fingerprint of tracks, review, infra and osm; the first zoom-in uses
  it in place of checking every detail against every track, 0.4 s, not 1.6 s) after any of those four files changes:
  `python -m rstools.network.detailoff` (`tests/test_network.py` fails until it is made again)
- Rebuild the network view's overlay pieces worked out in advance (writes `rstools/network/fitted.json.zst`: TPS's
  line speeds fitted onto the tracks, OpenStreetMap's electrified lines put on them, and the tracks' curves, in
  grid metres, with a fingerprint of tps, tracks, review and osm and `fitted.VERSION`; the app works them out as
  before while it is out of date, about 10 s each time an overlay is first shown) after any of those files, or
  the way the pieces are worked out (then bump `VERSION`), changes: `python -m rstools.network.fitted`
  (`tests/test_network.py` fails until it is made again)
- Rebuild the network view's background map (writes `rstools/network/basemap.json.zst`: land, towns, lakes, national
  parks, rivers, motorways, main roads and place names from Ordnance Survey's OS Open Zoomstack, OGL v3, credited in
  the notices): `python -m rstools.network.basemap OS_Open_Zoomstack.gpkg`
- BPLAN geography files come from the Rail Data Marketplace's *NWR BPLAN Geography* (the owner's sign-in; the
  Open Rail Data wiki no longer has them): three `PIFyyyymmdd....txt.gz` files a week, one per timetable, read as
  they come. Use the one whose first line's dates cover the timetable now running. Each record that changes at the
  next timetable ends on that change's eve, so a record ending on or after the file's first day is in force
  (`bplan.in_force`; 5.0.2: before that, Bedford's lines and others were dropped). The December 2026 file also
  leaves out running lines still in use (Bognor Regis to Barnham Up, Battersea Park to Victoria): the BPLAN rebuild
  keeps every link and running time the shipped file has and the new one lacks (`bplan.keep_missing`, and says
  how many), and the places rebuild keeps a timing point that moved more than 1 km unless TPS agrees with the new
  place (`places.steady`; it put Derby R.T.C. 99 km north). Change BPLAN's line in `datadates.py` after both.
- Rebuild Live's timing points of Great Britain (writes `rstools/network/places.json.zst` from a BPLAN geography
  file's LOC records): `python -m rstools.network.places PIFyyyymmdd....txt.gz`
- Rebuild the track maps' running lines and sectional running times (writes `rstools/network/bplan.json.zst`, the
  GTR area's lines and electric units' running times; OGL v3, credited in the notices). Then run
  `packaging/trackmap_check.py check`: `python -m rstools.network.bplan PIFyyyymmdd....txt.gz`
- Rebuild Live's platforms and running lines (writes `rstools/network/tps.json.zst`: each timing point's tracks, with
  platform, line code and order across the railway; every plain stretch of track between points with its length,
  the way its signals face, each edge's line speed (EMU where TPS gives one) and a point every 250 m placed by ELR
  mileage (`mileage.json.zst`, so rebuild mileages first if both change); and every numbered signal's place, facing
  and track (Live's berths: berth 0273 is signal T273, matched near SMART's place for it in `tps.BerthSignals`).
  From Network Rail's TPS network model, the tar.bz2 served at `SupportingFileAuthenticate?type=TPS` with the
  owner's account, downloaded by the owner; Network Rail's data feeds licence, credited in the notices; bz2 is
  unpacked only in this builder). Each stretch's points are then matched onto `tracks.json.zst`'s tracks
  (`rstools/network/fit.py`: by mileage alone a point can be 100 m off, on another railway), so rebuild the tracks
  first; after rebuilding the tracks alone, run `python -m rstools.network.tps --refit`:
  `python -m rstools.network.tps TPS_Data.tar.bz2`
- Rebuild the capacity report's station codes for GTR's loadings (writes `rstools/statspack/crs.json.gz`, CRS ->
  TIPLOCs, with the TIPLOCs of the same STANOX that have no CRS of their own; from Network Rail's CORPUS, data feeds
  licence, credited in the notices): `python -m rstools.statspack.loadings CORPUS.json[.gz]`. GTR's loading files
  themselves are for internal use only: never commit or ship one. What was read of one is kept in the data folder's
  `loadings` (5.0.27, the owner's choice: on that PC only, so never in a backup, the file exchange or a release).
- Rebuild the built-in train service codes (writes `rstools/livefeed/service_codes.json.gz`, from Network Rail's
  CORPUS Train Service Codes on the Rail Data Marketplace):
  `python -m rstools.livefeed.servicecodes TSCyyyymmdd.xml.gz`
- Rebuild the built-in delay reasons (writes `rstools/livefeed/delay_reasons.json.gz`, from the Open Rail Data
  wiki's page *Darwin:Late Running reason codes and text* saved as HTML; CC BY-SA 4.0, credited in the notices):
  `python -m rstools.livefeed.reasons PAGE.html`
- Rebuild Live's shared signalling (adds a Live data folder's learned signalling bits, placed track sections and
  signalling tables to `rstools/livefeed/signalling_shared.json.gz`; it counts the sections from the folder's
  recordings when it has not counted them yet, and only reads the folder). Learned meanings only, never the
  recordings themselves; the weekly `.github/workflows/signalling-weekly.yml` job adds to it on the
  signalling-weekly release, which Live fetches (`rstools/livefeed/shared.py`):
  `python -m rstools.livefeed.shared "PATH/TrainPlanningTools-data/livefeed"`
- Generate app icons:
  `python packaging/make_icon.py`

## Lessons learned (keep to these)

Started on 15 Dec 2026 from the releases 4.37.7 to 4.37.25, and added to through the plan to 5.0. Every chat follows them; add a
lesson here when a fault teaches one (with its version), and keep each to a line or two.

- **Check each tool's own exit code.** `mypy ... | tail -1 && git commit` committed mypy errors twice (4.37.25):
  the pipe hides the exit code. Run checks one by one, or with `packaging/prepush.py` (4.37.26).
- **A test that picks files by type or pattern fails when it finds none.** The credits test quietly stopped
  covering the network files when they moved from `.json.gz` to `.json.zst` (4.37.25).
- **A failure only GitHub sees is a real fault,** never one to rerun to green. The runner is slower than this PC,
  its screen is 1024 pixels wide and Windows is in light mode there: window tests must not assume a fast PC, a wide
  screen or dark mode.
- **Delete a working branch only after the release run has passed** (in 4.37.23 a clean-up removed it first; it was
  restored from the run's commit).
- **Bump the version above `main`'s at push time,** not when the work starts: another session's release can take the
  number in between (4.35.16 and 4.35.17 were taken once).
- **Helper threads' messages can arrive after their window is deleted:** drop them (`workers.Dispatcher`, 4.37.18;
  a late one crashed the CI run with heap corruption). A test's teardown never waits for work that was not started
  (the booked tracks' 15 s wait made the suite take 3.5 to 6 minutes).
- **Scripts run from source keep away from the owner's data:** set `LOCALAPPDATA` as well as `APPDATA`. The owner's
  own copy is `Downloads\Train Planning Tools` (with its data folder): read it, never write to it or close it.
- **Measurements say what was measured:** a data folder that opens on the track map adds about 200 MB of graphics
  driver memory. Sizes are in MB of 1,000,000 bytes, never MiB (the README once said 11 MB for 7.3 MB).
- **Before an output changes on purpose,** run the previous release and the new code on every real file and compare
  them cell by cell (the berthing date-split check, 4.37.11 against 4.37.17): only the intended differences may
  show. Real-file findings in notes, messages and commits are counts only. Since stage 1 of the plan to 5.0 this is
  `python packaging/output_check.py check` (about 16 minutes, under the heavy run lock; `--only NAME ...` for a few
  runs, `show NAME` for one run's differences in full): every tool on the real test files with its newer choices
  off and on, compared cell by cell, line by line and page by page with the accepted baseline (today's date, the
  version and its work folder masked), and every workbook and Word file opened in LibreOffice. Its input names map
  to real files in `inputs.json` in its results folder (`%LOCALAPPDATA%\TrainPlanningTools-checks\outputs`), never
  in the repository. When every difference listed is one the change means, `accept`.
- **Before Live's train or signal placing changes,** run `python packaging/live_check.py check` (stage 1 of the plan
  to 5.0; about 18 minutes for the two recorded days, under the heavy run lock; `--day YYYY-MM-DD`, `--hours N`,
  `--every MIN`, `--no-lock` for a short run; `show` for every difference). It plays the recorded TD messages and
  kept TRUST reports in `Files for Claude testing\Live recordings 10-11 Dec 2026` (remembered after the first
  `--data`) through `LiveState`, `sclass.Signalling` and `Placing`, in a process of its own with a temporary data
  folder and a fixed hash seed, and lists every train (where last reported, and moved on between reports) and
  learned signal that moved more than 5 m, changed berth, aspect or way of placing, appeared or vanished at each
  15-minute sample. No timetable is played, so placing along plans is not covered. Results are in
  `%LOCALAPPDATA%\TrainPlanningTools-checks\live`; when every difference is intended, `accept`.
- **Never format empty cells in a workbook:** Excel counts every formatted blank cell and calls the file slow
  (`xlsxw.SheetWriter.row` skips them, 4.35.37). New writers do the same.
- **Give many cells one look with `xlsave.Looks`** in a write-only workbook: setting a font, border and fill on each
  cell took most of the time a CWN took to write (5.0.41). A week built from the XML is read with `fromxml.read_built`,
  never written and read back; it and `write` share `tab_rows` and `cover_rows`, so change a row there.
- **The CWN tasks write their rows themselves** (`rstools/xlrows.py`, 5.0.45): Create a CWN and CWNs by period hand
  `rows_for` values with a look, and the comparison saves with `save_workbook(..., quick=True)`. openpyxl still writes
  everything round the rows, and any cell that is not plain text or a whole number. The file must stay openpyxl's byte
  for byte: `tests/test_xlrows.py` saves each workbook both ways. A workbook holding anything `why_not` does not know
  is written the old way; `TPT_OLD_ROWS=1` in the environment always takes it (for support: compare the two files).
  An openpyxl past 3.1 takes the old way until `KNOWN` is changed and those tests pass on it.
- **A PDF's long table goes to reportlab a page of rows at a time** (`docexport._PdfRows`, 5.0.68): given the whole
  table, reportlab styles every remaining row again at each page break. The pieces carry the grid commands
  reportlab leaves after a split (`_grid`), so the file is the same stroke for stroke; a change to a table's
  styles must keep `test_a_pdf_laid_out_a_page_of_rows_at_a_time_is_the_same_file` passing.
- **The other saves were timed both ways on the real files and left** (5.0.70): only `timetable.xlstyle.save` gained
  (2 s of a big delay report) and was switched; the berthing chart, station working book and associations saves
  gain under half a second, and the platform workings, *Find other trains*, changes report and track map saves
  were not reached by the real-file runs. Don't switch those without a measured gain and a same-file test.
- **A task that saves a planner's CWN again saves it with `quick=True`** (5.0.67): the date split and the reorder
  still wrote every cell through openpyxl, a third of their time, two releases after the comparison stopped. A new
  such task gets its *same file either way* test in `tests/test_xlrows.py`.
- **A tool's run goes inside `quietgc.fewer()`** (5.0.74): the collector looking through a run's millions of live
  objects took a seventh of a CWN comparison. The command line (`TrainPlanningTools.main`) and the window
  (`RunPage.start_run`) both do; a new way of starting a run does the same. Not for the window as a whole: the map
  is drawn on its thread.
- **A size given to a label as a font of its own does not follow the text size** (5.0.86: page titles and list headings
  kept the old one): give it by `role` in the stylesheet (`theme._page_title`), or set it again on `FontChange`. A menu
  bar's words grow only with a `QMenuBar::item` rule. Check by opening one window at a size and changing another to it, and at
  880 x 530 with the largest text: a few pixels more of menu bar and title squeezed the track map's controls.
- **Window scripts that call `processEvents()` never run `deleteLater`** unless they also send `DeferredDelete`: old
  controls then show under new ones in the pictures, which is not a fault in the app.
- **A big workbook with several sheets is read a sheet to a helper process** (`loadings._side_by_side`, 5.0.85: a real
  loadings file in about 30 s, not 90 s), each with the same row reader, so the result cannot differ. Look for Stop
  while waiting for them, and read in the app where helpers cannot be used. Time a first read, not one already kept.
- **A check over chosen days looks at the last day's night too** (5.0.74): visits past midnight handed to "the next
  day" were lost when that day was not chosen (station checks' re-occupations, Friday night of Monday to Friday).
- **A CWN day ends at 03:00, and a train can stand across it** (5.0.75, the owner): the platform workings check
  counts such a train to the end of its day's tab and at the start of the next day's (`workings_check.carried_over`;
  the macro's `CarriedStay`), where a stay ending before it began had no length and nothing was checked against it.
- **A download or copy cut short still reads** (5.0.87): a CIF ends with a `ZZ` record, and in a VPT, which has no end
  record, every train's last leg ends at its destination (all of three real files' trains). The readers say what
  looks cut off through `formats.cut_short`, which reaches every tool's log and result and Side by side's notes. A
  made-up VPT must keep both, and records of one length, or it is called cut off.
- **Files that do not wait on each other are read side by side** (`isolate.Helper.all`), with a second try one at a time
  when any fails, so the message names it (5.0.87: the TPRs' station figures were read one after another).
- **A crew turn's clock is not a train's** (5.0.75): a turn's runs on from its sign-on, a train's from its own
  start, and real running is measured on the train's. A link between them takes its times from the trains' calls
  (`robust.crew_links`); kept on the turn's clock, every changeover after midnight read as a day late.
- **A label's fixed screen-reader name hides its words:** set the name with the text (`widgets.Note.setText`, the
  loading and result bars, 5.0.75), keeping a fixed one only while the label is empty.
- **Work a date's rule out once, not for every report** (`livefeed.model._summer`, 5.0.67): summer time's two
  Sundays were found again for each of half a million times, a quarter of the crowding check.
- **openpyxl changes a workbook as it writes it** (a column's outline level is added the second time): decide which way
  to write before the first tab, and put back what it changed before writing again (`_save_quick`, 5.0.45).
- **Data worked out at build time** (`detail_off`, `fitted`) carries a fingerprint of its sources and a test that
  fails until it is rebuilt; new shipped data follows the same pattern. Network files are read and written through
  `rstools/zfile.py` (`ZstdError` is not an `OSError`).
- **Tried and dropped (don't retry without a new reason):** `PYTHON_JIT=1` (slower on the line-speed fit); lazy
  imports for Qt (`-X lazy_imports=all` ends the process in shiboken); caching PyInstaller's build folder (every
  release changes code). A package upgrade also runs the suite with `TPT_LAZY_IMPORTS=1`: PySide6 6.12.0 broke
  Python 3.15's lazy imports.
- **HSP's gateway** answers 504 after about 55 seconds and 503 when busy: ask in 60-minute pieces, split a piece on
  504 and retry 503 after a pause that notices Stop (4.35.23, 4.35.59).
- **When an owner's answer and the evidence disagree** (the berthing chart's LE / CE notes, 4.37.11), build on
  neither: show the owner the evidence and ask again.
- **A window test that lets events run must hold the window's own timers:** the other pages are built 1.5 s
  after the window opens (`MainWindow.start_prebuild`), so on a busy PC one `processEvents()` built them and a
  start-up test failed only in a full run (4.37.26). Stop the timer, or wait for the condition itself.
- **A window test checks focus with `window().focusWidget()`, never `hasFocus()`:** `hasFocus` is true only while
  the window is active, and on the runner another window can be (main's 4.37.27 build failed on it). The window's
  own code asks `widgets.typing_in(edit)` for the same reason (4.52.0: a typed path was shared before Enter).
- **A window test never waits to catch a passing state** (a day being read, a load under way): between two looks the
  window can go through all of it, 1 run in 24 beside other work (5.0.64). Start the step itself and check at once,
  or wait for how it ends.
- **A window a test closed must be deleted before the next test** (5.0.88, `conftest.delete_closed_windows`): pytest-qt
  only queues it, and `processEvents()` never runs that queue, so a closed track map's timer opened a message box in a
  later test and the worker crashed. A message box that a helper thread's result opens checks its window is still open.
- **GitHub's runner keeps the repository on D: and its temp folder on C:**: `os.path.relpath` across drives raises
  ValueError, so a path shown relative to the repository needs a fallback (`prepush.shown_path`, 4.37.26).
- **One full suite or build at a time across the PC:** a TPT run beside the Sims 2 build at 13:31 on 15 Dec had no
  line in the coordination note, and the build ran four times slower and failed. The heavy run lock (4.37.27) now
  makes the runs take turns; never get round it.
- **A file a script writes for GitHub must be tracked:** `.gitignore` blocks every `.json`, so
  `packaging/test_times.json` was never committed and the runners split the tests blind from 4.37.22 to 4.38.0
  (142 s against 207 s). Whitelist such a file with `!` and check `git ls-files` (stage 2).
- **A script's output folder must exist:** `fsutil.output_folder` falls back to Downloads for a folder that does not,
  so a trial run on real files wrote its reports into the owner's Downloads (stage 8; moved out at once). Make the
  folder first, or pass the scratch folder.
- **A chart made to check the plan shows the plan as made,** even where it does not work: working something out
  for the planner (next-day workings from the berths) may only be listed beside it in the Notes, never drawn in
  its place (4.45.1: the berths choice re-paired Bognor's units, so the chart no longer matched Attune).
- **A check that masks today's date also masks a fixture's own date that falls on today:** on 17 Dec 2026 four
  samples looked changed (the crowding sample's counts end that day), which would have failed the release build.
  `expected.json.zst` now keeps the day it was made (masked as well later) and each output's dates with a
  fingerprint masking them, compared only on such a day (stage 13). Fixture dates in the future are fine.
- **A build opens the app's window on the owner's screen** (the smoke list's `selftest`): on 17 Dec it came to the
  front during a Sims 2 in-game sitting and broke a click sequence. No build, smoke run or app start while the
  coordination note shows an in-game sitting or screen work (stage 14).
- **cmd reads a batch file in the console's code page,** so `build_windows.bat` names no file with an en dash in it
  (it once matched them with `?` wildcards; since 4.37.24 the smoke list in `packaging/smoke.py` names them).

- **The STP macro workbook is timed as its buttons run it** (`CompareWith(new, old, "")`): given an output path,
  function 1 also lists every mark for `macro_check_fn1.py`, which took longer than the comparison itself on a big
  CWN. Real Excel's speed and memory are not LibreOffice's: compare old with new there, never quote either as Excel's.
- **One VBA module that does not compile makes every macro call in LibreOffice return nothing,** with no error (a
  variable named `read` did it): when results come back empty, load the modules one at a time.
- **The STP macros are checked in real Excel before a release: `python packaging/macro_check_excel.py`** (5.0.44, about
  2.5 minutes; `--quick`, 15 s, only makes, compiles and presses). LibreOffice accepts what Excel's compiler refuses
  (an array's item given to a typed ByRef parameter), so two of the six buttons could not run in Excel from 5.0.0 to
  5.0.39. It makes the workbook, has Excel compile all of it (Debug > Compile: running a module's empty procedure
  does not), presses every button, and runs `tests/test_stpmacro*.py` with Excel in LibreOffice's place
  (`TPT_MACRO_IN=excel`), on made-up files, in a hidden Excel of its own. `prepush.py` runs it when the macros changed
  and says *not run* without Excel or its *Trust access to the VBA project object model*, which only the owner ticks:
  then don't release a macro change.
- **Excel's `.Value` gives a cell shown as a time as a plain number,** a date as a date; LibreOffice gives a date for
  both. *Check RSIDs* lost every departure time of an Excel list this way (5.0.44).
- **An Excel started with a made-up `USERPROFILE` can neither save nor open some files** (the tests set one): start it
  through `macro_check_excel.run_vba`, or put `REAL_FOLDERS` before the script.
- **A rule changed in the app is changed in its macro in the same release,** with a made-up case both are checked
  on: more than a dozen of the app's rules from 5.0.21 to 5.0.31 were missing from the macros until 5.0.44.
- **In Excel, one call for a whole block of rows, never one a row:** unhiding and pasting row by row took 53 of a
  55 s run (5.0.40). Close one workbook before opening the next: two whole CWNs open at once took 4.7 GB.
- **The macros let events run (`DoEvents`) in Excel only,** and clear another run's working folder only once it is a
  day old: LibreOffice ended in the middle of a call, and a comparison beside another lost its copy (5.0.40).
- **Macros run in LibreOffice on its main thread** (`packaging/lo_vba.py`, started inside it). Called from another
  program they run on a second thread while the main one draws the hidden workbooks, and LibreOffice ended with an
  access violation in 4 of 132 replays of the tests' own runs, against none of 396 since (5.0.46). An ended run is
  made again once, and said (`LibreOfficeEnded`, and beside *passed* in `prepush.py`): look into one that comes often.
  An access violation leaves no Windows dump or event: the exit code and the step are in the warning.
- **A message box a check means Excel to show is named to the run** (`excel.run(..., expected=)`): the compiler's
  box stays up until Excel closes, and the once-a-second look for a stuck Excel fell on it one run in five, so
  the fault test failed by chance (5.0.66). A box caught as it opens has its title and not yet its words.
- **Never set a new hidden Excel's `Visible` to false:** real Excel then refuses the next calls (0x800AC472), so opening
  a good file failed most times (5.0.40; no PC that ran the tests had Excel before).
- **VBA copies a whole array when a Variant holding one is assigned, returned or sorted by swapping:** sort places
  with `SortKeys` (`NumKey` for numbers), read `list(i)(j)` in place, put results in with `PutBlock`, read a sheet
  with `ReadGrid`, and take a tab's last row from `LastTextRow`, not `UsedRange` (Excel counts formatted cells).

- **A word on the map is drawn about its middle** (`scene.OverlayLayer`): the room kept for it
  (`model.labels_apart`, a left edge and a baseline) is worked out from where it is drawn, or labels meet (5.0.77).
- **A name on the network map goes where no drawn line runs through it** (`rstools/network/nameroom.py`,
  5.0.79): each box's line is worked out once for a zoom and kept (`NetworkView._room`), never on each move;
  the lines are filed for the view only (`nameroom.Sorted`, 5.0.81: all of the railway's took 160 ms a zoom).
- **Never loop over a set where the order reaches an output** (`for x in set(a) & set(b)`): go through the list it came
  from and test membership. A sort by time alone keeps the loop's order among trains at the same time, so the CWN check's
  rows changed places run to run, and `tests/test_outputs.py` saw nothing as its inputs had no ties (5.0.57).
- **A train can be at one place twice:** look up what the VPT says of a stop by visit, not by TIPLOC alone
  (`vpt.activities`, `fromxml._Plan.activities`; 5.0.57). Live's reports too: each visit takes the report planned nearest its own
  time (`delays._live_day`), and a real dwell is kept by visit (`placelist.add_real`; 5.0.76).
- **A speed restriction's comment may say where it is** (5.0.76, `tsr.noted`, `tsr.mileages`): two mileages, the
  mileage it starts at, a route code, or a place within the stretch. The feed's own mileages come first. Never take
  anything from a sentence about warning, repeater or termination boards: they stand away from the restriction. The
  map (`tsr.placed`) and the report (`restrictions.by_mileage`) both go through `tsr.mileages`, so they agree.
- **Station figures by name and service** (5.0.61): a TPR's figures go to a place only by an exact name
  (`trackmap.lengths.station_with`), never to a siding or signal named after a station. London Bridge's suburban
  turnaround is for Southern Metro trains, told by headcode (`crowding.METRO_STARTS`), as an Attune XML has no service
  code. A TPR may list a station's platforms under parts of it (a side in brackets, a level, a group of platforms), its
  own entry holding only sidings: `trackmap.lengths.platforms_at` joins them (5.0.63), and every check of a train's
  length and the macros' data ask it, never `station_with` or `station_of`. The platform workings check's
  re-occupation margins are joined the same way, a part's rows for its own platforms (`workings_check.Margins`,
  5.0.64). Platform lengths read from a planner's Sectional Appendix (`network/platformlengths.py`) stay in the
  settings folder and are never given to the macro workbook.
- **A page's own key must not be one of the window's** (`menus.SHORTCUTS`): Qt then fires neither. A table that needs one
  takes it itself (`ShortcutOverride`, `editor.side.RowsView`: Ctrl+D; 5.0.90).
- **A wrapped row of controls needs `FlowLayout(tall=True)` on a page that scrolls,** or its second line is not given any
  height; and pytest-qt closes a test's windows before its fixtures end, so a question asked on closing is answered by a patch (5.0.90).
- **Two units that swap numbers keep their places in the train:** a coupled list is changed entry by entry, each following
  its own diagram, never by which numbers it should hold (that is the same set after a swap; 5.0.91).
- **What Attune keeps for each version is no difference between two** (5.0.92): the VPT's UID was compared, so the merge check
  found 1 train merge where there were 10. Try a comparison on real files with every optional input given.
- **Two reports made one after the other can say different minutes:** compare a report's cells with
  `test_outputs._values`, which masks the *Made* line's time, never with a reader of the test's own (a test failed only on
  GitHub, when the clock went from 17:17 to 17:18; 5.0.52).

- **A check that masks what may differ must keep where it stood** (5.0.95): with coupled numbers masked by unit type, [BI1,
  BI2] and [BI2, BI1] looked the same, so 23 to 46 merges a timetable swapped a unit's place. Compare a merge's effect date by
  date on real files, never its fingerprint alone.
- **What an edit did is read from the file's own fields,** never added up from each action's own account (`Timetable.changes`,
  5.0.95). A model that is edited keeps its row order and cursor: `layoutChanged` with the persistent indexes, not a reset.

## Audit follow-up checklist

Before finishing a bugfix or audit pass:

1. For any writable-folder check, use a uniquely named temporary file, and cover it with a synthetic test that places an unrelated file at the probe path and confirms it is left unchanged.
2. Review `.gitignore` for repository-wide coverage of real timetable data, especially `*.xml`, `*.xlsx`, `*.xls*`, `*.docx`, and portable data directories.
3. Test ignore-rule coverage using sample nested XML and Office files, ensuring real planning fixtures stay untracked while synthetic test fixtures remain in `tests/`.
4. Check that the packaged executable and source build use the same pinned dependencies (`packaging/build-requirements.txt`).

## Cleanup and bugfix checklist

When asked for a cleanup, audit, or debloat pass:

1. Check for duplicated helpers across `cwn_compare/` and `rstools/`, especially Attune XML parsing, workbook saving, and path helpers.
   Dead code is checked by vulture in `tests/test_hygiene.py::test_no_dead_code` (`python -m vulture cwn_compare
   rstools tpt_qt TrainPlanningTools.py packaging --min-confidence 60`, about 3 seconds): code only a test calls
   counts as dead. Add a name to `packaging/vulture_whitelist.py` only when Qt, Python, openpyxl or ctypes uses it
   unseen, or it is a hook the window tests drive (added 4.37.20, the owner's choice).
2. Remove dead parameters, unreachable branches, and stale references left behind by renamed flags or modes.
3. Verify `pyproject.toml`, `build_windows.bat`, `.github/workflows/build-windows.yml`, `packaging/TrainPlanningTools.spec`, and `README.md` agree on the Python version (checked by `tests/test_release.py`), bundled data files, and packaging steps.
4. Preserve synthetic test coverage for parsing and output behaviour; real CWN, TRENT, or Attune data must not be committed.

## Edge-case conventions (settled during the audit, 3.38 to 3.42.36)

- A CIF public time of `0000` means "no public time"; a CIF deletion or cancellation (`C`) runs nothing; for each UID
  and days run the schedule valid for longest is kept, and the rest are reported as a warning.
- Typed times run 00:00 to 24:00 (24:30 is refused). Print-report times are 00 to 23 h; plain times (`plain_secs`) may run to
  29:59 past midnight.
- A reversible line counts as both directions in Section 4 blocking checks.
- Track diagram PDFs: strong (not pastel) yellow strokes with nothing under them are running lines; pastel bars are
  not. Results from real books were checked page by page; keep `tests/test_trackmap.py` synthetic.
- **A change to the track map reader or matching** (`rstools/trackmap/`) is checked against the real books before
  it is pushed: `python packaging/trackmap_check.py check` (about 3 minutes; the folder of real books and
  timetables is remembered, `--data` names it the first time). It re-reads every book and compares every page,
  every place each XML uses and every VPT leg with the last accepted result, and lists what moved. Every change it
  lists must be one the fix intends; then `python packaging/trackmap_check.py accept`. Its results are made from
  real data and stay outside the repository (it refuses a folder inside it). Its movement report counts, page by
  page, trains hidden while they should be on the page, drawn off the line or over another train, and legs only a
  turning-back or straight way finds (4.4.0: off line 12, overlap 2,019, turn back 99, straight 14); a change must
  not raise them. `python packaging/trackmap_ink.py OUT` pictures the drawn track a kept map leaves out, page by page
  (signal heads, frames and the bands over lines still show there; it finds gaps, not a count to drive to nil).
- **Track map book profiles:** each book is read as one drawing family (`pdfmap.book_family`: track bands,
  line bands, thin lines or strip), using only that family's style rules (`pdfmap.FAMILY_RULES`, less any
  rule a book's name leaves out in `BOOK_RULES_LEFT_OUT`). A new way of reading a drawing is a new named rule
  in `STYLE_RULES`, recorded where it changes a page (`rules[...] += 1`), allowed only in the families whose
  books draw that way, and checked with `trackmap_check.py` (its report shows the rules used on each page
  that changed).
- An exe run from a network share keeps its data in the user's Downloads, never on the share.
- Settings lists are read only through `rstools.csvfile` (size-limited; a file that is not a readable CSV raises
  `OSError` with its name), and the user's copy of a built-in list is upgraded without losing their own rows.
- A batch that is stopped keeps every pair it finished, including one that finished just before Stop arrived.