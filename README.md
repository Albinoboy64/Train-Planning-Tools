<img src="https://raw.githubusercontent.com/Albinoboy64/Train-Planning-Tools/main/packaging/logo.png" alt="Train Planning Tools logo" width="96" align="right">

# Train Planning Tools

A portable Windows desktop app for GTR train planning (formerly *Rolling Stock Tools* and *CWN Compare*). It has four tools, listed down the left of its window:

* **Stock Tools** compares two **Carriage Working Notices (CWNs)**, puts a multi-day CWN's day variants in order ([see below](#putting-day-variants-in-order)) and makes **TRACS-RS style station working books** from an Attune XML ([see below](#station-working-book-tracs-rs-layout)). A comparison produces:
  1. **A comparison CWN.** This is the updated CWN with every amendment highlighted in a colour you choose. Tabs that contain changes are highlighted too.
  2. **A change report.** This is a separate Excel workbook summarising every change by category, by location tab and by train.
* **Stats Pack** builds the rolling stock stats pack (the same tabs and figures as the TRACS-RS stats pack), **unit reports** (washes and CETs, depot returns and swaps, captive units, the 171 fuel check) and **capacity reports** from an Attune diagram XML and the TRENT unit diagram prints (SNGX and TLGN). It can also compare two plans, or two stats packs, to show the mileage and other effects of a new plan. See [Stats Pack](#stats-pack).
* **Timing Tools** checks a timetable against the Network Rail timetable, Attune **train prints** or an Attune **train list** (each as the reference) and writes the approved *Consolidated TT Comparison* workbook. It also compares two sets of train prints (PDF or Word) or Attune VPT exports, two Attune train list exports (Excel or CSV), two sets of **Section 4** documents and two sets of **Timetable Planning Rules**, and runs the **Section 4 check** (the trains running in a possession window). See [Timing Tools](#timing-tools).
* **Live View** shows any of these comparisons inside the app, train by train, and refreshes as you save the files. See [Live View](#live-view).

## Running it (no admin rights needed)

1. Download `TrainPlanningTools-portable.zip` from the latest release on the [Releases](https://github.com/Albinoboy64/Train-Planning-Tools/releases) page and extract it anywhere you can write to, such as your Desktop, Documents or a network drive. It holds one folder, **Train Planning Tools**, with `TrainPlanningTools.exe` (and this guide) in it: everything the app keeps is saved in that same folder, so the whole app is in one place. (`TrainPlanningTools.exe` is also on the page on its own.) Whatever it runs from, its outputs are only ever saved on your PC (see [Where outputs are saved](#where-outputs-are-saved)).
2. Double-click `TrainPlanningTools.exe`. Nothing is installed, and no admin rights or Python are needed.

### "Windows protected your PC" / unknown publisher

Windows shows this warning for any downloaded program that isn't **digitally signed** with a code-signing certificate. The app itself can't switch the warning off. The exe carries its name, version, publisher ("GTR Train Planning") and icon in *Properties → Details*, and its start-up code is built specially to avoid false antivirus alerts. The publisher only shows as verified once the exe is signed.

Updates installed with *Help > Check for updates* never show this warning: the app downloads them itself, so they don't carry the "downloaded from the internet" mark. Only the first download from the browser does.

Ways to stop the warning, from quickest to most complete:

1. **Unblock it once.** Right-click `TrainPlanningTools.exe` (or the zip, *before* extracting it), choose **Properties**, tick **Unblock**, then **OK**. Windows won't warn again for that copy.
2. **Run it from a GTR network share.** Programs on an internal file share don't carry the "downloaded from the internet" mark, so SmartScreen doesn't prompt. Unblock it once, copy it to the shared drive, and the team runs it from there.
3. **Ask IT to allow it.** IT can publish the exe through Company Portal / Intune, or allow it by its file hash or publisher. Each release's notes on GitHub give the exe's SHA-256 hash for this.
4. **Sign it (removes "unknown publisher" for good).** Get a code-signing certificate, either from GTR/Govia IT or from a public certificate authority such as DigiCert or Sectigo. Then add two repository secrets on GitHub: `SIGNING_CERT_PFX_BASE64` (the `.pfx` file, base64-encoded) and `SIGNING_CERT_PASSWORD`. Every build is then signed and time-stamped automatically. To base64-encode the certificate in PowerShell, run
   `[Convert]::ToBase64String([IO.File]::ReadAllBytes("cert.pfx")) | Set-Clipboard`.
   A certificate from an internal GTR certificate authority is trusted on GTR-managed PCs. A public one is trusted everywhere. A brand-new public certificate can still show a SmartScreen notice until it builds up reputation.

Your option choices, theme, recent files, rule sets, fleet data and the error log are kept in a **TrainPlanningTools-data** folder beside the exe, so the app is portable: move or copy the exe and that folder together. An exe run from a network drive keeps that folder in your **Downloads** folder on this PC instead, so your settings and error log never go on the share. If the exe's folder cannot be written to, they are kept in `%LOCALAPPDATA%\TrainPlanningTools` instead (nothing is written to the registry). Every file you drop on the app or choose with a Browse button (CWNs, XMLs, VPTs, train lists, PDFs, track diagram books) is also copied into the data folder's **Imported files** folder, in the background: the app goes on reading the original while it is there, and the copy once it has been moved or deleted, so remembered files and track maps keep working. From a dropped folder, only the kinds of file the app reads are copied. A changed original replaces its own copy; files over 4 GB (`IMPORT_KEEP_MAX_BYTES`) are not copied. A copy not used for 180 days is removed, and the copies together are kept under 2 GB (`IMPORT_TOTAL_MAX_BYTES`, the least recently used removed first). *Settings > General > Keep a copy of each file brought in* turns the copying off. You can delete *Imported files*, or anything in it, whenever you like. The first time the data folder is made, settings already saved in `%LOCALAPPDATA%` are copied into it. *Settings > Open settings folder* shows where they are. Recent-file lists show each file's name (with its folder where two share a name); *Settings > General > Show full paths in recent files* shows the whole path instead. A file that has been moved, renamed or deleted is listed in red with that note, and hovering over a file shows its full path beside the list. Help tips never open over a drop-down list. Press **F5** or **Ctrl+Enter** to run the current tab. *Settings > Theme* switches between *Follow Windows*, *Light*, *Dark* and *High contrast*.

**Menus and keyboard.** *Settings* opens the **Settings** window (also **Ctrl+,**), and has quick theme and text size choices and a shortcut to each page; *Saved settings* keeps each tab's files and options to load or run again; *Help* has the user guide, shortcuts and drag and drop, updates and the error log.

**Settings window.** Every setting in one place, a page each: *General* (theme, text size, open the output when a run finishes, notifications, full paths in recent files), *Updates* (check at start, check now, GitHub access token), *Fleet data*, *Depots*, *Stabling locations* and *Corridors* (edited as tables in the app: double-click a cell to change it, add, delete or move rows, *Back to built-in*, *Save*; *Open in Excel* is still there for big changes), *Berthing locations* (each chart's sheets and berths - see [Berthing charts](#berthing-charts)), *Berthing notes*, *Rules* (the Network Rail rules and Section 4 rule sets) and *File limits* (the largest files the app reads). *Open settings folder* shows where they are kept. The *Output name* box shows the name an output gets (greyed) until you type your own, and the folder box shows *Downloads* until you choose one. *Settings > Clear remembered inputs...* empties every box the app filled in from earlier runs (files, recent-file lists, folders, names, stations, berthing locations left out or added, Stats Pack's groups, stations and dates) and keeps colours, options, operator choices, saved settings and everything in Settings. Shortcuts: **F5** or **Ctrl+Enter** run the tab, **Esc** stops a run, **Ctrl+1** to **4** or **Ctrl+Tab** switch tabs, **Ctrl+F** finds a train in the Live View and **Space** confirms it (*Help > Shortcuts and drag and drop* lists them all).

**Accessibility.** *Settings > Text size* makes all text in the app *Small*, *Normal*, *Large* or *Extra large* (also **Ctrl +**, **Ctrl -** and **Ctrl 0**); boxes, columns and tables grow with it. *High contrast* is white text on black with yellow buttons and focus outlines and cyan selections (the Windows high-contrast colours), and *Follow Windows* switches to it automatically when Windows high-contrast mode is on. Both only change the app window, not the outputs. The app uses the Windows fonts: Segoe UI Variable (Windows 11) or Segoe UI for text and Cascadia Mono or Consolas for logs.

### Updates

*Help > Check for updates...* finds the latest release, shows what's new and installs it in place (the app closes and reopens on the new version). The repository is public, so no account or token is needed. (For a private copy of the repository, add a read-only access token once in *Settings > Updates*: on GitHub go to *Settings > Developer settings > Personal access tokens > Fine-grained tokens*, give it access to that repository only with *Contents: Read-only*, and paste it in. The token is stored encrypted for your Windows login (DPAPI) and is only ever sent to GitHub.)

**Upgrading from 3.11.0 or earlier:** those versions look for updates in the app's previous repository, which is now private, so they report that GitHub did not allow access. Download **TrainPlanningTools.exe** from this repository's [Releases](https://github.com/Albinoboy64/Train-Planning-Tools/releases) once and replace the old exe; your settings are kept, and updates work from the app again after that.

### Where outputs are saved

Every output (comparison CWNs, change reports, tidied CWNs, station books, berthing charts, stats packs, unit and capacity reports, timetable comparisons) is saved **on your PC only**. Leave *Save to folder* blank to save to your **Downloads** folder (where Windows keeps it, even if IT has moved it). A folder on a network or shared drive (a `\\server\share` path or a drive letter mapped to one) is refused, whether it is chosen, typed or was saved in your settings, and the box goes back to blank. A batch of CWN comparisons with no folder chosen goes into a folder in Downloads named after the updated CWNs' folder. On the command line, `--out` must also be a local folder. Settings stay in the app's data folder as before.

### Dragging and dropping files

Files can be dropped on any tab. Dropped on a file box (or its label or *Browse* button), a file **replaces** what is in that box (a box that takes several train prints adds it). Dropped anywhere else, each file goes to an empty box that takes it; when every such box is full it **replaces** the file in the box it belongs in (e.g. a second CWN replaces the *Updated CWN*). Two files for a pair of boxes go in date order, the older first.

## Using the app (Stock Tools tab)

How to use each tab (Stock Tools, Stats Pack, Timing Tools, Live View and the track map) is in the app: **Help > User guide**, or press **F1** for the guide of the tab you are on. Rest the mouse on any control for a short explanation of it. The headings below are the guide's sections.

### How trains are compared

In the app: *Help > User guide > Stock Tools > How trains are compared*.

### Change types

In the app: *Help > User guide > Stock Tools > Change types*.

### Comparing two folders of CWNs (batch)

In the app: *Help > User guide > Stock Tools > Comparing two folders of CWNs (batch)*.

### Checking only some days of the week

In the app: *Help > User guide > Stock Tools > Checking only some days of the week*.

### Putting day variants in order

In the app: *Help > User guide > Stock Tools > Putting day variants in order*.

### Station Working Book (TRACS-RS layout)

In the app: *Help > User guide > Stock Tools > Station Working Book (TRACS-RS layout)*.

### Berthing charts

In the app: *Help > User guide > Stock Tools > Berthing charts*.

### Platform workings

In the app: *Help > User guide > Stock Tools > Platform workings*.

### Add a new round to an earlier comparison

In the app: *Help > User guide > Stock Tools > Add a new round to an earlier comparison*.

### Change report contents

In the app: *Help > User guide > Stock Tools > Change report contents*.

## Stats Pack

In the app: *Help > User guide > Stats Pack*.

### Input files

In the app: *Help > User guide > Stats Pack > Input files*.

### Using the Stats Pack tab

In the app: *Help > User guide > Stats Pack > Using the Stats Pack tab*.

### Mileage for a period

In the app: *Help > User guide > Stats Pack > Mileage for a period*.

### Comparisons

In the app: *Help > User guide > Stats Pack > Comparisons*.

### Unit reports (washes and CETs, depot returns / swaps, captive units, fuel check)

In the app: *Help > User guide > Stats Pack > Unit reports (washes and CETs, depot returns / swaps, captive units, fuel check)*.

### Output formats

In the app: *Help > User guide > Stats Pack > Output formats*.

### Fleet data

In the app: *Help > User guide > Stats Pack > Fleet data*.

### Output files

In the app: *Help > User guide > Stats Pack > Output files*.

### Comparing two timetables (unit and capacity reports)

In the app: *Help > User guide > Stats Pack > Comparing two timetables (unit and capacity reports)*.

### Capacity report

In the app: *Help > User guide > Stats Pack > Capacity report*.

## Timing Tools

In the app: *Help > User guide > Timing Tools*.

### Check the GTR timetable against the Network Rail timetable

In the app: *Help > User guide > Timing Tools > Check the GTR timetable against the Network Rail timetable*.

### Check a timetable against train prints or an Attune train list

In the app: *Help > User guide > Timing Tools > Check a timetable against train prints or an Attune train list*.

### Compare two sets of train prints (PDF or Word) or Attune VPT exports

In the app: *Help > User guide > Timing Tools > Compare two sets of train prints (PDF or Word) or Attune VPT exports*.

### Compare two Attune train list exports (Excel or CSV)

In the app: *Help > User guide > Timing Tools > Compare two Attune train list exports (Excel or CSV)*.

### Compare two sets of Section 4 documents (PDF)

In the app: *Help > User guide > Timing Tools > Compare two sets of Section 4 documents (PDF)*.

### Compare two sets of Timetable Planning Rules (PDF)

In the app: *Help > User guide > Timing Tools > Compare two sets of Timetable Planning Rules (PDF)*.

### Section 4 check

In the app: *Help > User guide > Timing Tools > Check an Attune XML against Section 4 possessions*.

## Saved settings, notifications and help

In the app: *Help > User guide > Saved settings, notifications and help*.

## Live View

In the app: *Help > User guide > Live View*.

### Track map view

In the app: *Help > User guide > Live View > Track map view*.

## Known issues

Still open after the second code audit (complete in 3.42.96):

* **Updates are not yet signed**: Help > Check for updates checks each download against GitHub's checksum, and a signed copy of the app accepts only signed updates, but the releases themselves are not signed yet (that needs a code-signing certificate).
* **Screen readers**: the window is built with Tk, which gives Windows' screen readers (Narrator, NVDA, JAWS) little to read: most buttons, boxes and lists have no accessible name, and the track maps have no text other than the Trains list beside them. Every control can be reached with the keyboard (Tab, Alt+letter, F5 to run, F1 for the guide).
* **High contrast**: the app's High contrast theme uses the colours of Windows' High Contrast Black. It does not take the colours of another contrast theme chosen in Windows (such as Desert or Dusk), and the track maps keep their own colours on a white page.
* **High-DPI**: the app follows each display's scaling and redraws itself when moved to a display with other scaling; every window was checked at 100%, 150% and 200% and at each text size in 3.42.90. Older Windows 10 versions ignore the call that colours the title bar, so it can stay light in the dark theme there.
* **For developers (TEST-49, believed fixed in 3.42.72)**: with Tcl/Tk 8.6 (Python 3.14.6, which the builds used until 3.42.71), a Tk window sometimes could not start in the tests because Tcl could not read its own library files from disk, about one window a build. Python 3.14.10 comes with Tcl/Tk 9, which reads its library from inside its DLL, and no window needed a second try in the local runs on it. The tests still start such a window again (up to five tries), list it at the end of the run, and fail rather than skip when it still cannot start.

## Licence

Train Planning Tools is free software under the [GNU General Public License v3.0](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/LICENSE): you may use, share and change it under the terms of that licence. It comes with no warranty; always check its results before relying on them.

## Third-party software

Train Planning Tools is built with open-source software (Python, Tcl/Tk, openpyxl, xlrd, pyxlsb, tkinterdnd2, ReportLab, pypdf, pypdfium2 / PDFium, Pillow and PyInstaller), each used under its own licence. The list and licences are under **Help > Third-party software and licences**, and in [`rstools/assets/THIRD_PARTY_NOTICES.txt`](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/rstools/assets/THIRD_PARTY_NOTICES.txt).

## Version history

The last ten versions are below; earlier ones are in [CHANGELOG.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/CHANGELOG.md).

**3.42.99** - A more modern window: tools down the left, a message bar, quicker page changes
* **Tools down the left**: Stock Tools, Stats Pack, Timing Tools and Live View are listed down the left of the window, each with its icon over its name, the one shown shaded with a bar beside it, as Windows 11 apps list their sections. Ctrl+1 to Ctrl+4, Ctrl+Tab and opening on the last tool used work as before. The window is a little wider to make room for the list.
* **Quicker page changes**: the window is painted once when the new page is in place, not piece by piece (about 40% quicker, and no half-drawn page).
* **A message bar instead of a box**: a run that ends with warnings, or fails, while you are using the app is shown in a bar across the top of the window (amber or red, with Show all for a long message and a cross to close it), so nothing has to be closed before you carry on. In the background a box is still shown, as before.
* **Live View**: before a comparison the details table shows the Live View icon and what to do in its middle; the sideways scrollbar under it shows only when a column does not fit.
* **Icons and controls drawn by Tk**: icons, tick boxes, buttons and boxes are SVG drawings that Tk draws itself. They look the same (all 372 images were compared), with a little less work at start-up.
* **Looked at and left as they are**: Windows' own notifications (Tk cannot tell when one is clicked, so it could not bring the app forward as the corner notice does), and building the hidden option sections later (they cost nothing when a page is changed).

**3.42.98** - Regression check and polish after the window review
* **Regression check**: every command-line task was run on the real test files with 3.42.96 and this version: the outputs are the same apart from stored times, and the logs differ only in the wording below.
* **Stats Pack at 150% and wider**: the fleet tick boxes no longer drop out of sight when the window is made wider or larger text is used; the two columns now share the width evenly.
* **Plural counts everywhere**: the logs and the command line say *1 train*, *3 cells*, *2 differences* instead of *train(s)*, and a station book error that applies to one station only now reads as a sentence.
* **Track map window**: a VPT dropped on the window goes into the VPT box (it was refused), both file boxes show the *Drop a file here* hint, and an empty library says *No track maps*.
* **Smaller touches**: the change types' reset button is also *Back to built-in*; Live View's empty-pane hint is grey, so it no longer reads as a heading; the station book's lists have an edge like the boxes round them, in the accent colour when in use.
* **For developers**: the window snapshot tool waits for each window to settle before taking its picture.

**3.42.97** - Window and wording review: clearer forms, messages and Live View
* **Changed: when a run ends**: the *Finished* box now shows only when the app is in the background (the status line and the Windows notice say it anyway). A run that ended with warnings or errors always shows a box, with the warning icon, not the information one. The progress bar empties when a run ends.
* **Changed: the Load/Save menu is now *Saved settings*** (Alt+A; Alt+L still works). It lists the current tab's saved settings as *(this tab)* and says when a tab has none.
* **Station book form**: one station box with *Add to list*, a list of the stations to make with Remove and Clear, the operator's own services line shown greyed until you type one, and the other operators' files as a list by name. The settings behind it are unchanged: saved settings and the command line work as before, and a before and after check on the real test files made the same books.
* **Live View**: a coloured block beside each train shows its kind of change, instead of colouring the whole row; the selected train's name, group and status head the details; the detail columns are sized for most values, not the longest one; options a task does not use are hidden; files already chosen on Stock Tools or Timing Tools are offered when the boxes are empty; and the empty panes say what to do.
* **Stats Pack**: comparing two packs hides the days, operators and fleets card; mileage says why its days are greyed; the fleet tick boxes use the width of a wide window.
* **Forms and windows**: a missing local output folder is offered to be made; Settings remembers its size and lists the common file limits first, with plainer names; Keyboard shortcuts and About are the app's own windows; names are asked for in the app's own box; the licences window scrolls sideways; the Live View window opens larger; the user guide's bullets hang neatly and start with the name in bold.
* **Wording**: one name for reset buttons (*Back to built-in*), one style of name hint (*[timetable]*, *[station]*), *Highlight colour* everywhere, plural counts (*1 train*, *2 trains*), run summaries without the counts of zero, plainer berthing buttons and guide section names, a clearer GitHub token note in Settings, and *Project page on GitHub* in the Help menu.
* **Left as they are**: the *GTR(TLGN)* and *TT* names (real output and template names), Gatwick Express red (the brand colour), the track map's small drawing labels and its three rows of controls, and Stock Tools' left column when maximised (the log fills the height).

**3.42.96** - Second audit closed: F1 opens the task's section, Imported files kept tidy
* **F1 opens the section of the task chosen**: on Stock Tools, Stats Pack and Timing Tools, F1 now opens the user guide at the section for the task picked (for example *Section 4 check*), not only the tab's chapter.
* **Imported files kept tidy**: a copy not used for 180 days is removed, and all the copies together are kept under 2 GB (the least recently used go first; the limit can be changed under *Settings > File limits*). *Settings > General* has a new tick box to turn the copying off; copies kept before are still used.
* **Track map fixes**: a row of your track map fixes file that cannot be read is no longer skipped silently; the track map window lists it with its line number and why.
* **Associations tracker**: the next tracker keeps the base's formulas, drop-down lists and conditional formats, and a list or format down a day tab's column reaches the rows added. None of the real trackers used these, so no output changes today.
* **More tests (for developers)**: synthetic tests for which way a platform's trains run on the track map, and for every task having a guide section. Dependabot security alerts are on for the repository.

**3.42.95** - Second full audit: damaged files reported plainly, dialogs open over the app
* **Damaged files never hang or crash a reader**: a damaged Attune XML time could make the station book, Stats Pack, berthing or associations reader run for ever; a time or number with a superscript digit, an XML naming an encoding that does not exist, a damaged coupled-unit position, a damaged part of an Excel or Word file, a timetable sheet Excel itself could not read and a PDF page the reader cannot load each ended a run with an unexpected error. Each is now reported as a plain message naming the file.
* **A stuck track diagram read stops sooner**: a book read a few pages at a time is stopped once no part has finished for 15 minutes, rather than 15 minutes for each part.
* **Imported files**: dropping a folder copies only the kinds of file the app reads (Excel, CSV, XML, VPT, CIF, text, PDF, Word, JSON), not everything in it. A file chosen on its own is still kept, whatever its kind.
* **Associations**: a tracker row whose Time is not a time (05.70, 27.15) is listed as an issue instead of being read as another time.
* **Dialogs open over the app**: Settings, the user guide, the error log, the licences, a berthing chart's locations and the update window open centred over the main window, on its display, rather than at the corner of the main display. The track map window sizes itself to the main window's display.
* **No stuck tooltips**: a button's tip no longer stays on screen after a window that covered it closes.
* **For developers**: `build_windows.bat` finds Python 3.14 through the `py` launcher when `python` is not on the PATH, and runs again without clearing its smoke-test folder by hand. Two new tests keep window code and backend apart and every number check digit-safe. The `docs/superpowers` notes are removed. The timings in `CLAUDE.md` are updated.

**3.42.94** - Every window's title starts with the app's name
* **Window titles**: Settings, the error log, the licences window and a berthing chart's locations now read *Train Planning Tools - ...*, like the user guide, the track map view and Live View's window, so each is easy to pick out on the taskbar.

**3.42.93** - Final look pass: Live View's window title bar, Stats Pack spacing
* **Live View's own window** (Pop out) now has the dark title bar in Dark and High contrast, like every other window.
* **Stats Pack**: the *1. Input* section sits as close under *Task* as in the other tabs.

**3.42.92** - The title bar shows the app's name only
* **Main window**: the title bar now reads *Train Planning Tools*. The version is still shown in the header beside the name, and in Help > About.

**3.42.91** - Live View's two tables start level; the change types table fills its card
* **Live View**: the train list and the details table now start at the same height, side by side, at every scaling and text size.
* **Stock Tools**: the *3. Changes to include* table spreads across the whole card instead of leaving its right side empty.

**3.42.90** - A modern Windows 11 look (part 5 of 5): checked at every scaling and text size
* **Fixed: Settings > File limits hid its Save button**: the limits were taller than the window, which cut off *Save* and *Back to defaults* unless the window was made bigger. They now scroll, and Save stays in view.
* **Every window follows the theme**: Settings, the user guide, the update window, Live View's own window and the track map now get the dark title bar in Dark and High contrast. The track map's Trains list and the edges round the map follow the theme too.
* **High contrast**: the hint in an empty box (*Drop a file here*, *Downloads*) is silver italics, so it is not taken for typed text. A button that is not available has a green edge as well as green text, as Windows draws it. The bar beside the chosen Settings page shows on the cyan selection, and Live View's colour key has white edges.
* **Larger scaling and text sizes**: icons keep a gap to their text at 150% and 200%, and boxes and buttons have more room round Large and Extra large text. The track map's Trains list and its empty-map hint follow the text size, and its operator key is no longer cut off.
* **Quieter help text**: Stats Pack's two grey lines and the second line of Live View's colour key are now tooltips. The associations and Track map names notes are shorter (the details are in the user guide). The run log starts empty, and the status bar is blank while nothing is running. The line under Stock Tools' days is reworded.
* **Tidier spacing**: no empty line under the track map's toolbar or above Stats Pack's fleets. The Rules page lines up with the other Settings pages and writes 5,848. Labels keep a gap to their boxes, and Timing Tools' *Swap the two files* sits where Stock Tools' Swap does. Live View's day buttons are greyed with the day ticks until you press Compare.
* **User guide**: a new *Appearance* section (theme, text size, display scaling). The README's *Known issues* now covers screen readers, high contrast and high-DPI. Every field, shortcut and output is as it was.

## Command line (optional)

```
TrainPlanningTools.exe --original OLD.xlsx --updated NEW.xlsx [--acwn] [--name NAME] [--out FOLDER]
               [--colour Yellow|RRGGBB] [--highlight-only] [--exclude PLATFORM,BERTHING] [--no-report] [--keep-links]
               [--exact-text] [--report-format xlsx|pdf|docx]
TrainPlanningTools.exe --previous EARLIER_COMPARISON.xlsx --updated NEWEST.xlsx --colour 92D050
TrainPlanningTools.exe --original OLD.xlsx --updated NEW.xlsx --days MO,FO        (Monday and Friday trains only)
TrainPlanningTools.exe --original-folder OLD_CWNS --updated NEW_CWNS [--out FOLDER]   (batch: every pair of CWNs in two folders)
TrainPlanningTools.exe reorder CWN.xlsx [--by-time] [--merge [--merge-diagrams] [--merge-berths [--merge-berth-diagrams]]] [--name NAME] [--out FOLDER]    (day variants in order)

TrainPlanningTools.exe statspack --xml PLAN.xml --trent VehicleLayout29.docx [--days MO,TO,WO] [--operators SNGX,TLGN]
               [--fleets 377/4,387/3] [--output totals_days|totals|days] [--name NAME] [--out FOLDER]
TrainPlanningTools.exe statspack --xml NEW.xml --trent NEW.docx --old-xml OLD.xml --old-trent OLD.docx
TrainPlanningTools.exe statspack --xml PLAN.xml --trent VL29.docx --capacity-group 1W
               [--capacity-corridor NAME --corridor-direction forward|reverse|both]
               [--capacity-from STATION --capacity-to STATION] [--no-seating] [--no-standing]
               [--between 07:00-10:00 --at "London Victoria" --direction arriving] [--per-day]
               (capacity reports; the older --seats-group / --seats-corridor / --seats-from / --seats-to still work)
TrainPlanningTools.exe statspack --old-pack OLD.xlsx --new-pack NEW.xlsx
               [--no-summary] [--changed-tabs-only] [--changed-rows-only] [--flag-miles 10] [--format xlsx|pdf|docx]
TrainPlanningTools.exe statspack --xml PLAN.xml --trent VehicleLayout29.docx --unit-reports washes,cets,depots,captive,fuel [--possible every|over|off] [--wash-carry]
TrainPlanningTools.exe statspack --trent "TLGN_SX.docx;TLGN_SO.docx;TLGN_SU.docx" --unit-reports washes,depots,captive   (no XML needed)
               [--unit-period week|days|timetable] [--format xlsx|pdf|docx]
TrainPlanningTools.exe statspack --xml PLAN.xml --trent VL29.docx --mileage-period timetable|month|custom
               [--month 2027-01] [--period-from 14/12/2026 --period-to 20/12/2026]   (mileage over a period)

TrainPlanningTools.exe timetable --gtr GTR.xlsx --nr NR.xlsx [--format xlsx|pdf|docx] [--name NAME] [--out FOLDER]
TrainPlanningTools.exe timetable --prints OLD.pdf [OLD2.docx ...] --vs NEW.pdf [NEW2.docx ...]
TrainPlanningTools.exe timetable --lists OLD.xlsx --vs NEW.xlsx
TrainPlanningTools.exe timetable --base-prints PRINT.pdf [PRINT2.pdf ...] --check TIMETABLE.xlsx
TrainPlanningTools.exe timetable --base-list ATTUNE_LIST.xlsx --check TIMETABLE.xlsx
TrainPlanningTools.exe timetable --prints OLD.pdf --vs NEW.pdf --passenger-only
TrainPlanningTools.exe timetable --s4 OLD_S4.pdf [...] --vs-s4 NEW_S4.pdf [...]       (two sets of Section 4 documents)
TrainPlanningTools.exe timetable --tpr OLD_TPR.pdf [...] --vs-tpr NEW_TPR.pdf [...]   (two sets of TPRs)
               [--highlight-pdfs]                                     (also save the PDFs with the changes marked)
TrainPlanningTools.exe section4 --xml PLAN.xml [--pdf SECTION4.pdf ...] [--vpt OURS.vpt] [--other-vpt OTHER.vpt|F3.pdf ...]
               [--out FOLDER] [--name NAME] [--format xlsx|pdf|docx]                   (Section 4 check)
               (--other and --others are other names for --other-vpt; --operator for berthing's --chart-operator)
TrainPlanningTools.exe timetable --s4-check PLAN.xml [--s4 SECTION4.pdf ...]           (the same, older form)
TrainPlanningTools.exe stationbook --xml PLAN.xml --station "London Kings Cross" [--book-operator TLGN|SNGX|GTR]
               [--platforms 10-15] [--sheets SX,SO,Su] [--label NAME] [--title-operator TITLE] [--timetable Dec26]
               [--services TEXT] [--merge OTHER_OPERATOR.xml|.vpt|.cif|F3.pdf ...] [--other-operators XC,SE]
               (--merge-xml and --others are other names for --merge; --operator for --title-operator)
TrainPlanningTools.exe stationbook --xml PLAN.xml --station "Cambridge; London Bridge [10-15]"   (a book each, on several cores)
TrainPlanningTools.exe berthing --xml LTP.xml [STP.xml] [--layout CHART.xlsx] [--counts] [--no-notes] [--issue "Proof 2"]
               [--chart-operator SNGX|TLGN] [--leave-out SHEET ...] [--add LOCATION ...] [--others OTHER.cif ...]
               [--name NAME] [--out FOLDER]                                         (make a berthing chart)
TrainPlanningTools.exe berthing --blank [--xml LTP.xml] [--chart-operator SNGX|TLGN] [--add LOCATION ...]
               [--timetable "May 2027"] [--from 2027-05-16 --to 2027-12-11]          (a blank chart to fill in)
TrainPlanningTools.exe berthing --chart CHART.xlsx --original OLD.xml --updated NEW.xml [--colour "Light green"|RRGGBB]
               [--issue "Proof 3"] [--counts]                                        (add a round of changes)
TrainPlanningTools.exe berthing --compare OLD_CHART.xlsx NEW_CHART.xlsx [--colour Yellow|RRGGBB]  (compare two charts)
TrainPlanningTools.exe workings-berthing --workings WORKINGS.xlsx [--xml PLAN.xml ...] [--others OTHER.cif ...] [--out FOLDER] [--name NAME]   (berthing arrangements for platform workings)
TrainPlanningTools.exe other-trains --file CWN_OR_WORKINGS.xlsx --others OTHER.xml|.vpt|.cif [...] [--out FOLDER] [--name NAME]   (add other operators' trains)
TrainPlanningTools.exe associations --base TRACKER.xlsx --xml PLAN.xml --vpt PLAN.vpt [--out FOLDER] [--name NAME]   (associations, RSIDs and split dwells against the tracker; the output is the next base)
TrainPlanningTools.exe --original OLD_WORKINGS.xlsx --updated NEW_WORKINGS.xlsx    (platform workings are compared like CWNs)
TrainPlanningTools.exe selftest ATTUNE_PRINT.pdf     (checks a built exe: PDF reader, built-in rules and layout, drag and drop)
```

Option combinations that would be ignored are refused before any file is read (for example `--acwn` with `--highlight-only`, an unknown `--exclude` category or `--unit-reports` name, `--capacity-group` with `--capacity-corridor`, `berthing --compare` with `--layout`, `--old-pack` with `--xml` or `--old-xml`, `--nr` without `--gtr`, an unknown `--sheets` day, `--name` with several stations or with `--original-folder`), so a script never silently gets a different output from the one asked for. A capacity report's group or corridor is checked against the list before the plan is read. Options must be spelt in full (an abbreviation such as `--orig` is refused).

**Exit codes:** `0` the run finished; `1` the run failed, with an `ERROR:` line saying why (an error the app did not expect is also saved to `error.log` in `TrainPlanningTools-data`, and the line says so); `2` the command was given wrongly (an unknown option, options that do not go together, a missing input file or folder, a `--colour` that is not a colour, an `--out` folder that does not exist or is on a network drive), with a usage line and `error:` on the error output, before any file is read.

**Running the exe from a Command Prompt or a script:** `TrainPlanningTools.exe` is a windowed app, so a command typed at a Command Prompt does not wait for it. Use **`TrainPlanningTools-cli.cmd`** (in the portable zip, beside the exe) in its place: it takes the same options, shows what the exe prints as it runs, waits for it and returns its exit code.

```
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --out C:\Planning
echo %ERRORLEVEL%
```

Using the exe on its own, without the zip? `TrainPlanningTools-cli.cmd` is three lines: `@echo off`, then `"%~dp0TrainPlanningTools.exe" %*`, then `exit /b %ERRORLEVEL%`; save them as a `.cmd` file beside the exe. Or start the exe with `start /wait "" TrainPlanningTools.exe ...`: what it prints shows in the Command Prompt, and `%ERRORLEVEL%` is its exit code. Inside a `.bat` script the exe is waited for without either. Output can still be sent to a file (`> run.txt 2>&1`). In PowerShell: `$p = Start-Process TrainPlanningTools.exe -ArgumentList 'statspack','--xml','PLAN.xml','--trent','VL29.docx' -Wait -NoNewWindow -PassThru; $p.ExitCode`. Usage errors and `--help` go to the error output.

## For developers

* Source code is in `cwn_compare/`:
  * `model.py` parses CWN tabs into train entries, driven by the column headings (platform workings too, with the berthing section kept apart from the trains).
  * `workings_berthing.py` makes the berthing arrangements of platform workings.
  * `compare.py` matches trains and classifies changes.
  * `writer.py` highlights the output, adds struck-through values and builds the ACWN.
  * `report.py` builds the change report.
  * `meta.py` stores the hidden data used for cumulative rounds.
  * `gui.py` is the desktop interface (the window and the Stock Tools tab).
* The Stats Pack is in `rstools/statspack/`:
  * `trent.py` reads the TRENT VehicleLayout29 and TLGN unit diagram prints, `attune.py` the Attune XML.
  * `model.py` joins them into diagrams, trains and formation parts for one day.
  * `stats.py` builds each tab's rows (and the weekly totals), `xlsxw.py` writes the workbook using `layout.json` (the TRACS-RS layout and styles).
  * `compare.py` compares packs and reads packs back from Excel; `engine.py` runs each mode; `gui_tab.py` is the Stats Pack tab.
  * `fleet_default.csv` is the built-in fleet table.
* The Live View is in `rstools/live/`: `adapters.py` turns each comparison into items (one per train / row), `gui_tab.py` is the tab, `popout.py` moves it into its own window and back (Tk's `wm manage` / `wm forget` on the plain frame holding it) and keeps the window's place on a screen. CWN days are in `cwn_compare/days.py`.
* **Berthing charts** are in `rstools/berthing/`: they show where every unit berths each night, made from Attune XML unit diagrams in the layout of an existing chart (or the built-in one).
  * `xmlread.py` reads the parts of the XML a chart needs (train platforms, unit diagrams); `stays.py` works out each unit's overnight stay (the end of one diagram to the start of the next);
  * `mapping.py` is the berth list (sheet, berth label, TIPLOC, platform / road codes; `berth_locations_default.csv`); `layout.py` reads a chart (cover, berths, capacities, notes, units) and holds the built-in layout (`default_layout.json.gz`, remade with `python -m rstools.berthing.layout CHART.xlsx`);
  * `chart.py` puts the stays on the chart's rows; `writer.py` writes the workbook; `compare.py` compares two charts cell by cell (`diff()` returns `(changes, marked)`: a `Change` per difference - sheet, berth, column, kind *Changed* / *Added* / *Removed*, old and new text - and the rows to highlight) and carries earlier highlight colours; `engine.py` runs the make / add a round / compare modes.
  * Tests: `tests/test_berthing.py` (synthetic XMLs and charts: making, updating, comparing and the built-in layout), the Live View berthing tests in `tests/test_live.py` (changed, added, removed and unchanged cells) and the berthing smoke tests of the exe.
* Shared helpers in `rstools/`: `attune_xml.py` (walking an Attune XML safely, times, plan types, location names; used by the Stats Pack, station book and berthing readers), `days.py` (day names and codes), `clock.py` (times as text), `filecache.py` (one thread-safe store of files already read, kept while unchanged), `isolate.py` (PDFium runs in a helper process), `cancel.py` (the Stop button), `xlsave.py` (saving workbooks so Excel opens them quickly; shared fills), `fsutil.py` (output folders, unique names, atomic writes, `save_output`), `naming.py` (output names), `stationbook.py`, `docexport.py` (PDF and Word outputs) and `dropping.py` (drag and drop).
* Parser safety is central: `rstools/limits.py` holds every input size limit (overridable in `limits.json`), and `rstools/safexml.py` checks XML files and Office XML parts before they are parsed. `rstools/errorlog.py` writes, redacts and exports the error log.
* The Timing Tools is in `rstools/timetable/`: `parse.py` reads the timetable grids, `compare.py` matches trains and finds issues, `output.py` fills `template.xlsx`, `prints.py` / `attune_print.py` and `trainlist.py` handle train prints and Attune lists, `vpt.py` Attune VPT exports, `base.py` turns a print or list into the reference timetable, `section4.py` / `s4remarks.py` / `s4lines.py` / `s4compare.py` the Section 4 check and comparison, `tpr.py` / `tprcompare.py` the TPRs, `doccompare.py` the document comparison output, `pdfgrid.py` / `pdfmark.py` read PDF tables and highlight PDFs, `xlstyle.py` is the shared report look (headings, filters, page set-up), `engine.py` runs them and `gui_tab.py` is the tab.
* Run from source with `pip install -r requirements.txt`, then `python TrainPlanningTools.py`.
* **Checks** (all run in CI, and all must pass before finishing a change), with the pinned packages from `packaging/build-requirements.txt` (`pip install --require-hashes --no-deps -r packaging/build-requirements.txt`):
  * lint: `ruff check .`
  * type-check: `mypy` (settings in `pyproject.toml`: Python 3.14, Windows)
  * tests: `python packaging/run_tests.py` (any pytest arguments may follow, for example a test file). It runs `python -m pytest -q tests` spread over the PC's cores (pytest-xdist, `-n auto`: about 1.5 minutes instead of 6 on an 8-core PC) and, on Windows, on a private desktop of its own, so the windows the tests open never show on the screen or take the keyboard; `--visible` runs them on your own desktop, `--serial` in one process. Tests marked `focus` (they send key presses, which go to the window with the keyboard focus) run after the others, one at a time, since a window another process opens could take the focus. CI runs the tests the same way. Plain `python -m pytest -q tests` works too. The tests generate synthetic CWNs, TRENT prints, XML, VPTs and PDFs, so no real data is needed. The window tests need a display (on Linux, run under `xvfb-run`).
  * coverage: `python -m pytest -q tests --cov --cov-report=term-missing` (for `cwn_compare` and `rstools`; the run fails under the `fail_under` floor in `pyproject.toml`, 75%; raise it as coverage grows).
  * track maps against the real books (by hand; they never come into the repository): `python packaging/trackmap_check.py check --data FOLDER` re-reads every track diagram book in FOLDER and compares each page, each place the folder's Attune XMLs use and each leg of its VPTs' trains with the last accepted result, listing what changed (exit code 1); `accept` makes the last check the one to compare with. Results are kept in `%LOCALAPPDATA%\TrainPlanningTools-checks`.
  * dependency audit: `pip install --require-hashes -r packaging/audit-requirements.txt`, then `pip-audit --strict --disable-pip --require-hashes -r packaging/build-requirements.txt`.
* **CI** (`.github/workflows/build-windows.yml`) runs separate jobs: **lint** and **typecheck** (Ubuntu), **test** with coverage (Windows, Python 3.14.10 with Tcl/Tk 9; `coverage.xml` is attached to the run), **audit** and **lowest** (the tests again with the oldest package versions `requirements.txt` allows); only when all five pass does **build** make the exe, run the smoke tests, make the SBOM and checksums and release; then **promote** merges into `main`. When promote fast-forwards `main` to the commit the branch build tested (the usual case), `main`'s own run does not check and build it again: its **reuse** job finds that branch run and **release-reused** publishes the exe it built and smoke-tested, after checking the files against its checksums. A merge commit, or a push no branch built, runs every job in full. pip's downloads are cached between runs (every file is still checked against its pinned hash), and the build job's cache keeps the PyInstaller compiled with its own bootloader until its pin changes. `.github/workflows/codeql.yml` runs **CodeQL** static analysis (security queries) on pushes to `main`, pull requests and weekly; results are under the repository's *Security* tab.
* The Windows exe is built by `.github/workflows/build-windows.yml` on every push, using PyInstaller and `packaging/TrainPlanningTools.spec`. The spec explains what is left out to keep the exe small. To build it locally on Windows, run `build_windows.bat` (needs Python 3.14 installed for the current user): it makes a clean virtual environment with the pinned packages, runs lint, type-check, the tests with coverage, builds the exe, runs smoke tests of the built exe (every subcommand and major mode: CWN comparisons, stats packs and unit / capacity reports, station books, timetable and train print checks, Section 4 and TPR comparisons, the Section 4 check, VPT comparison, berthing charts, day variants in order and `selftest`) and makes and checks the SBOM. It runs the same list of smoke tests as the CI build (every subcommand and major mode, including `selftest`). A new subcommand or mode needs a smoke test in both.
* **Release files and verification.** Each release has `TrainPlanningTools.exe`, `TrainPlanningTools-portable.zip`, **`TrainPlanningTools.cdx.json`** (a CycloneDX 1.6 SBOM made by `packaging/make_sbom.py`: the app, Python, every runtime package pinned in the `# the app` section of `build-requirements.txt`, with `pkg:pypi` purls, and the native parts bundled with them: Tcl/Tk, tkdnd, PDFium and the PyInstaller bootloader; `packaging/check_sbom.py` fails the build if any pin is missing or differs, and `tests/test_release.py` checks the same) and **`SHA256SUMS.txt`** (SHA-256 of the exe, zip and SBOM; check one with `Get-FileHash TrainPlanningTools.exe`). Where the repository's plan supports it, a **build provenance attestation** is made for the exe, zip and SBOM (`gh attestation verify TrainPlanningTools.exe --repo OWNER/REPO`); where it does not, that step is skipped with a warning. Nothing from the data folder, settings, tokens or planning files is packaged: the spec bundles only the app's own assets under `rstools/`, and `tests/test_release.py` fails if any other kind of file (XML, workbooks, Word, PDF, VPT, logs) appears there.
* **Automatic merge to main and release.** Every push builds the portable exe (lint, type-check, tests, exe, smoke tests; the exe and zip are attached to the run as an artifact). When any branch other than `main` builds green, the workflow's `promote` job merges it into `main` (a fast-forward, or a merge commit if `main` has moved on, which is linted, type-checked and tested before it is pushed; a conflict, a failing check or a version lower than `main`'s stops it with a message and leaves `main` unchanged). If `main` moves while the checks run (another branch merged first), the merge is checked again on the new `main`, so branches that pass at the same time are all merged in turn; the push is refused unless `main` is still the commit that was checked. The token that pushes is given only to that push step, never to the install and tests of the merged code. This is the same for a branch pushed from any account; Dependabot branches are built and tested but not merged, then builds `main` and, for a new version, publishes the portable exe and zip as a GitHub release `vX.Y.Z`. A version is released once: bump `__version__` in `cwn_compare/__init__.py` for a new release.
  * It needs **Settings > Actions > General > Workflow permissions** to allow GitHub Actions to write to the repository (*Read and write permissions*), and **no branch protection rule on `main`** that blocks pushes (or a rule that lets GitHub Actions bypass it).
  * GitHub's own token cannot change files in `.github/workflows`, so a change to the workflow itself must be merged by hand (a pull request) once. To lift that limit and have the push to `main` start the build by itself, add a repository secret **`AUTO_MERGE_TOKEN`**: a fine-grained personal access token for this repository with *Contents* and *Workflows* read and write.
* Real CWN workbooks, TRENT prints and XML exports are git-ignored, so they are never committed.
