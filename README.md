<img src="https://raw.githubusercontent.com/Albinoboy64/Train-Planning-Tools/main/packaging/logo.png" alt="Train Planning Tools logo" width="96" align="right">

# Train Planning Tools

A portable Windows desktop app for GTR train planning (formerly *Rolling Stock Tools* and *CWN Compare*). It has six tools, listed down the left of its window:

* **Timetables** keeps each timetable's files together as a set and checks everything for it in one go.
* **Stock Tools** compares two **Carriage Working Notices (CWNs)** or platform workings and adds rounds to an earlier comparison, puts a multi-day CWN's day variants in order, splits a CWN by date, adds berthing arrangements and other operators' trains to platform workings, makes and compares **berthing charts** (with next-day diagram numbers, or for chosen dates), makes a CWN from the XML and combines CWNs by period, reports date splits, checks unit diagrams and trains for possible merges, lists the trains at chosen locations, and makes **TRACS-RS style station working books** from an Attune XML. A CWN comparison produces:
  1. **A comparison CWN.** This is the updated CWN with every amendment highlighted in a colour you choose. Tabs that contain changes are highlighted too.
  2. **A change report.** This is a separate workbook summarising every change by category, by location tab and by train.
* **Stats Pack** builds the rolling stock stats pack (the same tabs and figures as the TRACS-RS stats pack), mileage for a period, **unit reports** (washes and CETs, depot returns and swaps, captive units, the 171 fuel check, the diagrams each unit really ran) and **capacity reports** from an Attune diagram XML and the TRENT unit prints (SNGX and TLGN). It also compares two plans, or two stats packs, to show the mileage and other effects of a new plan, and makes a **timetable summary** of an Attune XML (or compares two).
* **Timing Tools** checks a timetable against the Network Rail timetable, Attune **train prints** or an Attune **train list** and writes the approved *Consolidated Timetable Comparison* workbook. It also compares two sets of train prints or Attune VPT exports, two Attune train lists, two sets of **Section 4** documents and two sets of **Timetable Planning Rules**; checks an Attune XML against Section 4 possessions and against the TPRs; checks associations and RSIDs against the tracker; makes a **changes sheet** (once the TOVR sheet) from Attune's changes report; shows how trains really ran against the plan; and summarises and checks timetable changes, crowding and robustness.
* **Side by side** shows these comparisons and checks inside the app, train by train, and compares again as you save the files.
* **Track map** shows the units at a station or siding on its track diagram, through the day or berthed overnight, every train on a map of the network, and the real trains now (*Live trains*).

Since version 4 the app has a new window. The previous one is kept as **Train Planning Tools Classic**, released on its own with the same tools and outputs, for anyone who prefers it (see [Updates](#updates)).

## Running it (no admin rights needed)

1. Download `TrainPlanningTools-portable.zip` from the latest release on the [Releases](https://github.com/Albinoboy64/Train-Planning-Tools/releases) page and extract it anywhere you can write to, such as your Desktop, Documents or a network drive. It holds one folder, **Train Planning Tools**, with the app in it: `TrainPlanningTools.exe`, `TrainPlanningTools-cli.exe` for the command line, its **TrainPlanningTools-app** folder (Python, the libraries the app uses, its licence and notices), and this guide. Everything the app keeps is saved in that same folder, so the whole app is in one place. Keep the folder together: the exe does not run without its *TrainPlanningTools-app* folder beside it. Whatever it runs from, its outputs are only ever saved on your PC (see [Where outputs are saved](#where-outputs-are-saved)).
2. Double-click `TrainPlanningTools.exe`. Nothing is installed, and no admin rights or Python are needed. To put it on the desktop, press *Add a desktop shortcut* in *Settings > General*. For the Start menu, right-click `TrainPlanningTools.exe` and choose *Pin to Start*: it can then be found by typing its name.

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

**Settings window.** Every setting in one place, a page each: *General* (theme, text size, *Save outputs to* (the one folder every tool saves to; see [Where outputs are saved](#where-outputs-are-saved)), *Open outputs when finished*, *Show a notification when a run finishes in the background*, *Show full paths in the file boxes' lists*, *Keep a copy of each file brought in*, *Clear remembered inputs...*, *Opening the app* and *Backups*), *Updates* (check for updates and for data updates when the app starts, check now, *Data updates...*, a GitHub access token), *Accounts and keys* (a card each for the Network Rail open data account, used by Live trains and *Help > Data updates*, with the days of real times to keep and the signalling tables; the HSP key for the delay checks; the Knowledgebase keys for the track map's data; the file exchange with your other PC; and *Share what Live trains learns*), *File limits* (the largest files the app reads), *Fleet data*, *Depots*, *Stabling locations* and *Corridors* (edited as tables in the app: double-click a cell to change it, add, delete or move rows, *Back to built-in*, *Save*; *Open in Excel* is still there for big changes), *Berthing locations* (each chart's sheets and berths; see *Berthing charts* in the guide), *Berthing notes*, *Track map names*, *Section 4 rules* (the Network Rail rules and Section 4 rule sets) and *Crew rules* (your crew diagram compendium's rules and the relief points, kept on this PC only). A change applies at once, apart from the account and keys and the list pages, which keep their own *Save*; Settings asks before closing with typing not yet saved. Your own copies of the SMART, CORPUS and train service code files are chosen in *Help > Data updates* under *Your own copies*.

A file box shows each file's name (with its folder where two share a name); *Show full paths in the file boxes' lists* shows the whole path instead. A file that has been moved, renamed or deleted is listed in red with that note, and hovering over a file shows its full path. The output name box, the *Save to folder* box and *Open* are explained in the user guide. *Clear remembered inputs...* empties every box the app filled in from earlier runs (files, recent-file lists, folders, names, stations, berthing locations left out or added, the list of other operators' files, Stats Pack's groups, stations and dates) and keeps colours, options, operator choices, saved settings and everything in Settings.

**Accessibility.** *Settings > Text size* makes all text in the app *Small*, *Normal*, *Large* or *Extra large* (also **Ctrl +**, **Ctrl -** and **Ctrl 0**); boxes, columns and tables grow with it. *Settings > Theme* switches between *Follow Windows*, *Light*, *Dark* and *High contrast*. *High contrast* is white text on black with yellow buttons and focus outlines and cyan selections (the Windows high-contrast colours), and *Follow Windows* switches to it automatically when Windows high-contrast mode is on. Both only change the app window, not the outputs. The app uses the Windows fonts: Segoe UI Variable (Windows 11) or Segoe UI for text, and Windows' fixed-width font for logs; its icons are Windows' own (Segoe Fluent Icons).

### Updates

*Help > Check for updates...* finds the latest release, shows what is new and installs it in place (the app closes and reopens on the new version). The new version is downloaded and checked against the checksum GitHub publishes for it, unpacked beside the app, and put in place in a moment once the window has closed. If anything goes wrong, the version you had is kept as it was. Your *TrainPlanningTools-data* folder is never touched. A copy run from a network share is never updated in place, as colleagues may be using it: the update is saved to your Downloads folder instead, for whoever looks after the shared copy to install when nobody has the app open. **Train Planning Tools Classic** (the previous window) is released on its own as *TrainPlanningTools-classic-portable.zip*; a Classic copy is only ever offered Classic updates, so to move from Classic to version 4, download *TrainPlanningTools-portable.zip* once and copy it over the Classic folder. The repository is public, so no account or token is needed. (For a private copy of the repository, add a read-only access token once in *Settings > Updates*: on GitHub go to *Settings > Developer settings > Personal access tokens > Fine-grained tokens*, give it access to that repository only with *Contents: Read-only*, and paste it in. The token is stored encrypted for your Windows login (DPAPI) and is only ever sent to GitHub.)

*Help > Data updates...* keeps Network Rail's reference lists (location codes, train describer berths and train service codes) up to date between versions of the app (see *Data updates* in the guide).

### Where outputs are saved

Every output (comparison CWNs, change reports, tidied CWNs, station working books, berthing charts, stats packs, unit and capacity reports, timetable comparisons, and the track map's reports and pictures) is saved **on your PC only**. *Settings > General > Save outputs to* is the one folder every tool saves to; leave it blank to save to your **Downloads** folder (where Windows keeps it, even if IT has moved it). A tool's own *Save to folder* is only for saving somewhere else: left blank, it uses the folder in Settings. The track map's reports, exports, speed check and seats, Side by side's *Export...* and *Save progress...*, and the error log's *Export...* use the folder in Settings too. A folder on a network or shared drive (a `\\server\share` path or a drive letter mapped to one) is refused, whether it is chosen, typed or was saved in your settings, and the box goes back to blank. A batch of CWN comparisons with no folder chosen goes into a folder in Downloads named after the updated CWNs' folder. On the command line, `--out` must also be a local folder. Settings stay in the app's settings folder as before.

### Dragging and dropping files

Files can be dropped on any tool. Dropped on a file box (or its label or *Browse...* button), a file **replaces** what is in a box that takes one file; a box that takes several files **adds** them (a TRENT unit print box is the exception: its prints are one set, so the files dropped replace them). Dropped anywhere else, each file goes to an empty box that takes it; when every such box is full it **replaces** the file in the box it belongs in (e.g. a second CWN replaces the *Updated CWN*). Two files for a pair of boxes go in date order, the older first. Wherever they are dropped, TRENT crew prints and crew compendiums go to *Settings > Crew rules* and are read there, and a Section 4 PDF dropped on a tool without a Section 4 box goes to Timing Tools (each known by its content, not its name).

## Using the app

The user guide is in the app: *Help > User guide*, or **F1** for the task or the Settings page shown. Its search box finds words in any order and form. Its chapters:

* **Getting started**: what each tool is for, a first run with the sample files, the files you need and where each comes from, reading a result, and where outputs are saved.
* **Timetables**: timetable sets, date split parts, *Check everything* and the menu for any train.
* **CWNs**: comparing, adding rounds, making a CWN from the XML, combining and splitting by date, day variants, the date splits check and the merge check.
* **Platform workings and station lists**: checks, berthing arrangements, other operators' trains, the STP macro workbook, station working books and trains at chosen locations.
* **Berthing charts**: making, reading, checking, updating and comparing them, and next-day diagram numbers.
* **Crew**: crew compendiums and prints, and what they are used for.
* **Stats Pack**: stats packs, mileage, unit and capacity reports, timetable summaries and fleet data.
* **Timing Tools**: a section for each of its tasks.
* **Side by side**: comparing train by train, confirming, and what each task shows.
* **Track map**: locations and pages, through the day and overnight, following a train, names and drawing fixes.
* **The network and Live trains**: the network map and its overlays, the real trains now and their signals.
* **Settings**: what each page holds, backups, the file exchange and shared learning.
* **Updates and troubleshooting**: updating, *Check this PC...*, the error log, and what to do when something goes wrong.
* **Glossary and command line**: railway terms and short forms, and an example of each command.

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

**5.0.76** - Speed restrictions placed by Network Rail's comments, and four small faults
* **Speed restrictions, where the feed sends no mileages:** Network Rail's comment on a restriction is now read for where it is. Two mileages in it (*40M 69CH - 40M 73CH*) place the restriction as its own mileages would, on the route the comment names where it names one; the map draws it solid and the card says the mileage is from the comment. The mileage it starts at (*commencing at ...*, or its speed indicator's) draws it from there to the second location named. A place the comment names within the stretch (*rail defect at ... Jn*) narrows it to that place. The last two stay dashed, and the card says which was used. A sentence about warning, repeater or termination boards is never used, as boards stand away from the restriction.
* **Trains passing speed restrictions:** a restriction with two mileages in its comment is matched by them, and *Matched by* then reads *Mileage (route), from the comment*; *Mileage From* and *Mileage To* show them.
* On the restrictions held on 28 December (none with mileages from the feed yet): of 374, 8 are now at their mileages, 4 start at the mileage given and 4 are at a place named; the rest have nothing in their comment to go on. In the report on the real test timetable three are matched by mileage, one of which had no trains listed before.
* **Trains at locations, real dwells:** a train that is at one place twice on a run (out to a terminus and back through the same station, say) now has each visit's own real dwell. Both rows showed the one dwell.
* **Live records, a place visited twice:** each visit takes the report planned nearest its own time, in the delay check, the crowding check, the robustness check and the change tools as well. One report was kept for the place, so the first visit had none.
* **Track map, hover cards:** a card already showing the train under the pointer is only moved as the mouse moves; its rows were made again on every move.
* **Track map, Section 4:** a check that fails is said in the warning colour, as the map's other failures are.
* **Buttons:** *Choose fleets* (Stats Pack) and *Edit* (*Changes to include*, Stock Tools) lose their *...*, as they unfold in the page and open no window.

**5.0.75** - Your eight answers of 28 Dec, and what two more reviews found
* **TPR figures by name:** a place with no TPR entry of its own takes a longer-named entry only when the extra words are a part of the station (a side in brackets, a level, a group of platforms). It no longer takes a neighbour whose name starts with its own. One exception is kept: its own name with *City* after it (*St Albans* takes *St Albans City*'s).
* **Check platform workings, trains across 03:00:** a train due after midnight that leaves after 03:00 is counted in its platform to the end of its day's tab and at the start of the next day's until it leaves. It had no length, so nothing was checked against it. The macro workbook does the same.
* **Live trains:** while another tool is shown or the window is minimised, the real trains are still heard and recorded but not placed or drawn; they are placed the moment the map is back.
* **Trains passing speed restrictions:** a restriction whose own mileages are held is matched by them, so the trains listed are those over the restriction itself, not over any of the stretch between its two locations; one given at a single location where routes meet can now be matched. Three new columns: *Mileage From*, *Mileage To* and *Matched by*. Others are matched by their locations as before.
* **Track map:** a speed restriction whose exact place is not held is drawn as a dashed line, with its own line in the key.
* **Side by side:** *Real time* carries on after *Train route* is unticked and ticked again; on a task that lists items, the tooltips and screen-reader names say *item*, not *train*.
* **Settings, Berthing locations:** the chart type cannot be switched while *Make from XML...* runs.
* **Robustness check:** a crew changeover after midnight is timed on the trains' own clocks (it could read as a day late and head the list); a run with a report missing keeps its section's delay in the replay of the timetable that ran.
* **Crowding check:** drafting rules keeps a column you added to a list, never writes over a list it could not read, and counts only what was saved; with two XMLs a train's fixes use its own XML's unit diagrams.
* **Track map, smaller faults:** an earlier Section 4 check no longer draws over a later one, and *no rule set* is said plainly, not as an unexpected error; emptying the XML box while a page is read no longer brings the plan's trains back.
* **Small things:** Stats Pack no longer runs a task chosen after Run was pressed during the TRENT read; a screen reader reads the loading and result bars' words and the location heading; *1 track map read again with every page*; a failed *Read the report* is titled *Report not read*; quicker lists of trains at locations over many dates.

**5.0.74** - A second polish pass: quicker CWN tools, and faults two reviews found
* **Quicker runs:** while a tool runs, Python tidies its memory less often. Comparing two full-week CWNs takes about 27 seconds where it took 31, the CWN check 19 where it took 22, a reorder about 7% less. The files are the same.
* **Station checks:** a platform re-occupied after midnight on the last day checked (Friday night of Monday to Friday, or a single day's own night) is now checked. It was passed over.
* **Robustness check, platform stays:** a train that calls at a station twice has each call's own platform and booked departure. The second call was given the first's, so a train on time could show a long overstay.
* **Command line, `--name`:** a name typed with *.xlsx*, or too long, is saved under the name the note gives by every command (some saved *name.xlsx.xlsx*).
* **Clearer messages:** a speed restrictions file or recordings folder of your own with nothing readable in it is said as that, not as *nothing held on this PC yet*; printing the map says when the printer could not start; a compendium that cannot be opened no longer says *Word* for a PDF.
* **Track map:** on a large plan opened straight on the network, *Show it on the network*, *Details...* and the checks' marks wait for the trains to be read (they did nothing, or marked nothing); the network view's zoom and fit buttons have tooltips; the TPR check's line counts the locations once they are marked; placing delays and another layer at once no longer share one helper unguarded.
* **Small things in the window:** a list opened in Excel from Settings is no longer listed under Recent outputs; date boxes take today's date after the app has been open past midnight; *1 day* and *1 minute* in number boxes; *1 other train shows the same headcode*; files dropped on Timetables during a run leave the run's status alone; two guide lines now name the button and task as the window does.
* **Quicker where it was needless work:** the robustness check's connections, the schedule check's STP choice (2 seconds for 4,000 trains) and Side by side's greyed rows.

**5.0.73** - Speed restrictions: faults a review found, before the first mileages arrive
* **Two restrictions with one Network Rail ID keep their own mileages:** saved by ID, the second took the first's place on the map after a restart. They are now saved row by row.
* **A restriction whose two names are one place on the map** (a station and its tunnel) is drawn at it, where it was counted as not placed.
* **A location starting *North*, *South*, *East* or *West* that is not on the map** no longer matches every place starting with that word.
* **A saved or weekly file with a value out of range never stops the layer or the card:** a time of receipt too big to be a number, a date past the year 3000, or a mileage that is no mileage. A mileage that cannot be read now costs the restriction its exact place only, not its place on the map.
* **The card's line row reads plainly:** *Up Direction Single Line*, once *Up Direction Single Line line, up*; *Down Main line*, once *Down Main line, down*.
* **Regression check of 5.0.72:** every tool run on the real test files matches the results accepted on 26 December; the track map books, two recorded days of Live trains and the network map's 36 pictures are unchanged; the macros pass in Excel.

## Command line (optional)

```
TrainPlanningTools-cli --original OLD.xlsx --updated NEW.xlsx --out C:\Planning        (compare two CWNs)
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --out C:\Planning
TrainPlanningTools-cli berthing --help                                                 (a command's options)
```

Every option of every command, with examples, is in [COMMANDS.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/COMMANDS.md). With no command name, two CWNs or platform workings are compared (or two folders of them, with `--original-folder`). The commands:

* `reorder`: day variants in order
* `cwn-build`: a CWN made from the XML
* `cwn-check`: a CWN checked against the XML
* `cwn-periods`: CWNs of timetable periods together, or a CWN split by date
* `cwn-split`: the earlier name of `cwn-periods --layout own`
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
* `delays`: delays for chosen trains, or between two stations
* `late-running`: how late trains ran, from Live records
* `running`: the earlier name of `delays` between two stations
* `trains-at`: the trains at chosen locations
* `map-coverage`: the track maps' coverage of a timetable
* `stretch-seats`: seats each hour between two locations
* `speed-restrictions`: the trains passing each speed restriction
* `signal-waits`: where trains wait at signals, from recordings
* `change-summary`: the changes between two timetables, in Word
* `change-check`: whether those changes worked
* `robustness`: where the plan is fragile
* `workings-check`: platform workings checked
* `timetable-work`: the work of each timetable change
* `schedule-check`: an Attune XML against Network Rail's own timetable
* `rsid-check`: every passenger train's RSID
* `crowding`: the worst trains for crowding and delays
* `crew-changes`: timetable changes from the crew side
* `crew-rules`: crew rules from compendiums and prints
* `crew-reliefs`: where units stand long enough for a crew change
* `crew-cancellations`: trains cancelled for a crew reason
* `crew-check`: crew prints checked against the timetable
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
