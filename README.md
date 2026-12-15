<img src="https://raw.githubusercontent.com/Albinoboy64/Train-Planning-Tools/main/packaging/logo.png" alt="Train Planning Tools logo" width="96" align="right">

# Train Planning Tools

A portable Windows desktop app for GTR train planning (formerly *Rolling Stock Tools* and *CWN Compare*). It has five tools, listed down the left of its window:

* **Stock Tools** compares two **Carriage Working Notices (CWNs)** or platform workings and adds rounds to an earlier comparison, puts a multi-day CWN's day variants in order, splits a CWN by date, adds berthing arrangements and other operators' trains to platform workings, makes and compares **berthing charts** (with next-day diagram numbers), and makes **TRACS-RS style station working books** from an Attune XML. A CWN comparison produces:
  1. **A comparison CWN.** This is the updated CWN with every amendment highlighted in a colour you choose. Tabs that contain changes are highlighted too.
  2. **A change report.** This is a separate workbook summarising every change by category, by location tab and by train.
* **Stats Pack** builds the rolling stock stats pack (the same tabs and figures as the TRACS-RS stats pack), mileage for a period, **unit reports** (washes and CETs, depot returns and swaps, captive units, the 171 fuel check, the diagrams each unit really ran) and **capacity reports** from an Attune diagram XML and the TRENT VL29 prints (SNGX and TLGN). It also compares two plans, or two stats packs, to show the mileage and other effects of a new plan, and makes a **timetable summary** of an Attune XML (or compares two). See [Stats Pack](#stats-pack).
* **Timing Tools** checks a timetable against the Network Rail timetable, Attune **train prints** or an Attune **train list** and writes the approved *Consolidated Timetable Comparison* workbook. It also compares two sets of train prints or Attune VPT exports, two Attune train lists, two sets of **Section 4** documents and two sets of **Timetable Planning Rules**; checks an Attune XML against Section 4 possessions and against the TPRs; checks associations and RSIDs against the tracker; makes a **changes sheet** (once the TOVR sheet) from Attune's changes report; finds day-only trains and diagrams that could be merged; and shows how trains really ran against the plan. See [Timing Tools](#timing-tools).
* **Side by side** shows these comparisons and checks inside the app, train by train, and compares again as you save the files. See [Side by side](#side-by-side).
* **Track map** shows the units at a station or siding on its track diagram, through the day or berthed overnight, every train on a map of the network, and the real trains now (*Live trains*). See [Track map](#track-map).

Version 4 has a new window. The previous one is kept as **Train Planning Tools Classic**, released on its own with the same tools and outputs, for anyone who prefers it (see [Updates](#updates)).

## Running it (no admin rights needed)

1. Download `TrainPlanningTools-portable.zip` from the latest release on the [Releases](https://github.com/Albinoboy64/Train-Planning-Tools/releases) page and extract it anywhere you can write to, such as your Desktop, Documents or a network drive. It holds one folder, **Train Planning Tools**, with the app in it: `TrainPlanningTools.exe`, `TrainPlanningTools-cli.exe` for the command line, its **TrainPlanningTools-app** folder (Python, the libraries the app uses, its licence and notices), and this guide. Everything the app keeps is saved in that same folder, so the whole app is in one place. Keep the folder together: the exe does not run without its *TrainPlanningTools-app* folder beside it. Whatever it runs from, its outputs are only ever saved on your PC (see [Where outputs are saved](#where-outputs-are-saved)).
2. Double-click `TrainPlanningTools.exe`. Nothing is installed, and no admin rights or Python are needed. To open it from the Start menu or the desktop, right-click `TrainPlanningTools.exe` and choose *Pin to Start*, or *Show more options > Send to > Desktop (create shortcut)*: on the Start menu it can then be found by typing its name.

Since 3.42.143 the app is a folder rather than a single exe. It opens in about 1.2 seconds rather than 2: a single exe had to unpack itself into a temporary folder at every start, and antivirus checked those files again each time. It also runs on PCs where IT does not allow programs to start from the temporary folder, and leaves nothing behind there. A copy from before 3.42.143 (a single exe) is moved to the folder app by hand once (see [Updates](#updates)).

### "Windows protected your PC" / unknown publisher

Windows shows this warning for any downloaded program that is not **digitally signed** with a code-signing certificate. The app itself cannot switch the warning off. The exe carries its name, version, publisher ("GTR Train Planning") and icon in *Properties → Details*, and its start-up code is built specially to avoid false antivirus alerts. The publisher only shows as verified once the exe is signed.

Updates installed with *Help > Check for updates...* never show this warning: the app downloads them itself, so they do not carry the "downloaded from the internet" mark. Only the first download from the browser does.

Ways to stop the warning, from quickest to most complete:

1. **Unblock it once.** Right-click the zip *before* extracting it (or `TrainPlanningTools.exe` afterwards), choose **Properties**, tick **Unblock**, then **OK**. Windows does not warn again for that copy.
2. **Run it from a GTR network share.** Programs on an internal file share do not carry the "downloaded from the internet" mark, so SmartScreen does not prompt. Unblock it once, copy the *Train Planning Tools* folder to the shared drive, and the team runs it from there. That copy is not updated from the app (see [Updates](#updates)).
3. **Ask IT to allow it.** IT can publish the exe through Company Portal / Intune, or allow it by its file hash or publisher. Each release's notes on GitHub give the exe's SHA-256 hash for this.
4. **Sign it (removes "unknown publisher" for good).** Get a code-signing certificate, either from GTR/Govia IT or from a public certificate authority such as DigiCert or Sectigo. Then add two repository secrets on GitHub: `SIGNING_CERT_PFX_BASE64` (the `.pfx` file, base64-encoded) and `SIGNING_CERT_PASSWORD`. Every build is then signed and time-stamped automatically. To base64-encode the certificate in PowerShell, run
   `[Convert]::ToBase64String([IO.File]::ReadAllBytes("cert.pfx")) | Set-Clipboard`.
   A certificate from an internal GTR certificate authority is trusted on GTR-managed PCs. A public one is trusted everywhere. A brand-new public certificate can still show a SmartScreen notice until it builds up reputation.

### Settings and the settings folder

Your option choices, theme, recent files, rule sets, fleet data and the error log are kept in a **TrainPlanningTools-data** folder beside the exe, so the app is portable: move or copy the whole *Train Planning Tools* folder. An exe run from a network drive keeps that folder in your **Downloads** folder on this PC instead, so your settings and error log never go on the share. If the exe's folder cannot be written to, they are kept in `%LOCALAPPDATA%\TrainPlanningTools` instead (nothing is written to the registry). The first time the settings folder is made, settings already saved in `%LOCALAPPDATA%` are copied into it. *Settings > Open settings folder* shows where it is.

Every file you drop on the app or choose with a Browse button (CWNs, XMLs, VPTs, train lists, PDFs, track diagram books) is also copied into the settings folder's **Imported files** folder, in the background: the app goes on reading the original while it is there, and the copy once it has been moved or deleted, so remembered files and track maps keep working. From a dropped folder, only the kinds of file the app reads are copied. A changed original replaces its own copy; files over 4 GB (`IMPORT_KEEP_MAX_BYTES`) are not copied. A copy not used for 180 days is removed, and the copies together are kept under 2 GB (`IMPORT_TOTAL_MAX_BYTES`, the least recently used removed first). *Settings > General > Keep a copy of each file brought in* turns the copying off. You can delete *Imported files*, or anything in it, whenever you like.

**Menus and keyboard.** The *Settings* menu opens the **Settings** window (also **Ctrl+,**), and has quick theme and text size choices and a shortcut to each list page; *Saved settings* keeps each tool's files and options to load or run again; *Recent outputs* lists the outputs saved lately by any tool, to open with a click (also on the app's taskbar button: right-click it); *Help* has the user guide, shortcuts and drag and drop, updates, data updates, the error log, a map speed check and the licences. Shortcuts: **F5** or **Ctrl+Enter** run the tool shown, **Esc** stops a run, **Ctrl+1** to **5** or **Ctrl+Tab** switch tools, **F1** opens the user guide at the tool shown, **Ctrl+F** finds a train in Side by side and **Space** confirms it (*Help > Shortcuts and drag and drop...* lists them all).

**Settings window.** Every setting in one place, a page each: *General* (theme, text size, *Save outputs to* (the one folder every tool saves to; see [Where outputs are saved](#where-outputs-are-saved)), *Open outputs when finished*, *Show a notification when a run finishes in the background*, *Show full paths in the file boxes' lists*, *Keep a copy of each file brought in*, and *Clear remembered inputs...*), *Updates* (check for updates and for data updates when the app starts, check now, *Data updates...*, a GitHub access token), *Accounts and keys* (a card each for the Network Rail open data account, used by Live trains and *Help > Data updates*, with the days of real times to keep and the signalling tables; the HSP key for *Check running against the plan*; and the Knowledgebase keys for the track map's data), *File limits* (the largest files the app reads), *Fleet data*, *Depots*, *Stabling locations* and *Corridors* (edited as tables in the app: double-click a cell to change it, add, delete or move rows, *Back to built-in*, *Save*; *Open in Excel* is still there for big changes), *Berthing locations* (each chart's sheets and berths; see [Berthing charts](#berthing-charts)), *Berthing notes*, *Track map names* and *Rules* (the Network Rail rules and Section 4 rule sets). A change applies at once, apart from the account and keys and the list pages, which keep their own *Save*; Settings asks before closing with typing not yet saved. Your own copies of the SMART, CORPUS and train service code files are chosen in *Help > Data updates* under *Your own copies*.

A file box shows each file's name (with its folder where two share a name); *Show full paths in the file boxes' lists* shows the whole path instead. A file that has been moved, renamed or deleted is listed in red with that note, and hovering over a file shows its full path. The *Output name* box shows the name an output gets (greyed) until you type your own; a name you type is used for one run and cleared after a run that saved. A tool's *Save to folder* box shows the default folder's name until you choose another. *Open* after a run opens the output, and its arrow has *Open output*, *Open report*, *Open folder* and *Open outputs when finished*. *Clear remembered inputs...* empties every box the app filled in from earlier runs (files, recent-file lists, folders, names, stations, berthing locations left out or added, the list of other operators' files, Stats Pack's groups, stations and dates) and keeps colours, options, operator choices, saved settings and everything in Settings.

**Accessibility.** *Settings > Text size* makes all text in the app *Small*, *Normal*, *Large* or *Extra large* (also **Ctrl +**, **Ctrl -** and **Ctrl 0**); boxes, columns and tables grow with it. *Settings > Theme* switches between *Follow Windows*, *Light*, *Dark* and *High contrast*. *High contrast* is white text on black with yellow buttons and focus outlines and cyan selections (the Windows high-contrast colours), and *Follow Windows* switches to it automatically when Windows high-contrast mode is on. Both only change the app window, not the outputs. The app uses the Windows fonts: Segoe UI Variable (Windows 11) or Segoe UI for text, and Windows' fixed-width font for logs; its icons are Windows' own (Segoe Fluent Icons).

### Updates

*Help > Check for updates...* finds the latest release, shows what is new and installs it in place (the app closes and reopens on the new version). The new version is downloaded and checked against the checksum GitHub publishes for it, unpacked beside the app, and put in place in a moment once the window has closed. If anything goes wrong, the version you had is kept as it was. Your *TrainPlanningTools-data* folder is never touched. A copy run from a network share is never updated in place, as colleagues may be using it: the update is saved to your Downloads folder instead, for whoever looks after the shared copy to install when nobody has the app open. A 3.42 copy updates to version 4 in the same way, keeping its settings. **Train Planning Tools Classic** (the previous window) is released on its own as *TrainPlanningTools-classic-portable.zip*; a Classic copy is only ever offered Classic updates, so to move from Classic to version 4, download *TrainPlanningTools-portable.zip* once and copy it over the Classic folder. The repository is public, so no account or token is needed. (For a private copy of the repository, add a read-only access token once in *Settings > Updates*: on GitHub go to *Settings > Developer settings > Personal access tokens > Fine-grained tokens*, give it access to that repository only with *Contents: Read-only*, and paste it in. The token is stored encrypted for your Windows login (DPAPI) and is only ever sent to GitHub.)

*Help > Data updates...* keeps Network Rail's reference lists (location codes, train describer berths and train service codes) up to date between versions of the app (see the guide's *Live trains* section).

**Upgrading from a copy before 3.42.143 (a single exe):** those versions cannot update themselves to the folder app (from 3.42.143 to 3.42.146 a release carried a helper that did it; it is no longer published), and copies of 3.11.0 or earlier look for updates in the app's previous repository. Download **TrainPlanningTools-portable.zip** from this repository's [Releases](https://github.com/Albinoboy64/Train-Planning-Tools/releases) once and copy what is in its *Train Planning Tools* folder into the old exe's folder. Your settings (the *TrainPlanningTools-data* folder) are kept, and updates work from the app again after that.

### Where outputs are saved

Every output (comparison CWNs, change reports, tidied CWNs, station books, berthing charts, stats packs, unit and capacity reports, timetable comparisons, and the track map's reports and pictures) is saved **on your PC only**. *Settings > General > Save outputs to* is the one folder every tool saves to; leave it blank to save to your **Downloads** folder (where Windows keeps it, even if IT has moved it). A tool's own *Save to folder* is only for saving somewhere else: left blank, it uses the folder in Settings. The track map's reports, exports, speed check and seats, Side by side's *Export...* and *Save progress...*, and the error log's *Export...* use the folder in Settings too. A folder on a network or shared drive (a `\\server\share` path or a drive letter mapped to one) is refused, whether it is chosen, typed or was saved in your settings, and the box goes back to blank. A batch of CWN comparisons with no folder chosen goes into a folder in Downloads named after the updated CWNs' folder. On the command line, `--out` must also be a local folder. Settings stay in the app's settings folder as before.

### Dragging and dropping files

Files can be dropped on any tool. Dropped on a file box (or its label or *Browse...* button), a file **replaces** what is in a box that takes one file; a box that takes several files **adds** them (a TRENT VL29 print box is the exception: its prints are one set, so the files dropped replace them). Dropped anywhere else, each file goes to an empty box that takes it; when every such box is full it **replaces** the file in the box it belongs in (e.g. a second CWN replaces the *Updated CWN*). Two files for a pair of boxes go in date order, the older first.

## Using the app

How to use each tool is in the app: **Help > User guide**, or press **F1** for the guide's section on the tool and task shown. Rest the mouse on any control for a short explanation of it. The headings below are the guide's chapters and sections.

## Stock Tools

In the app: *Help > User guide > Stock Tools*.

### How trains are compared

In the app: *Help > User guide > Stock Tools > How trains are compared*.

### Change types

In the app: *Help > User guide > Stock Tools > Change types*.

### Comparing two folders of CWNs (batch)

In the app: *Help > User guide > Stock Tools > Comparing two folders of CWNs (batch)*.

### Checking only some days of the week

In the app: *Help > User guide > Stock Tools > Checking only some days of the week*.

### Splitting a CWN by date

In the app: *Help > User guide > Stock Tools > Splitting a CWN by date*.

### Putting day variants in order

In the app: *Help > User guide > Stock Tools > Putting day variants in order*.

### Station working book (TRACS-RS layout)

In the app: *Help > User guide > Stock Tools > Station working book (TRACS-RS layout)*.

### Berthing charts

In the app: *Help > User guide > Stock Tools > Berthing charts*.

### Platform workings

In the app: *Help > User guide > Stock Tools > Platform workings*.

### Adding other operators' trains

In the app: *Help > User guide > Stock Tools > Adding other operators' trains*.

### Add a new round to an earlier comparison

In the app: *Help > User guide > Stock Tools > Add a new round to an earlier comparison*.

### Change report contents

In the app: *Help > User guide > Stock Tools > Change report contents*.

## Stats Pack

In the app: *Help > User guide > Stats Pack*.

### Input files

In the app: *Help > User guide > Stats Pack > Input files*.

### Using Stats Pack

In the app: *Help > User guide > Stats Pack > Using Stats Pack*.

### Mileage for a period

In the app: *Help > User guide > Stats Pack > Mileage for a period*.

### Comparisons

In the app: *Help > User guide > Stats Pack > Comparisons*.

### Unit reports (washes and CETs, depot returns / swaps, captive units, fuel check)

In the app: *Help > User guide > Stats Pack > Unit reports (washes and CETs, depot returns / swaps, captive units, fuel check, diagrams run)*.

### Output formats

In the app: *Help > User guide > Stats Pack > Output formats*.

### Fleet data

In the app: *Help > User guide > Stats Pack > Fleet data*.

### Output files

In the app: *Help > User guide > Stats Pack > Output files*.

### Comparing two timetables (unit and capacity reports)

In the app: *Help > User guide > Stats Pack > Comparing two plans (unit and capacity reports)*.

### Capacity report

In the app: *Help > User guide > Stats Pack > Capacity report*.

### Timetable summary

In the app: *Help > User guide > Stats Pack > Timetable summary*.

## Timing Tools

In the app: *Help > User guide > Timing Tools*.

### Check the GTR timetable against Network Rail

In the app: *Help > User guide > Timing Tools > Check the GTR timetable against Network Rail*.

### Check a timetable against train prints or an Attune train list

In the app: *Help > User guide > Timing Tools > Check a timetable against train prints or an Attune train list*.

### Compare two sets of train prints or VPT exports

In the app: *Help > User guide > Timing Tools > Compare two sets of train prints or VPT exports*.

### Compare two Attune train lists

In the app: *Help > User guide > Timing Tools > Compare two Attune train lists*.

### Compare two sets of Section 4 documents

In the app: *Help > User guide > Timing Tools > Compare two sets of Section 4 documents*.

### Compare two sets of Timetable Planning Rules

In the app: *Help > User guide > Timing Tools > Compare two sets of Timetable Planning Rules*.

### Check an Attune XML against the Timetable Planning Rules

In the app: *Help > User guide > Timing Tools > Check an Attune XML against the Timetable Planning Rules*.

### Check an Attune XML against Section 4 possessions

In the app: *Help > User guide > Timing Tools > Check an Attune XML against Section 4 possessions*.

### Check associations and RSIDs against the tracker

In the app: *Help > User guide > Timing Tools > Check associations and RSIDs against the tracker*.

### Create a changes sheet from an Attune changes report

In the app: *Help > User guide > Timing Tools > Create a changes sheet from an Attune changes report*.

### Check which day-only trains and diagrams could be merged

In the app: *Help > User guide > Timing Tools > Check which day-only trains and diagrams could be merged*.

### Check running against the plan

In the app: *Help > User guide > Timing Tools > Check running against the plan*.

## Saved settings, notifications and help

In the app: *Help > User guide > Saved settings, notifications and help*.

### Appearance

In the app: *Help > User guide > Saved settings, notifications and help > Appearance*.

## Side by side

In the app: *Help > User guide > Side by side*.

### Confirming trains and saving progress

In the app: *Help > User guide > Side by side > Confirming trains and saving progress*.

### Pop out, export and the right-click menu

In the app: *Help > User guide > Side by side > Pop out, export and the right-click menu*.

### Train route

In the app: *Help > User guide > Side by side > Train route*.

### Comparing a train's two versions on the track map

In the app: *Help > User guide > Side by side > Comparing a train's two versions on the track map*.

### Berthing charts and the Section 4 check

In the app: *Help > User guide > Side by side > Berthing charts and the Section 4 check*.

### Next-day diagram numbers

In the app: *Help > User guide > Side by side > Next-day diagram numbers*.

### The changes sheet

In the app: *Help > User guide > Side by side > The changes sheet*.

### Running against the plan

In the app: *Help > User guide > Side by side > Running against the plan*.

## Track map

In the app: *Help > User guide > Track map*.

### Places and pages

In the app: *Help > User guide > Track map > Places and pages*.

### Through the day and overnight

In the app: *Help > User guide > Track map > Through the day and overnight*.

### The Show menu, labels and colours

In the app: *Help > User guide > Track map > The Show menu, labels and colours*.

### Other operators' trains on the map

In the app: *Help > User guide > Track map > Other operators' trains on the map*.

### Following a train

In the app: *Help > User guide > Track map > Following a train*.

### How the map is read

In the app: *Help > User guide > Track map > How the map is read*.

### Track map names and drawing fixes

In the app: *Help > User guide > Track map > Track map names and drawing fixes*.

### Keeping the maps up to date

In the app: *Help > User guide > Track map > Keeping the maps up to date*.

### Moving around, exporting and more maps

In the app: *Help > User guide > Track map > Moving around, exporting and more maps*.

### The network view

In the app: *Help > User guide > Track map > The network view*.

### Data on the network

In the app: *Help > User guide > Track map > Data on the network*.

### Live trains

In the app: *Help > User guide > Track map > Live trains*.

### Live trains' signalling

In the app: *Help > User guide > Track map > Live trains' signalling*.

## Known issues

None open. The issues left after the second code audit (unsigned releases, screen readers, other high-contrast themes, high-DPI on older Windows 10, the TEST-49 test start-up fault and the one-file exe) were closed on 3 December 2026, and those left after the third audit on 5 December 2026; they are kept under *Parked for later* in [CHANGELOG.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/CHANGELOG.md#parked-for-later), to come back to.

## Licence

Train Planning Tools is free software under the [GNU General Public License v3.0](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/LICENSE): you may use, share and change it under the terms of that licence. It comes with no warranty; always check its results before relying on them.

## Third-party software

Train Planning Tools is built with open-source software, each used under its own licence:

* Python (Python Software Foundation License).
* Qt 6 and Qt for Python (PySide6-Essentials and shiboken6), under the GNU Lesser General Public License v3.
* openpyxl and et_xmlfile (MIT), xlrd (BSD) and pyxlsb (LGPL v3 or later), for Excel workbooks.
* ReportLab (BSD), pypdf (BSD 3-Clause), pypdfium2 with PDFium (BSD 3-Clause / Apache 2.0) and Pillow (MIT-CMU), for PDFs and pictures.
* The PyInstaller bootloader (GPL 2.0 with the PyInstaller exception), which starts the app.

Data that comes with the app:

* Section 4 possessions (the Section 4 check's built-in rule set): Network Rail's Engineering Access Statement, 2027 timetable, version 4.
* Station locations: the Department for Transport's NaPTAN rail stops (Open Government Licence v3.0).
* Railway lines, route mileages, points, buffer stops and mileposts: Network Rail's Infrastructure Network Model (Open Government Licence v3.0).
* Signals, level crossings, platforms, tunnels, bridges and electrified lines: © OpenStreetMap contributors (Open Database Licence).
* Background map: Ordnance Survey's OS Open Zoomstack. Contains OS data © Crown copyright and database right (Open Government Licence v3.0).
* Running lines, sectional running times and timing points: Network Rail's BPLAN geography (Open Government Licence v3.0).
* Platforms, running lines and signals for Live: Network Rail's TPS network model (Network Rail's data feeds licence).
* Station codes for the capacity report: Network Rail's CORPUS (data feeds licence). Train service codes: Network Rail's CORPUS Train Service Codes, from the Rail Data Marketplace.
* Delay reasons, and the names of the train describer's signalling bits: the Open Rail Data wiki (CC BY-SA 4.0). What the bits mean is learned from Network Rail's train describer feed (data feeds licence).

Data fetched or read only when a planner uses it (none of it ships with the app):

* Network Rail's open data feeds and reference files, for Live, with the planner's own account; and the weekly speed restrictions the project's own job collects from them.
* From the Rail Data Marketplace, with the planner's own key or files: National Rail Enquiries' Knowledgebase (engineering works, stations and service status), Historical Service Performance, Network Rail's historic delay attribution, and the Passenger Train Allocation and Consist archive by OpenTrainTimes.
* Environment Agency flood and river level data from the real-time data API (Beta), under the Open Government Licence v3.0, and Met Office Weather Warnings, from the Met Office website.
* The Office of Rail and Road's Estimates of station usage (Open Government Licence v3.0).

The network view shows the OpenStreetMap and Ordnance Survey credits in its bottom left corner while their data is drawn. The full list, with each licence, is under **Help > Third-party software and licences**, and in [`rstools/assets/THIRD_PARTY_NOTICES.txt`](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/rstools/assets/THIRD_PARTY_NOTICES.txt).

## Version history

The last ten versions are below; earlier ones are in [CHANGELOG.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/CHANGELOG.md).

**4.37.16** - Date splits: review, clearer Name the date splits window, one main part everywhere
* **Name the date splits...** has a column each for the part's kind, how many diagrams differ, its likely cause and its service groups, so nothing is cut off; point at a part for the full detail. With *Show short weeks and small splits* ticked, each part says what a run would do with it (crossover week, short week, staggered change, small split): a stagger was called a short week before.
* **One main part**: ticking *Show short weeks and small splits*, and the *Check the date splits* report, now keep the main part a normal run uses (on the new May 27 export, ticking it moved the main part to 28/08–19/09).
* **Notes and warnings**: the berthing chart and next-day list log their date-split notes (the parts found, those left out or taken in) as *Note:* lines, and the result bar lists what needs checking first. The chart's own Notes sheet is unchanged.
* **Split a CWN by date**: its likely causes cover only the CWN's own weekdays (a Saturday CWN hears only of Saturdays' changes).
* **Likely cause**: *What changes* names the biggest change first (a summer's trains taken out before its retimings); two causes are shorter: *Notes and coupling only* and *Longer running times (engineering works?)*.
* A temporary change is now found on the weekdays both parts have, so a Monday to Friday part no longer counts the Saturday diagrams it lacks as changed.
* Checked against 4.37.11 on every real XML, CWN and TRENT print: every difference is one of the date-split changes made since.

**4.37.15** - Split a CWN by date: diagram letters matched, the same main part as everywhere else
* **Diagram letters**: a diagram number the CWN writes with a letter (*102A*) is now matched to the XML's diagram 102 when the XML has no 102A, and the letter stays on the number shown in each part. On a real Monday to Friday CWN, about a quarter of the unit rows were left unmatched (the same on every tab) before this.
* **One main part**: the CWN's own tab is now the main part as every other date-split output takes it (the timetable that runs on the most days), not the part most of the CWN's rows ran in, which could be a different one.
* The run's likely causes are shown as a note, not a warning.
* *Check the date splits*: in *Patterns*, a part without a weekday (a Monday to Friday stagger) leaves that weekday's cells blank instead of showing *–* (not running); a staggered change says *Takes it into its period*.

**4.37.14** - Date splits: the likely cause and area of each, staggered changes taken in, and fewer false flags
* **Likely cause and area**: each part of a date split is now compared with the main part, diagram by diagram and weekday by weekday, and the app says what changes (trains retimed, with longer or shorter running times; added; taken out; renumbered; diverted; more or fewer units; notes only), a likely cause (*Autumn (leaf fall): longer running times*, *Summer: fewer or shorter trains*, *Notes only: next-day workings or stabling*, *Diagrams end with no later version*...) and the routes and places it touches. *Name the date splits...*, the chart's and CWN split's run notes, the *Check the date splits* report and the Stats Pack's *Mileage by Date Split* (a new *Likely cause* column) show it. It is a guess from the diagrams alone.
* **Check the date splits** has two new sheets: *Changes* (each change from the part before) and *Patterns* (how the diagrams run across the parts), and the *Parts* sheet gains the cause, what changes, the weekdays and the area.
* **Staggered changes**: a change that starts on different weekdays (leaf fall from Monday 4 October for weekdays but Saturday 9 October for Saturdays) is now taken into its period, not left out as a short week. The new May 27 export now shows main 16/05–16/07, summer 17/07–27/08, 28/08–02/10 and leaf fall 03/10–11/12 with no gaps.
* **Fewer false flags**: a change of notes only, the end of a summer (going back to the earlier diagrams) and diagrams that simply end are no longer flagged as two timetable periods overlapping. The old May 27 export's flag was one of these: its 75 and 78 diagrams have no later version in the export.
* The *Diagrams* sheet no longer marks diagrams as changed in a week that lacks their weekday.

**4.37.13** - Date splits: small splits taken in, short weeks hidden everywhere, and STP versions make no splits
* **Small splits**: a part of two weeks or less in which 1 diagram in 20 or fewer changes (a few diagrams retimed for a fortnight, say) is now taken into the part beside it, which shows its own diagrams over those dates; a blip between two parts that run the same leaves one part. The new May 27 export now shows 4 parts for SNGX, not 8. Tick *Show short weeks and small splits* (was *Show short weeks*) to see every part.
* **Main part**: the main part is now the timetable that runs on the most days, counting every part nearly the same as it, so a timetable broken by a summer is still the main one.
* **Weekdays**: parts are compared only on the weekdays both have, so a week of six days no longer counts the seventh day's diagrams as changed (246 diagrams on the new May 27 export, really 23).
* **Overlaps**: a change that goes back to an earlier part's diagrams (the end of a summer timetable) is no longer flagged as a second timetable period.
* *Name the date splits...* and *Save each date split as its own file* now list only the parts a run shows.
* Only LTP diagrams make date splits. An STP export attached (a week's STP, say) used to give each day it changed a part of its own; its versions now replace the LTP ones on their own dates as before, without extra parts. The diagrams chosen for each day are unchanged.

**4.37.12** - Date splits: short weeks left out, overlaps flagged, a file for each part, a check report and mileage by date split
* **Short weeks**: a part of a week or less is now left out, and the chart, next-day list or CWN split shows only the longer parts, the main one being where most of the diagrams run. At the start or end of the export it is a crossover week (the change to the next timetable); in the middle, a short week. The run says which were left out, and *Name the date splits...* marks them. Tick *Show short weeks* to keep them. Command line: `--short-weeks`.
* **Overlaps and temporary changes**: where one change of diagrams is still running when another change of other diagrams starts (two leaf-fall timetables on different routes, say), the run flags it with each change's date and service groups; so it does for a change that goes back as it was. May 27's plan has one overlap: 75 diagrams from 16/09/27 and 3 more (1F, 1U, 2U) from 07/10/27.
* **Only the chart's diagrams**: on a berthing chart, date splits come only from the diagrams it shows: the operator's own and another operator's that berth at a place on the chart.
* **The main part everywhere**: without *Split tabs by date*, a chart or list shows the main part's version of each diagram (another part's only where the main part has none), not every part's mixed. *Add a round of changes*, platform workings' berthing and other operators' trains take the timetable the same way, and the Stats Pack and station book take the version valid longest where two LTP versions run on a day.
* **A file for each date split**: *Save each date split as its own file* saves a chart, next-day list or CWN copy for each part, short weeks included, named with the part. Command line: `--each-split`.
* **Check the date splits** (new task, Berthing charts): a report of each part, its kind and what it changes, every diagram that changes in each part, and what to check (overlaps, temporary changes, parts changing very few diagrams, diagrams with no version in a part). Command line: `date-splits PLAN.xml [STP.xml]`.
* **Mileage by Date Split**: the Stats Pack's mileage over a period adds a tab with each date split's miles a week and how it differs from the main part, to see whether a scheme saves miles.

**4.37.11** - Road ends from the berthing chart's LE and CE notes
* **Road ends**: a berth whose notes on the berthing chart say LE or CE is now taken as closed at the London or Country end, after your own choice under *Road ends...* and before Network Rail's track model and the trains. This gives ends to Horsham's Down Sidings North, Carriage Sidings and Up Siding South and Littlehampton's sheds, where none was known, and changes Littlehampton 3 and 4 Sidings and 3 Shed and Oxted Platform 3. On May 26's plan, six next-day workings at Horsham and Littlehampton now leave in reverse order and show as differing from Attune's notes.

**4.37.10** - Berthing rules checked on the next-day list and the berthing chart, and road ends from route mileages
* **Berthing rules**: the next-day list has a *Berthing rules* sheet listing each unit that breaks one: *Attach or detach not allowed* (an ATTACH or DETACH planned, or a formation that changes overnight, where attaching and detaching is not allowed), *Over capacity* (more cars on a road on a night than it holds, or any where stabling is not allowed), *Blocked* (a unit on a road that another road's cars block that night) and *12-car 700 not allowed*. The rules come from the berthing chart's own notes and capacities and from any TPR (PDF) or rule book (Word) added under *Berthing rules...*; the files are read when the list or chart is made and never kept in the app. A *Rules read* sheet lists every rule, where it came from and the platform or road it was matched to, or why it was not.
* **On the chart**: *Highlight units that break a berthing rule* fills each such unit in a colour for each kind (chosen under *Berthing rules...*) and lists them in the Notes. Command line: `--mark-rules` and `--rules FILE...`.
* **Road ends**: where a branch curves back towards London, the end of a road nearer London was sometimes taken as its far end. A place on one route now takes its ends from the route's mileage, so Tattenham Corner's platforms are now closed at the Country end.

**4.37.9** - Missing activities on the next-day list and the berthing chart, and each date split's changes in its own colour
* **Missing activities**: the next-day list has an *Activities* sheet listing what the diagrams could or should have and don't. *Stabled*: a diagram that ends with no STABLD, wherever it ends. *Attach* and *detach*: a formation that grows or shrinks, in the day or overnight at the berth, with no ATTACH (or ATTTT) or DETACH (or DETTT) in any of its diagrams. *CET*: a unit berthed overnight on a road where units get a CET, no further along than the furthest that does, with none of its own. *CET and wash*: another version of the same stand (the same diagram on other days or dates, or the same train in another diagram) has one, and this one stands at the same place and road at least as long.
* **On the chart**: *Highlight units missing an activity* fills each such unit in a colour for each kind (*Activity colours...*) and lists them in the Notes. Command line: `--mark-activities`.
* **Date-split changes**: *Highlight what each date split changes* fills, on each part's tabs, the cells that differ from the main part in the part's colour, chosen beside its name under *Name the date splits...*. *Include changes the chart does not show* also splits and fills for diagrams that changed though they look the same. Command line: `--mark-splits`, `--mark-all-splits`.

**4.37.8** - Berthing chart date splits: every train on every tab, splits only where the chart changes, and what each split covers
* **Every train on every tab**: with *Split tabs by date*, a diagram with no version of its own in a part (one that ends before it, with nothing in its place) was left off that part's tabs, so trains with no date split of their own went missing. Each part now shows it as the nearest part has it, on the chart and in the next-day list.
* **Splits only where the chart changes**: a location gets a tab for each part only when an arrival or departure time, the siding, road or platform, the formation or the unit type differs. A change the chart doesn't show (a headcode, a diagram number, Attune's notes, which row a unit sits on, the STP marking) leaves one tab.
* **A whole week for each part**: each part's tabs show its first whole week, from a Friday night to the next Saturday morning, so the opening Friday night and the closing Saturday morning both belong to that part. The tab names the week.
* **What each split covers**: *Name the date splits...* shows, for each part, how many diagrams differ from the main part, their operator and their service groups (point at one for the full list). The run's *Date splits* line, also in the chart's Notes, says the same.

**4.37.7** - The TOVR sheet is now the changes sheet, with day merges, operators, kept notes, the previous plan and Side by side
* **Renamed**: *Create a TOVR sheet* is now *Create a changes sheet from an Attune changes report*, and its file is *[report] – Changes sheet*. On the command line it is `changes-sheet`; `tovr` still works.
* **Day merges**: an FO train cancelled and the FSX train extended to SX are now one row under the new days, *Day merge: now runs SX vice FSX and FO*, with the cancelled train's start if it differed. The cancelled train is matched by its TID first, else by route within a quarter of an hour. A train given extra days with nothing cancelled on them is listed in the log.
* **Operators**: an optional Attune XML of the same plan gives each train's operator from the units that work it, and *Operators to show* leaves out the operators you untick. A cancelled train takes its replacement's operator; one still not known is kept and listed. (The VPT cannot do this: it gives every GTR train the same operator code.)
* **Rows and notes**: *Read the report* lists every row the sheet will have. Type a note beside a row (it goes in that row's Other information, after the words for every row: *Bid 5 – Driver request*), reword its alteration, or tick *Leave off*. These are kept for the report as you type, so they are there again next time it is read (the last 40 reports).
* **Previous plan**: the plan Network Rail already have (Attune XML or VPT, train prints or NR's CIF, one or more files). With the plan now, each train is compared with it, and one changed back to it, or added since and now cancelled, is listed: nothing need be sent for it, and with a tracker its rows there that can come off are named. Each row's result shows in the review table.
* **Operator column**: *Add an Operator column* (needs the XML) puts each row's operator after Other information, and in a tracker's own Operator column if it has one.
* **Second changes**: a train the tracker has already, on any tab, is noted with what its row there says, so the earlier row can be checked.
* **Report reading**: a change the browser wrapped onto the next line is joined up, web address footers, soft hyphens and hidden characters are left out, and a line that looks like a train but could not be read is listed in the log.
* **Side by side**: *Create a changes sheet from an Attune changes report* is now a Side by side task, showing each row with the train call by call in the previous plan and now.
* **Trains to check**: an optional list of the trains you meant to change (Excel, CSV or a VPT of them). Each is checked for a row on the sheet and, with the XML or VPT, for a place in Attune.
* **Changes that slipped through**: a bid status change other than reinstated was dropped, so a withdrawn train read *Retimed*; it now reads *Bid / Offer status now CA (was OF)*. An amended train the report gives no detail for reads *Amended – no detail in the report* (it said *Retimed*). The log now warns of pages missing from the PDF, a train listed twice, an entry kind this version doesn't know (it was taken as a line of the train above), and changes listed under an added or cancelled train. A long unknown line straight after a train is no longer joined onto its destination.

## Command line (optional)

```
TrainPlanningTools-cli --original OLD.xlsx --updated NEW.xlsx [--acwn] [--name NAME] [--out FOLDER]
               [--colour Yellow|RRGGBB] [--highlight-only] [--exclude PLATFORM,BERTHING] [--no-report] [--keep-links]
               [--exact-text] [--report-format xlsx|pdf|docx]
TrainPlanningTools-cli --previous EARLIER_COMPARISON.xlsx --updated NEWEST.xlsx --colour 92D050
TrainPlanningTools-cli --original OLD.xlsx --updated NEW.xlsx --days MO,FO        (Monday and Friday trains only)
TrainPlanningTools-cli --original-folder OLD_CWNS --updated NEW_CWNS [--out FOLDER]   (batch: every pair of CWNs in two folders)
TrainPlanningTools-cli reorder CWN.xlsx [--by-time] [--merge [--merge-diagrams] [--merge-berths [--merge-berth-diagrams]]] [--name NAME] [--out FOLDER]    (day variants in order)
TrainPlanningTools-cli cwn-split CWN.xlsx --xml PLAN.xml [STP.xml] [--colour Yellow|RRGGBB] [--name NAME] [--out FOLDER] [--short-weeks] [--each-split]   (a tab for each date split, or a copy for each with --each-split; names kept in the app are used; short weeks and small splits left out unless --short-weeks)
TrainPlanningTools-cli date-splits PLAN.xml [STP.xml] [--name NAME] [--out FOLDER]   (a report of the date splits and what to check)

TrainPlanningTools-cli statspack --xml PLAN.xml --trent VehicleLayout29.docx [--days MO,TO,WO] [--operators SNGX,TLGN]
               [--fleets 377/4,387/3] [--output totals_days|totals|days] [--name NAME] [--out FOLDER]
TrainPlanningTools-cli statspack --xml NEW.xml --trent NEW.docx --old-xml OLD.xml --old-trent OLD.docx
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --capacity-group 1W
               [--capacity-corridor NAME --corridor-direction forward|reverse|both]
               [--capacity-from STATION --capacity-to STATION] [--no-seating] [--no-standing]
               [--between 07:00-10:00 --at "London Victoria" --direction arriving] [--per-day]
               [--loadings "2026-27 P08 GTR Passenger Loading.xlsx" ...]   (adds GTR's counted loads, internal use only)
               [--consists passenger-consist-20261203.log.gz ...]   (adds the formations run, from the PTAC archive)
               (capacity reports; the older --seats-group / --seats-corridor / --seats-from / --seats-to still work)
TrainPlanningTools-cli statspack --old-pack OLD.xlsx --new-pack NEW.xlsx
               [--no-summary] [--changed-tabs-only] [--changed-rows-only] [--flag-miles 10] [--format xlsx|pdf|docx]
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VehicleLayout29.docx --unit-reports washes,cets,depots,captive,fuel [--possible every|over|off] [--wash-carry]
TrainPlanningTools-cli statspack --trent "TLGN_SX.docx;TLGN_SO.docx;TLGN_SU.docx" --unit-reports washes,depots,captive   (no XML needed)
               [--unit-period week|days|timetable] [--format xlsx|pdf|docx]
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VehicleLayout29.docx --unit-reports ran --consists passenger-consist-20261203.log.gz ...
               (which unit worked each diagram, from the PTAC archive)
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --mileage-period timetable|month|rail_period|custom
               [--month 2027-01] [--rail-period "2026-27 P10"] [--period-from 14/12/2026 --period-to 20/12/2026]
               (mileage over a period)
TrainPlanningTools-cli statspack --xml PLAN.xml --timetable-summary [--days MO,WO,SO,SU]   (no TRENT print needed)
TrainPlanningTools-cli statspack --old-xml OLD.xml --xml NEW.xml --timetable-summary [--days WO]   (what changed)

TrainPlanningTools-cli timetable --gtr GTR.xlsx --nr NR.xlsx [--format xlsx|pdf|docx] [--name NAME] [--out FOLDER]
TrainPlanningTools-cli timetable --prints OLD.pdf [OLD2.docx ...] --vs NEW.pdf [NEW2.docx ...]
TrainPlanningTools-cli timetable --lists OLD.xlsx --vs NEW.xlsx
TrainPlanningTools-cli timetable --base-prints PRINT.pdf [PRINT2.pdf ...] --check TIMETABLE.xlsx
TrainPlanningTools-cli timetable --base-list ATTUNE_LIST.xlsx --check TIMETABLE.xlsx
TrainPlanningTools-cli timetable --prints OLD.pdf --vs NEW.pdf --passenger-only
TrainPlanningTools-cli timetable --s4 OLD_S4.pdf [...] --vs-s4 NEW_S4.pdf [...]       (two sets of Section 4 documents)
TrainPlanningTools-cli timetable --tpr OLD_TPR.pdf [...] --vs-tpr NEW_TPR.pdf [...]   (two sets of TPRs)
               [--highlight-pdfs]                                     (also save the PDFs with the changes marked)
TrainPlanningTools-cli timetable --tpr-check PLAN.xml --tpr-pdf TPR.pdf [...]   (TPR headways and BPLAN running times)
TrainPlanningTools-cli section4 --xml PLAN.xml [--pdf SECTION4.pdf ...] [--vpt OURS.vpt] [--other-vpt OTHER.vpt|F3.pdf ...]
               [--out FOLDER] [--name NAME] [--format xlsx|pdf|docx]                   (Section 4 check)
               (--other and --others are other names for --other-vpt; --operator for berthing's --chart-operator)
TrainPlanningTools-cli timetable --s4-check PLAN.xml [--s4 SECTION4.pdf ...]           (the same, older form)
TrainPlanningTools-cli stationbook --xml PLAN.xml --station "London Kings Cross" [--book-operator TLGN|SNGX|GTR]
               [--platforms 10-15] [--sheets SX,SO,Su] [--label NAME] [--title-operator TITLE] [--timetable Dec26]
               [--services TEXT] [--merge OTHER_OPERATOR.xml|.vpt|.cif|F3.pdf ...] [--other-operators XC,SE]
               (--merge-xml and --others are other names for --merge; --operator for --title-operator)
TrainPlanningTools-cli stationbook --xml PLAN.xml --station "Cambridge; London Bridge [10-15]"   (a book each, on several cores)
TrainPlanningTools-cli berthing --xml LTP.xml [STP.xml] [--layout CHART.xlsx] [--counts] [--summary] [--no-notes] [--issue "Proof 2"]
               [--chart-operator SNGX|TLGN] [--leave-out SHEET ...] [--add LOCATION ...] [--others OTHER.cif ...]
               [--name NAME] [--out FOLDER]                                         (make a berthing chart)
               [--next-day attune|berths] [--split-dates [--mark-splits [--mark-all-splits]]] [--mark-activities]   (next-day workings checked against, or worked out from, the berths; a tab per date split, its changes filled in its colour; units missing STABLD, CET, wash, attach or detach filled)
               [--mark-rules [--rules TPR.pdf RULEBOOK.docx ...]] [--short-weeks] [--each-split]   (units that break a berthing rule filled: the chart's own notes and capacities, and each TPR or rule book given)
TrainPlanningTools-cli berthing --xml LTP.xml [STP.xml] --next-list [--next-day berths|attune] [--split-dates] [--short-weeks] [--each-split] [--rules FILE ...]   (the next-day diagram numbers list, with the berthing rules broken)
TrainPlanningTools-cli berthing --blank [--xml LTP.xml] [--chart-operator SNGX|TLGN] [--add LOCATION ...]
               [--timetable "May 2027"] [--from 2027-05-16 --to 2027-12-11]          (a blank chart to fill in)
TrainPlanningTools-cli berthing --chart CHART.xlsx --original OLD.xml --updated NEW.xml [--colour "Light green"|RRGGBB]
               [--issue "Proof 3"] [--counts] [--summary] [--next-day attune|berths]   (add a round of changes)
TrainPlanningTools-cli berthing --compare OLD_CHART.xlsx NEW_CHART.xlsx [--colour Yellow|RRGGBB] [--summary]  (compare two charts)
               (--summary, with any of these or --blank: a front page with each location's counts, as Excel formulas)
TrainPlanningTools-cli workings-berthing --workings WORKINGS.xlsx [--xml PLAN.xml ...] [--others OTHER.cif ...] [--out FOLDER] [--name NAME]   (berthing arrangements for platform workings)
TrainPlanningTools-cli other-trains --file CWN_OR_WORKINGS.xlsx --others OTHER.xml|.vpt|.cif [...] [--out FOLDER] [--name NAME]   (add other operators' trains)
TrainPlanningTools-cli associations --base TRACKER.xlsx --xml PLAN.xml --vpt PLAN.vpt [--out FOLDER] [--name NAME]   (associations, RSIDs and split dwells against the tracker; the output is the next base)
TrainPlanningTools-cli changes-sheet --report CHANGES.pdf [--vpt PLAN.vpt] [--xml PLAN.xml [--operators Southern,Thameslink] [--operator-column]] [--trains LIST.xlsx] [--previous OLD.xml [OLD.vpt ...]] [--tracker TRACKER.xlsx] [--merge-hours] [--other TEXT] [--out FOLDER] [--name NAME]   (a changes sheet, once the TOVR sheet, from Attune's changes report printed to PDF; tovr still works as the command's name; the VPT of the same plan adds detail and checks every train in it has an entry; --xml finds each train's operator from its units and --operators keeps those operators' rows only; --operator-column adds an Operator column; --previous takes the plan Network Rail already have (Attune XML, VPT, train prints or CIF) and lists trains changed back to it; --trains checks a list of the trains meant to change (.xlsx, .xlsm, .csv, .txt or a .vpt of them) for a row on the sheet and, with --xml or --vpt, a place in Attune; --tracker adds the rows to a copy of an existing tracker, keeping all it has; --merge-hours puts trains with the same change at a standard interval on one row; --other puts your own words in every row's Other information)
TrainPlanningTools-cli day-merge --xml PLAN.xml [--vpt PLAN.vpt] [--out FOLDER] [--name NAME]   (the day-only trains and unit diagrams that could be merged in Attune, and those that differ in one thing only)
TrainPlanningTools-cli --original OLD_WORKINGS.xlsx --updated NEW_WORKINGS.xlsx    (platform workings are compared like CWNs)
TrainPlanningTools-cli running --from BTN --to VIC --times 0700-1000 --dates 2026-11-02:2026-11-27 [--days weekday|saturday|sunday]
               [--operators GX,SN] [--out FOLDER] [--name NAME]   (running against the plan on past days, from HSP; needs the HSP key in Settings > Accounts and keys)
TrainPlanningTools-cli live-learn --hours HOURS [--no-record]     (Live's signalling: listen with the saved account, learning and recording)
TrainPlanningTools-cli live-learn --work-out [--recordings FOLDER] [--areas TB,XA] [--no-keep] [--out FOLDER] [--name NAME]   (work every bit out from the recordings; a CSV report)
TrainPlanningTools-cli selftest ATTUNE_PRINT.pdf     (checks a built exe: PDF reader, built-in rules and layout, drag and drop, the window with every tool)
```

Option combinations that would be ignored are refused before any file is read (for example `--acwn` with `--highlight-only`, an unknown `--exclude` category or `--unit-reports` name, `--capacity-group` with `--capacity-corridor`, `berthing --compare` with `--layout`, `--old-pack` with `--xml` or `--old-xml`, `--nr` without `--gtr`, an unknown `--sheets` day, `--report-format` with `--no-report`, `--flag-miles` without a comparison, `--name` with several stations or with `--original-folder`), so a script never silently gets a different output from the one asked for. A capacity report's group or corridor is checked against the list before the plan is read. Options must be spelt in full (an abbreviation such as `--orig` is refused).

**Exit codes:** `0` the run finished; `1` the run failed, with an `Error:` line saying why (an error the app did not expect is also saved to `error.log` in `TrainPlanningTools-data`, and the line says so); `2` the command was given wrongly (an unknown option, options that do not go together, a missing input file or folder, a `--colour` that is not a colour, an `--out` folder that does not exist or is on a network drive), with a usage line and `error:` on the error output, before any file is read.

**Running it from a Command Prompt, PowerShell or a script:** use **`TrainPlanningTools-cli.exe`**, beside `TrainPlanningTools.exe`. It is the same app built for the command line: it takes the same options, prints as it runs, and the prompt waits for it. Its output can be piped or sent to a file, **Ctrl+C** stops it, and its exit code is kept. Started with no options, it lists them. `--version` prints the version, for IT and scripts.

```
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --out C:\Planning
echo %ERRORLEVEL%
TrainPlanningTools-cli --version
```

`TrainPlanningTools.exe` is a windowed app, so a command typed at a Command Prompt does not wait for it. Use the console exe instead, or `start /wait "" TrainPlanningTools.exe ...` (what it prints shows in the Command Prompt, and `%ERRORLEVEL%` is its exit code). Inside a `.bat` script it is waited for either way. `--help` goes to the normal output and usage errors to the error output. Copies from 3.42.143 and 3.42.144 had a `TrainPlanningTools-cli.cmd` for this. Since 3.42.145 the console exe takes its place, and an update removes the `.cmd`: scripts that call `TrainPlanningTools-cli` keep working, as Windows finds the exe by that name.

## For developers

* Source code is in `cwn_compare/`:
  * `model.py` parses CWN tabs into train entries, driven by the column headings (platform workings too, with the berthing section kept apart from the trains).
  * `workings_berthing.py` makes the berthing arrangements of platform workings.
  * `compare.py` matches trains and classifies changes.
  * `writer.py` highlights the output, adds struck-through values and builds the ACWN.
  * `report.py` builds the change report.
  * `meta.py` stores the hidden data used for cumulative rounds.
* The Stats Pack is in `rstools/statspack/`:
  * `trent.py` reads the TRENT VehicleLayout29 and TLGN unit diagram prints, `attune.py` the Attune XML.
  * `model.py` joins them into diagrams, trains and formation parts for one day.
  * `stats.py` builds each tab's rows (and the weekly totals), `xlsxw.py` writes the workbook using `layout.json` (the TRACS-RS layout and styles).
  * `compare.py` compares packs and reads packs back from Excel; `engine.py` runs each mode.
  * `fleet_default.csv` is the built-in fleet table.
* Side by side is in `rstools/live/`: `adapters.py` turns each comparison into items (one per train / row). CWN days are in `cwn_compare/days.py`.
* The window (Qt 6) is in `tpt_qt/`: `shell.py` the main window, `theme.py` the stylesheet, `widgets.py` the shared controls, and a package or module for each tool (`stock/`, `statspack/`, `timing/`, `live/`, `trackmap/`). It holds no rules of its own: what a task shows, checks and says comes from the backend modules above.
* **Berthing charts** are in `rstools/berthing/`: they show where every unit berths each night, made from Attune XML unit diagrams in the layout of an existing chart (or the built-in one).
  * `xmlread.py` reads the parts of the XML a chart needs (train platforms, unit diagrams); `stays.py` works out each unit's overnight stay (the end of one diagram to the start of the next);
  * `mapping.py` is the berth list (sheet, berth label, TIPLOC, platform / road codes; `berth_locations_default.csv`); `layout.py` reads a chart (cover, berths, capacities, notes, units) and holds the built-in layout (`default_layout.json.gz`, remade with `python -m rstools.berthing.layout CHART.xlsx`);
  * `chart.py` puts the stays on the chart's rows; `writer.py` writes the workbook; `compare.py` compares two charts cell by cell (`diff()` returns `(changes, marked)`: a `Change` per difference, giving the sheet, berth, column, kind (*Changed*, *Added* or *Removed*) and the old and new text, and the rows to highlight) and carries earlier highlight colours; `engine.py` runs the make / add a round / compare modes.
  * Tests: `tests/test_berthing.py` (synthetic XMLs and charts: making, updating, comparing and the built-in layout), the Side by side berthing tests in `tests/test_live.py` (changed, added, removed and unchanged cells) and the berthing smoke tests of the exe.
* Shared helpers in `rstools/`: `attune_xml.py` (walking an Attune XML safely, times, plan types, location names; used by the Stats Pack, station book and berthing readers), `days.py` (day names and codes), `clock.py` (times as text), `filecache.py` (one thread-safe store of files already read, kept while unchanged), `isolate.py` (PDFium runs in a helper process), `cancel.py` (the Stop button), `xlsave.py` (saving workbooks so Excel opens them quickly; shared fills), `fsutil.py` (output folders, unique names, atomic writes, `save_output`), `naming.py` (output names), `stationbook.py`, `docexport.py` (PDF and Word outputs) and `dropping.py` (drag and drop).
* Parser safety is central: `rstools/limits.py` holds every input size limit (overridable in `limits.json`), and `rstools/safexml.py` checks XML files and Office XML parts before they are parsed. `rstools/errorlog.py` writes, redacts and exports the error log.
* The Timing Tools is in `rstools/timetable/`: `parse.py` reads the timetable grids, `compare.py` matches trains and finds issues, `output.py` fills `template.xlsx`, `prints.py` / `attune_print.py` and `trainlist.py` handle train prints and Attune lists, `vpt.py` Attune VPT exports, `base.py` turns a print or list into the reference timetable, `section4.py` / `s4remarks.py` / `s4lines.py` / `s4compare.py` the Section 4 check and comparison, `tpr.py` / `tprcompare.py` the TPRs, `doccompare.py` the document comparison output, `pdfgrid.py` / `pdfmark.py` read PDF tables and highlight PDFs, `xlstyle.py` is the shared report look (headings, filters, page set-up), `engine.py` runs them; the tab is in `tpt_qt/timing/`.
* Run from source with `pip install -r requirements.txt`, then `python TrainPlanningTools.py`.
* **Checks** (all run in CI, and all must pass before finishing a change), with the pinned packages from `packaging/build-requirements.txt` (`pip install --require-hashes --no-deps -r packaging/build-requirements.txt`):
  * lint: `ruff check .`
  * type-check: `mypy` (settings in `pyproject.toml`: Python 3.14, Windows)
  * tests: `python packaging/run_tests.py` (any pytest arguments may follow, for example a test file). It runs `python -m pytest -q tests` in one parallel run (pytest-xdist, one worker per logical core, at most 10: about 5 minutes on an 8-core PC) and, on Windows, on a private desktop of its own, so the windows the tests open never show on the screen or take the keyboard; `--visible` runs them on your own desktop, `--serial` in one process. CI runs the tests the same way. The tests generate synthetic CWNs, TRENT prints, XML, VPTs and PDFs, so no real data is needed. The window tests (`tests/test_qt_*.py`) need Qt (PySide6, from the pinned packages) and Windows.
  * coverage: `python -m pytest -q tests --cov --cov-report=term-missing` (for `cwn_compare`, `rstools` and `tpt_qt`; the run fails under the `fail_under` floor in `pyproject.toml`, 75%; raise it as coverage grows).
  * track maps against the real books (by hand; they never come into the repository): `python packaging/trackmap_check.py check --data FOLDER` re-reads every track diagram book in FOLDER and compares each page, each place the folder's Attune XMLs use and each leg of its VPTs' trains with the last accepted result, listing what changed (exit code 1); `accept` makes the last check the one to compare with. Results are kept in `%LOCALAPPDATA%\TrainPlanningTools-checks`.
  * dependency audit: `pip install --require-hashes -r packaging/audit-requirements.txt`, then `pip-audit --strict --disable-pip --require-hashes -r packaging/build-requirements.txt`.
* **CI** (`.github/workflows/build-windows.yml`) runs separate jobs: **lint** and **typecheck** (Ubuntu), **test** with coverage (Windows, Python 3.14.11; `coverage.xml` is attached to the run), **audit** and **lowest** (the tests again with the oldest package versions `requirements.txt` allows, run only when `requirements.txt` or `pyproject.toml` change, on runs that are not plain pushes, and every Monday on `main`). **build** makes the exe while the tests run, then runs the smoke tests and makes the SBOM and checksums; **release** and **promote** (which merges into `main`) wait on every result by name, so a skipped check never counts as passed. A push that changes only prose (README, CHANGELOG, CLAUDE.md and the like; `packaging/ci_scope.py` decides) runs lint and the release and audit tests only, and is merged but not released. When promote fast-forwards `main` to the commit the branch build tested (the usual case), `main`'s own run does not check and build it again: its **reuse** job finds that branch run and **release-reused** publishes the exe it built and smoke-tested, after checking the files against its checksums. A merge commit, or a push no branch built, runs every job in full. pip's downloads are cached between runs (every file is still checked against its pinned hash), and the build job's cache keeps the PyInstaller compiled with its own bootloader until its pin changes. `.github/workflows/codeql.yml` runs **CodeQL** static analysis (security queries) on pushes to `main`, pull requests and weekly; results are under the repository's *Security* tab.
* The Windows app is built by `.github/workflows/build-windows.yml` on every push that changes code (a push of prose only is checked but not built), using PyInstaller and `packaging/TrainPlanningTools.spec`. The spec explains what is left out to keep the exe small. To build it locally on Windows, run `build_windows.bat` (needs Python 3.14 installed for the current user): it makes a clean virtual environment with the pinned packages, runs lint, type-check, the tests with coverage, builds the exe, runs smoke tests of the built exe (every subcommand and major mode: CWN comparisons, stats packs and unit / capacity reports, station books, timetable and train print checks, Section 4 and TPR comparisons, the Section 4 check, VPT comparison, berthing charts, day variants in order and `selftest`) and makes and checks the SBOM. It runs the same list of smoke tests as the CI build (every subcommand and major mode, including `selftest`). A new subcommand or mode needs a smoke test in both.
* **Release files and verification.** Each release has `TrainPlanningTools-portable.zip`, **`TrainPlanningTools.cdx.json`** (a CycloneDX 1.6 SBOM made by `packaging/make_sbom.py`: the app, Python, every runtime package pinned in the `# the app` section of `build-requirements.txt`, with `pkg:pypi` purls, and the native parts bundled with them: PDFium and the PyInstaller bootloader (Qt's libraries come inside the PySide6-Essentials package); `packaging/check_sbom.py` fails the build if any pin is missing or differs, and `tests/test_release.py` checks the same) and **`SHA256SUMS.txt`** (SHA-256 of the zip and the SBOM; check one with `Get-FileHash TrainPlanningTools-portable.zip`). Where the repository's plan supports it, a **build provenance attestation** is made for the zip and the SBOM (`gh attestation verify TrainPlanningTools-portable.zip --repo OWNER/REPO`); where it does not, that step is skipped with a warning. Nothing from the settings folder, settings, tokens or planning files is packaged: the spec bundles only the app's own assets under `rstools/`, and `tests/test_release.py` fails if any other kind of file (XML, workbooks, Word, PDF, VPT, logs) appears there.
* **Automatic merge to main and release.** Every push that changes code builds the portable app (lint, type-check, tests, app, smoke tests; the zip, SBOM and checksums are attached to the run as an artifact). When any branch other than `main` builds green, the workflow's `promote` job merges it into `main` (a fast-forward, or a merge commit if `main` has moved on, which is linted, type-checked and tested before it is pushed; a conflict, a failing check or a version lower than `main`'s stops it with a message and leaves `main` unchanged). If `main` moves while the checks run (another branch merged first), the merge is checked again on the new `main`, so branches that pass at the same time are all merged in turn; the push is refused unless `main` is still the commit that was checked. The token that pushes is given only to a separate job, `promote-push`, which runs none of the branch's code and pushes only the very commit that was checked. It then builds `main` and, for a new version, publishes the portable zip as a GitHub release `vX.Y.Z`. This is the same for a branch pushed from any account; Dependabot branches are built and tested but not merged. A version is released once: bump `__version__` in `cwn_compare/__init__.py` for a new release.
  * It needs **Settings > Actions > General > Workflow permissions** to allow GitHub Actions to write to the repository (*Read and write permissions*), and **no branch protection rule on `main`** that blocks pushes (or a rule that lets GitHub Actions bypass it).
  * GitHub's own token cannot change files in `.github/workflows`, so a change to the workflow itself must be merged by hand (a pull request) once. To lift that limit and have the push to `main` start the build by itself, add a repository secret **`AUTO_MERGE_TOKEN`**: a fine-grained personal access token for this repository with *Contents* and *Workflows* read and write.
* Real CWN workbooks, TRENT prints and XML exports are git-ignored, so they are never committed.
