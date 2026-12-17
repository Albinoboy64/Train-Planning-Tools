<img src="https://raw.githubusercontent.com/Albinoboy64/Train-Planning-Tools/main/packaging/logo.png" alt="Train Planning Tools logo" width="96" align="right">

# Train Planning Tools

A portable Windows desktop app for GTR train planning (formerly *Rolling Stock Tools* and *CWN Compare*). It has five tools, listed down the left of its window:

* **Stock Tools** compares two **Carriage Working Notices (CWNs)** or platform workings and adds rounds to an earlier comparison, puts a multi-day CWN's day variants in order, splits a CWN by date, adds berthing arrangements and other operators' trains to platform workings, makes and compares **berthing charts** (with next-day diagram numbers), and makes **TRACS-RS style station working books** from an Attune XML. A CWN comparison produces:
  1. **A comparison CWN.** This is the updated CWN with every amendment highlighted in a colour you choose. Tabs that contain changes are highlighted too.
  2. **A change report.** This is a separate workbook summarising every change by category, by location tab and by train.
* **Stats Pack** builds the rolling stock stats pack (the same tabs and figures as the TRACS-RS stats pack), mileage for a period, **unit reports** (washes and CETs, depot returns and swaps, captive units, the 171 fuel check, the diagrams each unit really ran) and **capacity reports** from an Attune diagram XML and the TRENT VL29 prints (SNGX and TLGN). It also compares two plans, or two stats packs, to show the mileage and other effects of a new plan, and makes a **timetable summary** of an Attune XML (or compares two). See [Stats Pack](#stats-pack).
* **Timing Tools** checks a timetable against the Network Rail timetable, Attune **train prints** or an Attune **train list** and writes the approved *Consolidated Timetable Comparison* workbook. It also compares two sets of train prints or Attune VPT exports, two Attune train lists, two sets of **Section 4** documents and two sets of **Timetable Planning Rules**; checks an Attune XML against Section 4 possessions and against the TPRs; checks associations and RSIDs against the tracker; makes a **changes sheet** (once the TOVR sheet) from Attune's changes report; and shows how trains really ran against the plan. See [Timing Tools](#timing-tools).
* **Side by side** shows these comparisons and checks inside the app, train by train, and compares again as you save the files. See [Side by side](#side-by-side).
* **Track map** shows the units at a station or siding on its track diagram, through the day or berthed overnight, every train on a map of the network, and the real trains now (*Live trains*). See [Track map](#track-map).

Version 4 has a new window. The previous one is kept as **Train Planning Tools Classic**, released on its own with the same tools and outputs, for anyone who prefers it (see [Updates](#updates)).

## Running it (no admin rights needed)

1. Download `TrainPlanningTools-portable.zip` from the latest release on the [Releases](https://github.com/Albinoboy64/Train-Planning-Tools/releases) page and extract it anywhere you can write to, such as your Desktop, Documents or a network drive. It holds one folder, **Train Planning Tools**, with the app in it: `TrainPlanningTools.exe`, `TrainPlanningTools-cli.exe` for the command line, its **TrainPlanningTools-app** folder (Python, the libraries the app uses, its licence and notices), and this guide. Everything the app keeps is saved in that same folder, so the whole app is in one place. Keep the folder together: the exe does not run without its *TrainPlanningTools-app* folder beside it. Whatever it runs from, its outputs are only ever saved on your PC (see [Where outputs are saved](#where-outputs-are-saved)).
2. Double-click `TrainPlanningTools.exe`. Nothing is installed, and no admin rights or Python are needed. To open it from the Start menu or the desktop, right-click `TrainPlanningTools.exe` and choose *Pin to Start*, or *Show more options > Send to > Desktop (create shortcut)*: on the Start menu it can then be found by typing its name.

The app is a folder rather than a single exe, so it opens quickly (nothing is unpacked into a temporary folder at each start), runs on PCs where IT does not allow programs to start from the temporary folder, and leaves nothing behind there.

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

**Settings window.** Every setting in one place, a page each: *General* (theme, text size, *Save outputs to* (the one folder every tool saves to; see [Where outputs are saved](#where-outputs-are-saved)), *Open outputs when finished*, *Show a notification when a run finishes in the background*, *Show full paths in the file boxes' lists*, *Keep a copy of each file brought in*, and *Clear remembered inputs...*), *Updates* (check for updates and for data updates when the app starts, check now, *Data updates...*, a GitHub access token), *Accounts and keys* (a card each for the Network Rail open data account, used by Live trains and *Help > Data updates*, with the days of real times to keep and the signalling tables; the HSP key for *Check running against the plan*; and the Knowledgebase keys for the track map's data), *File limits* (the largest files the app reads), *Fleet data*, *Depots*, *Stabling locations* and *Corridors* (edited as tables in the app: double-click a cell to change it, add, delete or move rows, *Back to built-in*, *Save*; *Open in Excel* is still there for big changes), *Berthing locations* (each chart's sheets and berths; see [Berthing charts](#berthing-charts)), *Berthing notes*, *Track map names*, *Rules* (the Network Rail rules and Section 4 rule sets) and *Crew rules* (your crew diagram compendium's rules and the relief points, kept on this PC only). A change applies at once, apart from the account and keys and the list pages, which keep their own *Save*; Settings asks before closing with typing not yet saved. Your own copies of the SMART, CORPUS and train service code files are chosen in *Help > Data updates* under *Your own copies*.

A file box shows each file's name (with its folder where two share a name); *Show full paths in the file boxes' lists* shows the whole path instead. A file that has been moved, renamed or deleted is listed in red with that note, and hovering over a file shows its full path. The *Output name* box shows the name an output gets (greyed) until you type your own; a name you type is used for one run and cleared after a run that saved. A tool's *Save to folder* box shows the default folder's name until you choose another. *Open* after a run opens the output, and its arrow has *Open output*, *Open report*, *Open folder* and *Open outputs when finished*. *Clear remembered inputs...* empties every box the app filled in from earlier runs (files, recent-file lists, folders, names, stations, berthing locations left out or added, the list of other operators' files, Stats Pack's groups, stations and dates) and keeps colours, options, operator choices, saved settings and everything in Settings.

**Accessibility.** *Settings > Text size* makes all text in the app *Small*, *Normal*, *Large* or *Extra large* (also **Ctrl +**, **Ctrl -** and **Ctrl 0**); boxes, columns and tables grow with it. *Settings > Theme* switches between *Follow Windows*, *Light*, *Dark* and *High contrast*. *High contrast* is white text on black with yellow buttons and focus outlines and cyan selections (the Windows high-contrast colours), and *Follow Windows* switches to it automatically when Windows high-contrast mode is on. Both only change the app window, not the outputs. The app uses the Windows fonts: Segoe UI Variable (Windows 11) or Segoe UI for text, and Windows' fixed-width font for logs; its icons are Windows' own (Segoe Fluent Icons).

### Updates

*Help > Check for updates...* finds the latest release, shows what is new and installs it in place (the app closes and reopens on the new version). The new version is downloaded and checked against the checksum GitHub publishes for it, unpacked beside the app, and put in place in a moment once the window has closed. If anything goes wrong, the version you had is kept as it was. Your *TrainPlanningTools-data* folder is never touched. A copy run from a network share is never updated in place, as colleagues may be using it: the update is saved to your Downloads folder instead, for whoever looks after the shared copy to install when nobody has the app open. A 3.42 copy updates to version 4 in the same way, keeping its settings. **Train Planning Tools Classic** (the previous window) is released on its own as *TrainPlanningTools-classic-portable.zip*; a Classic copy is only ever offered Classic updates, so to move from Classic to version 4, download *TrainPlanningTools-portable.zip* once and copy it over the Classic folder. The repository is public, so no account or token is needed. (For a private copy of the repository, add a read-only access token once in *Settings > Updates*: on GitHub go to *Settings > Developer settings > Personal access tokens > Fine-grained tokens*, give it access to that repository only with *Contents: Read-only*, and paste it in. The token is stored encrypted for your Windows login (DPAPI) and is only ever sent to GitHub.)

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

### Merge check

In the app: *Help > User guide > Stats Pack > Merge check*.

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

### Check how robust the plan is

In the app: *Help > User guide > Timing Tools > Check how robust the plan is*.

### Check running against the plan

In the app: *Help > User guide > Timing Tools > Check running against the plan*.

### Check delays for chosen services

In the app: *Help > User guide > Timing Tools > Check delays for chosen services*.

### List the trains at chosen locations

In the app: *Help > User guide > Timing Tools > List the trains at chosen locations*.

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

The last five versions are below; earlier ones are in [CHANGELOG.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/CHANGELOG.md).

**4.59.0** - Berthing chart: CET and wash where they can be done, timed washes, capacity at one time, and no gap between portions
* **Missing activities:** where the berthing rules name a place's CET roads (the chart's own *CET* and *Max 12 CET* notes, a TPR's *CET facility*, the rule book's *No 3 CET Road* or *(CET)*), CET is looked for on those roads only, and a wash only at places with a carriage washer. Sidings with no CET or wash facility are no longer marked.
* **Timed washes:** where the rule book gives the time a shunt into the sidings takes with a wash (its *Shunt Moves*, by train length and route), each shunt is checked against it: *Wash* (the time but no WASH), the new *Wash without the time* (WASH but not the time, magenta) and *Wash could fit* (not the time, but the unit's own wait and the other trains through the same sidings leave room for one, silver). Moves through a washer shown as its own stop count as one shunt. CET where the rule book gives CET shunt times is flagged only when the shunt has the time.
* **A cell is filled only for a problem at its own berth;** one elsewhere in the diagram's day (a wash at another place) is listed in the Notes only.
* **Over capacity and blocked roads** count the cars on a road at one time, from each unit's arrival and departure: a unit that leaves before another comes is no longer counted with it, and one that leaves the same day is no longer counted all week.
* **No gap between portions:** a unit that leaves from a berth in place of one that went out from another road (Bognor's Sidings 2 in leaf fall) now shares that unit's row, so the train's portions stand together.
* **Colour key:** a chart made from an XML no longer says *Changed in an earlier round* beside a date split's own colour; every mark keeps its own colour.
* **Date splits report:** a train renumbered between two parts, the same journey at the same times, is compared call by call on the *Stations and platforms* tab, not counted as calls added and removed at every stop (audit 5, EN-7).

**4.58.0** - Crew turn splits moved to the date splits report (stage 13b), and choosing the checks to run
* **Date splits report, Crew turn splits:** with the *Crew* tabs chosen, a new tab lists every crew turn in the timetable's dates printed as more than one version, split by days, dates or both. Each version's crew work is compared with the first version's, and the tab says whether the split changes the crew work at all and what differs, in words (sign on and off, trains, where and when they are joined and left, breaks, reliefs, route codes, hours, miles, link and notes). Line day codes, unit types and unit diagram numbers do not count. Versions with the same crew work that could be one are given the days and dates the merged version would show, and each version lists the notes another version of the turn has that it lacks.
* **Merge check:** its *Crew turn splits* tab, added in 4.57.0, is taken out; its crew turn merges are as before.
* **Timetables page, Checks:** tick the checks *Check everything for this timetable* runs for a set (kept with it). The files the ticked checks need lose *(optional)* after their label, and a line under the ticks names them and says which are still to choose. On the command line, `timetable-set save NAME --checks ...` and `timetable-set check NAME --checks ...`.
* Crew prints read before 4.57.0 need reading again (Settings > Crew rules > *Read crew prints...*); the report says how many versions were left out.

**4.57.0** - Crew turn splits (stage 13b)
* **Merge check, Crew turn splits:** a new tab lists every crew turn printed as more than one version, split by days, dates or both. Each version's crew work is compared with the first version's, and the tab says whether the split changes the crew work at all and what differs, in words (sign on and off, trains, where and when they are joined and left, breaks, reliefs, route codes, hours, miles, link). Line day codes, unit types and unit diagram numbers do not count. Versions with the same crew work that could be one are given the days and dates the merged version would show, and each version lists the notes another version of the turn has that it lacks. Side by side's merge check shows the same.
* **Crew prints:** the crew turns list now keeps each version's work, so read the crew prints again (Settings > Crew rules > *Read crew prints...*) to see the splits; the merge check says how many versions were read before this version and left out.

**4.56.0** - Housekeeping (stage 13)
* **Track map:** its window code is split into parts (live trains, the network's menus, playing the timetable, the data layers, making maps, saving and printing), with nothing changed on screen.
* **Side by side** starts, stops and finishes its runs with the same code as the other tool pages.
* **Parked for later** (the end of the change log) is checked against the Qt window: the Tk-only notes are closed or rewritten.
* **Help > Check this PC...** no longer reports a sample as changed on a day that is one of the sample's own dates (17 December 2026 is a count date of the crowding sample, so four samples looked changed that day). The build's smoke tests run the same check, so this would have held up releases on such days.

**4.55.0** - The Show menu and the berthing chart's choices tidied (stage 12, second part)
* **Track map, Show menu:** the Network section is grouped: *Railway details when zoomed in* with *Signals, points and crossings* under it, *Trains' tails* moved there, then *Colour the lines by*, *Line details, one at a time* and *From the plan*.
* **Berthing chart:** its tick boxes sit under four headings, *The chart*, *Date splits*, *Highlights* and *Notes on each unit's cell*, with the same words; a task shows only the headings over its own ticks.

## Command line (optional)

```
TrainPlanningTools-cli --original OLD.xlsx --updated NEW.xlsx [--acwn] [--name NAME] [--out FOLDER]
               [--colour Yellow|RRGGBB] [--highlight-only] [--exclude PLATFORM,BERTHING] [--no-report] [--keep-links]
               [--exact-text] [--report-format xlsx|pdf|docx] [--only-changed]   (only the changed words marked, bold in a darker shade, in place of filling the cell)
TrainPlanningTools-cli --previous EARLIER_COMPARISON.xlsx --updated NEWEST.xlsx --colour 92D050
TrainPlanningTools-cli --original OLD.xlsx --updated NEW.xlsx --days MO,FO        (Monday and Friday trains only)
TrainPlanningTools-cli --original-folder OLD_CWNS --updated NEW_CWNS [--out FOLDER]   (batch: every pair of CWNs in two folders)
TrainPlanningTools-cli reorder CWN.xlsx [--by-time] [--merge [--merge-diagrams] [--merge-berths [--merge-berth-diagrams]]] [--name NAME] [--out FOLDER]    (day variants in order)
TrainPlanningTools-cli cwn-build PLAN.xml [--vpt PLAN.vpt] [--learn-from EARLIER_CWN.xlsx] [--days SX|SO|SU] [--week YYYY-MM-DD] [--title NAME] [--name NAME] [--out FOLDER]   (a CWN made from the XML for one week, in TRENT's layout; the VPT gives reversals, attaching and detaching; an earlier CWN gives names, tabs and route lines)
TrainPlanningTools-cli cwn-periods BASE_CWN.xlsx [LATER_CWN.xlsx ... | --xml PLAN.xml [--vpt PLAN.vpt]] [--all-changes [--vpts BASE.vpt LATER.vpt ...]] [--layout merged|separate] [--changes-only] [--whole-row] [--no-highlight] [--short-notes] [--no-diagrams] [--in-order] [--names NAME ...] [--name NAME] [--out FOLDER]   (the CWNs of timetable periods together, or the XML's date-split parts laid onto the first week's CWN: each later period's changes, added trains and trains that no longer run, day by day; --all-changes also marks changes the CWN does not show)
TrainPlanningTools-cli cwn-split CWN.xlsx --xml PLAN.xml [STP.xml] [--colour Yellow|RRGGBB] [--name NAME] [--out FOLDER] [--short-weeks] [--each-split] [--calendar] [--only-changed]   (a tab for each date split, or a copy for each with --each-split; names kept in the app are used; short weeks and small splits left out unless --short-weeks; --calendar adds a Calendar tab of the parts; --only-changed marks only the changed words)
TrainPlanningTools-cli merge-check PLAN.xml [--vpt PLAN.vpt] [--after AFTER.xml] [--any-days] [--operators SNGX,TLGN,Other] [--name NAME] [--out FOLDER]   (weekday versions of unit diagrams, trains and crew turns that could be one version, a suggested renumbering and the steps for Attune, and the versions one thing apart; --vpt compares the trains in full from the same plan's VPT; --after checks the XML after the merges runs the same on every date)
TrainPlanningTools-cli date-splits PLAN.xml [STP.xml] [--show-staggers] [--operators SNGX,TLGN,Other] [--tabs trains,crew,stations,stock,calendar,groups] [--name NAME] [--out FOLDER]   (a report of the date splits and what to check; staggered changes are shown in the part they belong to unless --show-staggers; --tabs adds tabs, none by default)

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
               [--no-summary] [--changed-tabs-only] [--changed-rows-only] [--only-changed] [--flag-miles 10] [--format xlsx|pdf|docx]
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VehicleLayout29.docx --unit-reports washes,cets,depots,captive,fuel,allowances [--possible every|over|off] [--wash-carry]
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
               [--cell-notes units trains]   (a hover note on each train: its unit diagrams and units, and the train each works next)
               (--merge-xml and --others are other names for --merge; --operator for --title-operator)
TrainPlanningTools-cli stationbook --xml PLAN.xml --station "Cambridge; London Bridge [10-15]"   (a book each, on several cores)
TrainPlanningTools-cli berthing --xml LTP.xml [STP.xml] [--layout CHART.xlsx] [--counts] [--summary] [--no-notes] [--issue "Proof 2"]
               [--chart-operator SNGX|TLGN] [--leave-out SHEET ...] [--add LOCATION ...] [--others OTHER.cif ...]
               [--name NAME] [--out FOLDER]                                         (make a berthing chart)
               [--next-day attune|berths] [--split-dates [--mark-splits [--mark-all-splits]]] [--mark-activities]   (next-day workings checked against, or worked out from, the berths; a tab per date split, its changes filled in its colour; units missing STABLD, CET, wash, attach or detach filled)
               [--mark-rules [--rules TPR.pdf RULEBOOK.docx ...]] [--short-weeks] [--each-split]   (units that break a berthing rule filled: the chart's own notes and capacities, and each TPR or rule book given)
               [--calendar]   (with --split-dates: a Calendar tab after the cover, every date in its part's colour)
               [--cell-notes units acts trains] [--only-changed]   (a hover note on each unit's cells: its units and next-day diagram, activities, trains in and out; with --mark-splits, only the changed words marked)
               [--colour-key]   (a key beside each sheet to the colours used on it)
TrainPlanningTools-cli berthing --xml LTP.xml [STP.xml] --next-list [--next-day berths|attune] [--split-dates] [--short-weeks] [--each-split] [--rules FILE ...]   (the next-day diagram numbers list, with the berthing rules broken)
               [--operators SNGX,TLGN,Other] [--cell-notes units acts trains]   (only those operators' units; a hover note on each row)
TrainPlanningTools-cli berthing --blank [--xml LTP.xml] [--chart-operator SNGX|TLGN] [--add LOCATION ...]
               [--timetable "May 2027"] [--from 2027-05-16 --to 2027-12-11]          (a blank chart to fill in)
TrainPlanningTools-cli berthing --chart CHART.xlsx --original OLD.xml --updated NEW.xml [--colour "Light green"|RRGGBB]
               [--issue "Proof 3"] [--counts] [--summary] [--next-day attune|berths]   (add a round of changes)
               [--cell-notes units acts trains] [--only-changed] [--colour-key]   (hover notes as above; only the changed words marked, bold in a darker shade, in place of filling the cell; a colour key beside each sheet)
TrainPlanningTools-cli berthing --compare OLD_CHART.xlsx NEW_CHART.xlsx [--colour Yellow|RRGGBB] [--summary] [--only-changed] [--colour-key]  (compare two charts)
               (--summary, with any of these or --blank: a front page with each location's counts, as Excel formulas)
TrainPlanningTools-cli workings-berthing --workings WORKINGS.xlsx [--xml PLAN.xml ...] [--others OTHER.cif ...] [--out FOLDER] [--name NAME] [--cell-notes units trains]   (berthing arrangements for platform workings; a hover note on each platform's line)
TrainPlanningTools-cli other-trains --file CWN_OR_WORKINGS.xlsx --others OTHER.xml|.vpt|.cif [...] [--out FOLDER] [--name NAME]   (add other operators' trains)
TrainPlanningTools-cli associations --base TRACKER.xlsx --xml PLAN.xml --vpt PLAN.vpt [--out FOLDER] [--name NAME]   (associations, RSIDs and split dwells against the tracker; the output is the next base)
TrainPlanningTools-cli changes-sheet --report CHANGES.pdf [--vpt PLAN.vpt] [--xml PLAN.xml [--operators Southern,Thameslink] [--operator-column]] [--trains LIST.xlsx] [--previous OLD.xml [OLD.vpt ...]] [--tracker TRACKER.xlsx] [--merge-hours] [--other TEXT] [--out FOLDER] [--name NAME]   (a changes sheet, once the TOVR sheet, from Attune's changes report printed to PDF; tovr still works as the command's name; the VPT of the same plan adds detail and checks every train in it has an entry; --xml finds each train's operator from its units and --operators keeps those operators' rows only; --operator-column adds an Operator column; --previous takes the plan Network Rail already have (Attune XML, VPT, train prints or CIF) and lists trains changed back to it; --trains checks a list of the trains meant to change (.xlsx, .xlsm, .csv, .txt or a .vpt of them) for a row on the sheet and, with --xml or --vpt, a place in Attune; --tracker adds the rows to a copy of an existing tracker, keeping all it has; --merge-hours puts trains with the same change at a standard interval on one row; --other puts your own words in every row's Other information)
TrainPlanningTools-cli --original OLD_WORKINGS.xlsx --updated NEW_WORKINGS.xlsx    (platform workings are compared like CWNs)
TrainPlanningTools-cli running --from BTN --to VIC --times 0700-1000 --dates 2026-11-02:2026-11-27 [--days weekday|saturday|sunday]
               [--operators GX,SN] [--out FOLDER] [--name NAME]   (running against the plan on past days, from HSP; needs the HSP key in Settings > Accounts and keys)
TrainPlanningTools-cli delays PLAN.xml --trains "1F23, 2H" --dates 2026-11-02:2026-11-27 [--days SX] [--source both|hsp|live] [--late-daily] [--sections]
               [--compare FIRST:LAST] [--records FOLDER] [--operators SNGX,TLGN,Other] [--out FOLDER] [--name NAME]   (delays for chosen trains (headcodes, service groups or corridors) on past days: On Time, Time to 3 and 15, PPM and CaSL, minutes lost by section and delay reasons, from HSP and Live records; HSP needs the key in Settings > Accounts and keys; --records reads Live records from another folder)
TrainPlanningTools-cli trains-at PLAN.xml [PLAN_STP.xml OTHER.vpt ...] --places "Brighton; HHE" --dates FIRST[:LAST] [--days SX] [--show calls,stops,passes,ecs]
               [--operators SNGX,TLGN,Other] [--compare [NEW.xml ...]] [--compare-date DATE] [--real both|hsp|live] [--records FOLDER] [--out FOLDER] [--name NAME]   (the trains at each location, a tab each, on a date or a range of dates, with an STP in place of the LTP on its own dates: times, planned dwell, platform, line, operator and stock; --compare and --compare-date pair each train with its version in another timetable or on another date, one date only; --real adds the real dwells recorded, HSP needing the key in Settings > Accounts and keys)
TrainPlanningTools-cli change-summary --old OLD.xml [OLD_STP.xml ...] --new NEW.xml [NEW_STP.xml ...] [--old-tprs TPR.pdf ... --new-tprs TPR.pdf ...]
               [--old-s4 S4.pdf ... --new-s4 S4.pdf ...] [--loadings LOADINGS.xlsx ...] [--reasons-from SUMMARY.docx ...] [--no-real-running] [--operators SNGX,TLGN] [--out FOLDER] [--name NAME]   (a Word document summarising the changes between two timetables, grouped and followed through to the unit diagrams, with evidence from both issues of the TPRs and Section 4, the Live records on this PC and GTR's loadings, and a Reason line per group; --reasons-from suggests reasons from earlier summaries)
TrainPlanningTools-cli change-check --summary SUMMARY.docx --old OLD.xml [OLD_STP.xml ...] --new NEW.xml [NEW_STP.xml ...] --before FIRST:LAST --after FIRST:LAST
               [--days SX] [--source both|hsp|live] [--records FOLDER] [--old-loadings LOADINGS.xlsx ... --new-loadings LOADINGS.xlsx ...] [--out FOLDER] [--name NAME]   (whether the changes a change summary gives reasons for worked: each reason's verdict, improved, worse, no clear change or not enough data yet, against similar unchanged trains before and after the change, from HSP and Live records; HSP needs the key in Settings > Accounts and keys)
TrainPlanningTools-cli robustness --check turnarounds|connections|platforms|replay|crew --xml PLAN.xml [PLAN_STP.xml ...] [--new NEW.xml ...] [--days SX]
               [--source live|hsp|both] [--running FIRST:LAST] [--records FOLDER] [--operators SNGX,TLGN,Other] [--tpr TPR.pdf ...] [--out FOLDER] [--name NAME]   (where the plan is fragile, from real running: tight unit turnarounds, connections at the stations in the data folder's robustness_rules interchanges list, platform use against the plan, last rail period's first-cause delays replayed through the unit diagrams and crew reliefs, or the crew changeovers in the crew prints read under Settings > Crew rules that the arriving train most often misses; --new also shows how a new plan would cope; --tpr gives each station's minimum turnaround, else 4 minutes; platforms and replay take Live records only, and HSP is asked about the 100 tightest turnarounds or connections; the running is the last 28 days, or for the replay the last complete rail period, unless --running gives others; a Word report and a workbook)
TrainPlanningTools-cli crowding --xml PLAN.xml [PLAN_STP.xml ...] --loadings LOADINGS.xlsx [LOADINGS.xlsx ...] [--days SX] [--source live|hsp|both|none]
               [--running FIRST:LAST] [--records FOLDER] [--operators SNGX,TLGN,Other] [--tpr TPR.pdf ...] [--out FOLDER] [--name NAME]   (the worst trains for crowding, delays and runs with no arrival recorded, the reasons the evidence suggests and fixes checked against the plan and the rules confirmed in the data folder's crowding_rules lists; --tpr gives the fixes each place's headway and minimum turn-round from the TPRs, else 3 and 4 minutes, and the report lists the places that used them; a Word report and a workbook; HSP needs the key in Settings > Accounts and keys)
TrainPlanningTools-cli crew-changes --old OLD.xml [OLD_STP.xml ...] --new NEW.xml [NEW_STP.xml ...] [--prints PRINT.docx ...] [--operators SNGX,TLGN] [--out FOLDER] [--name NAME]   (the changes between two timetables from the crew side, as a workbook by depot: the turns each changed train touches, connections and breaks cut, sign-on and sign-off moved, trains sent where a depot's turns do not go or given a unit type they do not use; the turns are the crew prints read under Settings > Crew rules, or --prints for this run only)
TrainPlanningTools-cli crew-rules COMPENDIUM.docx [TAXI_TIMES.docx WALKING_TIMES.docx ...]   (read crew diagram compendiums into the crew rules lists on this PC; a compendium only in PDF gives its walking times; with no files, list what is kept)
TrainPlanningTools-cli crew-reliefs --xml PLAN.xml [STP.xml ...] [--days SX] [--least 5] [--operators SNGX,TLGN] [--out FOLDER] [--name NAME]   (where units stand long enough for a crew change at the relief points, by station and hour, with the walk between platforms and to signing on: the compendium's walking times, else estimated from the map)
TrainPlanningTools-cli crew-cancellations --dates FIRST:LAST [--days SX] [--out FOLDER] [--name NAME]   (trains cancelled for a crew reason in the running record kept while Live was on, traced to the crew prints' turns and depots, by turn, depot, day and hour)
TrainPlanningTools-cli crew-rules --prints PRINT.docx [PRINT.docx ...] [--xml PLAN.xml]   (work out the relief points list from TRENT crew prints, linked to the XML's places)
TrainPlanningTools-cli live-learn --hours HOURS [--no-record]     (Live's signalling: listen with the saved account, learning and recording)
TrainPlanningTools-cli live-learn --work-out [--recordings FOLDER] [--areas TB,XA] [--no-keep] [--out FOLDER] [--name NAME]   (work every bit out from the recordings; a CSV report)
TrainPlanningTools-cli selftest ATTUNE_PRINT.pdf     (checks a built exe: PDF reader, built-in rules and layout, drag and drop, the window with every tool)
TrainPlanningTools-cli check-pc [--samples-only] [--no-office] [--xml PLAN.xml] [--vpt PLAN.vpt] [--trent VL29.docx] [--cwn A.xlsx B.xlsx] [--out FOLDER]   (Help > Check this PC...: the built-in sample files through every tool against their expected results, the outputs opened in Excel and Word, start-up, save and network checked, in a report with no names or paths; --samples-only checks the samples alone, exit code 1 if any differ)
TrainPlanningTools-cli check-pc --compare FIRST.txt SECOND.txt     (the outputs whose fingerprints differ between two reports; exit code 1 if any do)
TrainPlanningTools-cli timetable-set save NAME [--xml ...] [--vpt ...] [--trent ...] [--crew-prints ...] [--cwn ...] [--section4 ...] [--earlier SET] [--rename NEW] [--checks CHECK ...] ...     (a period's files chosen once, its date split parts worked out once; --checks: the checks Check everything runs for it; --help lists every kind)
TrainPlanningTools-cli timetable-set list | show NAME | remove NAME | check NAME [--checks CHECK ...] [--out FOLDER]     (check: every chosen check the set's files allow, into a new folder with one checklist; CHECK is date-splits, merges, section4, associations, change-summary or crew-changes)
TrainPlanningTools-cli exchange send FILE [FILE ...]     (the file exchange set up in Settings > Accounts and keys: files encrypted on this PC and sent to your other PC through your private GitHub repository)
TrainPlanningTools-cli exchange get [--delete] [--out FOLDER]     (the files your other PC sent, decrypted under their own names into From my other PC beside the outputs; --delete removes them from GitHub once fetched)
TrainPlanningTools-cli exchange list     (how many files wait for this PC, and how many this PC sent that are not fetched yet)
```

Option combinations that would be ignored are refused before any file is read (for example `--acwn` with `--highlight-only`, an unknown `--exclude` category or `--unit-reports` name, `--capacity-group` with `--capacity-corridor`, `berthing --compare` with `--layout`, `--old-pack` with `--xml` or `--old-xml`, `--nr` without `--gtr`, an unknown `--sheets` day, `--report-format` with `--no-report`, `--flag-miles` without a comparison, `--name` with several stations or with `--original-folder`), so a script never silently gets a different output from the one asked for. A capacity report's group or corridor is checked against the list before the plan is read. Options must be spelt in full (an abbreviation such as `--orig` is refused).

**Exit codes:** `0` the run finished; `1` the run failed, with an `Error:` line saying why (an error the app did not expect is also saved to `error.log` in `TrainPlanningTools-data`, and the line says so); `2` the command was given wrongly (an unknown option, options that do not go together, a missing input file or folder, a `--colour` that is not a colour, an `--out` folder that does not exist or is on a network drive), with a usage line and `error:` on the error output, before any file is read.

**Running it from a Command Prompt, PowerShell or a script:** use **`TrainPlanningTools-cli.exe`**, beside `TrainPlanningTools.exe`. It runs the app's own command line: it takes the same options, prints as it runs, and the prompt waits for it. Its output can be piped or sent to a file, **Ctrl+C** stops it, and its exit code is kept. Started with no options, it lists them. `--version` prints the version, for IT and scripts.

```
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --out C:\Planning
echo %ERRORLEVEL%
TrainPlanningTools-cli --version
```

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
  * type-check: `mypy` (settings in `pyproject.toml`: Python 3.15, Windows)
  * tests: `python packaging/run_tests.py` (any pytest arguments may follow, for example a test file). It runs `python -m pytest -q tests` in one parallel run (pytest-xdist, one worker per logical core, at most 10: about 5 minutes on an 8-core PC) and, on Windows, on a private desktop of its own, so the windows the tests open never show on the screen or take the keyboard; `--visible` runs them on your own desktop, `--serial` in one process. CI runs the tests the same way. The tests generate synthetic CWNs, TRENT prints, XML, VPTs and PDFs, so no real data is needed. The window tests (`tests/test_qt_*.py`) need Qt (PySide6, from the pinned packages) and Windows.
  * coverage: `python -m pytest -q tests --cov --cov-report=term-missing` (for `cwn_compare`, `rstools` and `tpt_qt`; the run fails under the `fail_under` floor in `pyproject.toml`, 88%; raise it as coverage grows).
  * track maps against the real books (by hand; they never come into the repository): `python packaging/trackmap_check.py check --data FOLDER` re-reads every track diagram book in FOLDER and compares each page, each place the folder's Attune XMLs use and each leg of its VPTs' trains with the last accepted result, listing what changed (exit code 1); `accept` makes the last check the one to compare with. Results are kept in `%LOCALAPPDATA%\TrainPlanningTools-checks`.
  * dependency audit: `pip install --require-hashes -r packaging/audit-requirements.txt`, then `pip-audit --strict --disable-pip --require-hashes -r packaging/build-requirements.txt`.
* **CI** (`.github/workflows/build-windows.yml`) runs separate jobs: **lint** and **typecheck** (Ubuntu), **test** with coverage (Windows, Python 3.15.3; `coverage.xml` is attached to the run), **audit** and **lowest** (the tests again with the oldest package versions `requirements.txt` allows, run only when `requirements.txt` or `pyproject.toml` change, on runs that are not plain pushes, and every Monday on `main`). **build** makes the exe while the tests run, then runs the smoke tests and makes the SBOM and checksums; **release** and **promote** (which merges into `main`) wait on every result by name, so a skipped check never counts as passed. A push that changes only prose (README, CHANGELOG, CLAUDE.md and the like; `packaging/ci_scope.py` decides) runs lint and the release and audit tests only, and is merged but not released. When promote fast-forwards `main` to the commit the branch build tested (the usual case), `main`'s own run does not check and build it again: its **reuse** job finds that branch run and **release-reused** publishes the exe it built and smoke-tested, after checking the files against its checksums. A merge commit, or a push no branch built, runs every job in full. pip's downloads are cached between runs (every file is still checked against its pinned hash), and the build job's cache keeps the PyInstaller compiled with its own bootloader until its pin changes. `.github/workflows/codeql.yml` runs **CodeQL** static analysis (security queries) on pushes to `main`, pull requests and weekly; results are under the repository's *Security* tab.
* The Windows app is built by `.github/workflows/build-windows.yml` on every push that changes code (a push of prose only is checked but not built), using PyInstaller and `packaging/TrainPlanningTools.spec`. The spec explains what is left out to keep the exe small. To build it locally on Windows, run `build_windows.bat` (needs Python 3.15 installed for the current user): it makes a clean virtual environment with the pinned packages, runs lint, type-check, the tests with coverage, builds the exe, runs smoke tests of the built exe (every subcommand and major mode: CWN comparisons, stats packs and unit / capacity reports, station books, timetable and train print checks, Section 4 and TPR comparisons, the Section 4 check, VPT comparison, berthing charts, day variants in order and `selftest`) and makes and checks the SBOM. It runs the same list of smoke tests as the CI build (every subcommand and major mode, including `selftest`). A new subcommand or mode needs a smoke test in both.
* **Release files and verification.** Each release has `TrainPlanningTools-portable.zip`, **`TrainPlanningTools.cdx.json`** (a CycloneDX 1.6 SBOM made by `packaging/make_sbom.py`: the app, Python, every runtime package pinned in the `# the app` section of `build-requirements.txt`, with `pkg:pypi` purls, and the native parts bundled with them: PDFium and the PyInstaller bootloader (Qt's libraries come inside the PySide6-Essentials package); `packaging/check_sbom.py` fails the build if any pin is missing or differs, and `tests/test_release.py` checks the same) and **`SHA256SUMS.txt`** (SHA-256 of the zip and the SBOM; check one with `Get-FileHash TrainPlanningTools-portable.zip`). Where the repository's plan supports it, a **build provenance attestation** is made for the zip and the SBOM (`gh attestation verify TrainPlanningTools-portable.zip --repo OWNER/REPO`); where it does not, that step is skipped with a warning. Nothing from the settings folder, settings, tokens or planning files is packaged: the spec bundles only the app's own assets under `rstools/`, and `tests/test_release.py` fails if any other kind of file (XML, workbooks, Word, PDF, VPT, logs) appears there.
* **Automatic merge to main and release.** Every push that changes code builds the portable app (lint, type-check, tests, app, smoke tests; the zip, SBOM and checksums are attached to the run as an artifact). When any branch other than `main` builds green, the workflow's `promote` job merges it into `main` (a fast-forward, or a merge commit if `main` has moved on, which is linted, type-checked and tested before it is pushed; a conflict, a failing check or a version lower than `main`'s stops it with a message and leaves `main` unchanged). If `main` moves while the checks run (another branch merged first), the merge is checked again on the new `main`, so branches that pass at the same time are all merged in turn; the push is refused unless `main` is still the commit that was checked. The token that pushes is given only to a separate job, `promote-push`, which runs none of the branch's code and pushes only the very commit that was checked. It then builds `main` and, for a new version, publishes the portable zip as a GitHub release `vX.Y.Z`. This is the same for a branch pushed from any account; Dependabot branches are built and tested but not merged. A version is released once: bump `__version__` in `cwn_compare/__init__.py` for a new release.
  * It needs **Settings > Actions > General > Workflow permissions** to allow GitHub Actions to write to the repository (*Read and write permissions*), and **no branch protection rule on `main`** that blocks pushes (or a rule that lets GitHub Actions bypass it).
  * GitHub's own token cannot change files in `.github/workflows`, so a change to the workflow itself must be merged by hand (a pull request) once. To lift that limit and have the push to `main` start the build by itself, add a repository secret **`AUTO_MERGE_TOKEN`**: a fine-grained personal access token for this repository with *Contents* and *Workflows* read and write.
* Real CWN workbooks, TRENT prints and XML exports are git-ignored, so they are never committed.
