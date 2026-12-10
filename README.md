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

**Settings window.** Every setting in one place, a page each: *General* (theme, text size, open the output when a run finishes, notifications, full paths in the file boxes' lists), *Updates* (check at start, check now, GitHub access token), *Fleet data*, *Depots*, *Stabling locations* and *Corridors* (edited as tables in the app: double-click a cell to change it, add, delete or move rows, *Back to built-in*, *Save*; *Open in Excel* is still there for big changes), *Berthing locations* (each chart's sheets and berths - see [Berthing charts](#berthing-charts)), *Berthing notes*, *Rules* (the Network Rail rules and Section 4 rule sets) and *File limits* (the largest files the app reads). *Open settings folder* shows where they are kept. The *Output name* box shows the name an output gets (greyed) until you type your own, and the folder box shows *Downloads* until you choose one. *Settings > Clear remembered inputs...* empties every box the app filled in from earlier runs (files, recent-file lists, folders, names, stations, berthing locations left out or added, Stats Pack's groups, stations and dates) and keeps colours, options, operator choices, saved settings and everything in Settings. Shortcuts: **F5** or **Ctrl+Enter** run the tool shown, **Esc** stops a run, **Ctrl+1** to **5** or **Ctrl+Tab** switch tools, **Ctrl+F** finds a train in the Live View and **Space** confirms it (*Help > Shortcuts and drag and drop* lists them all).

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

Train Planning Tools is built with open-source software (Python, Qt 6 and Qt for Python, openpyxl, xlrd, pyxlsb, ReportLab, pypdf, pypdfium2 / PDFium, Pillow and PyInstaller), each used under its own licence. The network view's station locations come from the Department for Transport's NaPTAN data, and its railway lines from Network Rail's Infrastructure Network Model (both Open Government Licence v3.0). The list and licences are under **Help > Third-party software and licences**, and in [`rstools/assets/THIRD_PARTY_NOTICES.txt`](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/rstools/assets/THIRD_PARTY_NOTICES.txt).

## Version history

The last ten versions are below; earlier ones are in [CHANGELOG.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/CHANGELOG.md).

**4.35.32** - Smoother maps and quicker tools
* **Line edges**: busy lines on the network view had a fringe of fine hairs along their edges, where each short piece of line ended square. The pieces of a line now meet at a shared corner, so the edges are clean. Sharp bends keep their square ends.
* **No more straight lines across the network**: zoomed in, a stretch of Network Rail's timetable (every operator's trains) is drawn only along the rails. One with no way along the rails, or only a long way round, is left out, rather than drawn as a straight line across the map. Zoomed out, the overview lines are as before.
* **Smoother playing**: playing now makes each picture as soon as the screen has shown the last one, rather than on a fixed timer. On a graphics card the track map plays at about 150 frames a second (was 62), and the network view at 80 to 130 (was 65 to 100).
* **Live trains glide**: Live trains now move smoothly to each new reported place, about 30 times a second, instead of jumping about twice a second. Only trains in view that move at least a pixel are redrawn, so the whole country in view costs almost nothing.
* **No more freezes on the network view**: the first zoom in far enough for points and signals froze the window for about 2 seconds while they were sorted, and the first hover over a train made the map stutter for about 6 seconds while the line speeds loaded. Both are now done in the background (the line speeds in a separate process). The longest the window waits while they load fell from about a quarter of a second to 21 ms.
* **Quicker tools**: putting variants in order takes 28 seconds on an 8 MB CWN (was 31), and the Timetable Planning Rules check 8.1 seconds on the Sussex TPR (was 9.0). Their outputs are the same, cell for cell.

**4.35.31** - Less lag on the network view and the Live map
* **Trains' dots**: each kind of train marker (its fill, edge, ring and nose) is now drawn once as a small picture the graphics card keeps, and every train is placed as one square of it. Before, the window worked out every corner of every train's circles in Python for each frame. With the whole of the Week 37 plan in view (4,247 trains), a frame's overlay took 18 ms and now takes 3 ms. Playing went from about 25 to about 45 frames a second when drawn without a graphics card, and should be smoother still on one. The markers look the same, with smoother edges.
* **Train tails**: points less than 1.5 pixels apart are left out, and each colour's tail is worked out once a frame, not once a train.
* **Live**: with every train in Great Britain shown (about 2,000 on a weekday evening), the map juddered while Live's helper placed trains, at times stopping for half a second. The helper now hands Python back to the window between pieces of work, Python switches between them every 1 ms rather than every 5 ms, and the first minute's search for the trains' ways along the rails takes half as much time each go. The line speeds for a train's card are read the first time a card is wanted, not as Live starts (about 6 seconds of work that made the first moments of Live jerky). Measured on a replay of 8 December's train describer messages: frames over 100 ms went from about one in 30 to none once the trains are on their lines.

**4.35.30** - Day-only trains and diagrams that could be merged; TOVR print steps and your own Other information
* **Check which day-only trains and diagrams could be merged**: a new Timing Tools task (under *Timetable changes*; `day-merge` on the command line). From the plan's Attune XML (and, if you like, its VPT), it lists the trains and unit diagrams written separately for single days, or groups of days, that have no difference that matters and could be merged into one in Attune: TO, WO and ThO into TWThO. Trains are compared by times, platforms, stops, formation and, with the VPT, every other detail (lines, allowances, activities, timing load); diagrams by the trains they work, the units coupled, activities and notes. A note that differs only in its day code (*BI20 04+29TO*, *BI20 04+29WO*) is merged with its days put together, and a diagram whose trains are separate day versions names the trains to merge with it. A *Nearly the same* tab lists the pairs that differ in one thing only, with what differs.
* **TOVR sheets**: the task now says how to make the changes report in Attune (select the trains, *Compare to previous timetable by date*, show the report, check its filter, then right-click, *Print preview*, print and save as PDF). A new *Other information* box (`--other` on the command line) puts your own words, such as the bid's name or a reason, in the Other information column of every row, on a new sheet or on the rows added to a tracker.

**4.35.29** - TOVR: every VPT train checked, adding to a tracker, standard-hour rows
* **Every train in the VPT has an entry**: with the VPT of the bid's trains chosen, the log says why its count of trains and the count of rows differ, term by term (a day split puts two of the VPT's trains on one row, a cancelled train is on the sheet but not in the VPT, a merged row holds several), and lists every train in the VPT that has no entry. A VPT of the whole plan is noticed and not listed train by train.
* **Add to tracker**: choose an existing tracker and the rows are added below the ones on each day's tab, in its own columns and formatting. Nothing on it is changed, moved or removed, and it is saved as a copy (*[tracker name] - updated*), so the tracker itself is not touched. A row it already has word for word is not added twice; a train it has with another change is added and noted in the log.
* **Merge trains with the same change at a standard interval into one row**: an option (and `--merge-hours`) putting trains with the same change, days and route every 15, 20 or 30 minutes, hourly or two-hourly on one row, listing each TID: *1W15BS-1W41BS, 09.09-15.39, Victoria platform 13F. Every 30 minutes, 14 trains: ...*.

**4.35.28** - TOVR sheets from Attune's changes report
* **Create a TOVR sheet from an Attune changes report**: a new Timing Tools task (under *Timetable changes*; `tovr` on the command line). Print the changes report from Attune to PDF and choose it, with the VPT of the same plan if you like. It saves a TOVR workbook laid out as the planners' own: SX, Sat and Sun tabs, one row a train, with TID, Days run, Time, From, To, Alteration and Other information (left blank for the reasons, which the report does not give).
* The alterations are worded as the planners write them: *Victoria platform 13F*, *Hove Yd siding 5*, *Retimed from Pouparts Jn, UBS from Battersea Pier Jn*, *Starts 4 minutes earlier*, *Now runs FSX*, *Additional*, *Cancelled*, and *Cancelled - replaced by ...* / *Replaces ...* where a train added on the same route within a quarter of an hour takes the place of a cancelled one. Places are shortened the same way (*Victoria*, *Lovers Walk*, *E Grinstead*).
* **Day splits**: Attune shows a train split in two by its days as one amended train (its days cut down, e.g. SX to MO) and one additional train with the same TID on the rest (MSX). The two are one row under the days the train ran before: *Day split: MO and MSX. MO Victoria platform 14*. Days that neither part runs any more are listed.
* **With the VPT**: a retime with no stop after it says the arrival it moves (*Retimed arrival at Victoria*), the two parts of a split are compared stop by stop, and a train the report has but the VPT does not is listed in the log.

**4.35.27** - No more trains drawn straight across the track maps
* **Track maps**: the last trains drawn in a straight line across a page now run along the track. A junction may be placed on any line within 150 pt of its name, tried after the nearer lines (*Factory Jn*'s Atlantic lines). A train that leaves the page and comes back through the same place may come back on another line (*West Norwood Jn*). A loop named for its direction is found by the page's label for it (*Southampton Down Goods Lp* is the *Down Loop*). A crossover drawn up to 3.5 pt short of its line now joins it, where it runs between two tracks.

**4.35.26** - Line speeds and trains on the right track in the network view; trains reversing at signals on the track maps
* **Network view**: Network Rail's TPS places each stretch of track by mileage alone, which can be 100 m or more out, sometimes on the next railway. Each stretch is now matched onto the tracks drawn, so line speeds, gradients, lines signalled both ways and the signals follow the track through curves and junctions. Electrified lines from OpenStreetMap are laid on the track beside them. Planned trains, which use the same points, run on their own tracks too. A few short stretches at junctions that cannot be matched are left plain rather than drawn in the wrong place.
* **Track maps**: a timing point named after a signal (*Southease Signal TLW17*, *Bognor Signal BR14*, *Woolston Signal E803*) is drawn at that signal where the page shows it, so trains reversing there are now drawn. Where the page does not show the signal, the train is left off at that moment, as before.
* **Track maps**: a train for one of Selhurst depot's roads runs in on that road (*Gullet*, *Arrival road*, *Departure road*, *No.1* and *No.2 Yard Road*). The depot's units are still counted at one spot.

**4.35.25** - A tidier track map page, and fewer trains drawn over one another
* **Track map page**: Previous, Play, Next, Network, Live trains, Follow, Show, Export and Print have icons, and the Find box a search icon you can click. The time, follow, export and print controls work only once a place or the network is shown, so they no longer look usable with nothing to act on. What to do first is said once, in the middle of the map, rather than twice. The empty side panel says what it will list, the status line takes no room while it has nothing to say, and the map has the same thin edge as the cards.
* **Every tool page**: Stop and the open buttons (*Open output*, *Open report*, *Open folder*) have icons.
* **Trains drawn over one another**: a train between two timing points the page draws at one spot (Selhurst Depot's points, found by the station's name, and the same at Victoria) was drawn as a dot that could not be moved aside, so trains waiting there were drawn on top of each other. It now stands at that spot, a train long, along the track it came by. A timing point is also looked for first by its own longer name (*Selhurst Depot*), which the page may label apart from its station. On the real books, trains drawn over another fell from 304 moments in a day to 18.

**4.35.24** - Maps: trains that move like trains, newer railway data, less lag
* **Movement**: on the track maps, the network view and Live, a train that stops now picks up speed as it leaves and brakes into its next stop, instead of running at one even speed from platform to platform. Trains are kept apart along the line and from units standing in platforms, so one no longer runs through another.
* **The network view** runs each planned train on the track its timetable books where Network Rail's TPS knows it, keeping left: a stopping train on the outer line, a fast one on the inner. Trains passing the other way now run beside one another rather than through each other (about a tenth as many close passes on a busy day). The day before's trains still running after midnight are shown, on the track maps too.
* **Track maps**: a shunt within one station runs along the tracks and turns back at the points, rather than vanishing or crossing the page in a straight line. A live train stands at its signal, with more than one at a signal laid side by side. A map with nothing to show says why (no track maps yet, choose a timetable, or choose a place).
* **Less lag**: while a map is dragged or zoomed, the trains and overlays move with it and are redrawn once it settles; names are measured once and kept; playing skips a frame rather than falling behind when drawing a frame takes longer than the clock allows; the network view's booked tracks are worked out in the background after it opens.
* **Newer railway data**: every track of Great Britain rebuilt (one copy of each, drawn true to within 1 m); Network Rail's TPS tracks and signals rebuilt with jumps, repeats and impossible speeds left out and each signal on its own track; mileages filled in between Network Rail's mileposts; timing points placed at their stations from NaPTAN, with bad places replaced; OpenStreetMap's signals, crossings and mileposts kept only near the tracks, duplicates merged and voltages read correctly. A signal on the network is no longer drawn twice when TPS and OpenStreetMap both have it.
* **Section 4**: the built-in possessions rebuilt, now reading possessions that run overnight, ignoring red underlines and notes boxes (5,818 possessions on 706 sections). The 171 is listed as a DMU in the built-in fleet list. A wrong Southampton station code is left out of the capacity report's codes.

**4.35.23** - Running checks no longer stopped by HSP's 504
* **Check running against the plan**: a big question, such as a whole day of a busy line, stopped with *HSP did not answer (error 504)*. HSP gives up on any question that takes it more than about 55 seconds, and the app asked about four weeks of the chosen times in one go, then asked the same again twice. It now asks for a week and an hour of departures at a time, splits any piece that still takes too long and keeps the smaller size for the rest, and waits out the minute or so that HSP stays busy afterwards. East Croydon to Victoria for a whole day, weekdays 1 to 7 December 2026, now reads all 195 trains (887 runs) in about 13 minutes before the runs' details are read. The progress line shows which part it is on.
* HSP's busy answers (503) are now waited out for longer when reading each run's details too, so a run is less likely to be listed as one HSP gave no details for.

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
TrainPlanningTools.exe berthing --blank [--xml LTP.xml] [--chart-operator SNGX|TLGN] [--add LOCATION ...]
               [--timetable "May 2027"] [--from 2027-05-16 --to 2027-12-11]          (a blank chart to fill in)
TrainPlanningTools.exe berthing --chart CHART.xlsx --original OLD.xml --updated NEW.xml [--colour "Light green"|RRGGBB]
               [--issue "Proof 3"] [--counts] [--summary]                            (add a round of changes)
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
* **CI** (`.github/workflows/build-windows.yml`) runs separate jobs: **lint** and **typecheck** (Ubuntu), **test** with coverage (Windows, Python 3.14.10; `coverage.xml` is attached to the run), **audit** and **lowest** (the tests again with the oldest package versions `requirements.txt` allows, run only when `requirements.txt` or `pyproject.toml` change, on runs that are not plain pushes, and every Monday on `main`). **build** makes the exe while the tests run, then runs the smoke tests and makes the SBOM and checksums; **release** and **promote** (which merges into `main`) wait on every result by name, so a skipped check never counts as passed. A push that changes only prose (README, CHANGELOG, CLAUDE.md and the like; `packaging/ci_scope.py` decides) runs lint and the release and audit tests only, and is merged but not released. When promote fast-forwards `main` to the commit the branch build tested (the usual case), `main`'s own run does not check and build it again: its **reuse** job finds that branch run and **release-reused** publishes the exe it built and smoke-tested, after checking the files against its checksums. A merge commit, or a push no branch built, runs every job in full. pip's downloads are cached between runs (every file is still checked against its pinned hash), and the build job's cache keeps the PyInstaller compiled with its own bootloader until its pin changes. `.github/workflows/codeql.yml` runs **CodeQL** static analysis (security queries) on pushes to `main`, pull requests and weekly; results are under the repository's *Security* tab.
* The Windows exe is built by `.github/workflows/build-windows.yml` on every push, using PyInstaller and `packaging/TrainPlanningTools.spec`. The spec explains what is left out to keep the exe small. To build it locally on Windows, run `build_windows.bat` (needs Python 3.14 installed for the current user): it makes a clean virtual environment with the pinned packages, runs lint, type-check, the tests with coverage, builds the exe, runs smoke tests of the built exe (every subcommand and major mode: CWN comparisons, stats packs and unit / capacity reports, station books, timetable and train print checks, Section 4 and TPR comparisons, the Section 4 check, VPT comparison, berthing charts, day variants in order and `selftest`) and makes and checks the SBOM. It runs the same list of smoke tests as the CI build (every subcommand and major mode, including `selftest`). A new subcommand or mode needs a smoke test in both.
* **Release files and verification.** Each release has `TrainPlanningTools-portable.zip`, **`TrainPlanningTools.cdx.json`** (a CycloneDX 1.6 SBOM made by `packaging/make_sbom.py`: the app, Python, every runtime package pinned in the `# the app` section of `build-requirements.txt`, with `pkg:pypi` purls, and the native parts bundled with them: PDFium and the PyInstaller bootloader (Qt's libraries come inside the PySide6-Essentials package); `packaging/check_sbom.py` fails the build if any pin is missing or differs, and `tests/test_release.py` checks the same) and **`SHA256SUMS.txt`** (SHA-256 of the exe, zip and SBOM; check one with `Get-FileHash TrainPlanningTools.exe`). Where the repository's plan supports it, a **build provenance attestation** is made for the exe, zip and SBOM (`gh attestation verify TrainPlanningTools.exe --repo OWNER/REPO`); where it does not, that step is skipped with a warning. Nothing from the settings folder, settings, tokens or planning files is packaged: the spec bundles only the app's own assets under `rstools/`, and `tests/test_release.py` fails if any other kind of file (XML, workbooks, Word, PDF, VPT, logs) appears there.
* **Automatic merge to main and release.** Every push builds the portable exe (lint, type-check, tests, exe, smoke tests; the exe and zip are attached to the run as an artifact). When any branch other than `main` builds green, the workflow's `promote` job merges it into `main` (a fast-forward, or a merge commit if `main` has moved on, which is linted, type-checked and tested before it is pushed; a conflict, a failing check or a version lower than `main`'s stops it with a message and leaves `main` unchanged). If `main` moves while the checks run (another branch merged first), the merge is checked again on the new `main`, so branches that pass at the same time are all merged in turn; the push is refused unless `main` is still the commit that was checked. The token that pushes is given only to that push step, never to the install and tests of the merged code. This is the same for a branch pushed from any account; Dependabot branches are built and tested but not merged, then builds `main` and, for a new version, publishes the portable exe and zip as a GitHub release `vX.Y.Z`. A version is released once: bump `__version__` in `cwn_compare/__init__.py` for a new release.
  * It needs **Settings > Actions > General > Workflow permissions** to allow GitHub Actions to write to the repository (*Read and write permissions*), and **no branch protection rule on `main`** that blocks pushes (or a rule that lets GitHub Actions bypass it).
  * GitHub's own token cannot change files in `.github/workflows`, so a change to the workflow itself must be merged by hand (a pull request) once. To lift that limit and have the push to `main` start the build by itself, add a repository secret **`AUTO_MERGE_TOKEN`**: a fine-grained personal access token for this repository with *Contents* and *Workflows* read and write.
* Real CWN workbooks, TRENT prints and XML exports are git-ignored, so they are never committed.
