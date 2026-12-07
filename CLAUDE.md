# Train Planning Tools Classic (the `tk-classic` branch)

This branch is Train Planning Tools Classic: the Tk window, kept and released on its own since `main` became the Qt
app (4.0.0, the owner's decision of 2026-12-07).

- A push to `tk-classic` builds, tests and releases its version once as a Classic release: tag `classic-v<version>`,
  files `TrainPlanningTools-classic-portable.zip`, `TrainPlanningTools-classic.cdx.json` and `SHA256SUMS.txt`,
  never marked as GitHub's latest release (that is the Qt app's, which 3.42.x copies update to). `promote` never
  runs here: nothing from this branch reaches `main`.
- `rstools/updater.py` reads the list of releases and offers only the newest `classic-v` one.
- Nothing is merged, cherry-picked or copied between `main` and `tk-classic`, in either direction, without the
  owner's confirmation in chat for that change. A fix made on one line is offered to the owner for the other.
- Bump `__version__` (3.42.x) and add a README version history entry for each release, as below.

# Train Planning Tools — Project Rules

## Stack and verification

- **Target runtime:** Python 3.14 on Windows (`pyproject.toml`, `.github/workflows/build-windows.yml`, `build_windows.bat`).
- **Required checks before finishing any task that changes code:**
  1. `ruff check .`
  2. `mypy` (every function body is checked, window modules included; there is no exception list)
  3. `python packaging/run_tests.py` (the whole suite in parallel, on a hidden desktop so no test window shows on the
     owner's screen; any pytest arguments may follow). Stage new files with `git add` first: `tests/test_audit.py`
     checks tracked files.
- **Run the full suite only when it is useful** (about 4 minutes with `run_tests.py` as of 3.42.95, mostly the window
  tests queueing for the screen):
  - No code changed (only notes, the README, `CHANGELOG.md`, `CLAUDE.md`, comments or other prose): no checks are
    needed, apart from `pytest -q tests/test_release.py tests/test_audit.py` when the README's version history,
    the version number or the set of tracked files changed.
  - While working on a change, run the test files for the code you touched (`python packaging/run_tests.py
    tests/test_x.py`, or `pytest -q tests/test_x.py` for one quick file with no windows), not the
    whole suite after every commit.
  - Run the full suite once, before pushing a set of code changes. If the branch build will run it anyway and the
    only change since a green local run is prose or a version bump, the targeted tests above are enough.
  - The window tests queue for Windows' screen drawing, which a whole session shares: the full run cannot go much
    below about 3.5 minutes (2026-12-03: the window tests' own time adds up to about 37 minutes; the queue is the
    whole session's, so separate hidden desktops do not help). `run_tests.py` uses one worker per logical core, at
    most 10 (`MOST_WORKERS`, the fastest measured on the owner's 8-core / 16-thread PC at 3.42.84: 4 workers
    117-129 s, 10 94-100 s, 16 104-111 s). A test that passes alone but fails only in the parallel run is a real
    fault to find, not one to rerun.
  - Tests marked `focus` (key presses) or `alone` (they time the window) run one at a time after the parallel ones.
    A test still running after 5 minutes is stuck: `tests/conftest.py` prints its stack and ends its worker, so it
    fails instead of holding the run (`TPT_STUCK_AFTER` sets the limit, for checking that). Five seconds before,
    `tests/stuck_report.py` prints the main thread's native stack, the windows Windows marks as not responding and
    the clipboard's owner: a test stuck inside Tk's `update()` shows nothing above it in Python's stack (CI,
    2026-12-06: `test_route.py`'s follow test, cause not yet known). Don't lower `TPT_STUCK_AFTER` while other
    window work runs: the shared screen queue makes a window test several times slower (a resize loop took 1.3 s
    alone, 22 s beside a full run), so it looks stuck when it isn't. Tests copy to a clipboard of their own
    (`conftest._private_clipboard`): Windows has one clipboard per session, the private desktop included. Tk 9.0.4
    crashes the process on `clipboard_clear` before a window's first `update`.
  - Start-up builds only the tab shown when the window's place is saved (`gui.App._make_tab`; `stats_tab`,
    `tt_tab`, `live_tab` and `live_window` are properties that build their tab). Code that only needs the tabs
    built so far uses `built_tabs()`. A tab built late must come out as at start-up (`tests/test_startup.py`).
    The others are built just after the window shows a part at a time (`_make_rest` / `_tab_steps`; Stats Pack and
    Live View pause with `yield` in `init_steps` / `_build_steps`), each part under about 65 ms, so a click is
    answered between them; a tab chosen part-built is finished at once. Keep a new long section of a tab's build
    behind a `yield`. Start-up loads no tool readers (station book, Stats Pack, berthing, XML, zipfile: `tests/test_startup.py::test_the_window_opens_without_loading_the_readers_its_tools_use`; a short list the window needs goes in a module of its own, as `rstools/berthing/issues.py`), no web code (urllib, http, email; `xml.sax.saxutils` pulls them in) and no
    `traceback` (use `errorlog.format_exc()`): `tests/test_hygiene.py` checks it. tkdnd is loaded by
    `gui_shell.require_tkdnd`, which skips tkinterdnd2's `platform` calls (two WMI queries, about 40 ms).
    The app is a folder since 3.42.143: its window shows in about 1.2 s (0.95 s warm), against 2.0 s (1.8 to 4.1)
    for the one-file exe it replaced (measured 2026-12-06 on a private desktop, `starttime`-style: start to window).
- **Pictures of the window** for checking a change to its look: `python packaging/ui_snapshots.py OUT [--label
  before] [--dialogs]` (OUT outside the repo). It runs on a hidden desktop with its own settings folder and captures
  each window with Windows' `PrintWindow`, so nothing on top of the app (the NVIDIA overlay, another window) shows
  in the pictures; checked on 2026-12-03 with a window covering the app (only the title bar's active colour
  differed). Compare two sets with `--label before` / `--label after`.
- **Drawing speed** on the owner's PC: `python packaging/draw_timing.py` opens the app on the real desktop and
  times each change of tool and each page's redraw by kind of control, with and without icons. Tk on Windows draws
  each control itself after Windows asks (a queued Expose), so a page shows piece by piece when its drawing takes
  longer than a screen refresh. Keep drawn images solid (paint the colour behind them in: an image with see-through
  pixels is blended pixel by pixel) and give wide 9-slice images a wide middle (`theme._WIDE`): each repeat of the
  middle is a separate draw. Every image draw costs about 0.05 ms on Windows (even an empty one: ttk draws each
  strip of a 9-slice image with one empty call more), so buttons, boxes and tabs have no top strip
  (`theme._top_cut`), buttons are drawn from an image their own height plus one spare row, cut at the sides only
  (`theme._exact_buttons`: 3 calls; every button of a style is one height), and text and drop-down boxes the
  same way (`theme._exact_boxes`); a section card is three bands, each taller than its place (`theme._card_rows`: 9 calls),
  the tools list is drawn as the buttons are (`theme._exact_rail`), and a tick box's, radio button's, progress bar's
  or grip's image is one row taller than the height its element asks for (one call, not two), and the focus outline's room is an
  empty image. A frame that only holds controls is
  `theme.Frame` (a plain Tk frame in the theme colour), not `ttk.Frame`; a `ttk.Frame`'s padding becomes a grid or
  pack gap (scaled by `theme.scale_spacing`) or an empty column sized with `theme.px` in a rescale (columns are not
  scaled for you), and `ScrollPage(body_padding=...)` keeps a padded `ttk.Frame` only where one is needed. A key of
  colours is one `widgets.ColourKey`. A table of tick boxes is one
  `widgets.CheckGrid`, and a row of days, formats or fleets one `widgets.Pills` (`day_pills`), not a control each. Help > Measure drawing speed... runs the
  same measurement in the exe (`cwn_compare/gui_timing.py`), for PCs without Python.
- **Pop-ups and menus on Windows 11** get Windows' rounded corners, edge and shadow: a borderless pop-up calls
  `theme.round_popup(win)` (its own edge only where that returns False; Tk puts a pop-up in its outer window only
  when first shown, so the corners are set on each `<Map>`), combobox lists are rounded by a class binding, and
  `theme._menu_frames` hooks each of Tk's own menu windows (#32768; `theme.tks_menu` leaves the system menu and the
  file dialogs' right-click menus to Windows) to paint its frame in the menu colour, since Tk draws the
  items itself and Windows would give it the old square frame (white in dark mode); Windows draws parts of that
  frame again without a WM_NCPAINT, so it is repainted after WM_PAINT and two set-up messages. It also redraws
  Tk's two-line dividers (items marked MFT_SEPARATOR) as one line in the edge colour. High contrast keeps Windows'.
- **The folder app** (3.42.143): `packaging/TrainPlanningTools.spec` builds `dist/TrainPlanningTools/`
  (`TrainPlanningTools.exe` and its contents folder `TrainPlanningTools-app`, no splash; the Python code stays packed
  inside the exe, so nothing in the folder is kept open and it can be renamed while the app runs).
  `packaging/make_portable.py` zips it reproducibly as `TrainPlanningTools-portable.zip` (one folder,
  *Train Planning Tools*, with both exes and the README), which the updater
  downloads, unpacks beside the app (`TrainPlanningTools-update`) and puts in place by renaming
  (`rstools/install.py`: each part becomes `.old`, undone if a rename fails; a script does it after the app ends if
  Windows refuses). From 3.42.143 to 3.42.146 each release also had a single `TrainPlanningTools.exe` (the
  "mover") that set the folder app up in place of a one-file copy; the owner retired it in 3.42.147, so a copy from
  before 3.42.143 is moved by hand (README, Updates). A release has three files: the zip, the SBOM, SHA256SUMS.
  Since 3.42.145 the spec also builds `TrainPlanningTools-cli.exe` (console) into the same folder; each exe carries
  its own 7.6 MB copy of the packed code: sharing it as loose files (`noarchive`) opened the window 0.15 s later and
  made an update unpack 1,085 files (1.1 s, not 0.15 s). The licence and notices are inside `TrainPlanningTools-app`;
  `install.RETIRED` lists what older versions left beside the exe, removed by `install.clean`.
- **The Windows shell** (3.42.147-148): `rstools/taskbar.py` (ITaskbarList3: progress, `Progress(taskbar=True)`),
  `rstools/winshell.py` (the main window subclassed: the taskbar preview's Stop button, Windows notifications from
  a notification-area icon, no registry) and `rstools/jumplist.py` (Recent outputs on the taskbar button), all
  through ctypes. The window procedure runs inside Tk's own event handling: it must never call Tk (tkinter's lock
  is held there, so it would deadlock); it makes Windows calls only and hands work to the window through a queue
  the pump reads (a ctypes callback that calls Tk crashes Python outright: "PyEval_RestoreThread ... the GIL is
  released"). Tests change APPDATA and USERPROFILE: a jump list needs their Recent folder made first. Opening real
  menus from a test by posted messages (SC_KEYMENU, a click on the menu bar) ended the test process with or without
  the app's hook (2026-12-06): test menu decisions as plain functions (`theme.tks_menu`) instead.
- **Updates** put the new folder in place by renaming (`rstools/install.py`); where Windows refuses, a script does
  it after the app ends (`updater._install_with_script`): each part remembers what it did, so a try again never
  moves one twice, and giving up puts the old version back. `tests/test_robustness.py` runs the real script with a
  file held open. An update waits while another copy runs from the same folder (`install.others_running`).
- **Packaging checks** (run by `build_windows.bat` and the workflow): `python packaging/make_sbom.py <out>.cdx.json`
  then `python packaging/check_sbom.py <out>.cdx.json`. The SBOM must list every runtime pin in
  `packaging/build-requirements.txt` at exactly its version, plus Python, Tcl/Tk, tkdnd, PDFium and the PyInstaller
  bootloader. Add a new runtime dependency to `build-requirements.txt`, and any new native library to `make_sbom.py`
  and the `NATIVE` list in `check_sbom.py`.
- With Tcl/Tk 8.6 (Python 3.14.6, the builds' Python until 3.42.71) a GUI test could fail with a Tcl `TclError` reading
  Tcl's own files (TEST-49); Tcl/Tk 9 (Python 3.14.10) reads them from its DLL. The tests still retry it and list
  each retry at the end of the run. Do not turn a real window failure into a skip.

## Security and file-safety invariants

- **Local outputs only:** never write outputs to network or UNC paths (`\\server\share` or mapped network drives). Resolve output folders through `rstools.fsutil.output_folder()` and support the app's portable Downloads behaviour.
- **Formula and XML safety:** all text copied from CWNs, XMLs, train lists, or PDFs must pass through `rstools.fsutil.clean_cell()` and `rstools.fsutil.plain_text()` so strings beginning with `=`, `+`, `-`, or `@` remain text. Strip control characters that could make output files invalid. `clean_cell()` also cuts text longer than an Excel cell holds (32,767 characters) with a note, since Excel calls such a file damaged.
- **Archive guards:** validate zipped Office inputs (`.xlsx`, `.xlsm`, `.xlsb`, `.docx`) with `rstools.fsutil.check_office_file()` or `rstools.fsutil.check_zip()` before unpacking.
- **XML guards and size limits:** read Attune XML through `rstools.safexml.check_file()` and the XML parts of Office files through `rstools.safexml.fromstring()`, so a `DOCTYPE` / `ENTITY` declaration or an oversized file is refused before it is parsed. Keep every input size limit in `rstools/limits.py` (overridable in `limits.json`), never as a new literal in a reader.
- **Atomic writes and no overwrites:** never overwrite existing user outputs. Use `unique_stem()` and `atomic_path()` / `write_zip()`. These flush the finished temporary file to the disk (`flush_to_disk()`) before it takes its name, so a power cut just after a save can't leave a damaged output; a new way of saving must do the same.
- **Unique temporary files:** temporary probe and write files must be created securely and uniquely. Never open or overwrite a predictable filename, and always remove it afterwards.
- **Real planning data:** never commit real CWNs, TRENT prints, Attune XML, or other sensitive timetable data. Use synthetic fixtures only. Repository ignore rules must cover relevant Office and XML files in all directories, not only the repository root.

## Architecture and consistency rules

- **Window code and backend are separate.** Parsing, matching, calculating and writing outputs live in backend
  modules that never import `tkinter`, `tkinterdnd2` or a window module, not even inside a function
  (`tests/test_hygiene.py::test_the_backend_never_loads_the_window_code`). Window modules are the `gui*.py`,
  `gui_tab.py` / `tab_*.py`, `popout.py`, `routepane.py`, `stock_*.py`, `*_window.py` / `window.py` files, the
  dialogs, and the shared widgets (`widgets`, `theme`, `icons`, `notify`, `help_text`, `autocomplete`,
  `table_editor`); `test_only_modules_named_as_window_code_load_tkinter` keeps it to these names. When a window
  needs a decision (for example the track map's follow and compare logic in `rstools/trackmap/follow.py`, or table
  rows in `rstools/table_rows.py`), put it in a backend module and call it from the window.
- **Windows that open and close leave nothing behind.** Tcl holds every callback, so a variable trace or a binding
  left on a closed window keeps it in memory until the app closes. In a window that can close (dialogs, Settings
  pages, the guide, the track map, Live View popped out), set traces with `widgets.watch(var, owner, fn)` (removed
  with `owner`) and remove bindings by the id `bind()` returns. Repeating timers run only while there is work (see
  `QueuePump`, and the track map's `_spawn` / `_poll`). `tests/test_leaks.py` opens and closes these windows and
  checks no callbacks are left.
- **Scrolling works with a touchpad too.** Tk 9 on Windows sends a precision touchpad's two-finger scroll as
  `<TouchpadScroll>`, not `<MouseWheel>`: wherever the app binds the wheel, bind `<TouchpadScroll>` as well
  (`widgets.touchpad_deltas`, `scroll_by_pixels`). `tests/test_audit.py` checks a page scrolls and a drop-down's
  choice does not change.
- **Widgets cost time to make.** A ttk widget takes about 1.9 ms to create on Windows (measured 2026-12-03, in
  Tk's own code: the same in Tk 8.6 and 9, any theme), a classic Tk widget about 0.02 ms. The window's start-up
  is mostly this, so keep the widget count down in what start-up builds. Swapping widget kinds does not pay,
  though: the start-up tab's 62 ttk labels were replaced on 2026-12-06 by plain Tk labels drawn pixel for pixel
  alike (making them took 6.7 ms, not 77 ms), and the window built no sooner (0.823 s against 0.819 s, median of
  three profiles; the frozen exe the same): the time moved to Tk's later work. It was not kept. In output writers, give many cells the
  same look by setting it on one cell and copying its `_style` (as `xlstyle.add_sheet`, `report._table` and the
  station book do): setting fonts, borders and fills cell by cell is the slowest part of a save.
- **One reader or rule per thing; do not add a second copy:**
  - Attune XML trains, legs and unit diagrams: `rstools/attune_xml.py` (`records`, `UnitDiagramParser`), used by the
    station book, berthing chart and Stats Pack.
  - Times: `rstools/clock.py`, one reader per source (`xml_secs`, `cif_secs`, `print_secs`, `plain_secs`,
    `cell_hhmm`, `typed_secs`). Times past midnight are continued only with `clock.unroll` / `unroll_calls`, where
    only working times move the day and public times never do.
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
  section). The README keeps only setup, the command line, *Known issues* and the version history. Document a new
  feature in the guide; document a new flag in the README.
- **Known issues:** the README's *Known issues* lists what is open now (none since 3.42.100). Items the owner closed
  to come back to later (signing, screen readers, other high-contrast themes, older Windows 10 high-DPI, the TEST-49
  test start-up fault, and what the third audit left open) are kept under *Parked for later* at the end of `CHANGELOG.md`; don't work
  on them unless the owner asks. Update the right list when you fix, add or park one.
- **CLI subcommands (`TrainPlanningTools.py`):**
  - Raise domain errors (for example `RunError`, `ReorderError`, `StatsPackError`, `StationBookError`, `BerthingError`, or `TimetableRunError`) inside helpers rather than calling `sys.exit()` directly.
  - Validate invalid flag combinations up front before reading large input files.
  - Add matching `.exe` smoke tests to both `.github/workflows/build-windows.yml` and `build_windows.bat` for every new subcommand or major mode.
  - Document new subcommands and flags in `README.md`.
- **Live View parity:** expose any new comparison mode in `rstools/live/adapters.py` and `rstools/live/gui_tab.py`, using the same underlying matching engine as the reports.
- **Portable data:** keep user-editable files, settings, rule sets, and `error.log` inside `TrainPlanningTools-data` beside the executable (via `rstools.branding.settings_dir()`), falling back to an app-local or platform-appropriate location when needed.

## Words (window text, messages and outputs)

Decisions made in 3.17.1, 3.37.0, 3.38.8 and the UI audit of 3.42.97; agreed by the owner on 2026-12-03. Follow
them in new text; the README's version history has the detail.

- UK English. Railway terms as the industry writes them: CWN, TRENT, Attune, VPT, TIPLOC, SNGX / TLGN, Section 4,
  berthing chart, outberth (one word).
- Sentence case for buttons, tabs, menus and headings (*Open berth list in Excel*); names keep their capitals.
- One name for each thing, the same everywhere: *Saved settings* (once *Load/Save*), *Back to built-in* (every
  reset), *Highlight colour*, *Swap the two files*, *Locations on this chart...*. Renaming one means renaming it
  everywhere, the guide and the README included.
- A task starts with what it does (*Compare...*, *Check...*, *Create...*, *Add...*), and its run button says the
  same. The task name is the same on its own tab and in Live View.
- Counts in words with the right plural (`naming.plural`: *1 train*, *2 trains*, never *train(s)*); a run summary
  leaves out counts of 0 (`naming.nonzero`).
- Output name hints show the parts in square brackets: *[operator] [timetable] Station Working Book - [station]*.
- Messages say what happened, then what to do next, in plain words: no "successfully", no exclamation marks, no
  blame, no internal names (setting keys, exception types). A file named in a sentence reads as words
  (`naming.plain_file_name`).
- "..." ends a button or menu item that opens a window or asks for more. "e.g." is fine in hints and tooltips.
- Tooltips are one or two sentences. Fuller help goes in the user guide (`rstools/guide.py`), which F1 opens at the
  task's section; the README holds setup, the command line and the version history only.
- Text written into output files (CWNs, reports, charts, books) changes only when the owner asks: planners compare
  outputs, and an output changed by wording alone shows up as a difference. One known exception is left as it is:
  the CWN change *No longer runs* / *Now runs on the chosen day(s)* (`cwn_compare/compare.py`).

## Releasing (standing instruction from the owner)

- Every finished change is merged into `main` and built as the app automatically, without asking: commit on the
  `claude/**` working branch and push it. The *Build portable Windows app* workflow builds every pushed branch and,
  after a green build of any branch other than `main`, merges it into `main`, builds `main` and publishes the release.
- A release is made once per version, so each new set of changes bumps `__version__` in `cwn_compare/__init__.py`
  (patch number for fixes and small features) and adds its entry at the top of the README's *Version history*.
- **Push once per request, not once per item** (the owner's choice: each push takes about 7 minutes to release - the
  branch build, with the exe built while the tests run, then promote; `main` reuses the branch's exe in about 30
  seconds, so it is not tested twice). For a request with several items, work through them locally with one
  commit per item, each checked with ruff, mypy and the tests for the code it touches. Then run the full suite once
  (`python packaging/run_tests.py`, never plain `pytest -q tests`: in parallel it takes about 4 minutes),
  bump the version once, write one *Version history* entry covering every item, and push at the end. Run
  `build_windows.bat` locally first when the packaging, the workflow smoke tests or the exe's start-up changed.
  Don't wait on GitHub between items.
- **What a push runs** (the owner's choice, 2026-12-06; `packaging/ci_scope.py` decides, in the `reuse` job): a push
  that changes only prose (README, CHANGELOG, CLAUDE.md, CONTRIBUTING, SECURITY, `packaging/qt-preview-notes.md`,
  the pull request template) runs lint and `tests/test_release.py` / `tests/test_audit.py` only (about 2 minutes),
  is merged, and is never released. The tests with the oldest versions `requirements.txt` allows
  (`.github/workflows/lowest.yml`, the slowest job) run only when `requirements.txt` or `pyproject.toml` changed, on
  any run that is not a plain push, and every Monday on `main`; without them a push takes about 4½ minutes, not 6½.
  `release` and `promote` name every result they need, so a skipped check never counts as passed.
- After pushing, check the workflow run; if it fails, fix the cause and push again (never skip tests to get green).
- Write a commit message to a file and use `git commit -F <file>` (or `-m` from Bash). Piping it to `git commit -F -`
  from PowerShell once failed in another of the owner's apps, and the wrong commit went out.
- This holds for a branch pushed from any account (another Claude user on a separate account included): start the
  branch from the latest `main` and bump `__version__` above `main`'s. When `main` has moved on, `promote` checks the
  merge result (ruff, mypy, pytest) before pushing it and refuses a version lower than `main`'s.
- GitHub's own token cannot push changes to `.github/workflows`. Unless the `AUTO_MERGE_TOKEN` secret is set, a change
  to a workflow file is merged into `main` with a pull request (open and merge it) once its branch build is green.

## Train Planning Tools Qt 6 (the owner's decisions, 2026-12-06)

The window is being rebuilt with Qt 6 (PySide6). The research and the plan are in the private report *Train
Planning Tools: UI framework options*.

- **While it is built:** the Qt window lives on `main`, in this repository, in its own package (`tpt_qt/`), with its
  own version number starting at 0.1 (`tpt_qt.__version__`, never compared with `cwn_compare.__version__`). It calls
  the same backend as the Tk window; it never imports the Tk window code, and the Tk window never imports it. It is
  tested on every build but left out of the released zip until the owner says it is ready. PySide6-Essentials,
  shiboken6 and pytest-qt are approved (pinned in `packaging/qt-requirements.txt`); any other new dependency needs
  the owner's approval first.
- **When it is ready, the Tk app is kept:** the last Tk release is branched off as `tk-classic`, which keeps
  receiving fixes and is released on its own (its own tag prefix and asset name, and an update check that offers a
  classic copy only classic releases, and a Qt copy only Qt releases). `main` becomes the Qt app.
- **The two never touch each other automatically.** Nothing (no workflow, script or session) merges, cherry-picks
  or copies changes between `main` and `tk-classic`, in either direction, without the owner's confirmation in chat
  for that change. A fix made on one line is offered to the owner for the other, never brought across unasked.
  Until `tk-classic` exists, the backend is shared on `main` and its fixes reach both windows; that is intended.
- **Working on it locally:** a worktree's own `.venv` (Python 3.14.10): `python -m venv .venv`, then
  `.venv\Scripts\python.exe -m pip install --require-hashes -r packaging\build-requirements.txt` and
  `... --require-hashes --no-deps -r packaging\qt-requirements.txt` (offline from a downloads folder with
  `--no-index --find-links`). Run commands from PowerShell with that venv's Python (`python` in Git Bash is the
  Microsoft Store stub). Run the window with `python -m tpt_qt`; `--selftest` opens it and draws a map scene.
- **Qt tests** are `tests/test_qt_*.py` (each starts with `pytest.importorskip("PySide6")`, so the job with the
  oldest allowed versions, which installs no Qt, skips them). `tests/conftest.py` marks them `qt`, and
  `run_tests.py` runs them in pytest processes of their own, with pytest-qt left out of the Tk runs
  (`-p no:pytest-qt`): a Tk window's `destroy` crashed a CI worker that had Qt loaded (2026-12-06), so no process
  holds both toolkits. Qt tests must not be marked `focus` or `alone`. They use Qt's normal Windows platform on
  `run_tests.py`'s private desktop, Direct3D 11 on WARP and Qt Quick's basic render loop (`tests/conftest.py`):
  the off-screen platform draws Qt Quick with the software renderer, which leaves out the map's geometry, and a
  picture of a Qt Quick window (`grabWindow`) never came back on the private desktop with the render thread. Take
  a picture only after the window's first frame (`qtbot.waitSignal(view.frameSwapped)`). Scene-graph code keeps a
  Python reference to every node, geometry, material and attribute set it hands Qt: PySide frees what Python lets go
  of, and a freed one ends the process. `frameSwapped` comes from the render thread: connect it queued.
  With `--cov`, `run_tests.py` reports coverage and checks its floor once, in the last run, so the Qt runs' data is
  counted (the first run checking it alone failed a build at 74%). A menu is tested as it is made (a function that
  returns the QMenu, as `LiveTab.list_menu_for`), never shown: a shown menu waits for a click, and patching
  `QMenu.exec` does not take in PySide.
- **One set of rules for both windows** (3.42.151-159): what each Tk tab decided is in backend modules both windows
  call: Stock Tools `cwn_compare/stock_state.py`, `stock_checks.py`, `stock_drop.py`; Stats Pack
  `rstools/statspack/choices.py`; Timing Tools `rstools/timetable/choices.py`; Live View `rstools/live/choices.py`
  and `routeview.py`; the track map `rstools/trackmap/style.py`, `playclock.py`, `panel.py`, `session.py`,
  `picking.py`. A change to a tab's rule, words or checks goes there, never into one window only. Each Qt tab has a
  parity test: its files the same, cell for cell, as the engine's given the same choices. Since 0.11 every part of
  the Tk app is in the preview.
- **The map is drawn with Qt Quick's scene graph from Python** (`tpt_qt/trackmap/scene.py`), chosen by the stage 1
  spike (2026-12-06, a made-up page of 15,000 strokes, 600 names and 200 trains, 4x MSAA, 144 Hz screen): the page
  builds in 11 ms (Qt Quick Shapes: 269 ms), pans, zooms and plays at 144 fps on the RTX 4070 and on WARP alike,
  with 0.1 to 0.3 ms of Python per frame. Trains are nodes that are only moved, never rebuilt.
- **Measured at 0.5** (2026-12-06, both exes built locally, `qt_timing.py`): window shown in 0.45 s warm, 0.55 s first
  (Tk 1.16 / 1.24 s); idle CPU 0 % (Tk 0.2 %), working set 95 MB (Tk 101 MB), private 43 MB (Tk 66 MB); preview zip
  50.7 MB. `qt_timing.py map` needs the display on and the window in view: Windows reports a covered window when the
  display is off, and Qt then draws no frames (it says so instead of timing).
- **The preview:** `packaging/TrainPlanningTools-qt.spec` (its own EXCLUDES and DROP lists) builds
  `dist/TrainPlanningTools-qt/`; the workflow's `preview` job builds it from every branch push, runs `--selftest`,
  checks the zip's size (about 49 MB at 0.1, the aim 60 MB) and uploads `TrainPlanningTools-qt-preview.zip` as it is (`archive: false`, so the download is one zip, not a zip
  in GitHub's zip; the SBOM is *TrainPlanningTools-qt-sbom*). The
  `make_version_file.py`, `make_notices.py`, `make_sbom.py`, `check_sbom.py` and `make_portable.py` scripts take
  `--qt` for it. `python packaging/qt_timing.py start|idle|map|size` measures it against the Tk app.
- **Releasing:** a push that changes only the Qt window keeps `cwn_compare.__version__` and adds no README version
  history entry: promote merges it into `main`, which builds without a new release. Bump `tpt_qt.__version__` and
  add its line to `packaging/qt-preview-notes.md` instead. A push that also changes the Tk app or the backend bumps
  the Tk version as usual.
- **The Tk spec's EXCLUDES** lists `tpt_qt`, `PySide6`, `shiboken6` and `pytestqt`, and the `build` job fails if
  any Qt file reaches the Tk folder. Remove them from EXCLUDES when the Qt window ships (`make_sbom.py` reads it).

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
  real data and stay outside the repository (it refuses a folder inside it).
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