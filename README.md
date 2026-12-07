<img src="https://raw.githubusercontent.com/Albinoboy64/Train-Planning-Tools/main/packaging/logo.png" alt="Train Planning Tools logo" width="96" align="right">

# Train Planning Tools

A portable Windows desktop app for GTR train planning (formerly *Rolling Stock Tools* and *CWN Compare*). It has five tools, listed down the left of its window:

* **Stock Tools** compares two **Carriage Working Notices (CWNs)**, puts a multi-day CWN's day variants in order ([see below](#putting-day-variants-in-order)) and makes **TRACS-RS style station working books** from an Attune XML ([see below](#station-working-book-tracs-rs-layout)). A comparison produces:
  1. **A comparison CWN.** This is the updated CWN with every amendment highlighted in a colour you choose. Tabs that contain changes are highlighted too.
  2. **A change report.** This is a separate Excel workbook summarising every change by category, by location tab and by train.
* **Stats Pack** builds the rolling stock stats pack (the same tabs and figures as the TRACS-RS stats pack), **unit reports** (washes and CETs, depot returns and swaps, captive units, the 171 fuel check) and **capacity reports** from an Attune diagram XML and the TRENT unit diagram prints (SNGX and TLGN). It can also compare two plans, or two stats packs, to show the mileage and other effects of a new plan. See [Stats Pack](#stats-pack).
* **Timing Tools** checks a timetable against the Network Rail timetable, Attune **train prints** or an Attune **train list** (each as the reference) and writes the approved *Consolidated TT Comparison* workbook. It also compares two sets of train prints (PDF or Word) or Attune VPT exports, two Attune train list exports (Excel or CSV), two sets of **Section 4** documents and two sets of **Timetable Planning Rules**, and runs the **Section 4 check** (the trains running in a possession window). See [Timing Tools](#timing-tools).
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

**Settings window.** Every setting in one place, a page each: *General* (theme, text size, open the output when a run finishes, notifications, full paths in recent files), *Updates* (check at start, check now, GitHub access token), *Fleet data*, *Depots*, *Stabling locations* and *Corridors* (edited as tables in the app: double-click a cell to change it, add, delete or move rows, *Back to built-in*, *Save*; *Open in Excel* is still there for big changes), *Berthing locations* (each chart's sheets and berths - see [Berthing charts](#berthing-charts)), *Berthing notes*, *Rules* (the Network Rail rules and Section 4 rule sets) and *File limits* (the largest files the app reads). *Open settings folder* shows where they are kept. The *Output name* box shows the name an output gets (greyed) until you type your own, and the folder box shows *Downloads* until you choose one. *Settings > Clear remembered inputs...* empties every box the app filled in from earlier runs (files, recent-file lists, folders, names, stations, berthing locations left out or added, Stats Pack's groups, stations and dates) and keeps colours, options, operator choices, saved settings and everything in Settings. Shortcuts: **F5** or **Ctrl+Enter** run the tool shown, **Esc** stops a run, **Ctrl+1** to **5** or **Ctrl+Tab** switch tools, **Ctrl+F** finds a train in the Live View and **Space** confirms it (*Help > Shortcuts and drag and drop* lists them all).

**Accessibility.** *Settings > Text size* makes all text in the app *Small*, *Normal*, *Large* or *Extra large* (also **Ctrl +**, **Ctrl -** and **Ctrl 0**); boxes, columns and tables grow with it. *High contrast* is white text on black with yellow buttons and focus outlines and cyan selections (the Windows high-contrast colours), and *Follow Windows* switches to it automatically when Windows high-contrast mode is on. Both only change the app window, not the outputs. The app uses the Windows fonts: Segoe UI Variable (Windows 11) or Segoe UI for text, and Windows' fixed-width font for logs; its icons are Windows' own (Segoe Fluent Icons).

### Updates

*Help > Check for updates...* finds the latest release, shows what's new and installs it in place (the app closes and reopens on the new version). The new version is downloaded and checked against the checksum GitHub publishes for it, unpacked beside the app, and put in place in a moment once the window has closed. If anything goes wrong, the version you had is kept as it was. Your *TrainPlanningTools-data* folder is never touched. A 3.42 copy updates to version 4 in the same way, keeping its settings. **Train Planning Tools Classic** (the previous window) is released on its own as *TrainPlanningTools-classic-portable.zip*; a Classic copy is only ever offered Classic updates, so to move from Classic to version 4, download *TrainPlanningTools-portable.zip* once and copy it over the Classic folder. The repository is public, so no account or token is needed. (For a private copy of the repository, add a read-only access token once in *Settings > Updates*: on GitHub go to *Settings > Developer settings > Personal access tokens > Fine-grained tokens*, give it access to that repository only with *Contents: Read-only*, and paste it in. The token is stored encrypted for your Windows login (DPAPI) and is only ever sent to GitHub.)

**Upgrading from a copy before 3.42.143 (a single exe):** those versions cannot update themselves to the folder app (from 3.42.143 to 3.42.146 a release carried a helper that did it; it is no longer published), and copies of 3.11.0 or earlier look for updates in the app's previous repository. Download **TrainPlanningTools-portable.zip** from this repository's [Releases](https://github.com/Albinoboy64/Train-Planning-Tools/releases) once and copy what is in its *Train Planning Tools* folder into the old exe's folder. Your settings (the *TrainPlanningTools-data* folder) are kept, and updates work from the app again after that.

### Where outputs are saved

Every output (comparison CWNs, change reports, tidied CWNs, station books, berthing charts, stats packs, unit and capacity reports, timetable comparisons) is saved **on your PC only**. Leave *Save to folder* blank to save to your **Downloads** folder (where Windows keeps it, even if IT has moved it). A folder on a network or shared drive (a `\\server\share` path or a drive letter mapped to one) is refused, whether it is chosen, typed or was saved in your settings, and the box goes back to blank. A batch of CWN comparisons with no folder chosen goes into a folder in Downloads named after the updated CWNs' folder. On the command line, `--out` must also be a local folder. Settings stay in the app's settings folder as before.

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

### Section 4 check

In the app: *Help > User guide > Timing Tools > Check an Attune XML against Section 4 possessions*.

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

Train Planning Tools is built with open-source software (Python, Qt 6 and Qt for Python, openpyxl, xlrd, pyxlsb, ReportLab, pypdf, pypdfium2 / PDFium, Pillow and PyInstaller), each used under its own licence. The network view's station locations come from the Department for Transport's NaPTAN data, and its railway lines from Network Rail's Infrastructure Network Model (both Open Government Licence v3.0). The list and licences are under **Help > Third-party software and licences**, and in [`rstools/assets/THIRD_PARTY_NOTICES.txt`](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/rstools/assets/THIRD_PARTY_NOTICES.txt).

## Version history

The last ten versions are below; earlier ones are in [CHANGELOG.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/CHANGELOG.md).

**4.4.0** - Trains on the track maps move as they really run
* **The right line**: an Attune XML gives no running lines, so each leg now takes the line Network Rail's BPLAN says it most likely runs on (the only one there is, or the one whose sectional running time fits the timetable, or the line of the leg beside it). A VPT's own line codes still come first.
* **No more trains drawn across the page**: a train that goes off the page between two of its stops drawn there (out to Crystal Palace and back to Norwood Junction, to Eastbourne and back to Hampden Park) runs off by the page's exit and comes back, instead of being drawn straight across the station or turning back through the points. Checked on every page of the real books, trains drawn off the line fell from 893 moments in a day to 12, and legs turning back through points from 412 to 99.
* **No trains drawn on top of each other**: a train that would be drawn on another is held back behind it along its own way.
* **Trains no longer vanish at stations**: a GTR train standing at any station on the page is drawn there, not only at the place chosen. Crystal Palace's platform 1 is found by the label beside it (trains were put on the out-of-use platform).
* **Moving trains** have a hover card (where it is going, its next stop, its units) and a right-click menu (follow it, copy its train ID).
* **Signals, points and level crossings** each page names are read from it, ready to be shown when zoomed in.

**4.3.0** - The network view on the real railway, and the timetable summary
* **Timetable summary (Stats Pack)**: *Create a timetable summary* makes a quick reference to a timetable from its Attune XML alone: for each passenger service group (a headcode group, with groups Southern and Great Northern share shown apart), its trains, trains per hour in the standard hour (10:00-16:00), the extra trains in the morning and evening peaks, the unit diagrams that work it and the most units it has in service at once, its stock and formations, and its first and last trains; each route with its journey time and usual calls; and each fleet's units in use against those available. *Compare two timetable summaries* lists what changed in the passenger timetable between two XMLs, and Live View can browse every group and route side by side. Excel, PDF or Word, and on the command line (`statspack --timetable-summary`).
* **Place details on the network**: right-click a place for *Details...*: the routes it is on with its mileage in miles and chains (from Network Rail's own route lines), the day's trains through it with the busiest hour, its platforms and service groups, and the distance to each next place along the rails.
* **Line speeds and signalling from the Sectional Appendix**: *Maps > Add Sectional Appendix PDFs...* reads Network Rail's Sectional Appendix books (Table A's scanned pages, through Windows' own text recognition, so nothing needs installing). A place's *Details...* then shows its line of route and mileage, the speed on each running line with GTR's own limit beside any faster one (100 mph, 90 mph south of the Thames), junction speeds, the signalling, signal box, electrification, route availability and remarks, and *Show Table A page...* opens the page it was read from to check against. What is read stays in the settings folder on your PC; the books are never shipped with the app.
* **Lines that follow the railway**: the network's lines now run along the real tracks, curves, junctions and all, from Network Rail's own track data (Open Government Licence), in place of straight lines between timing points. A fast train no longer cuts across country between the places it is timed at (Dorking to Warnham now runs by Holmwood and Ockley), and the trains move along the rails. Junctions sit where the trains' ways part (Arundel and Littlehampton Junctions at the Ford triangle, Copyhold Jn by Haywards Heath), and Wixams, too new for the station list, is at its real place.
* **Easier to read**: busy lines are drawn wider, stations are rings sized by how busy they are (small dots when zoomed out), and each train is a dot in its operator's colour with a short tail showing which way it is going.
* **Zoom into a place to open its page**: zoom in on a place and the status bar offers its track diagram; zoom in further and the page opens there. Zoom well out of that page to go back to the network.
* **Right-click**: on a train, show its whole route, follow it on the track diagrams or copy its train ID; on a place, open its track diagram, zoom in or copy its name; anywhere, show the whole network, export it (Export...) or go back to the track diagram.
* **Line speeds**: a point placed from the timings is kept where a GTR train can be in its time (100 mph, or 90 mph south of the Thames), judged by the fastest trains through it, which puts Balcombe Tunnel Jn about 2 km south of Three Bridges rather than 4.6 km.
* **Faster tab switching**: the other tools' pages are made while the window waits after it opens, so the first switch to a tool is as quick as any other (about 15 ms, down from up to a third of a second). The track map's page also opens faster.
* **Look and wording**: in high contrast the track map follows Windows' colours and drop-downs have an edge; main buttons are the same height as the buttons beside them, and switched-on buttons (Files, the side panel) no longer look like the main button. Tidier Live View (no empty band, no blank header), Stats Pack (the TRENT box clears with its own cross, so the boxes line up), Settings headings, the shortcuts list and the guide's contents; the third-party licences show in Consolas with their own line breaks. The status bar no longer repeats "Ready". Error messages say what to do next, and the guide's Appearance and track map sections match the window (the result bar, Previous and Next, the Start menu).
* **Checked**: the full test suite passes, with tests for each change; on the real plans only two legs in a day need more than GTR's line speed, both timed at half a minute between stations, every place is placed, and the network still draws each frame in under a millisecond. Every output is the same, cell for cell, as 4.2.2's.

**4.2.2** - Faster with large files
* **CWN Compare**: a comparison with many trains put back struck through takes about 40% less time (54 s to 32 s for two full May 27 proofs). The files are identical to before.
* **Section 4 check**: several Section 4 PDFs are read at the same time, each in a helper process of its own (11 s to 6.5 s for five PDFs and a full-week XML).
* **Live View**: Find in a long list is about five times faster (42,611 items: 182 ms to 37 ms), as each row's shading is no longer worked out again as it is drawn.
* **Start-up**: the installed fonts are listed once instead of eight times.
* **Messages**: three messages that said *PDF(s)* now give the count in words.
* **Checked**: the full test suite passes, with tests for each change; every output is the same, cell for cell, as 4.2.1's. Each tool was also run on the largest real files to hand (a 45 MB full-week XML, two 7.5 MB and 2.6 MB CWN proofs, five Section 4 and six TPR PDFs) and on the network with three plans at once.

**4.2.1** - The network view checked
* **Network**: dragging the time bar moves the trains; the zoom, arrow and Home keys move the network, not the hidden track diagram; Export and Print work with no place shown; Play stops when you leave the network with nothing else to play. Zooming and adding a plan keep the view where it is, the network opens about four times faster, and ticking *Other operators* updates it straight away. A place with no track diagram page now says so instead of closing the network.
* **Network places**: sidings at a station called Junction (Clapham Junction Yard) sit at that station; a depot is placed past the end of the line even when the two points before it share a place; a name shared by two far-apart stations (London Road) is no longer guessed. Find takes a full train ID (1A01XX), and a lone dash finds nothing. No place moved on the real plans checked.
* **Plans**: a plan file that has been moved shows *(not found)* in the menu, and one that cannot be read says why in plain words. Plans are read only while the network is shown.
* **Live View**: a column width saved in the settings that is out of range is ignored, and changing to a comparison with more columns no longer saves widths you didn't set.
* **Checked**: the full test suite passes, with tests for each fix; every output is the same, cell for cell, as 4.2.0's.

**4.2.0** - The network view
* **Track map: Network** (N): every train of the day on a map of the network at the time shown, for the whole of GTR. Each station and junction sits at its real location (stations from the Department for Transport's NaPTAN data), joined along the routes the trains take, and each train moves along them in its operator's colour, other operators' trains included. Where SNGX and TLGN come in separate XMLs, *Plans > Add an Attune XML...* shows both together. Play, the time bar and Find work on it; hover a train for where it runs, where it is and its next stop, and double-click a place to open its track diagram.
* **Live View**: the detail columns fit their text as it is drawn (not a count of characters), the last one takes the spare width, and a column you widen or narrow by hand keeps that width the next time.
* **Checked**: the full test suite passes, with tests for each change; every output is the same, cell for cell, as 4.1.1's.

**4.1.1** - Every page checked: layout, high contrast, file boxes and wording
* **Track map**: a moving train's label no longer turns into a solid block of colour hiding its headcode (seen at London Victoria), labels keep clear of a train's front, and the overview shows no outline when the whole page is in view. The place box finds any part of a name (victoria finds London Victoria).
* **File boxes**: click in an empty box (or press Down) to pick from the files used there before; Browse... opens in the folder of the file shown; a path pasted with quotes round it is taken as it is.
* **Layout**: one set of day names (Mon to Sun) on every tool; Stock Tools' change types table shows every row; the boxes in each card line up; the track map no longer makes the window wider.
* **High contrast**: fields, buttons and lists have a visible edge, and disabled controls look disabled.
* **Settings**: each page has a heading, Save is in the same place on every page, Berthing locations can be searched, and list columns fit their text.
* **Shortcuts and wording**: the Shortcuts window lists Live View's and the track map's keys; messages no longer say PDF(s) and the like, and two save failures say what to do next.
* **Checked**: the full test suite passes, with tests for each change; every output is the same, cell for cell, as 4.1.0's.

**4.1.0** - The track map upgraded, and the last of the old window's ways
* **Track map: more room**: the controls above the map are one slim bar; the XML, VPT and other operators' files fold away once the XML is read (*Files* shows them). The side panel hides with a button or F9, and F11 fills the screen with the map (F11 or Esc to come back).
* **Track map: Find** (Ctrl+F): type a headcode or a place and the map glides there; a train at the place is picked, one elsewhere is followed.
* **Track map: overview and zoom buttons**: zoom in, zoom out and fit sit in the map's corner beside an overview of the page; click or drag on the overview to move there.
* **Track map: trains**: hovering a train shows a card with where it goes next, its next stop, where it stands and when, what it came in as, its units and length. Trains between stations have an arrow showing the way they go.
* **Track map: Stop**: *Regenerate maps*, *Trim maps* and reading older maps again can be stopped; the maps being read are finished and the rest kept as they were.
* **Settings lists**: a click on a column's heading sorts the list shown (the file keeps its own order).
* **Checked**: the full test suite passes, with tests for each change; every output is the same, cell for cell, as 4.0.0's.

**4.0.0** - A new window
* **New window**: Train Planning Tools has a new window, built with Qt 6. The five tools are listed down the left with an icon each (Ctrl+1 to Ctrl+5), and each tool's page has its name and what it is for at the top, its choices in cards, and a bar at the foot with the run button, progress, Stop and the outputs. A run ends with what it made shown above that bar instead of a message box; *Details* shows what the run did. Light, dark and high contrast follow Windows or your choice, and the window is sharp at every display scaling. Every tool makes exactly the same files as before: the planning calculations have not changed.
* **Track map**: the track map is a tool of its own in the list (it was opened from Live View), with the plan and place at the top, the map below, and the time, following a train, what is shown and export at its foot. It is drawn by the graphics card.
* **Live View**: a long train list shows at once, and *Refresh when a file is saved* now notices a save straight away.
* **Settings and updates**: your settings, saved settings and lists carry over. Each settings list has a search box. *Check for updates* says when a newer version is out in a line at the top of the window, rather than opening a window at start-up.
* **Progress and Stop**: *Make from XML...*, *Add Section 4 rule set...* and *Find berthing locations in the XML* name each file as they read it, with Stop beside them, and the track map's *Regenerate maps* and *Trim maps* fill a progress bar.
* **Quicker and smaller**: the window opens in about 0.6 seconds (1.4 seconds before), and the download is 52 MB.
* **Train Planning Tools Classic**: the previous window is kept, as Train Planning Tools Classic, for anyone who prefers it. It is released on its own (TrainPlanningTools-classic-portable.zip on the Releases page) and makes the same files; a Classic copy is only ever offered Classic updates.
* **Checked**: the full test suite passes, including every output compared with 3.42.161's and an automated walk through every tool, task, menu item and window.

**3.42.161** - Drag and drop on a busy PC, and the tests' clipboard and stuck tests
* **Drag and drop**: on a busy PC Windows could, for a moment, report drag and drop's own start-up file as missing although it was there, and the window then opened without drag and drop. The file is now read again in that case, as it already was when Windows refused it for a moment; a file that is really missing is still reported at once.
* **For developers**: the tests copy to a clipboard of their own, so a test run no longer replaces what you had copied (Windows has one clipboard for the whole session, the tests' private desktop included). A test that is stuck now also reports what it was waiting for inside Windows (its native call stack, the windows not responding and who holds the clipboard), so the next rare stuck window test on the build can be traced.
* **Checked**: the full test suite passes, with tests for each change.

**3.42.160** - Fixes from an audit of the Qt 6 groundwork
* **Timing Tools**: one train print, VPT or train list dropped on the window goes in the right box again. Since 3.42.157 it could go in the second box, or leave the first empty, when the drop also switched the comparison.
* **Stats Pack**: a TRENT print dropped again after it was saved is read again (its fleets and days updated); the output folder is offered (when it does not exist) before the options are checked, as before 3.42.156; loading saved settings starts Browse from the usual folder again.
* **Builds**: a push that changes only notes can no longer skip the checks by changing the rules that decide what a push needs, or by renaming code to a notes file; such a push also runs the checks that read the notes; a version whose release did not finish is still released by the next push; an exe is reused for a release only when every check of its build passed.
* **Checked**: the full test suite passes, with tests for each fix; every output is the same, cell for cell, as 3.42.150's, and the window looks the same apart from the version number.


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
TrainPlanningTools.exe berthing --blank [--xml LTP.xml] [--chart-operator SNGX|TLGN] [--add LOCATION ...]
               [--timetable "May 2027"] [--from 2027-05-16 --to 2027-12-11]          (a blank chart to fill in)
TrainPlanningTools.exe berthing --chart CHART.xlsx --original OLD.xml --updated NEW.xml [--colour "Light green"|RRGGBB]
               [--issue "Proof 3"] [--counts] [--summary]                            (add a round of changes)
TrainPlanningTools.exe berthing --compare OLD_CHART.xlsx NEW_CHART.xlsx [--colour Yellow|RRGGBB] [--summary]  (compare two charts)
               (--summary, with any of these or --blank: a front page with each location's counts, as Excel formulas)
TrainPlanningTools.exe workings-berthing --workings WORKINGS.xlsx [--xml PLAN.xml ...] [--others OTHER.cif ...] [--out FOLDER] [--name NAME]   (berthing arrangements for platform workings)
TrainPlanningTools.exe other-trains --file CWN_OR_WORKINGS.xlsx --others OTHER.xml|.vpt|.cif [...] [--out FOLDER] [--name NAME]   (add other operators' trains)
TrainPlanningTools.exe associations --base TRACKER.xlsx --xml PLAN.xml --vpt PLAN.vpt [--out FOLDER] [--name NAME]   (associations, RSIDs and split dwells against the tracker; the output is the next base)
TrainPlanningTools.exe --original OLD_WORKINGS.xlsx --updated NEW_WORKINGS.xlsx    (platform workings are compared like CWNs)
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
* **Release files and verification.** Each release has `TrainPlanningTools.exe`, `TrainPlanningTools-portable.zip`, **`TrainPlanningTools.cdx.json`** (a CycloneDX 1.6 SBOM made by `packaging/make_sbom.py`: the app, Python, every runtime package pinned in the `# the app` section of `build-requirements.txt`, with `pkg:pypi` purls, and the native parts bundled with them: Tcl/Tk, tkdnd, PDFium and the PyInstaller bootloader; `packaging/check_sbom.py` fails the build if any pin is missing or differs, and `tests/test_release.py` checks the same) and **`SHA256SUMS.txt`** (SHA-256 of the exe, zip and SBOM; check one with `Get-FileHash TrainPlanningTools.exe`). Where the repository's plan supports it, a **build provenance attestation** is made for the exe, zip and SBOM (`gh attestation verify TrainPlanningTools.exe --repo OWNER/REPO`); where it does not, that step is skipped with a warning. Nothing from the settings folder, settings, tokens or planning files is packaged: the spec bundles only the app's own assets under `rstools/`, and `tests/test_release.py` fails if any other kind of file (XML, workbooks, Word, PDF, VPT, logs) appears there.
* **Automatic merge to main and release.** Every push builds the portable exe (lint, type-check, tests, exe, smoke tests; the exe and zip are attached to the run as an artifact). When any branch other than `main` builds green, the workflow's `promote` job merges it into `main` (a fast-forward, or a merge commit if `main` has moved on, which is linted, type-checked and tested before it is pushed; a conflict, a failing check or a version lower than `main`'s stops it with a message and leaves `main` unchanged). If `main` moves while the checks run (another branch merged first), the merge is checked again on the new `main`, so branches that pass at the same time are all merged in turn; the push is refused unless `main` is still the commit that was checked. The token that pushes is given only to that push step, never to the install and tests of the merged code. This is the same for a branch pushed from any account; Dependabot branches are built and tested but not merged, then builds `main` and, for a new version, publishes the portable exe and zip as a GitHub release `vX.Y.Z`. A version is released once: bump `__version__` in `cwn_compare/__init__.py` for a new release.
  * It needs **Settings > Actions > General > Workflow permissions** to allow GitHub Actions to write to the repository (*Read and write permissions*), and **no branch protection rule on `main`** that blocks pushes (or a rule that lets GitHub Actions bypass it).
  * GitHub's own token cannot change files in `.github/workflows`, so a change to the workflow itself must be merged by hand (a pull request) once. To lift that limit and have the push to `main` start the build by itself, add a repository secret **`AUTO_MERGE_TOKEN`**: a fine-grained personal access token for this repository with *Contents* and *Workflows* read and write.
* Real CWN workbooks, TRENT prints and XML exports are git-ignored, so they are never committed.
