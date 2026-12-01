<img src="https://raw.githubusercontent.com/Albinoboy64/Train-Planning-Tools/main/packaging/logo.png" alt="Train Planning Tools logo" width="96" align="right">

# Train Planning Tools

A portable Windows desktop app for GTR train planning (formerly *Rolling Stock Tools* and *CWN Compare*). It has four tabs:

* **Stock Tools** compares two **Carriage Working Notices (CWNs)**, puts a multi-day CWN's day variants in order ([see below](#putting-day-variants-in-order)) and makes **TRACS-RS style station working books** from an Attune XML ([see below](#station-working-book-tracs-rs-layout)). A comparison produces:
  1. **A comparison CWN.** This is the updated CWN with every amendment highlighted in a colour you choose. Tabs that contain changes are highlighted too.
  2. **A change report.** This is a separate Excel workbook summarising every change by category, by location tab and by train.
* **Stats Pack** builds the rolling stock stats pack (the same tabs and figures as the TRACS-RS stats pack), **unit reports** (washes and CETs, depot returns and swaps, captive units, the 171 fuel check) and **capacity reports** from an Attune diagram XML and the TRENT unit diagram prints (SNGX and TLGN). It can also compare two plans, or two stats packs, to show the mileage and other effects of a new plan. See [Stats Pack](#stats-pack).
* **Timing Tools** checks a timetable against the Network Rail timetable, Attune **train prints** or an Attune **train list** (each as the reference) and writes the approved *Consolidated TT Comparison* workbook. It also compares two sets of train prints (PDF or Word) or Attune VPT exports, two Attune train list exports (Excel or CSV), two sets of **Section 4** documents and two sets of **Timetable Planning Rules**, and runs the **Section 4 check** (the trains running in a possession window). See [Timing Tools](#timing-tools).
* **Live View** shows any of these comparisons inside the app, train by train, and refreshes as you save the files. See [Live View](#live-view).

## Running it (no admin rights needed)

1. Download `TrainPlanningTools.exe` (or `TrainPlanningTools-portable.zip`, which also contains this guide) from the latest release on the [Releases](https://github.com/Albinoboy64/Train-Planning-Tools/releases) page.
2. Save `TrainPlanningTools.exe` anywhere you can write to, such as your Desktop, Documents or a network drive. Whatever it runs from, its outputs are only ever saved on your PC (see [Where outputs are saved](#where-outputs-are-saved)).
3. Double-click it. Nothing is installed, and no admin rights or Python are needed.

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

Your option choices, theme, recent files, rule sets, fleet data and the error log are kept in a **TrainPlanningTools-data** folder beside the exe, so the app is portable: move or copy the exe and that folder together. An exe run from a network drive keeps that folder in your **Downloads** folder on this PC instead, so your settings and error log never go on the share. If the exe's folder cannot be written to, they are kept in `%LOCALAPPDATA%\TrainPlanningTools` instead (nothing is written to the registry). The first time the data folder is made, settings already saved in `%LOCALAPPDATA%` are copied into it. *Settings > Open settings folder* shows where they are. Recent-file lists show each file's name (with its folder where two share a name); *Settings > General > Show full paths in recent files* shows the whole path instead. A file that has been moved, renamed or deleted is listed in red with that note, and hovering over a file shows its full path beside the list. Help tips never open over a drop-down list. Press **F5** or **Ctrl+Enter** to run the current tab. *Settings > Theme* switches between *Follow Windows*, *Light*, *Dark* and *High contrast*.

**Menus and keyboard.** *Settings* opens the **Settings** window (also **Ctrl+,**), and has quick theme and text size choices and a shortcut to each page; *Load/Save* keeps each tab's files and options to load or run again; *Help* has the user guide, shortcuts and drag and drop, updates and the error log.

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

In the app: *Help > User guide > Timing Tools > Section 4 check*.

## Saved settings, notifications and help

In the app: *Help > User guide > Saved settings, notifications and help*.

## Live View

In the app: *Help > User guide > Live View*.

### Track map view

In the app: *Help > User guide > Live View > Track map view*.

## Known issues

Still open after the code audit (complete in 3.42.39):

* **Updates are not yet signed**: Help > Check for updates checks each download against GitHub's checksum, and a signed copy of the app accepts only signed updates, but the releases themselves are not signed yet (that needs a code-signing certificate).
* **For developers**: on Windows, about one full test run in two has a Tk window that cannot start because Tcl cannot read its own library files (the cause is not known: it happens with no other thread running, and not when the environment the tests set up is copied outside them); the tests start such a window again (up to five tries), list it at the end of the run, and fail rather than skip when it still cannot start. With the tests run in parallel (`packaging/run_tests.py`, 8 processes) it is much more frequent, about ten windows a run, a few of them on the third try, which fits several processes reading Tcl's library files at once.

## Licence

Train Planning Tools is free software under the [GNU General Public License v3.0](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/LICENSE): you may use, share and change it under the terms of that licence. It comes with no warranty; always check its results before relying on them.

## Third-party software

Train Planning Tools is built with open-source software (Python, Tcl/Tk, openpyxl, xlrd, pyxlsb, tkinterdnd2, ReportLab, pypdf, pypdfium2 / PDFium, Pillow and PyInstaller), each used under its own licence. The list and licences are under **Help > Third-party software and licences**, and in [`rstools/assets/THIRD_PARTY_NOTICES.txt`](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/rstools/assets/THIRD_PARTY_NOTICES.txt).

## Version history

The last ten versions are below; earlier ones are in [CHANGELOG.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/CHANGELOG.md).

**3.42.50** - Track map: every place the May 27 XML uses found; more of the network joined
* **Track map view - places found**: Letchworth EMU Sidings, Stewarts Lane Berthing Sidings 1 and 2, Streatham Hill Up Siding and Shed Siding (two stretches of one drawn line), Beckenham Junction's bay platform, Ashford International, Newhaven Marine, St Leonards Railway Engineering's shed, Coldham Lane Down Goods Loop, and all ten of Bedford's roads (Jowett Sidings, the Run Round Siding and the North sidings are on the WCML book's page). With all seven real books kept: 225 of 225 roads used by the May 27 SNGX XML found, 369 of 381 for Week 37 (9 of the rest are drawn on another page, listed beside the map).
* **Track map view - a unit at a place the XML gives no platform for** (West Worthing, Polegate, Newhaven Harbour) goes on the platform of the line its train runs in on; a place no map draws (Stewarts Lane Jn) is marked beside a neighbour its trains call at; a junction with no platform is placed by its own name (Highbury Vale Jn).
* **Track map view - more of the track joined**: Streatham Common to Streatham North Jn, Fratton to Hilsea, Ewell East to Epsom, Portsmouth Harbour and West Croydon to Waddon; the WCML book's dotted sidings and names written one word per line are read. Train legs following the drawn track: 9,591 -> 10,179; legs joined only by turning back: 316 -> 145. Kept maps are read again.

**3.42.49** - Faster checks and releases
* **For developers - quicker test runs, with no windows on the screen**: `python packaging/run_tests.py` runs the tests spread over the PC's cores and, on Windows, on a private desktop of their own, so the windows the tests open never appear or take the keyboard while you work (`--visible` shows them, `--serial` runs one at a time). The whole suite takes about 1.5 minutes instead of 6. Two track map window tests that counted on an idle PC now wait for what they check.
* **For developers - quicker releases**: when a branch build has already checked, built and smoke-tested a commit and `main` is moved on to that same commit, `main`'s run publishes that exe (after checking it against the build's checksums) instead of checking and building it all again. The test jobs run in parallel and package downloads are cached (still checked against their pinned hashes). A release came out about 21 minutes after a push; the second half of that is now about a minute.

**3.42.48** - Track map: trains run on and off the page; running lines from a VPT
* **Track map view - trains run to and from the page's edges**: with *Trains between stations* ticked, a train whose next stop is on another page is now drawn running from its platform along its line to the edge it leaves by (the page's *To Battersea Park, See 2*, or in the strip books the side its next page lies beyond), for up to two and a half minutes; one arriving runs in from the edge it comes by, and one passing over the page is drawn crossing it. Victoria's page went from one train moving all day to up to five at once.
* **Track map view - Running lines (VPT)...** (beside *Other operators' files*): choose a VPT of the same timetable as the XML (a GTR VPT) and the XML's trains take its timing points, platforms and line codes, so they keep to the lines they are booked on. Checked with the May 27 XML: all 2,421 trains matched; at Clapham Junction trains on a line other than booked fell from 1,134 to 185 of 2,481 positions, at Three Bridges from 59 to 1.
* **Track map view - more of the track joined**: junctions are placed by their own labels (on the line a train is booked on), platform boxes drawn with an arrowhead after them are no longer taken for lines, lines broken where others cross them or through a tunnel are run across, and the EM book's black dash-dot lines are read as running lines. Train legs following the drawn track: 8,510 -> 9,591.
* **Track map view - places found**: Bedford North Sidings (the EMU Stabling Siding, on the next page), St Albans Centre Sidings, Lewisham platform 4, and Three Bridges Tilgate Sidings' badge on its own sidings. With all seven real books kept: 214 of 225 roads used by the May 27 SNGX XML found, 354 of 381 for Week 37. Kept maps are offered for reading again (or use *Regenerate maps...*).

**3.42.47** - Track map: trains follow the drawn track; Havant, Brighton, Bowes Park, Cricklewood
* **Track map view - trains between stations follow the track far more often**: a timing point with no platform given (half of a VPT's) is now put on whichever of the station's platforms the train runs to and on from, not on the line nearest the station's name; a page drawn in strips is followed from one strip to the next by its connector letters (*A*, *B*); lines drawn broken where they cross others (Peckham Rye) are run across; a line drawn as a chain of strokes carries on through its last short one (Victoria's crossovers to the carriage sidings); and the wide coloured bands marking routes over the lines are no longer taken for lines. Checked with the GTR VPT on every Sussex, Kent and Wessex page: train legs following the drawn track 6,022 -> 8,441, with no way along it 4,488 -> 1,300.
* **Track map view - places found**: Havant platform 1 (its line drawn as grey bands between curves), Brighton Down Siding 1N, 1S and 2 (the Thameslink Top Yard: the Down Main Sidings No. 1 and No. 2 on Sussex 24, 1N and 1S the two ends of No. 1), Bowes Park R.R.L. (the reversing siding between the running lines), Cricklewood D (the Depot Exit Road) and Victoria C.H.S. (the carriage holding sidings, Pugshole: shown with London Victoria, so empty trains between them and platforms 15-19 run along the track instead of across the page). With all seven real books kept: 214 of 225 roads used by the May 27 SNGX XML found (was 213), 353 of 381 for Week 37 (was 350). Kept maps are offered for reading again (or use *Regenerate maps...*).

**3.42.46** - Track map: more sidings and loops found, fewer false links
* **Track map view - places found**: Eastbourne C.S. (the map's *UP CARRIAGE SIDING*, which the PDF writes in two pieces), Dorking Down Siding (the one siding at Dorking, unnamed on the map: the siding under its exit signal CBK27), Bowes Park platform 2 (*Platform* over *2* inside the island) and Southampton's Up Goods Loop and Down Goods Loop (drawn in pale red west of Southampton Central). A *Track map names* row may now say which station a location is at (*Up Goods Loop @ Southampton Central*), for a town with several stations.
* **Track map view - more of the maps read**: the Sussex and Kent books' few pages drawn with fewer lines (Dorking, Mitcham Junction, Canterbury West...) now keep their sidings, points and platforms; roads drawn in pale red (Ramsgate's carriage shed and reception roads, goods loops) are read as sidings; red platform boxes beside a line stay platforms. Kept maps are offered for reading again (or use *Regenerate maps...*).
* **Coverage report**: a siding is no longer said to be on another station's page because that page uses a generic word (*1 DOWN* for Brighton Down Siding 1) or another place's (*Distribution Centre* for St. Albans Centre Sidings). With all seven real books kept: 213 of 225 roads used by the May 27 SNGX XML found (was 209), 350 of 381 for Week 37 (was 345).

**3.42.45** - Track map: more sidings found by their other names
* **Track map view - siding names**: from a table of verified siding names, the ones the maps write are now found: Horsham Thameslink Sidings are the map's HORSHAM FIELD SIDINGS, Letchworth A/D Line roads 1 and 2 are the Letchworth Arrival / Departure Road, Reigate's road DPL (Down Passenger Loop) is platform 2, and Gillingham platform 3 is found (the map's *Gillingham (Carriage Servicing Depot)* had been taken for the station). In *Settings > Track map names*, a row can now name one road of a location (*REIGATE DPL*), and given a platform (*Plat 2*) that road is drawn on it. On the real files: 209 of 225 roads for the May 27 SNGX XML, 345 of 381 for the Week 37 XML.

**3.42.44** - Track map: the track joined up, so trains follow the lines
* **Track map view - trains follow the drawn track more often**: crossovers drawn in two curved halves, or ending just beside the lines they join, and tunnels drawn as dashes between their portals are now read as joining the lines, so trains between stations run along the track there instead of straight across. A signalling panel's name written on another station's page (*Three Bridges "T" Panel 6*, *Dorking "CBK"*) is no longer taken for that station, which had put trains on the wrong page. Kept maps are offered for reading again (or use *Regenerate maps...*).
* **Track map view - VPT running lines**: where a line is drawn twice over (a coloured band with the line on it), the line's name is now found, so a train from a VPT keeps to the line its line code books it on. Checked with a real VPT on the Sussex and Kent maps: 358 of 3,322 train legs now take the booked line, and the distance run on a line named otherwise fell by 21%.

**3.42.43** - Track map: the Wessex book, more places found, a fuller coverage report
* **Track map view - the Wessex book**: its running lines (drawn as thin filled bands in blue and grey) and its bays (long red lines) are now read, so Portsmouth & Southsea and Portsmouth Harbour are shown with every platform. Kept Wessex maps are offered for reading again (or use *Regenerate maps...*); the other books read as before.
* **Track map view - more places found**: Lewes platform 5 and Clapham Junction's islands (a book writing *P3 P4* or *Plat 4 Plat 5* as one label: the first platform is the track above), Crystal Palace's signal VC167 (written *167* on the map), Littlehampton Wash Road (*Carriage / washing* over two lines) and Orpington Down Sidings (*SIDING 1* to *SIDING 4*). A book's overview map or index page is never taken for the page of a place.
* **Coverage report**: checks every page the map view does (Three Bridges was reported as 5 of 8; its own page shows all of them), and names the other page that shows a road the best page does not (*Cambridge Carriage Sidings (on Page 47 - CAMBRIDGE SIDINGS)*), with a count of those in the status line and the saved workbook. With all seven real books kept: 208 of 225 roads used by the May 27 SNGX XML are on the best page (was 197), and 338 of 381 for the Week 37 XML (was 325).

**3.42.42** - Track map: other operators' trains, one view of Victoria, more accurate maps
* **Track map view - other operators**: *Other operators' files...* (beside *Add PDFs...*) draws other operators' trains on the map too, from their Attune XML, VPT, Network Rail CIF or Attune F3 print. They are drawn while they run over the page and while they stand at a stop, labelled with the operator code and headcode, in a colour of their own for each operator (added to the key) when *Operator colours* is ticked, else grey. *Show > Other operators* hides or shows them; the files are remembered.
* **Track map view - one view of each place**: London Victoria and London Victoria (C) are now one place, so units on platforms 1-8 and 9-19 are drawn on the same diagram (whichever side is picked, or a train followed there). Where no one page shows every platform and road the XML uses at a place but two or three pages do together, they are joined into one view at the top of the Page box, lined up by the names and codes both pages write and only where their tracks then lie on each other. Pages that cannot be lined up are never joined; the page showing most roads is shown, as before.
* **Track map view - more accurate maps**: lines are named from the names the map writes beside them (UP FAST, DOWN BRIGHTON SLOW), trains never turn back through a set of points between stations, and a train from a VPT keeps to the line its line code books it on (the Attune XML has no running lines, so its trains take the shortest way a train can run). Horsham's carriage sidings and Down Branch Sidings are now found, and Streatham Hill's Up Sidings are drawn on the roads the map numbers (they were one road out). On the real Sussex and Kent books: 190 of 225 roads used by the May 27 SNGX XML are on the maps (was 187), and 239 of 381 for the Week 37 XML (was 236). Kept maps are offered for reading again (or use *Regenerate maps...*).

**3.42.41** - Track map: every train moving, Real time as a speed, regenerating maps
* **Track map view - trains between stations**: with *Trains between stations* ticked, every train running over the page is now drawn on its way between stations, not only a train you follow or compare. A followed train keeps its highlight colour. The Attune XML has no running lines, so a train takes the shortest drawn way between its timing points.
* **Track map view - time bar**: *Real time* is now the first choice in the speed list beside **Play**, instead of a tick-box of its own. Choose it and press **Play** to play the map a second of the day each second from the time shown; **Pause** stops it, and picking another speed while it plays carries on at that speed. Following a train from the Live View with its *Real time* ticked starts the map in Real time, as before.
* **Track map view - day**: *(busiest)* is gone. The map opens on today, or on the next day the XML has unit diagrams for when it has none today (an XML exported without its Saturday diagrams, say). A day you pick, or a followed train's day, is kept.
* **Track map view - Regenerate maps...**: reads every kept track map again from its PDF (after an update, or if a map looks wrong) with a progress bar, and reads the XMLs afresh too. A map whose PDF has moved is kept and named so you can drop it again. Older maps read again when the window opens show the same progress bar.
* **Track map view - stations with no platform given**: a unit at a station the XML gives no platform for (Uckfield) is now shown where that is clear: on its one platform, or on the line beside its name.
* **Sliders**: the time sliders have an accent-coloured grip in every mode (in dark mode it was nearly invisible), and a click on the bar moves straight there instead of creeping a second at a time.
* **Section 4 check**: a train that calls at one end of a section, goes elsewhere and comes back is judged on its run between the ends, and an LTP train replaced on the period's days and dates by its STP version is no longer reported. On the two real XMLs checked, the clashes reported were the same as before (618 and 2,262).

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
  * dependency audit: `pip install --require-hashes -r packaging/audit-requirements.txt`, then `pip-audit --strict --disable-pip --require-hashes -r packaging/build-requirements.txt`.
* **CI** (`.github/workflows/build-windows.yml`) runs separate jobs: **lint** and **typecheck** (Ubuntu), **test** with coverage (Windows, Python 3.14.6; `coverage.xml` is attached to the run), **audit** and **lowest** (the tests again with the oldest package versions `requirements.txt` allows); only when all five pass does **build** make the exe, run the smoke tests, make the SBOM and checksums and release; then **promote** merges into `main`. When promote fast-forwards `main` to the commit the branch build tested (the usual case), `main`'s own run does not check and build it again: its **reuse** job finds that branch run and **release-reused** publishes the exe it built and smoke-tested, after checking the files against its checksums. A merge commit, or a push no branch built, runs every job in full. pip's downloads are cached between runs (every file is still checked against its pinned hash), and the build job's cache keeps the PyInstaller compiled with its own bootloader until its pin changes. `.github/workflows/codeql.yml` runs **CodeQL** static analysis (security queries) on pushes to `main`, pull requests and weekly; results are under the repository's *Security* tab.
* The Windows exe is built by `.github/workflows/build-windows.yml` on every push, using PyInstaller and `packaging/TrainPlanningTools.spec`. The spec explains what is left out to keep the exe small. To build it locally on Windows, run `build_windows.bat` (needs Python 3.14 installed for the current user): it makes a clean virtual environment with the pinned packages, runs lint, type-check, the tests with coverage, builds the exe, runs smoke tests of the built exe (every subcommand and major mode: CWN comparisons, stats packs and unit / capacity reports, station books, timetable and train print checks, Section 4 and TPR comparisons, the Section 4 check, VPT comparison, berthing charts, day variants in order and `selftest`) and makes and checks the SBOM. It runs the same list of smoke tests as the CI build (every subcommand and major mode, including `selftest`). A new subcommand or mode needs a smoke test in both.
* **Release files and verification.** Each release has `TrainPlanningTools.exe`, `TrainPlanningTools-portable.zip`, **`TrainPlanningTools.cdx.json`** (a CycloneDX 1.6 SBOM made by `packaging/make_sbom.py`: the app, Python, every runtime package pinned in the `# the app` section of `build-requirements.txt`, with `pkg:pypi` purls, and the native parts bundled with them: Tcl/Tk, tkdnd, PDFium and the PyInstaller bootloader; `packaging/check_sbom.py` fails the build if any pin is missing or differs, and `tests/test_release.py` checks the same) and **`SHA256SUMS.txt`** (SHA-256 of the exe, zip and SBOM; check one with `Get-FileHash TrainPlanningTools.exe`). Where the repository's plan supports it, a **build provenance attestation** is made for the exe, zip and SBOM (`gh attestation verify TrainPlanningTools.exe --repo OWNER/REPO`); where it does not, that step is skipped with a warning. Nothing from the data folder, settings, tokens or planning files is packaged: the spec bundles only the app's own assets under `rstools/`, and `tests/test_release.py` fails if any other kind of file (XML, workbooks, Word, PDF, VPT, logs) appears there.
* **Automatic merge to main and release.** Every push builds the portable exe (lint, type-check, tests, exe, smoke tests; the exe and zip are attached to the run as an artifact). When any branch other than `main` builds green, the workflow's `promote` job merges it into `main` (a fast-forward, or a merge commit if `main` has moved on, which is linted, type-checked and tested before it is pushed; a conflict, a failing check or a version lower than `main`'s stops it with a message and leaves `main` unchanged). If `main` moves while the checks run (another branch merged first), the merge is checked again on the new `main`, so branches that pass at the same time are all merged in turn; the push is refused unless `main` is still the commit that was checked. The token that pushes is given only to that push step, never to the install and tests of the merged code. This is the same for a branch pushed from any account; Dependabot branches are built and tested but not merged, then builds `main` and, for a new version, publishes the portable exe and zip as a GitHub release `vX.Y.Z`. A version is released once: bump `__version__` in `cwn_compare/__init__.py` for a new release.
  * It needs **Settings > Actions > General > Workflow permissions** to allow GitHub Actions to write to the repository (*Read and write permissions*), and **no branch protection rule on `main`** that blocks pushes (or a rule that lets GitHub Actions bypass it).
  * GitHub's own token cannot change files in `.github/workflows`, so a change to the workflow itself must be merged by hand (a pull request) once. To lift that limit and have the push to `main` start the build by itself, add a repository secret **`AUTO_MERGE_TOKEN`**: a fine-grained personal access token for this repository with *Contents* and *Workflows* read and write.
* Real CWN workbooks, TRENT prints and XML exports are git-ignored, so they are never committed.
