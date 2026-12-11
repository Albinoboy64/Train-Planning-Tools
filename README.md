<img src="https://raw.githubusercontent.com/Albinoboy64/Train-Planning-Tools/main/packaging/logo.png" alt="Train Planning Tools logo" width="96" align="right">

# Train Planning Tools

A portable Windows desktop app for GTR train planning (formerly *Rolling Stock Tools* and *CWN Compare*). It has five tools, listed down the left of its window:

* **Stock Tools** compares two **Carriage Working Notices (CWNs)**, puts a multi-day CWN's day variants in order ([see below](#putting-day-variants-in-order)) and makes **TRACS-RS style station working books** from an Attune XML ([see below](#station-working-book-tracs-rs-layout)). A comparison produces:
  1. **A comparison CWN.** This is the updated CWN with every amendment highlighted in a colour you choose. Tabs that contain changes are highlighted too.
  2. **A change report.** This is a separate Excel workbook summarising every change by category, by location tab and by train.
* **Stats Pack** builds the rolling stock stats pack (the same tabs and figures as the TRACS-RS stats pack), **unit reports** (washes and CETs, depot returns and swaps, captive units, the 171 fuel check) and **capacity reports** from an Attune diagram XML and the TRENT unit diagram prints (SNGX and TLGN). It can also compare two plans, or two stats packs, to show the mileage and other effects of a new plan, and make a **timetable summary** of an Attune XML (or compare two). See [Stats Pack](#stats-pack).
* **Timing Tools** checks a timetable against the Network Rail timetable, Attune **train prints** or an Attune **train list** (each as the reference) and writes the approved *Consolidated Timetable Comparison* workbook. It also compares two sets of train prints (PDF or Word) or Attune VPT exports, two Attune train list exports (Excel or CSV), two sets of **Section 4** documents and two sets of **Timetable Planning Rules**, runs the **Section 4 check** (the trains running in a possession window) and checks an Attune XML against the **Timetable Planning Rules** (headways, and BPLAN's sectional running times). See [Timing Tools](#timing-tools).
* **Live View** shows any of these comparisons inside the app, train by train, and refreshes as you save the files. See [Live View](#live-view).
* **Track map** shows the units at a station or siding on its track diagram, through the day or berthed overnight. See [Track map](#track-map).

Version 4 has a new window. The previous one is kept as **Train Planning Tools Classic**, released on its own with the same tools and outputs, for anyone who prefers it (see [Updates](#updates)).

## Running it (no admin rights needed)

1. Download `TrainPlanningTools-portable.zip` from the latest release on the [Releases](https://github.com/Albinoboy64/Train-Planning-Tools/releases) page and extract it anywhere you can write to, such as your Desktop, Documents or a network drive. It holds one folder, **Train Planning Tools**, with the app in it: `TrainPlanningTools.exe`, `TrainPlanningTools-cli.exe` for the command line, its **TrainPlanningTools-app** folder (Python, the libraries the app uses, its licence and notices), and this guide. Everything the app keeps is saved in that same folder, so the whole app is in one place. Keep the folder together: the exe does not run without its *TrainPlanningTools-app* folder beside it. Whatever it runs from, its outputs are only ever saved on your PC (see [Where outputs are saved](#where-outputs-are-saved)).
2. Double-click `TrainPlanningTools.exe`. Nothing is installed, and no admin rights or Python are needed. To open it from the Start menu or the desktop, right-click `TrainPlanningTools.exe` and choose *Pin to Start*, or *Show more options > Send to > Desktop (create shortcut)*: on the Start menu it can then be found by typing its name.

Since 3.42.143 the app is a folder rather than a single exe. It opens in about 1.2 seconds rather than 2: a single exe had to unpack itself into a temporary folder at every start, and antivirus checked those files again each time. It also runs on PCs where IT does not allow programs to start from the temporary folder, and leaves nothing behind there. A copy from before 3.42.143 (a single exe) is moved to the folder app by hand once (see [Updates](#updates)).

### "Windows protected your PC" / unknown publisher

Windows shows this warning for any downloaded program that isn't **digitally signed** with a code-signing certificate. The app itself can't switch the warning off. The exe carries its name, version, publisher ("GTR Train Planning") and icon in *Properties → Details*, and its start-up code is built specially to avoid false antivirus alerts. The publisher only shows as verified once the exe is signed.

Updates installed with *Help > Check for updates* never show this warning: the app downloads them itself, so they don't carry the "downloaded from the internet" mark. Only the first download from the browser does.

Ways to stop the warning, from quickest to most complete:

1. **Unblock it once.** Right-click the zip *before* extracting it (or `TrainPlanningTools.exe` afterwards), choose **Properties**, tick **Unblock**, then **OK**. Windows won't warn again for that copy.
2. **Run it from a GTR network share.** Programs on an internal file share don't carry the "downloaded from the internet" mark, so SmartScreen doesn't prompt. Unblock it once, copy the *Train Planning Tools* folder to the shared drive, and the team runs it from there.
3. **Ask IT to allow it.** IT can publish the exe through Company Portal / Intune, or allow it by its file hash or publisher. Each release's notes on GitHub give the exe's SHA-256 hash for this.
4. **Sign it (removes "unknown publisher" for good).** Get a code-signing certificate, either from GTR/Govia IT or from a public certificate authority such as DigiCert or Sectigo. Then add two repository secrets on GitHub: `SIGNING_CERT_PFX_BASE64` (the `.pfx` file, base64-encoded) and `SIGNING_CERT_PASSWORD`. Every build is then signed and time-stamped automatically. To base64-encode the certificate in PowerShell, run
   `[Convert]::ToBase64String([IO.File]::ReadAllBytes("cert.pfx")) | Set-Clipboard`.
   A certificate from an internal GTR certificate authority is trusted on GTR-managed PCs. A public one is trusted everywhere. A brand-new public certificate can still show a SmartScreen notice until it builds up reputation.

Your option choices, theme, recent files, rule sets, fleet data and the error log are kept in a **TrainPlanningTools-data** folder beside the exe, so the app is portable: move or copy the whole *Train Planning Tools* folder. An exe run from a network drive keeps that folder in your **Downloads** folder on this PC instead, so your settings and error log never go on the share. If the exe's folder cannot be written to, they are kept in `%LOCALAPPDATA%\TrainPlanningTools` instead (nothing is written to the registry). Every file you drop on the app or choose with a Browse button (CWNs, XMLs, VPTs, train lists, PDFs, track diagram books) is also copied into the settings folder's **Imported files** folder, in the background: the app goes on reading the original while it is there, and the copy once it has been moved or deleted, so remembered files and track maps keep working. From a dropped folder, only the kinds of file the app reads are copied. A changed original replaces its own copy; files over 4 GB (`IMPORT_KEEP_MAX_BYTES`) are not copied. A copy not used for 180 days is removed, and the copies together are kept under 2 GB (`IMPORT_TOTAL_MAX_BYTES`, the least recently used removed first). *Settings > General > Keep a copy of each file brought in* turns the copying off. You can delete *Imported files*, or anything in it, whenever you like. The first time the settings folder is made, settings already saved in `%LOCALAPPDATA%` are copied into it. *Settings > Open settings folder* shows where they are. Recent-file lists show each file's name (with its folder where two share a name); *Settings > General > Show full paths in recent files* shows the whole path instead. A file that has been moved, renamed or deleted is listed in red with that note, and hovering over a file shows its full path beside the list. Help tips never open over a drop-down list. Press **F5** or **Ctrl+Enter** to run the current tab. *Settings > Theme* switches between *Follow Windows*, *Light*, *Dark* and *High contrast*.

**Menus and keyboard.** *Settings* opens the **Settings** window (also **Ctrl+,**), and has quick theme and text size choices and a shortcut to each page; *Saved settings* keeps each tab's files and options to load or run again; *Recent outputs* lists the outputs saved lately by any tool, to open with a click (also on the app's taskbar button: right-click it); *Help* has the user guide, shortcuts and drag and drop, updates and the error log.

**Settings window.** Every setting in one place, a page each: *General* (theme, text size, open the output when a run finishes, notifications, full paths in the file boxes' lists), *Updates* (check at start, check now, GitHub access token, check for data updates at start, *Data updates...*), *Fleet data*, *Depots*, *Stabling locations* and *Corridors* (edited as tables in the app: double-click a cell to change it, add, delete or move rows, *Back to built-in*, *Save*; *Open in Excel* is still there for big changes), *Berthing locations* (each chart's sheets and berths - see [Berthing charts](#berthing-charts)), *Berthing notes*, *Rules* (the Network Rail rules and Section 4 rule sets) and *File limits* (the largest files the app reads). *Open settings folder* shows where they are kept. The *Output name* box shows the name an output gets (greyed) until you type your own, and the folder box shows *Downloads* until you choose one. *Settings > Clear remembered inputs...* empties every box the app filled in from earlier runs (files, recent-file lists, folders, names, stations, berthing locations left out or added, Stats Pack's groups, stations and dates) and keeps colours, options, operator choices, saved settings and everything in Settings. Shortcuts: **F5** or **Ctrl+Enter** run the tool shown, **Esc** stops a run, **Ctrl+1** to **5** or **Ctrl+Tab** switch tools, **Ctrl+F** finds a train in the Live View and **Space** confirms it (*Help > Shortcuts and drag and drop* lists them all).

**Accessibility.** *Settings > Text size* makes all text in the app *Small*, *Normal*, *Large* or *Extra large* (also **Ctrl +**, **Ctrl -** and **Ctrl 0**); boxes, columns and tables grow with it. *High contrast* is white text on black with yellow buttons and focus outlines and cyan selections (the Windows high-contrast colours), and *Follow Windows* switches to it automatically when Windows high-contrast mode is on. Both only change the app window, not the outputs. The app uses the Windows fonts: Segoe UI Variable (Windows 11) or Segoe UI for text, and Windows' fixed-width font for logs; its icons are Windows' own (Segoe Fluent Icons).

### Updates

*Help > Check for updates...* finds the latest release, shows what's new and installs it in place (the app closes and reopens on the new version). The new version is downloaded and checked against the checksum GitHub publishes for it, unpacked beside the app, and put in place in a moment once the window has closed. If anything goes wrong, the version you had is kept as it was. Your *TrainPlanningTools-data* folder is never touched. A 3.42 copy updates to version 4 in the same way, keeping its settings. **Train Planning Tools Classic** (the previous window) is released on its own as *TrainPlanningTools-classic-portable.zip*; a Classic copy is only ever offered Classic updates, so to move from Classic to version 4, download *TrainPlanningTools-portable.zip* once and copy it over the Classic folder. The repository is public, so no account or token is needed. (For a private copy of the repository, add a read-only access token once in *Settings > Updates*: on GitHub go to *Settings > Developer settings > Personal access tokens > Fine-grained tokens*, give it access to that repository only with *Contents: Read-only*, and paste it in. The token is stored encrypted for your Windows login (DPAPI) and is only ever sent to GitHub.)

**Upgrading from a copy before 3.42.143 (a single exe):** those versions cannot update themselves to the folder app (from 3.42.143 to 3.42.146 a release carried a helper that did it; it is no longer published), and copies of 3.11.0 or earlier look for updates in the app's previous repository. Download **TrainPlanningTools-portable.zip** from this repository's [Releases](https://github.com/Albinoboy64/Train-Planning-Tools/releases) once and copy what is in its *Train Planning Tools* folder into the old exe's folder. Your settings (the *TrainPlanningTools-data* folder) are kept, and updates work from the app again after that.

### Where outputs are saved

Every output (comparison CWNs, change reports, tidied CWNs, station books, berthing charts, stats packs, unit and capacity reports, timetable comparisons) is saved **on your PC only**. Leave *Save to folder* blank to save to your **Downloads** folder (where Windows keeps it, even if IT has moved it). A folder on a network or shared drive (a `\\server\share` path or a drive letter mapped to one) is refused, whether it is chosen, typed or was saved in your settings, and the box goes back to blank. A batch of CWN comparisons with no folder chosen goes into a folder in Downloads named after the updated CWNs' folder. On the command line, `--out` must also be a local folder. Settings stay in the app's settings folder as before.

### Dragging and dropping files

Files can be dropped on any tab. Dropped on a file box (or its label or *Browse* button), a file **replaces** what is in that box (a box that takes several train prints adds it). Dropped anywhere else, each file goes to an empty box that takes it; when every such box is full it **replaces** the file in the box it belongs in (e.g. a second CWN replaces the *Updated CWN*). Two files for a pair of boxes go in date order, the older first.

## Using the app (Stock Tools)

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

### Station working book (TRACS-RS layout)

In the app: *Help > User guide > Stock Tools > Station working book (TRACS-RS layout)*.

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

### Using Stats Pack

In the app: *Help > User guide > Stats Pack > Using Stats Pack*.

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

### Section 4 check

In the app: *Help > User guide > Timing Tools > Check an Attune XML against Section 4 possessions*.

### TOVR sheet from an Attune changes report

In the app: *Help > User guide > Timing Tools > Create a TOVR sheet from an Attune changes report*.

## Saved settings, notifications and help

In the app: *Help > User guide > Saved settings, notifications and help*.

## Live View

In the app: *Help > User guide > Live View*.

### Track map

In the app: *Help > User guide > Track map*.

## Known issues

None open. The issues left after the second code audit (unsigned releases, screen readers, other high-contrast themes, high-DPI on older Windows 10, the TEST-49 test start-up fault and the one-file exe) were closed on 3 December 2026, and those left after the third audit on 5 December 2026; they are kept under *Parked for later* in [CHANGELOG.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/CHANGELOG.md#parked-for-later), to come back to.

## Licence

Train Planning Tools is free software under the [GNU General Public License v3.0](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/LICENSE): you may use, share and change it under the terms of that licence. It comes with no warranty; always check its results before relying on them.

## Third-party software

Train Planning Tools is built with open-source software (Python, Qt 6 and Qt for Python, openpyxl, xlrd, pyxlsb, ReportLab, pypdf, pypdfium2 / PDFium, Pillow and PyInstaller), each used under its own licence. The network view's station locations come from the Department for Transport's NaPTAN data, and its railway lines from Network Rail's Infrastructure Network Model (both Open Government Licence v3.0). Its flood warnings use Environment Agency flood and river level data from the real-time data API (Beta), also under the Open Government Licence v3.0. Its weather warnings are Met Office Weather Warnings, from the Met Office website. The list and licences are under **Help > Third-party software and licences**, and in [`rstools/assets/THIRD_PARTY_NOTICES.txt`](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/rstools/assets/THIRD_PARTY_NOTICES.txt).

## Version history

The last ten versions are below; earlier ones are in [CHANGELOG.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/CHANGELOG.md).

**4.35.53** - Next-day workings from the berths, date splits and the berthing chart's layout
* **Next-day workings** (berthing charts): *Next-day workings from* chooses Attune's notes (as before) or the berths. With the berths, each unit's next diagram is worked out from where it stands: its platform or siding road, the order units came in (front first, as Attune lists a coupled train) and which end of each road is closed, so a train that reverses into a dead-end road leaves rear unit first. Either way, a unit whose next working cannot work at the berth (behind another unit, on the wrong road, the wrong type, or sent to a diagram that is not in the XML) is filled light orange and listed with why on the Notes sheet. Checked on a real week: of 784 units whose next diagram Attune's notes give, the berths agree on 716 and differ on 68, and 46 of Attune's own links could not work as written.
* **Road ends...**: lists every platform and road units berth on with its closed end, guessed from Network Rail's track model or from the trains using it, for you to correct. Your choices are kept for every run.
* **Next-day diagram numbers**: a new task, *Create next-day diagram numbers from an Attune XML*, lists every unit that ends a diagram, where it berths and its place in the formation, the next-day diagram, Attune's own and whether they agree, with red rows for any that cannot work.
* **Date splits**: *Split tabs by date where the diagrams differ* gives each berthing chart sheet that changes part way through the timetable a tab for each part beside it, named with its dates or a name you give under *Name the date splits...*. A new task, *Split a CWN into its date splits*, does the same for a CWN: each changed tab gets a copy for each part, with the diagrams that change then highlighted and trains that do not run left off. Command line: `berthing --next-day`, `--next-list`, `--split-dates`, and `cwn-split`.
* **Berthing chart layout**: arrivals (FINISH) are aligned to the right of their cell and departures (START) to the left, and units that leave coupled together sit on rows next to each other with no gap.

**4.35.52** - National Rail's feeds read as the Rail Data Marketplace sends them
* **Engineering works, station details and service status** fetched from the Rail Data Marketplace can now be read: it sends them packed (gzip), which the app now unpacks.
* **Station details**: the stations feed is one file a station operator, so an address with *{TOC}* in it is fetched for every operator. Its stations are matched to the map's places by their station code.
* **Service status**: an address that gives the incidents instead now says so.
* **Weekly speed restrictions**: until the GitHub job has made its first file, the app no longer notes the missing file in the error log.

**4.35.51** - Weather warnings, punctuality, station details and usage, and daylight on the network
* **Data on the network**: the map layers read from other data are now together under *Maps > Data on the network*, which also takes each one off again.
* **Weather warnings**: *Show Met Office weather warnings* draws a disc in each region of Great Britain with a severe weather warning, yellow, amber or red. Right-click one to open the Met Office's full warning.
* **Punctuality**: *Show punctuality from Live's kept times* colours each place by its average lateness, from the real times kept on this PC while Live trains was on.
* **Station details and service status**: with your own Rail Data Marketplace keys (Knowledgebase Stations and National Service Indicator, in *Settings > Live data*), station cards show staffing and step-free access, and *Operators' service status...* lists each operator's status, GTR's first.
* **Station usage**: *Add station usage from the Office of Rail and Road...* reads its Table 1410. Zoomed in, busier stations then have larger rings, and each card gives the station's yearly entries and exits.
* **Daylight**: every place's card and Details give today's sunrise and sunset there, for trains running in the dark in the railhead season.
* **Engineering works**: right-click one to open it on National Rail's website.

**4.35.50** - Delays, engineering works and flood warnings on the network, and the week's speed restrictions without a PC on
* **Speed restrictions**: Network Rail sends them once a week, on Friday at 06:00, only to those connected then. A GitHub job of the project's own now listens each Friday and keeps the week's batch, and Live fetches it when it starts, so no PC needs to be on at 06:00. The job uses the project's own Network Rail account, added to the repository by the owner.
* **Delays**: *Maps > Show delays from Network Rail's delay files...* reads Network Rail's historic delay attribution files (CSV, or a zip of them, from the Rail Data Marketplace) and colours each stretch of the network by its delay minutes, pale yellow to deep red. Cancellations are left out. Hover a stretch for its minutes, worst hour and main causes. *Maps > Delays shown* counts only a peak or the night, or one operator's trains.
* **Engineering works and disruption**: *Maps > Show engineering works and disruption* fetches National Rail's incidents for the next week with your own Rail Data Marketplace key (Knowledgebase Incidents; add its address and key in *Settings > Live data*), or reads a copy saved from the Marketplace. Each "between X and Y" is drawn along the rails in purple, deeper while the works are on.
* **Flood warnings**: *Maps > Show flood warnings near the railway* draws the Environment Agency's flood warnings in force in England within 3 km of a station or timing point, as blue discs by severity. No account is needed.

**4.35.49** - Quieter zoomed-out network, possessions in Live, and speed restrictions explained
* **Station names**: the plan's stations are now named from the same zoom as every other station, rather than GTR's busiest at every zoom.
* **Live signals**: on the network, the red and green signals now show only once zoomed in as far as the points and crossings. On a track diagram page they show once zoomed in, as the plan's signals do. Occupied track circuits still show at any zoom.
* **Section 4 possessions in Live**: with Live trains on, or with no Attune XML chosen, *Show > Section 4 possessions* now draws the rule set's possessions for today, amber while in force. Before, it drew nothing without a plan. When none applies today, the status line says when the rule set's periods start (the built-in 2027 set starts on Sunday 13 December 2026). Network Rail publishes no live possessions, so these are the planned ones from Section 4.
* **Speed restrictions**: when none has been received yet, the status line says that Network Rail sends them once a week, on Friday at 06:00, only to those connected then, rather than showing *0 restrictions*.

**4.35.48** - Fixes for full screen and the key in Live
* **Fixed**: the app stopped responding, and Windows closed it, when the track map came back from full screen. Windows resized the window while the map was being drawn, and the two waited on each other for good. This had been there since earlier versions, not only 4.35.47.
* **Key in Live**: the key now counts the real trains as they are drawn on the map, each by the timetable it was matched to. Before, it looked for a train ID that most trains do not carry, so nearly every one was listed as *Operator not known*. Hiding an operator on a track diagram page in Live uses the same match.
* **Live trains coloured by operator**: freight trains are now coloured by their company, as in the key, rather than all grey.
* The key keeps its height when the window changes size.

**4.35.47** - Every operator in the key, with a tick box to show or hide its trains
* **Key under the map**: a tick box for each operator with trains on the map, in its colour. Untick one to hide its trains on the track diagram and the network, in the plan and in Live; right-click one for *Show only* that operator, and *Show all* brings every one back. The choice is remembered. The key has a row of its own under the map and takes at most two lines; any operators that do not fit are under a *More* button at its end.
* **Every operator in Great Britain** has a name and colour of its own: the other passenger operators, charter and heritage operators (West Coast Railways, Locomotive Services, the steam railways), freight companies, and Network Rail and engineering trains. Network Rail's timetable gives every freight company the same code, so the app now tells them apart by the train's service code (GB Railfreight, DB Cargo, Freightliner, Colas, DRS, Rail Operations Group, Devon and Cornwall Railways and the rest). The built-in train service codes list now carries each code's sector for this; a list of your own from Data updates gets the sectors from the built-in one. Live's train cards name the freight company too.
* **Loading bar**: it now also shows other operators' trains being read, the page as drawn, a Section 4 check, today's timetable for Live, and the network's signals, points, platforms and layers. When several things are loading, it names what else is still to come.
* The key lists only the GTR brands the plan has trains for.

**4.35.46** - Live trains that keep to the rules of the railway, and fixes from a full check
* **Fixed**: an *Unexpected error: list index out of range* box when Show was changed (for example to see temporary speed restrictions) with Live trains drawn on a track diagram page.
* **Smooth movement (Show > Move smoothly between reports)**: trains now keep to the line speed, brake in good time for the signal ahead, and are never drawn on top of one another. Each rule was measured over a minute of 8 December's real train describer messages across Great Britain, and kept only where it helped. Trains drawn over the line speed fell from 3.1% of the time to 0.5%; braking harder than a train can fell from 5.7% to 3.6%; trains that raced up and then stood fell by half; and trains drawn on top of another fell from 24% of those sharing a stretch of line to 0.25% (one train reported twice, an old train describer record lingering, is now drawn once). Rules that measured no better were left out. Trains rarely run backwards already, and the few that do are being put right by a newer report. Stopping at booked calls and at signals at danger come from the signalling: a train waits at its berth's signal until the train describer moves it on.
* **Trains waiting at one signal** queue back along the line they came in on, where Network Rail's data has the signal facing the wrong way, and a queue longer than a short berth carries on back rather than piling up at one point. The hover card's *speed over the last berth* is back when trains are shown where reported.
* **Track maps**: Find no longer pauses for a second or two on each key with Live on. A place opened from the network that no track diagram shows takes you back to the network with a note, rather than to an empty page. A train asked for before it was placed is no longer flown to minutes later. The loading bar shows each time the network is opened, and the hover card of a train no longer drawn no longer appears.
* **Data updates**: a train service codes list of your own, renamed, is no longer taken for an older one and replaced.

**4.35.45** - Live trains shown where they were reported, with smooth movement as a choice
* **Shown where reported**: Live trains are now shown only where Network Rail last reported them, and move when the next report comes: at the signal each is waiting at (its train describer berth), or else at the place it last passed. Nothing is estimated, so a train is never drawn racing ahead, crawling or somewhere it is not. Over a minute of 8 December's real train describer messages, every train drawn was on the rails.
* **Smooth movement as a choice**: tick Show > Move smoothly between reports (estimated) to see trains run along the rails between reports, as before.
* **Smooth movement improved**: a train is now placed by its train describer berth whenever the berth's signal is anywhere near its booked journey or the place it was last reported at, not only when its timetable estimate is within 3 km of the signal. Trains whose berth was known but which were still drawn from their timetable estimate fell from 24,876 placings a minute across Great Britain to 3,219, and trains drawn more than 30 m from any track fell from 2.8% of the time to 0.1%. A train whose estimated place leaps more than 500 m (as when Live or smooth movement is turned on) is put there at once rather than raced across the map, and a train stopping at a signal now brakes at under 2 m/s².

**4.35.44** - Live trains that move like trains, and names that keep up with the map
* **Names while the map moves**: with Live on, place and station names no longer drift away from the map while it is dragged or zoomed. Each frame of a moving train redrew the map for the new view but reused the names from where the map was before; they are now moved with the map until it stops and they are written afresh.
* **No more racing and stopping**: a Live train that fell behind its estimated place used to make up the gap at up to 60 m/s (about 134 mph), then crawl to a stop. Each train now keeps about the pace it has kept over the last 20 seconds, speeds up or slows down gradually, catches up only a little faster than that pace, and brakes evenly to stop where the signalling says it waits. Over a minute of 8 December's real train describer messages in London, the share of moving time faster than 100 mph fell from 15.6% to 2.6%, and trains that raced and then stopped fell from 53 to 5.
* **No more streaks across the map**: a train placed afresh more than 500 m from where it was drawn (for example from its last reported place to where its timetable puts it) is now shown there at once, not swept across the map in under a second.
* **On the rails**: a train placed by its timetable on a stretch whose way along the rails is still being worked out, or was not found, used to be drawn on a straight line across the land; it now waits where it set off, or is kept on the nearest track. So is a train standing at a timing point beside the railway, or shown at the place it was last reported. Across Great Britain, timetable-placed trains more than 300 m from any track fell from 9.2% of the time to 0.4%.
* **No running on and coming back**: about a quarter of the ways found between timing points doubled back on themselves where a train's booked track joins the railway, so a train ran past the junction and came back. Those out-and-back pieces are now cut, from the ways between timing points and between train describer berths alike (320 of 1,240 ways before, 24 of 1,716 after).

## Command line (optional)

```
TrainPlanningTools.exe --original OLD.xlsx --updated NEW.xlsx [--acwn] [--name NAME] [--out FOLDER]
               [--colour Yellow|RRGGBB] [--highlight-only] [--exclude PLATFORM,BERTHING] [--no-report] [--keep-links]
               [--exact-text] [--report-format xlsx|pdf|docx]
TrainPlanningTools.exe --previous EARLIER_COMPARISON.xlsx --updated NEWEST.xlsx --colour 92D050
TrainPlanningTools.exe --original OLD.xlsx --updated NEW.xlsx --days MO,FO        (Monday and Friday trains only)
TrainPlanningTools.exe --original-folder OLD_CWNS --updated NEW_CWNS [--out FOLDER]   (batch: every pair of CWNs in two folders)
TrainPlanningTools.exe reorder CWN.xlsx [--by-time] [--merge [--merge-diagrams] [--merge-berths [--merge-berth-diagrams]]] [--name NAME] [--out FOLDER]    (day variants in order)
TrainPlanningTools.exe cwn-split CWN.xlsx --xml PLAN.xml [STP.xml] [--colour Yellow|RRGGBB] [--name NAME] [--out FOLDER]   (a tab for each date split; names kept in the app are used)

TrainPlanningTools.exe statspack --xml PLAN.xml --trent VehicleLayout29.docx [--days MO,TO,WO] [--operators SNGX,TLGN]
               [--fleets 377/4,387/3] [--output totals_days|totals|days] [--name NAME] [--out FOLDER]
TrainPlanningTools.exe statspack --xml NEW.xml --trent NEW.docx --old-xml OLD.xml --old-trent OLD.docx
TrainPlanningTools.exe statspack --xml PLAN.xml --trent VL29.docx --capacity-group 1W
               [--capacity-corridor NAME --corridor-direction forward|reverse|both]
               [--capacity-from STATION --capacity-to STATION] [--no-seating] [--no-standing]
               [--between 07:00-10:00 --at "London Victoria" --direction arriving] [--per-day]
               [--loadings "2026-27 P08 GTR Passenger Loading.xlsx" ...]   (adds GTR's counted loads, internal use only)
               [--consists passenger-consist-20261203.log.gz ...]   (adds the formations run, from the PTAC archive)
               (capacity reports; the older --seats-group / --seats-corridor / --seats-from / --seats-to still work)
TrainPlanningTools.exe statspack --old-pack OLD.xlsx --new-pack NEW.xlsx
               [--no-summary] [--changed-tabs-only] [--changed-rows-only] [--flag-miles 10] [--format xlsx|pdf|docx]
TrainPlanningTools.exe statspack --xml PLAN.xml --trent VehicleLayout29.docx --unit-reports washes,cets,depots,captive,fuel [--possible every|over|off] [--wash-carry]
TrainPlanningTools.exe statspack --trent "TLGN_SX.docx;TLGN_SO.docx;TLGN_SU.docx" --unit-reports washes,depots,captive   (no XML needed)
               [--unit-period week|days|timetable] [--format xlsx|pdf|docx]
TrainPlanningTools.exe statspack --xml PLAN.xml --trent VehicleLayout29.docx --unit-reports ran --consists passenger-consist-20261203.log.gz ...
               (which unit worked each diagram, from the PTAC archive)
TrainPlanningTools.exe statspack --xml PLAN.xml --trent VL29.docx --mileage-period timetable|month|rail_period|custom
               [--month 2027-01] [--rail-period "2026-27 P10"] [--period-from 14/12/2026 --period-to 20/12/2026]
               (mileage over a period)
TrainPlanningTools.exe statspack --xml PLAN.xml --timetable-summary [--days MO,WO,SO,SU]   (no TRENT print needed)
TrainPlanningTools.exe statspack --old-xml OLD.xml --xml NEW.xml --timetable-summary [--days WO]   (what changed)

TrainPlanningTools.exe timetable --gtr GTR.xlsx --nr NR.xlsx [--format xlsx|pdf|docx] [--name NAME] [--out FOLDER]
TrainPlanningTools.exe timetable --prints OLD.pdf [OLD2.docx ...] --vs NEW.pdf [NEW2.docx ...]
TrainPlanningTools.exe timetable --lists OLD.xlsx --vs NEW.xlsx
TrainPlanningTools.exe timetable --base-prints PRINT.pdf [PRINT2.pdf ...] --check TIMETABLE.xlsx
TrainPlanningTools.exe timetable --base-list ATTUNE_LIST.xlsx --check TIMETABLE.xlsx
TrainPlanningTools.exe timetable --prints OLD.pdf --vs NEW.pdf --passenger-only
TrainPlanningTools.exe timetable --s4 OLD_S4.pdf [...] --vs-s4 NEW_S4.pdf [...]       (two sets of Section 4 documents)
TrainPlanningTools.exe timetable --tpr OLD_TPR.pdf [...] --vs-tpr NEW_TPR.pdf [...]   (two sets of TPRs)
               [--highlight-pdfs]                                     (also save the PDFs with the changes marked)
TrainPlanningTools.exe timetable --tpr-check PLAN.xml --tpr-pdf TPR.pdf [...]   (TPR headways and BPLAN running times)
TrainPlanningTools.exe section4 --xml PLAN.xml [--pdf SECTION4.pdf ...] [--vpt OURS.vpt] [--other-vpt OTHER.vpt|F3.pdf ...]
               [--out FOLDER] [--name NAME] [--format xlsx|pdf|docx]                   (Section 4 check)
               (--other and --others are other names for --other-vpt; --operator for berthing's --chart-operator)
TrainPlanningTools.exe timetable --s4-check PLAN.xml [--s4 SECTION4.pdf ...]           (the same, older form)
TrainPlanningTools.exe stationbook --xml PLAN.xml --station "London Kings Cross" [--book-operator TLGN|SNGX|GTR]
               [--platforms 10-15] [--sheets SX,SO,Su] [--label NAME] [--title-operator TITLE] [--timetable Dec26]
               [--services TEXT] [--merge OTHER_OPERATOR.xml|.vpt|.cif|F3.pdf ...] [--other-operators XC,SE]
               (--merge-xml and --others are other names for --merge; --operator for --title-operator)
TrainPlanningTools.exe stationbook --xml PLAN.xml --station "Cambridge; London Bridge [10-15]"   (a book each, on several cores)
TrainPlanningTools.exe berthing --xml LTP.xml [STP.xml] [--layout CHART.xlsx] [--counts] [--summary] [--no-notes] [--issue "Proof 2"]
               [--chart-operator SNGX|TLGN] [--leave-out SHEET ...] [--add LOCATION ...] [--others OTHER.cif ...]
               [--name NAME] [--out FOLDER]                                         (make a berthing chart)
               [--next-day attune|berths] [--split-dates]   (next-day workings checked against, or worked out from, the berths; a tab per date split)
TrainPlanningTools.exe berthing --xml LTP.xml [STP.xml] --next-list [--next-day berths|attune] [--split-dates]   (the next-day diagram numbers list)
TrainPlanningTools.exe berthing --blank [--xml LTP.xml] [--chart-operator SNGX|TLGN] [--add LOCATION ...]
               [--timetable "May 2027"] [--from 2027-05-16 --to 2027-12-11]          (a blank chart to fill in)
TrainPlanningTools.exe berthing --chart CHART.xlsx --original OLD.xml --updated NEW.xml [--colour "Light green"|RRGGBB]
               [--issue "Proof 3"] [--counts] [--summary] [--next-day attune|berths]   (add a round of changes)
TrainPlanningTools.exe berthing --compare OLD_CHART.xlsx NEW_CHART.xlsx [--colour Yellow|RRGGBB] [--summary]  (compare two charts)
               (--summary, with any of these or --blank: a front page with each location's counts, as Excel formulas)
TrainPlanningTools.exe workings-berthing --workings WORKINGS.xlsx [--xml PLAN.xml ...] [--others OTHER.cif ...] [--out FOLDER] [--name NAME]   (berthing arrangements for platform workings)
TrainPlanningTools.exe other-trains --file CWN_OR_WORKINGS.xlsx --others OTHER.xml|.vpt|.cif [...] [--out FOLDER] [--name NAME]   (add other operators' trains)
TrainPlanningTools.exe associations --base TRACKER.xlsx --xml PLAN.xml --vpt PLAN.vpt [--out FOLDER] [--name NAME]   (associations, RSIDs and split dwells against the tracker; the output is the next base)
TrainPlanningTools.exe tovr --report CHANGES.pdf [--vpt PLAN.vpt] [--tracker TRACKER.xlsx] [--merge-hours] [--other TEXT] [--out FOLDER] [--name NAME]   (a TOVR sheet from Attune's changes report printed to PDF; the VPT of the same plan adds detail and checks every train in it has an entry; --tracker adds the rows to a copy of an existing tracker, keeping all it has; --merge-hours puts trains with the same change at a standard interval on one row; --other puts your own words in every row's Other information)
TrainPlanningTools.exe day-merge --xml PLAN.xml [--vpt PLAN.vpt] [--out FOLDER] [--name NAME]   (the day-only trains and unit diagrams that could be merged in Attune, and those that differ in one thing only)
TrainPlanningTools.exe --original OLD_WORKINGS.xlsx --updated NEW_WORKINGS.xlsx    (platform workings are compared like CWNs)
TrainPlanningTools.exe running --from BTN --to VIC --times 0700-1000 --dates 2026-11-02:2026-11-27 [--days weekday|saturday|sunday]
               [--operators GX,SN] [--out FOLDER] [--name NAME]   (running against the plan on past days, from HSP; needs the HSP key in Settings > Live data)
TrainPlanningTools.exe live-learn --hours HOURS [--no-record]     (Live's signalling: listen with the saved account, learning and recording)
TrainPlanningTools.exe live-learn --work-out [--recordings FOLDER] [--areas TB,XA] [--no-keep] [--out FOLDER] [--name NAME]   (work every bit out from the recordings; a CSV report)
TrainPlanningTools.exe selftest ATTUNE_PRINT.pdf     (checks a built exe: PDF reader, built-in rules and layout, drag and drop, the window with every tool)
```

Option combinations that would be ignored are refused before any file is read (for example `--acwn` with `--highlight-only`, an unknown `--exclude` category or `--unit-reports` name, `--capacity-group` with `--capacity-corridor`, `berthing --compare` with `--layout`, `--old-pack` with `--xml` or `--old-xml`, `--nr` without `--gtr`, an unknown `--sheets` day, `--name` with several stations or with `--original-folder`), so a script never silently gets a different output from the one asked for. A capacity report's group or corridor is checked against the list before the plan is read. Options must be spelt in full (an abbreviation such as `--orig` is refused).

**Exit codes:** `0` the run finished; `1` the run failed, with an `ERROR:` line saying why (an error the app did not expect is also saved to `error.log` in `TrainPlanningTools-data`, and the line says so); `2` the command was given wrongly (an unknown option, options that do not go together, a missing input file or folder, a `--colour` that is not a colour, an `--out` folder that does not exist or is on a network drive), with a usage line and `error:` on the error output, before any file is read.

**Running it from a Command Prompt, PowerShell or a script:** use **`TrainPlanningTools-cli.exe`**, beside `TrainPlanningTools.exe`. It is the same app built for the command line: it takes the same options, prints as it runs, and the prompt waits for it. Its output can be piped or sent to a file, **Ctrl+C** stops it, and its exit code is kept. Started with no options, it lists them. `--version` prints the version, for IT and scripts.

```
TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --out C:\Planning
echo %ERRORLEVEL%
TrainPlanningTools-cli --version
```

`TrainPlanningTools.exe` is a windowed app, so a command typed at a Command Prompt does not wait for it. Use the console exe instead, or `start /wait "" TrainPlanningTools.exe ...` (what it prints shows in the Command Prompt, and `%ERRORLEVEL%` is its exit code). Inside a `.bat` script it is waited for either way. Usage errors and `--help` go to the error output. Copies from 3.42.143 and 3.42.144 had a `TrainPlanningTools-cli.cmd` for this. Since 3.42.145 the console exe takes its place, and an update removes the `.cmd`: scripts that call `TrainPlanningTools-cli` keep working, as Windows finds the exe by that name.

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
* The Live View is in `rstools/live/`: `adapters.py` turns each comparison into items (one per train / row). CWN days are in `cwn_compare/days.py`.
* The window (Qt 6) is in `tpt_qt/`: `shell.py` the main window, `theme.py` the stylesheet, `widgets.py` the shared controls, and a package or module for each tool (`stock/`, `statspack/`, `timing/`, `live/`, `trackmap/`). It holds no rules of its own: what a task shows, checks and says comes from the backend modules above.
* **Berthing charts** are in `rstools/berthing/`: they show where every unit berths each night, made from Attune XML unit diagrams in the layout of an existing chart (or the built-in one).
  * `xmlread.py` reads the parts of the XML a chart needs (train platforms, unit diagrams); `stays.py` works out each unit's overnight stay (the end of one diagram to the start of the next);
  * `mapping.py` is the berth list (sheet, berth label, TIPLOC, platform / road codes; `berth_locations_default.csv`); `layout.py` reads a chart (cover, berths, capacities, notes, units) and holds the built-in layout (`default_layout.json.gz`, remade with `python -m rstools.berthing.layout CHART.xlsx`);
  * `chart.py` puts the stays on the chart's rows; `writer.py` writes the workbook; `compare.py` compares two charts cell by cell (`diff()` returns `(changes, marked)`: a `Change` per difference - sheet, berth, column, kind *Changed* / *Added* / *Removed*, old and new text - and the rows to highlight) and carries earlier highlight colours; `engine.py` runs the make / add a round / compare modes.
  * Tests: `tests/test_berthing.py` (synthetic XMLs and charts: making, updating, comparing and the built-in layout), the Live View berthing tests in `tests/test_live.py` (changed, added, removed and unchanged cells) and the berthing smoke tests of the exe.
* Shared helpers in `rstools/`: `attune_xml.py` (walking an Attune XML safely, times, plan types, location names; used by the Stats Pack, station book and berthing readers), `days.py` (day names and codes), `clock.py` (times as text), `filecache.py` (one thread-safe store of files already read, kept while unchanged), `isolate.py` (PDFium runs in a helper process), `cancel.py` (the Stop button), `xlsave.py` (saving workbooks so Excel opens them quickly; shared fills), `fsutil.py` (output folders, unique names, atomic writes, `save_output`), `naming.py` (output names), `stationbook.py`, `docexport.py` (PDF and Word outputs) and `dropping.py` (drag and drop).
* Parser safety is central: `rstools/limits.py` holds every input size limit (overridable in `limits.json`), and `rstools/safexml.py` checks XML files and Office XML parts before they are parsed. `rstools/errorlog.py` writes, redacts and exports the error log.
* The Timing Tools is in `rstools/timetable/`: `parse.py` reads the timetable grids, `compare.py` matches trains and finds issues, `output.py` fills `template.xlsx`, `prints.py` / `attune_print.py` and `trainlist.py` handle train prints and Attune lists, `vpt.py` Attune VPT exports, `base.py` turns a print or list into the reference timetable, `section4.py` / `s4remarks.py` / `s4lines.py` / `s4compare.py` the Section 4 check and comparison, `tpr.py` / `tprcompare.py` the TPRs, `doccompare.py` the document comparison output, `pdfgrid.py` / `pdfmark.py` read PDF tables and highlight PDFs, `xlstyle.py` is the shared report look (headings, filters, page set-up), `engine.py` runs them; the tab is in `tpt_qt/timing/`.
* Run from source with `pip install -r requirements.txt`, then `python TrainPlanningTools.py`.
* **Checks** (all run in CI, and all must pass before finishing a change), with the pinned packages from `packaging/build-requirements.txt` (`pip install --require-hashes --no-deps -r packaging/build-requirements.txt`):
  * lint: `ruff check .`
  * type-check: `mypy` (settings in `pyproject.toml`: Python 3.14, Windows)
  * tests: `python packaging/run_tests.py` (any pytest arguments may follow, for example a test file). It runs `python -m pytest -q tests` spread over the PC's cores (pytest-xdist, `-n auto`: about 1.5 minutes instead of 6 on an 8-core PC) and, on Windows, on a private desktop of its own, so the windows the tests open never show on the screen or take the keyboard; `--visible` runs them on your own desktop, `--serial` in one process. Tests marked `focus` (they send key presses, which go to the window with the keyboard focus) run after the others, one at a time, since a window another process opens could take the focus. CI runs the tests the same way. Plain `python -m pytest -q tests` works too. The tests generate synthetic CWNs, TRENT prints, XML, VPTs and PDFs, so no real data is needed. The window tests need a display (on Linux, run under `xvfb-run`).
  * coverage: `python -m pytest -q tests --cov --cov-report=term-missing` (for `cwn_compare` and `rstools`; the run fails under the `fail_under` floor in `pyproject.toml`, 75%; raise it as coverage grows).
  * track maps against the real books (by hand; they never come into the repository): `python packaging/trackmap_check.py check --data FOLDER` re-reads every track diagram book in FOLDER and compares each page, each place the folder's Attune XMLs use and each leg of its VPTs' trains with the last accepted result, listing what changed (exit code 1); `accept` makes the last check the one to compare with. Results are kept in `%LOCALAPPDATA%\TrainPlanningTools-checks`.
  * dependency audit: `pip install --require-hashes -r packaging/audit-requirements.txt`, then `pip-audit --strict --disable-pip --require-hashes -r packaging/build-requirements.txt`.
* **CI** (`.github/workflows/build-windows.yml`) runs separate jobs: **lint** and **typecheck** (Ubuntu), **test** with coverage (Windows, Python 3.14.11; `coverage.xml` is attached to the run), **audit** and **lowest** (the tests again with the oldest package versions `requirements.txt` allows, run only when `requirements.txt` or `pyproject.toml` change, on runs that are not plain pushes, and every Monday on `main`). **build** makes the exe while the tests run, then runs the smoke tests and makes the SBOM and checksums; **release** and **promote** (which merges into `main`) wait on every result by name, so a skipped check never counts as passed. A push that changes only prose (README, CHANGELOG, CLAUDE.md and the like; `packaging/ci_scope.py` decides) runs lint and the release and audit tests only, and is merged but not released. When promote fast-forwards `main` to the commit the branch build tested (the usual case), `main`'s own run does not check and build it again: its **reuse** job finds that branch run and **release-reused** publishes the exe it built and smoke-tested, after checking the files against its checksums. A merge commit, or a push no branch built, runs every job in full. pip's downloads are cached between runs (every file is still checked against its pinned hash), and the build job's cache keeps the PyInstaller compiled with its own bootloader until its pin changes. `.github/workflows/codeql.yml` runs **CodeQL** static analysis (security queries) on pushes to `main`, pull requests and weekly; results are under the repository's *Security* tab.
* The Windows exe is built by `.github/workflows/build-windows.yml` on every push, using PyInstaller and `packaging/TrainPlanningTools.spec`. The spec explains what is left out to keep the exe small. To build it locally on Windows, run `build_windows.bat` (needs Python 3.14 installed for the current user): it makes a clean virtual environment with the pinned packages, runs lint, type-check, the tests with coverage, builds the exe, runs smoke tests of the built exe (every subcommand and major mode: CWN comparisons, stats packs and unit / capacity reports, station books, timetable and train print checks, Section 4 and TPR comparisons, the Section 4 check, VPT comparison, berthing charts, day variants in order and `selftest`) and makes and checks the SBOM. It runs the same list of smoke tests as the CI build (every subcommand and major mode, including `selftest`). A new subcommand or mode needs a smoke test in both.
* **Release files and verification.** Each release has `TrainPlanningTools-portable.zip`, **`TrainPlanningTools.cdx.json`** (a CycloneDX 1.6 SBOM made by `packaging/make_sbom.py`: the app, Python, every runtime package pinned in the `# the app` section of `build-requirements.txt`, with `pkg:pypi` purls, and the native parts bundled with them: PDFium and the PyInstaller bootloader (Qt's libraries come inside the PySide6-Essentials package); `packaging/check_sbom.py` fails the build if any pin is missing or differs, and `tests/test_release.py` checks the same) and **`SHA256SUMS.txt`** (SHA-256 of the exe, zip and SBOM; check one with `Get-FileHash TrainPlanningTools.exe`). Where the repository's plan supports it, a **build provenance attestation** is made for the exe, zip and SBOM (`gh attestation verify TrainPlanningTools.exe --repo OWNER/REPO`); where it does not, that step is skipped with a warning. Nothing from the settings folder, settings, tokens or planning files is packaged: the spec bundles only the app's own assets under `rstools/`, and `tests/test_release.py` fails if any other kind of file (XML, workbooks, Word, PDF, VPT, logs) appears there.
* **Automatic merge to main and release.** Every push builds the portable exe (lint, type-check, tests, exe, smoke tests; the exe and zip are attached to the run as an artifact). When any branch other than `main` builds green, the workflow's `promote` job merges it into `main` (a fast-forward, or a merge commit if `main` has moved on, which is linted, type-checked and tested before it is pushed; a conflict, a failing check or a version lower than `main`'s stops it with a message and leaves `main` unchanged). If `main` moves while the checks run (another branch merged first), the merge is checked again on the new `main`, so branches that pass at the same time are all merged in turn; the push is refused unless `main` is still the commit that was checked. The token that pushes is given only to that push step, never to the install and tests of the merged code. This is the same for a branch pushed from any account; Dependabot branches are built and tested but not merged, then builds `main` and, for a new version, publishes the portable exe and zip as a GitHub release `vX.Y.Z`. A version is released once: bump `__version__` in `cwn_compare/__init__.py` for a new release.
  * It needs **Settings > Actions > General > Workflow permissions** to allow GitHub Actions to write to the repository (*Read and write permissions*), and **no branch protection rule on `main`** that blocks pushes (or a rule that lets GitHub Actions bypass it).
  * GitHub's own token cannot change files in `.github/workflows`, so a change to the workflow itself must be merged by hand (a pull request) once. To lift that limit and have the push to `main` start the build by itself, add a repository secret **`AUTO_MERGE_TOKEN`**: a fine-grained personal access token for this repository with *Contents* and *Workflows* read and write.
* Real CWN workbooks, TRENT prints and XML exports are git-ignored, so they are never committed.
