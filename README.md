<img src="https://raw.githubusercontent.com/Albinoboy64/Train-Planning-Tools/main/packaging/logo.png" alt="Train Planning Tools logo" width="96" align="right">

# Train Planning Tools

A portable Windows desktop app for GTR train planning (formerly *Rolling Stock Tools* and *CWN Compare*). It has six tools, listed down the left of its window:

* **Timetables** keeps each timetable's files together as a set and checks everything for it in one go.
* **Stock Tools** compares two **Carriage Working Notices (CWNs)** or platform workings and adds rounds to an earlier comparison, puts a multi-day CWN's day variants in order, splits a CWN by date, adds berthing arrangements and other operators' trains to platform workings, makes and compares **berthing charts** (with next-day diagram numbers, or for chosen dates), makes a CWN from the XML and combines CWNs by period, reports date splits, checks unit diagrams and trains for possible merges, lists the trains at chosen locations, and makes **TRACS-RS style station working books** from an Attune XML. A CWN comparison produces:
  1. **A comparison CWN.** This is the updated CWN with every amendment highlighted in a colour you choose. Tabs that contain changes are highlighted too.
  2. **A change report.** This is a separate workbook summarising every change by category, by location tab and by train.
* **Stats Pack** builds the rolling stock stats pack (the same tabs and figures as the TRACS-RS stats pack), mileage for a period, **unit reports** (washes and CETs, depot returns and swaps, captive units, the 171 fuel check, the diagrams each unit really ran) and **capacity reports** from an Attune diagram XML and the TRENT VL29 prints (SNGX and TLGN). It also compares two plans, or two stats packs, to show the mileage and other effects of a new plan, and makes a **timetable summary** of an Attune XML (or compares two). See [Stats Pack](#stats-pack).
* **Timing Tools** checks a timetable against the Network Rail timetable, Attune **train prints** or an Attune **train list** and writes the approved *Consolidated Timetable Comparison* workbook. It also compares two sets of train prints or Attune VPT exports, two Attune train lists, two sets of **Section 4** documents and two sets of **Timetable Planning Rules**; checks an Attune XML against Section 4 possessions and against the TPRs; checks associations and RSIDs against the tracker; makes a **changes sheet** (once the TOVR sheet) from Attune's changes report; shows how trains really ran against the plan; and summarises and checks timetable changes, crowding and robustness. See [Timing Tools](#timing-tools).
* **Side by side** shows these comparisons and checks inside the app, train by train, and compares again as you save the files. See [Side by side](#side-by-side).
* **Track map** shows the units at a station or siding on its track diagram, through the day or berthed overnight, every train on a map of the network, and the real trains now (*Live trains*). See [Track map](#track-map).

Since version 4 the app has a new window. The previous one is kept as **Train Planning Tools Classic**, released on its own with the same tools and outputs, for anyone who prefers it (see [Updates](#updates)).

## Running it (no admin rights needed)

1. Download `TrainPlanningTools-portable.zip` from the latest release on the [Releases](https://github.com/Albinoboy64/Train-Planning-Tools/releases) page and extract it anywhere you can write to, such as your Desktop, Documents or a network drive. It holds one folder, **Train Planning Tools**, with the app in it: `TrainPlanningTools.exe`, `TrainPlanningTools-cli.exe` for the command line, its **TrainPlanningTools-app** folder (Python, the libraries the app uses, its licence and notices), and this guide. Everything the app keeps is saved in that same folder, so the whole app is in one place. Keep the folder together: the exe does not run without its *TrainPlanningTools-app* folder beside it. Whatever it runs from, its outputs are only ever saved on your PC (see [Where outputs are saved](#where-outputs-are-saved)).
2. Double-click `TrainPlanningTools.exe`. Nothing is installed, and no admin rights or Python are needed. To open it from the Start menu or the desktop, right-click `TrainPlanningTools.exe` and choose *Pin to Start*, or *Show more options > Send to > Desktop (create shortcut)*: on the Start menu it can then be found by typing its name.

The app is a folder rather than a single exe, so it opens quickly (nothing is unpacked into a temporary folder at each start), runs on PCs where IT does not allow programs to start from the temporary folder, and leaves nothing behind there.

### "Windows protected your PC" / unknown publisher

Windows shows this warning for any downloaded program that is not **digitally signed** with a code-signing certificate. The app itself cannot switch the warning off. The exe carries its name, version, publisher ("GTR Train Planning") and icon in *Properties > Details*, and its start-up code is built specially to avoid false antivirus alerts. The publisher only shows as verified once the exe is signed.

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

Every file you drop on the app or choose with a Browse button (CWNs, XMLs, VPTs, train lists, PDFs, track diagram books) is also copied into the settings folder's **Imported files** folder: the app goes on reading the original while it is there, and the copy once it has been moved or deleted, so remembered files and track maps keep working. From a dropped folder, only the kinds of file the app reads are copied. A changed original replaces its own copy; files over 4 GB (`IMPORT_KEEP_MAX_BYTES`) are not copied. A copy not used for 180 days is removed, and the copies together are kept under 2 GB (`IMPORT_TOTAL_MAX_BYTES`, the least recently used removed first). *Settings > General > Keep a copy of each file brought in* turns the copying off. You can delete *Imported files*, or anything in it, whenever you like.

**Menus and keyboard.** The *Settings* menu opens the **Settings** window (also **Ctrl+,**), and has quick theme and text size choices and a shortcut to each list page; *Saved settings* keeps each tool's files and options to load or run again; *Recent outputs* lists the outputs saved lately by any tool, to open with a click (also on the app's taskbar button: right-click it); *Help* has the user guide, shortcuts and drag and drop, updates, data updates, the error log, *Check this PC...* and the licences. Shortcuts: **F5** or **Ctrl+Enter** run the tool shown, **Esc** stops a run, **Ctrl+T**, **Ctrl+1** to **5** or **Ctrl+Tab** switch tools, **F1** opens the user guide at the tool shown, **Ctrl+O** opens the last output, **Ctrl+D** shows *Details*, **Ctrl+F** finds a train in Side by side and **Space** confirms it (*Help > Shortcuts and drag and drop...* lists them all).

**Settings window.** Every setting in one place, a page each: *General* (theme, text size, *Save outputs to* (the one folder every tool saves to; see [Where outputs are saved](#where-outputs-are-saved)), *Open outputs when finished*, *Show a notification when a run finishes in the background*, *Show full paths in the file boxes' lists*, *Keep a copy of each file brought in*, *Clear remembered inputs...*, *Opening the app* and *Backups*), *Updates* (check for updates and for data updates when the app starts, check now, *Data updates...*, a GitHub access token), *Accounts and keys* (a card each for the Network Rail open data account, used by Live trains and *Help > Data updates*, with the days of real times to keep and the signalling tables; the HSP key for *Check running against the plan*; the Knowledgebase keys for the track map's data; the file exchange with your other PC; and *Share what Live learns*), *File limits* (the largest files the app reads), *Fleet data*, *Depots*, *Stabling locations* and *Corridors* (edited as tables in the app: double-click a cell to change it, add, delete or move rows, *Back to built-in*, *Save*; *Open in Excel* is still there for big changes), *Berthing locations* (each chart's sheets and berths; see [Berthing charts](#berthing-charts)), *Berthing notes*, *Track map names*, *Section 4 rules* (the Network Rail rules and Section 4 rule sets) and *Crew rules* (your crew diagram compendium's rules and the relief points, kept on this PC only). A change applies at once, apart from the account and keys and the list pages, which keep their own *Save*; Settings asks before closing with typing not yet saved. Your own copies of the SMART, CORPUS and train service code files are chosen in *Help > Data updates* under *Your own copies*.

A file box shows each file's name (with its folder where two share a name); *Show full paths in the file boxes' lists* shows the whole path instead. A file that has been moved, renamed or deleted is listed in red with that note, and hovering over a file shows its full path. The output name box, the *Save to folder* box and *Open* are explained in the user guide. *Clear remembered inputs...* empties every box the app filled in from earlier runs (files, recent-file lists, folders, names, stations, berthing locations left out or added, the list of other operators' files, Stats Pack's groups, stations and dates) and keeps colours, options, operator choices, saved settings and everything in Settings.

**Accessibility.** *Settings > Text size* makes all text in the app *Small*, *Normal*, *Large* or *Extra large* (also **Ctrl +**, **Ctrl -** and **Ctrl 0**); boxes, columns and tables grow with it. *Settings > Theme* switches between *Follow Windows*, *Light*, *Dark* and *High contrast*. *High contrast* is white text on black with yellow buttons and focus outlines and cyan selections (the Windows high-contrast colours), and *Follow Windows* switches to it automatically when Windows high-contrast mode is on. Both only change the app window, not the outputs. The app uses the Windows fonts: Segoe UI Variable (Windows 11) or Segoe UI for text, and Windows' fixed-width font for logs; its icons are Windows' own (Segoe Fluent Icons).

### Updates

*Help > Check for updates...* finds the latest release, shows what is new and installs it in place (the app closes and reopens on the new version). The new version is downloaded and checked against the checksum GitHub publishes for it, unpacked beside the app, and put in place in a moment once the window has closed. If anything goes wrong, the version you had is kept as it was. Your *TrainPlanningTools-data* folder is never touched. A copy run from a network share is never updated in place, as colleagues may be using it: the update is saved to your Downloads folder instead, for whoever looks after the shared copy to install when nobody has the app open. **Train Planning Tools Classic** (the previous window) is released on its own as *TrainPlanningTools-classic-portable.zip*; a Classic copy is only ever offered Classic updates, so to move from Classic to version 4, download *TrainPlanningTools-portable.zip* once and copy it over the Classic folder. The repository is public, so no account or token is needed. (For a private copy of the repository, add a read-only access token once in *Settings > Updates*: on GitHub go to *Settings > Developer settings > Personal access tokens > Fine-grained tokens*, give it access to that repository only with *Contents: Read-only*, and paste it in. The token is stored encrypted for your Windows login (DPAPI) and is only ever sent to GitHub.)

*Help > Data updates...* keeps Network Rail's reference lists (location codes, train describer berths and train service codes) up to date between versions of the app (see the guide's *Live trains* section).

### Where outputs are saved

Every output (comparison CWNs, change reports, tidied CWNs, station books, berthing charts, stats packs, unit and capacity reports, timetable comparisons, and the track map's reports and pictures) is saved **on your PC only**. *Settings > General > Save outputs to* is the one folder every tool saves to; leave it blank to save to your **Downloads** folder (where Windows keeps it, even if IT has moved it). A tool's own *Save to folder* is only for saving somewhere else: left blank, it uses the folder in Settings. The track map's reports, exports, speed check and seats, Side by side's *Export...* and *Save progress...*, and the error log's *Export...* use the folder in Settings too. A folder on a network or shared drive (a `\\server\share` path or a drive letter mapped to one) is refused, whether it is chosen, typed or was saved in your settings, and the box goes back to blank. A batch of CWN comparisons with no folder chosen goes into a folder in Downloads named after the updated CWNs' folder. On the command line, `--out` must also be a local folder. Settings stay in the app's settings folder as before.

### Dragging and dropping files

Files can be dropped on any tool. Dropped on a file box (or its label or *Browse...* button), a file **replaces** what is in a box that takes one file; a box that takes several files **adds** them (a TRENT VL29 print box is the exception: its prints are one set, so the files dropped replace them). Dropped anywhere else, each file goes to an empty box that takes it; when every such box is full it **replaces** the file in the box it belongs in (e.g. a second CWN replaces the *Updated CWN*). Two files for a pair of boxes go in date order, the older first. Wherever they are dropped, TRENT crew prints and crew compendiums go to *Settings > Crew rules* and are read there, and a Section 4 PDF dropped on a tool without a Section 4 box goes to Timing Tools (each known by its content, not its name).

## Using the app

How to use each tool is in the app: **Help > User guide**, or press **F1** for the guide's section on the tool and task shown. Rest the mouse on any control for a short explanation of it. The headings below are the guide's chapters and sections.

## Timetables

In the app: *Help > User guide > Timetables*. Its sections:
* *Help > User guide > Timetables > Check everything for this timetable*.
* *Help > User guide > Timetables > The timetable line on each page*.
* *Help > User guide > Timetables > The menu for any train*.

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

### Creating a CWN from the XML

In the app: *Help > User guide > Stock Tools > Creating a CWN from the XML*.

### Combining CWNs by timetable period

In the app: *Help > User guide > Stock Tools > Combining CWNs by timetable period*.

### Putting day variants in order

In the app: *Help > User guide > Stock Tools > Putting day variants in order*.

### Merge check

In the app: *Help > User guide > Stock Tools > Merge check*.

### List the trains at chosen locations

In the app: *Help > User guide > Stock Tools > List the trains at chosen locations*.

### Station working book (TRACS-RS layout)

In the app: *Help > User guide > Stock Tools > Station working book (TRACS-RS layout)*.

### Berthing charts

In the app: *Help > User guide > Stock Tools > Berthing charts*.

### Crew rules from a compendium

In the app: *Help > User guide > Stock Tools > Crew rules from a compendium*.

### Platform workings

In the app: *Help > User guide > Stock Tools > Platform workings*.

### Adding other operators' trains

In the app: *Help > User guide > Stock Tools > Adding other operators' trains*.

### Add a new round to an earlier CWN comparison

In the app: *Help > User guide > Stock Tools > Add a new round to an earlier CWN comparison*.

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

### Summarise the changes between two timetables

In the app: *Help > User guide > Timing Tools > Summarise the changes between two timetables*.

### Check whether timetable changes worked

In the app: *Help > User guide > Timing Tools > Check whether timetable changes worked*.

### Check crowding and performance

In the app: *Help > User guide > Timing Tools > Check crowding and performance*.

### Measure the work of each timetable change

In the app: *Help > User guide > Timing Tools > Measure the work of each timetable change*.

### Check every passenger train's RSID

In the app: *Help > User guide > Timing Tools > Check every passenger train's RSID*.

### Check how robust the plan is

In the app: *Help > User guide > Timing Tools > Check how robust the plan is*.

### Check running against the plan

In the app: *Help > User guide > Timing Tools > Check running against the plan*.

### Check delays for chosen services

In the app: *Help > User guide > Timing Tools > Check delays for chosen services*.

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

### Date splits

In the app: *Help > User guide > Side by side > Date splits*.

### Changes between two timetables

In the app: *Help > User guide > Side by side > Changes between two timetables*.

### Did the changes work

In the app: *Help > User guide > Side by side > Did the changes work*.

### The worst trains

In the app: *Help > User guide > Side by side > The worst trains*.

### Where the plan is fragile

In the app: *Help > User guide > Side by side > Where the plan is fragile*.

### The changes sheet

In the app: *Help > User guide > Side by side > The changes sheet*.

### Running against the plan

In the app: *Help > User guide > Side by side > Running against the plan*.

### Delays for chosen services

In the app: *Help > User guide > Side by side > Delays for chosen services*.

### List the trains at chosen locations

In the app: *Help > User guide > Side by side > List the trains at chosen locations*.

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

* Network Rail's live feed has no encrypted connection, so the open data account's email and password are sent to it unencrypted. Use a password you use nowhere else.

Nothing else is open. Items closed to come back to later (unsigned releases, screen readers on the map, high contrast beyond Windows 11, older Windows 10's title bar, checks not yet made on screen or on real files, and one audit suggestion) are kept under *Parked for later* in [CHANGELOG.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/CHANGELOG.md#parked-for-later).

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
* Railway lines, route mileages, points, buffer stops and mileposts: Network Rail's track model, extract of 23 November 2026 (Open Government Licence v3.0). Contains OS data © Crown copyright and database rights 2023 Ordnance Survey AC0000849662.
* Signals, level crossings, platforms, tunnels, bridges and electrified lines: © OpenStreetMap contributors (Open Database Licence).
* Background map: Ordnance Survey's OS Open Zoomstack. Contains OS data © Crown copyright and database right (Open Government Licence v3.0).
* Running lines, sectional running times and timing points: Network Rail's BPLAN geography, from the Rail Data Marketplace (Open Government Licence v3.0).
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

The last four versions are below; earlier ones are in [CHANGELOG.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/CHANGELOG.md), and those before 4.0.0 in [CHANGELOG-3.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/CHANGELOG-3.md).

**5.0.33** - Pages that remember, sample files and smaller windows
* **Berthing chart:** a round of changes on a chart split by date fills each tab from its own dates, and a dated chart can have a round. Boxes keep the size the chart was made with, the *Runs* line stays with location notes off, and a short note in a day column is no longer lost. Make again any split chart that had a round before this version, and any split chart made with notes off before adding a round.
* **Crew:** a turn that only prepares a train is listed again, marked *prep*. Where there is no signing-on point or walk, *Relief points and walking* says how the crew gets there (*PASS* on a train, a taxi) with its time, or why it is not known; long walks are no longer estimated from the map. Reliefs after midnight are placed on their own day, and two operators' compendiums are kept side by side. Read your crew prints again with their XML, and each operator's compendium, in *Settings > Crew rules*.
* **Section 4 check:** a row that could not be read makes the result amber only when the timetable has trains through it. **CWNs by period:** 19 and 19A are the same diagram. **CWN comparison:** a removed train after midnight (*00.02+1*) is listed at the end of its sheet, as in the CWN, not at the top.
* **Kept when you close:** the task, files and dates of Stock Tools, Stats Pack, Timing Tools and Side by side, and what the track map was showing. Files that have gone since are named.
* **Sample files:** more tasks have them, the comparisons use two different files, and they are never mixed with your own. A task without any says why.
* **Before a run:** a folder in a file box, dates that are no use, and an output folder that is not there are said on the page, and the folder can be made.
* **Settings:** a list row that cannot be kept is named, *Save* and Excel no longer overwrite each other, and *Back up now* and *Undo the last restore...* are new. An update can be cancelled or tried again.
* **Track map:** type a time, find a unit diagram on the network, follow a train without leaving it, and see when trains run on a day with none now.
* **Window:** it can be made smaller (880 by 530) with nothing cut off, at Extra large text too. **Ctrl+O** opens the last output and **Ctrl+D** shows *Details*.

**5.0.32** - Notes, reliefs and possession windows no longer lost
* **Section 4 check:** times and possessions the PDFs strike through are no longer checked as if in force, and windows passed over without a word (*until* or a dash for *to*, a missing *to*) are read. 26 of the 30 windows that could not be read now are; five rows are left on *Not Checked*, four of them with no days in the PDF. Add your own rule sets again to have this.
* **Berthing chart:** a round of changes keeps every box's height, the notes you edited for a location on its date split tabs, the hover notes of smaller boxes, and the cells earlier rounds' units left. Berths made for units with no place of their own no longer pile up under the last one.
* **Crew:** every table of the compendium is read, a relief written after *On* or *Off* is a relief, and a train a crew only prepares is not one it joins. A headcode worked twice in a turn is compared with the right one, and every line of work that differs is said. The walking times of a compendium, a PDF and a file of their own are kept together. Read your crew prints, compendiums and walking times again in *Settings > Crew rules*.
* **CWNs by period:** the part of the XML a CWN is for is told from its dates and its trains, and nothing is combined when it cannot be. CWNs for different days say that nothing was compared, two periods of one name are kept apart, columns are matched by their headings, and trains after midnight stay in order.
* **CWN comparison:** the Word change report's long tables are cut into tables of up to 500 rows, each with the heading row, so it opens sooner.
* **Timetable comparison:** a train that calls at a place twice has each call compared with its own. **RSID check:** a train in two date ranges at the same time, each with its RSID, is not reported as changed; make the STP macro workbook again to have this there.
* **Timetables page:** renaming a set no longer blanks the *Timetable* line, and sets cannot be changed while *Check everything* runs.
* **Track map:** line widths, busiest hours and the seats on a stretch count a train over midnight once. **GTR loadings:** a kept copy damaged on the disk is read again from the workbook.

**5.0.31** - Results that say what happened
* **Results:** green means a run finished with nothing to look at. Nothing measured or matched, or something to check, is amber and says so first; a failure is red, *Check everything* included, and is never notified as finished.
* **Section 4 check:** a *Not Checked* sheet lists each possession window that could not be read (30 in the built-in rules), so its result is amber. The TPR, crowding and robustness checks say when they checked nothing.
* **Add berthing arrangements:** a unit put on a road by guess is filled amber in the workbook, with a note to check it.
* **Wrong files:** the same file in two boxes, a timetable given as the changes tracker, a CWN compared with platform workings, and a file that is not the list or rule it is chosen for are refused. A mistyped location or service group, and files that have gone, are named.
* **Stop:** station books already saved are listed, *Check everything* still saves its checklist, the change summary keeps its history, and loading files stop being read at once.
* **Window:** another task, set or refused run clears the last run's result, Details and *Open*. Enter presses *OK* in the berthing chart's dialogs, and means *No* when asked to delete, replace or forget. *Check everything* does not run on a set with no files.
* **RSID check:** the dates on its *Issues* sheet are day first.

**5.0.30** - Wrong results put right
* **Section 4 check:** possession windows with their days written as letters run together (*TWThF*, *FS*), or once after the times, are read; the built-in rules are rebuilt with them (6,448 possession rows, 5,818 before), and a window that cannot be read is named in the log. *After passage of* and *until passage of* remarks follow the night over midnight. Trains sharing a headcode each have their row. A rule set you added needs adding again.
* **Crew prints:** a unit's time in brackets no longer moves the times after it on by a day; work on the grade's line is kept; reading one grade's print keeps the other's lists; and the walking report takes the signing-on point from the compendium's depot. Read all your crew prints again, together, in *Settings > Crew rules*; the compendium need not be.
* **Berthing chart:** a berth with a capacity shows the note beside its name again (*NO ATTACH* at Three Bridges Tilgate No 1 to 5, *Cannot Attach* at Brighton Plat 4).
* **CWNs:** a CWN made from the XML lists each visit of a train that calls twice at a location. A cover reading *SO – Saturdays only* means Saturdays. **RSID check:** a train still in two date ranges is not reported as retimed.
* **Stock Tools:** the options of *List the trains at chosen locations* and four other tasks are on the page again.
* **Stats Pack:** the months and rail periods are listed once a print is read, and a fleet new to a print comes up ticked. Look over your fleet ticks once: one already left out stays so.
* **Track map:** *How full the plan's trains are* works, and a place's details count a train over midnight once.

## Command line (optional)

```
TrainPlanningTools-cli --original OLD.xlsx --updated NEW.xlsx --out C:\Planning        (compare two CWNs)
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --out C:\Planning
TrainPlanningTools-cli berthing --help                                                 (a command's options)
```

Every option of every command, with examples, is in [COMMANDS.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/COMMANDS.md). With no command name, two CWNs or platform workings are compared (or two folders of them, with `--original-folder`). The commands:

* `reorder`: day variants in order
* `cwn-build`: a CWN made from the XML
* `cwn-periods`: CWNs of timetable periods together
* `cwn-split`: a CWN split by date
* `merge-check`: day versions that could be one
* `date-splits`: a report of the date splits
* `statspack`: the Stats Pack: unit, mileage and capacity reports, and comparisons
* `timetable`: checks and comparisons of GTR and Network Rail timetables, train prints, train lists, Section 4 documents and TPRs
* `section4`: a plan against Section 4 possessions
* `stationbook`: a station working book
* `berthing`: a berthing chart: made, updated or compared
* `workings-berthing`: berthing arrangements for platform workings
* `other-trains`: other operators' trains added
* `associations`: associations and RSIDs against the tracker
* `changes-sheet`: a changes sheet from Attune's report
* `running`: running against the plan, from HSP
* `delays`: delays for chosen trains
* `trains-at`: the trains at chosen locations
* `change-summary`: the changes between two timetables, in Word
* `change-check`: whether those changes worked
* `robustness`: where the plan is fragile
* `workings-check`: platform workings checked
* `timetable-work`: the work of each timetable change
* `rsid-check`: every passenger train's RSID
* `crowding`: the worst trains for crowding and delays
* `crew-changes`: timetable changes from the crew side
* `crew-rules`: crew rules from compendiums and prints
* `crew-reliefs`: where units stand long enough for a crew change
* `crew-cancellations`: trains cancelled for a crew reason
* `live-learn`: Live trains' signalling
* `selftest`: checks a built exe
* `check-pc`: Help > Check this PC...
* `stp-macro`: the STP macro workbook
* `timetable-set`: a period's files saved as a set, and checked together
* `exchange`: files to and from your other PC

Option combinations that would be ignored are refused before any file is read (for example `--acwn` with `--highlight-only`, an unknown `--exclude` category or `--unit-reports` name, `--capacity-group` with `--capacity-corridor`, `berthing --compare` with `--layout`, `--old-pack` with `--xml` or `--old-xml`, `--nr` without `--gtr`, an unknown `--sheets` day, `--report-format` with `--no-report`, `--flag-miles` without a comparison, `--name` with several stations or with `--original-folder`), so a script never silently gets a different output from the one asked for. A capacity report's group or corridor is checked against the list before the plan is read. Options must be spelt in full (an abbreviation such as `--orig` is refused).

**Exit codes:** `0` the run finished; `1` the run failed, with an `Error:` line saying why (an error the app did not expect is also saved to `error.log` in `TrainPlanningTools-data`, and the line says so); `2` the command was given wrongly (an unknown option, options that do not go together, a missing input file or folder, a `--colour` that is not a colour, an `--out` folder that does not exist or is on a network drive), with a usage line and `error:` on the error output, before any file is read.

**Running it from a Command Prompt, PowerShell or a script:** use **`TrainPlanningTools-cli.exe`**, beside `TrainPlanningTools.exe`. It runs the app's own command line: it takes the same options, prints as it runs, and the prompt waits for it. Its output can be piped or sent to a file, **Ctrl+C** stops it, and its exit code is kept. Started with no options, it lists them. `--version` prints the version, for IT and scripts.

`TrainPlanningTools.exe` is a windowed app, so a command typed at a Command Prompt does not wait for it. Use the console exe instead, or `start /wait "" TrainPlanningTools.exe ...` (what it prints shows in the Command Prompt, and `%ERRORLEVEL%` is its exit code). Inside a `.bat` script it is waited for either way. `--help` goes to the normal output and usage errors to the error output.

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
* Side by side is in `rstools/sidebyside/`: `adapters.py` turns each comparison into items (one per train / row). CWN days are in `cwn_compare/days.py`.
* The window (Qt 6) is in `tpt_qt/`: `shell.py` the main window, `theme.py` the stylesheet, `widgets.py` the shared controls, and a package or module for each tool (`stock/`, `statspack/`, `timing/`, `live/`, `trackmap/`). It holds no rules of its own: what a task shows, checks and says comes from the backend modules above.
* **Berthing charts** are in `rstools/berthing/`: they show where every unit berths each night, made from Attune XML unit diagrams in the layout of an existing chart (or the built-in one).
  * `xmlread.py` reads the parts of the XML a chart needs (train platforms, unit diagrams); `stays.py` works out each unit's overnight stay (the end of one diagram to the start of the next);
  * `mapping.py` is the berth list (sheet, berth label, TIPLOC, platform / road codes; `berth_locations_default.csv`); `layout.py` reads a chart (cover, berths, capacities, notes, units) and holds the built-in layout (`default_layout.json.gz`, remade with `python -m rstools.berthing.layout CHART.xlsx`);
  * `chart.py` puts the stays on the chart's rows; `writer.py` writes the workbook; `compare.py` compares two charts cell by cell (`diff()` returns `(changes, marked)`: a `Change` per difference, giving the sheet, berth, column, kind (*Changed*, *Added* or *Removed*) and the old and new text, and the rows to highlight) and carries earlier highlight colours; `engine.py` runs the make / add a round / compare modes.
  * Tests: `tests/test_berthing.py` (synthetic XMLs and charts: making, updating, comparing and the built-in layout), the Side by side berthing tests in `tests/test_sidebyside.py` (changed, added, removed and unchanged cells) and the berthing smoke tests of the exe.
* Shared helpers in `rstools/`: `attune_xml.py` (walking an Attune XML safely, times, plan types, location names; used by the Stats Pack, station book and berthing readers), `days.py` (day names and codes), `clock.py` (times as text), `filecache.py` (one thread-safe store of files already read, kept while unchanged), `isolate.py` (PDFium runs in a helper process), `cancel.py` (the Stop button), `xlsave.py` (saving workbooks so Excel opens them quickly; shared fills), `fsutil.py` (output folders, unique names, atomic writes, `save_output`), `naming.py` (output names), `stationbook.py`, `docexport.py` (PDF and Word outputs) and `dropping.py` (drag and drop).
* Parser safety is central: `rstools/limits.py` holds every input size limit (overridable in `limits.json`), and `rstools/safexml.py` checks XML files and Office XML parts before they are parsed. `rstools/errorlog.py` writes, redacts and exports the error log.
* Timing Tools is in `rstools/timetable/`: `parse.py` reads the timetable grids, `compare.py` matches trains and finds issues, `output.py` fills `template.xlsx`, `prints.py` / `attune_print.py` and `trainlist.py` handle train prints and Attune lists, `vpt.py` Attune VPT exports, `base.py` turns a print or list into the reference timetable, `section4.py` / `s4remarks.py` / `s4lines.py` / `s4compare.py` the Section 4 check and comparison, `tpr.py` / `tprcompare.py` the TPRs, `doccompare.py` the document comparison output, `pdfgrid.py` / `pdfmark.py` read PDF tables and highlight PDFs, `xlstyle.py` is the shared report look (headings, filters, page set-up), `engine.py` runs them; the tab is in `tpt_qt/timing/`.
* Run from source with `pip install -r requirements.txt`, then `python TrainPlanningTools.py`.
* **Checks** (all run in CI, and all must pass before finishing a change), with the pinned packages from `packaging/build-requirements.txt` (`pip install --require-hashes --no-deps -r packaging/build-requirements.txt`):
  * lint: `ruff check .`
  * type-check: `mypy` (settings in `pyproject.toml`: Python 3.15, Windows)
  * tests: `python packaging/run_tests.py` (any pytest arguments may follow, for example a test file). It runs `python -m pytest -q tests` in one parallel run (pytest-xdist, one worker per logical core, at most 10: about 3 minutes on an 8-core PC) and, on Windows, on a private desktop of its own, so the windows the tests open never show on the screen or take the keyboard; `--visible` runs them on your own desktop, `--serial` in one process. CI runs the tests the same way. The tests generate synthetic CWNs, TRENT prints, XML, VPTs and PDFs, so no real data is needed. The window tests (`tests/test_qt_*.py`) need Qt (PySide6, from the pinned packages) and Windows.
  * coverage: `python packaging/run_tests.py --cov --cov-report=term-missing` (for `cwn_compare`, `rstools` and `tpt_qt`; the run fails under the `fail_under` floor in `pyproject.toml`, 88%; raise it as coverage grows).
  * track maps against the real books (by hand; they never come into the repository): `python packaging/trackmap_check.py check --data FOLDER` re-reads every track diagram book in FOLDER and compares each page, each place the folder's Attune XMLs use and each leg of its VPTs' trains with the last accepted result, listing what changed (exit code 1); `accept` makes the last check the one to compare with. Results are kept in `%LOCALAPPDATA%\TrainPlanningTools-checks`.
  * dependency audit: `pip install --require-hashes -r packaging/audit-requirements.txt`, then `pip-audit --strict --disable-pip --require-hashes -r packaging/build-requirements.txt`.
* **CI** (`.github/workflows/build-windows.yml`) runs separate jobs: **lint** and **typecheck** (Ubuntu), **test** in two shards side by side and **coverage**, which combines them and checks the floor (Windows, Python 3.15.3), **audit** and **lowest** (the tests again with the oldest package versions `requirements.txt` allows, run only when `requirements.txt` or `pyproject.toml` change, on runs that are not plain pushes, and every Monday on `main`). **build** makes the exe while the tests run, then runs the smoke tests and makes the SBOM and checksums; **release** and **promote** (which merges into `main`) wait on every result by name, so a skipped check never counts as passed. A push that changes only prose (README, CHANGELOG, CLAUDE.md and the like; `packaging/ci_scope.py` decides) runs lint and the release, audit, hygiene and supply-chain tests only, and is merged but not released. When `main` is fast-forwarded to the tested commit, its run publishes the branch build's exe (**release-reused**). Every package is checked against its pinned hash. `.github/workflows/codeql.yml` runs **CodeQL** static analysis (security queries) on pushes to `main`, pull requests and weekly; results are under the repository's *Security* tab.
* The Windows app is built by `.github/workflows/build-windows.yml` on every push that changes code (a push of prose only is checked but not built), using PyInstaller and `packaging/TrainPlanningTools.spec`. The spec explains what is left out to keep the exe small. To build it locally on Windows, run `build_windows.bat` (needs Python 3.15 installed for the current user): it makes a clean virtual environment with the pinned packages, runs lint, type-check, the tests with coverage, builds the exe, runs the smoke tests of the built exe (`packaging/smoke.py`: every subcommand and major mode, `selftest` included, the same list as the CI build) and makes and checks the SBOM. A new subcommand or mode needs a smoke test in both.
* **Release files and verification.** Each release has `TrainPlanningTools-portable.zip`, **`TrainPlanningTools.cdx.json`** (a CycloneDX 1.6 SBOM made by `packaging/make_sbom.py`: the app, Python, every runtime package pinned in the `# the app` section of `build-requirements.txt`, with `pkg:pypi` purls, and the native parts bundled with them: PDFium and the PyInstaller bootloader (Qt's libraries come inside the PySide6-Essentials package); `packaging/check_sbom.py` fails the build if any pin is missing or differs, and `tests/test_release.py` checks the same) and **`SHA256SUMS.txt`** (SHA-256 of the zip and the SBOM; check one with `Get-FileHash TrainPlanningTools-portable.zip`). Where the repository's plan supports it, a **build provenance attestation** is made for the zip and the SBOM (`gh attestation verify TrainPlanningTools-portable.zip --repo OWNER/REPO`); where it does not, that step is skipped with a warning. Nothing from the settings folder, settings, tokens or planning files is packaged: the spec bundles only the app's own tracked assets under `rstools/`, and `tests/test_release.py` fails if any other kind of file (XML, workbooks, Word, PDF, VPT, logs) appears there.
* **Automatic merge to main and release.** Every push that changes code builds the portable app (lint, type-check, tests, app, smoke tests; the zip, SBOM and checksums are attached to the run as an artifact). When any branch other than `main` builds green, the workflow's `promote` job merges it into `main` (a fast-forward, or a merge commit if `main` has moved on, which is linted, type-checked and tested before it is pushed; a conflict, a failing check or a version lower than `main`'s stops it with a message and leaves `main` unchanged). If `main` moves while the checks run (another branch merged first), the merge is checked again on the new `main`, so branches that pass at the same time are all merged in turn; the push is refused unless `main` is still the commit that was checked. The token that pushes is given only to a separate job, `promote-push`, which runs none of the branch's code and pushes only the very commit that was checked. It then builds `main` and, for a new version, publishes the portable zip as a GitHub release `vX.Y.Z`. This is the same for a branch pushed from any account; Dependabot branches are built and tested but not merged. A version is released once: bump `__version__` in `cwn_compare/__init__.py` for a new release.
  * It needs **Settings > Actions > General > Workflow permissions** to allow GitHub Actions to write to the repository (*Read and write permissions*), and **no branch protection rule on `main`** that blocks pushes (or a rule that lets GitHub Actions bypass it).
  * GitHub's own token cannot change files in `.github/workflows`, so a change to the workflow itself must be merged by hand (a pull request) once. To lift that limit and have the push to `main` start the build by itself, add a repository secret **`AUTO_MERGE_TOKEN`**: a fine-grained personal access token for this repository with *Contents* and *Workflows* read and write.
* Real CWN workbooks, TRENT prints and XML exports are git-ignored, so they are never committed.
