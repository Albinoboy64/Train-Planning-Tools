<img src="packaging/logo.png" alt="Train Planning Tools logo" width="96" align="right">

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

Your option choices, theme, recent files, rule sets, fleet data and the error log are kept in a **TrainPlanningTools-data** folder beside the exe, so the app is portable: move or copy the exe and that folder together. If the exe's folder cannot be written to, they are kept in `%LOCALAPPDATA%\TrainPlanningTools` instead (nothing is written to the registry). The first time the data folder is made, settings already saved in `%LOCALAPPDATA%` are copied into it. *Settings > Open settings folder* shows where they are. Recent-file lists show each file's name (with its folder where two share a name); *Settings > General > Show full paths in recent files* shows the whole path instead. A file that has been moved, renamed or deleted is listed in red with that note, and hovering over a file shows its full path beside the list. Help tips never open over a drop-down list. Press **F5** or **Ctrl+Enter** to run the current tab. *Settings > Theme* switches between *Follow Windows*, *Light*, *Dark* and *High contrast*.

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

| Step | What to do |
|---|---|
| Task | Choose the task from the **Task** list at the top. The list has a heading for each group - **CWNs and platform workings**, **Berthing charts**, **Station books** - and the tasks in the order the work goes. Only what the chosen task needs is shown below. |
| 1. Input | **Compare two CWNs or platform workings**, **Add a new round to an earlier comparison** or **Compare two folders of CWNs or workings (batch)**, then the **Original CWN** and the **Updated CWN** (in the same section), either with *Browse* or by **dragging and dropping** the files onto this section. If you drop both files at once, the older file becomes the original. Use *Swap* if they end up the wrong way round. In "add a new round" mode, the first file is a comparison CWN that this app made earlier. The same **Input** section holds the one-file tools: **Put each train's day variants in order (one CWN)** ([see below](#putting-day-variants-in-order)) and the **Station Working Book** ([see below](#station-working-book-tracs-rs-layout)), with their own box and drop area. |
| 2. Output | **Full CWN with changes highlighted and noted** (previous values struck through, change notes and cancelled trains put back, as set under *3. Changes to include*), **Full CWN with new or changed items highlighted only** (the updated CWN as it is, with anything new or changed highlighted and no original versions: no previous values, notes or cancelled trains, which are still in the change report), or **ACWN** (amended trains only, with unchanged trains and unchanged tabs removed). Pick the highlight colour, the output folder (blank: Downloads) and the output name. If you leave the name blank, today's date and the two CWN names are used, e.g. `19-11-2026 Proof 1 vs Proof 2`. *Keep links between tabs* keeps the clickable headcode links; it's off by default because they make the file much slower to open in Excel. |
| 3. Changes to include | For each change type, choose whether it is **shown in the CWN**, whether the **previous value / note** is shown, and whether it is **included in the report** |
| 4. Run | Press **Compare** (or *Compare folders* / *Add round*), then use *Open output*, *Open report* or *Open folder* |

Supported input formats are `.xlsx`, `.xlsm`, `.xls`, `.xlsb`, `.xltx` and `.xltm`. The output is always `.xlsx`.

### How trains are compared

The comparison is **train to train, not row to row**:

* Each location tab is split into train entries. An entry is the headcode row plus its coupled-unit rows and note rows, such as `(via Redhill)`.
* Entries are matched by **headcode (and days run) within the same location tab**. A train that has moved to a different line, or a tab that has moved position in the workbook, is **not** treated as a change.
* **Day splits are not treated as new or changed trains.** For example, an SX train might become FSX and FO entries. Each new part is compared with the original train, ignoring the days code, and only real differences, such as a different time or platform on the FO part, are highlighted. Merges work the same way, for example FSX + FO becoming SX.
* Unit diagram numbers (DIAG) are only used to line up coupled units. Diagram changes are not checked or highlighted.
* Values are normalised before they are compared. Fonts, bold, italics, fills, spacing, case, the bracket markers on coupled units, and `5.10` vs `05.10` are all ignored, so **formatting-only edits are not reported**.

### Change types

| Change type | Detected when | Shown in the CWN as |
|---|---|---|
| Cancelled train | The headcode no longer appears anywhere in the updated CWN | The train is re-inserted **struck through and highlighted**. You can switch this off to remove it entirely. |
| New train | The headcode was not in the original CWN | The whole train entry is highlighted |
| Time change | TIME, inward departure or INWARDS time changed | The new time is highlighted, with the old time **struck through above it** |
| Location change | Destination, FROM, start/call/pass (LOC) changed, or the train was added to / removed from a location tab | New value highlighted, old value struck through. A train removed from a tab is re-inserted struck through. |
| Platform change | PL changed | New platform highlighted, old platform struck through above |
| Stock / unit change | Unit type changed, or a unit was added or removed | New value highlighted, old value struck through. Removed units are shown struck through. |
| Inbound / outbound working change | An inbound service now forms a different outbound service, or vice versa | Both affected trains are highlighted, and a note is added, e.g. *"Amended: previously formed from 1W08BT"* or *"Amended: inbound 5C02BT previously formed 2C02BT"* |
| Berthing / next-day working change | AM/PM berth changed, or a next-day working or berth line really changed (berth road or next time). Re-ordered lines and day-of-week-only differences are ignored. | New value highlighted, old value struck through |
| Days run change | DAYS changed | If nothing else about the train changed, only the days cell is highlighted, with no old value. Otherwise the new value is highlighted with the old value struck through above it. |
| Notes / routing change | A note row was added or removed | Added notes are highlighted. Removed notes are shown struck through. |

Old values are written **in the same cell**: the previous value is struck through on the line above the new one, in the cell's own font, so it reads like the rest of the sheet. The row height is increased to fit, and a column is only widened if a value would otherwise wrap. Times are always shown as `HH.MM`, or `HH+MM` for ECS moves.

For each type you can:

* **Show in CWN.** Untick to strip that change type out of the CWN entirely. For cancelled trains, unticking removes them from the CWN instead of showing them struck through.
* **Show previous value / note.** Untick to only highlight the new data. No previous values, struck-through rows or notes are added. The *Highlight only* button unticks this for every type.
* **Notes** explaining a change (e.g. *Amended: previously formed from 1W08BT*) go in a **Change notes** column just to the right of the CWN, on the row of the change they explain.
* Only cells that hold text are coloured. A new or re-inserted train is not coloured across its empty cells.
* **Include in report.** Untick to strip that change type out of the report entirely.

### Comparing two folders of CWNs (batch)

Choose **Compare two folders of CWNs or workings (batch)** under *Task* (or drop two folders on the tab), then choose the folder of original CWNs and the folder of updated CWNs.
* Each updated CWN is paired with its original: the same file name first, then the same name ignoring proof, draft and version numbers (*Proof 2*, *v1.2*, *V1_2*, *D12*), dates (*14-12-2026*, *14_12_2026*, a *260918_* stamp) and words such as *final* or *CWN*, then the clearly most similar name. Underscores and hyphens count as spaces, so `260918_-_GTRTLGN_Dec26_D12_Draft_CWN_-_SX` pairs with `261002_-_GTRTLGN_Dec26_D13_Draft_CWN_-_SX`. The pairs found are shown under the folders, and you confirm the list before it starts. Files that can't be paired are listed and left out.
* Every pair gets the same options (output type, colour, report, change types) and its own comparison CWN and change report, named as usual.
* Several pairs are compared at once, one per CPU core with one core left free for the window, and only as many as fit in free memory. One file that can't be read doesn't stop the others; it is shown in the log.
* The day tickboxes are not used for folders: every day is checked.

### Checking only some days of the week

Under *2. Output*, **Days to check** lists Mon-Sun. Once both CWNs are chosen, the app reads which days they cover and greys out the others. Untick days to check and output only the trains running on the ticked days. For example, tick only *Fri* to get just the Friday trains from a Monday-Friday CWN.
* A train's days come from its DAYS cell: blank = every day the CWN covers, `MO` / `FO` / `ThFO` = those days only, `MX` / `FSX` = the CWN's days except those. The days a CWN covers come from its wording (e.g. *Mondays to Fridays* on the cover or above the headings), its file name (`SX`, `SO`, `Su`...) and the DAYS codes used. If none of these say, the note under the tickboxes says the days were judged from the DAYS codes.
* The comparison CWN then holds only those trains, the change report says which days were checked, and the default name ends with the days, e.g. `... (Fri)`.
* A train that still runs on other days but no longer on a chosen day is reported as a **Days** change ("No longer runs on the chosen day(s)"), never as cancelled.
* Every day is ticked again whenever new files are chosen, so a day filter is never left on by accident.

### Putting day variants in order

A multi-day CWN often lists the day variants of the same train (for example 1A23 MO, 1A23 TWThO and 1A23 FO) in no particular order. Choose **Put each train's day variants in order (one CWN)**, choose the CWN (or drop it on the Input box) and press **Put variants in order**. A copy is saved, e.g. `Proof 2 (variants in day order).xlsx`; the CWN itself is not touched.
* **By first day run** (default): the first day each variant runs decides its place, whatever the departure times: an MO or MWO variant first, then TO, then WO, ThFO, FO, then SO and Su. Variants are put in order even when they run hours apart or either side of midnight.
* **By departure time**: the earliest-departing variant first (an FO train at 05.30 before an MO train at 06.10), then day order for variants at the same time.
* **Merge variants that are the same apart from their days** (optional), tab by tab: on each tab, two or more variants of a train with the same times, platforms, destination, activity, units, inward working and notes on that tab become one, with the days of both in its DAYS cell (MO and FO become *MFO*; MTWThO and FO in a weekday CWN become one with no days code, like any every-day train). The DAYS column is widened when a merged code needs more room. **AM / PM berths never keep variants apart**: they say where the unit starts and ends its day, not anything about this location. Where they differ, the cell shows the berth used on most days followed by a teal **▾**; click the cell to see every day's berth (Excel shows a small box listing e.g. *MTWThO: THBDTGS* and *FO: EBOUSID*, and a drop-down with the same list). The log lists each variant that was kept apart and the first thing that differs on that tab (e.g. *2C02BT (TO) kept apart from 2C02BT (MO) (platform: 7 vs 8)*). The rows of the variants merged away are removed, the rows below move up, and links to them lead to the merged variant. The copy is named e.g. `Proof 2 (variants in day order, merged).xlsx`. Three further options widen what may differ:
  * **Also when only the diagram numbers differ**: the DIAG cell shows the diagram used on most days with a **▾**; click it to see each day's diagram (e.g. *WSX: 549*, *WO: 549A*). A diagram used by one variant keeps that variant's own code.
  * **Also when they berth for the same next working**: variants whose berth lines lead to the same train next day (e.g. *Berth HE317 05.17TO* on MO, *...05.17WO* on TO, *...05.17ThO* on WO, *...05.17FO* on ThO) become one, and the berth line's day code covers them all: *Berth HE317 05.17TWThFO*. A variant berthing for a different next working (another time or train, e.g. *Berth HE317 04.49SO* on FO) stays separate.
  * **... also when that next working's diagram number differs**: berthing for the same next working on a different diagram (HE317 one day, HE318 another) still merges; the berth line shows the diagram for most days with a **▾** (*Berth HE317 ▾ 05.17TWThFO*), and clicking it lists each one with its next-day days.
* On the command line the three extra options only refine `--merge`, so `--merge-diagrams` and `--merge-berths` need `--merge`, and `--merge-berth-diagrams` needs `--merge-berths`; a flag that would be ignored stops the run with a message, before the CWN is read.
* Only the variants of the same train swap places, within the rows they already used, so every other train stays exactly where it was. Rows move whole: values, formatting, row heights, notes and coupled-unit rows. Links from other tabs are re-pointed to the rows' new positions. Nothing else is changed or removed.
* A tab with merged cells or formulas among its trains is left as it was (moving rows could break them), and the log says so.
* **A comparison CWN made by this app can be put in order too.** Its highlights, struck-through previous values and change notes move with their rows; variants merge only if their changes are shown exactly the same way, so no highlighted change is hidden. The comparison data inside it is kept, so it can still have rounds added (a new round is laid out like its updated CWN, so put that in order again afterwards).
* Put the variants in order before comparing if you want the comparison CWN to follow the same order.
* The ▾ marker is ignored when a tidied CWN is read again (compared, or put in order again).
* **Diagram numbers (DIAG, AM and PM cells) are not links** in the copy: clicking one stays on the cell, so its each-day values (the ▾ box) can be read. Tab links on headcodes are kept and follow their rows.

### Station Working Book (TRACS-RS layout)

Choose **Create a station working book from an Attune XML (TRACS-RS layout)** then the Attune XML (in the Input box, or drop it there; an Attune XML with the unit diagrams is preferred, a VPT export also works but gives no stock), the **station**, and optionally:
* **Platforms**, e.g. `10-15` for the London Bridge low level book, or `1, 2, 4A`.
* **Operator**: **TLGN** (Thameslink and Great Northern), **SNGX** (Southern and Gatwick Express) or **All GTR**. It decides which of GTR's trains the book has and its page header, file name and sheet names (e.g. *GTR(SNGX) Dec26 Station Working Book - Brighton (Southern and Gatwick Express services only)*). Each train's operator comes from the depot of the unit diagrams that work it (SNGX: BI, SU, SL; TLGN: HE, TB). Trains worked by neither operator's diagrams are only in an *All GTR* book; the run's messages list any left out. Command line: `--book-operator TLGN|SNGX|GTR` (default TLGN).
* **Timetable** for the page header and file name, e.g. *Dec23* (filled in from the XML), and **Services** for the header (blank: the operator's, e.g. *Thameslink and Great Northern services only*).
* **Sheet name**, e.g. *London Bridge LL* (default: the station and the operator in brackets, e.g. *London Kings Cross (TLGN)*), and which **sheets**: SX, SO, Su.
* **Other operators** (optional): one or more files from other operators - an **Attune XML** (preferred: it has the unit diagrams, so it gives the stock), an Attune **VPT** export (`.vpt`), a Network Rail **CIF** schedule file (`.cif`, as TPS exports them) or an Attune **Single Train Report (F3) print** (PDF or Word). A VPT, CIF or print has no unit diagrams, so its trains show working times and a blank stock; a print names each train's own operator (e.g. *SN* from *Greater Thameslink Railway (Southern)*). Drop `.vpt` files (or prints, while the Station book task is chosen) to add them. Their trains calling at the station are merged into the book, each marked with its operator under the stock (e.g. `[XC]`); a train or diagram ID the book already has is renamed *ID/OPERATOR*. The files must cover the same dates. Command line: `--merge OTHER.xml|.vpt|.cif|F3.pdf [...]`.
* **Other operators shown**: tick which of the operators found in those files are shown (all by default; one ticked off stays off for files added later). Command line: `--other-operators XC,SE` (needs `--merge`).
* **Several stations** at once: pick a station (and any platforms) and press **Add to list**, or type them separated by `;` with platforms in brackets, e.g. `London Kings Cross; London Bridge [10-15]; Cambridge`. Each station gets its own book (named after the station), made on several CPU cores at once; a station that cannot be found is reported and the others are still made. Command line: `--station "London Kings Cross; Cambridge"`.

The book has the TRACS-RS layout: one row per train leaving the station, in departure order **by stock day** (as in the CWN): each day starts with the first train of that day's unit diagrams, and a train worked after midnight by the previous day's diagram is at the end of that previous day, not the start of the next. Trains with no unit diagram stay on the day they run. It uses Calibri 13, the blue heading row repeated on each page, row heights fitted to the text, the page header and *page/pages* footer:

| Column | What it shows |
|---|---|
| Train ID / Origin Time / Station of Origin / Arrival Time | The train(s) the units arrive on (in their order in the departing train, front first), *Berth* when a unit starts the day in the platform, and *RP* / *FP* when the departing train is the rear / front portion of a train that divides here. For a train calling here, its own origin and arrival. |
| Train ID (Stock) | The departing headcode and one line per unit, front first, e.g. `(387/1)` |
| Origin Time, Origin, Destination | Of the departing train |
| Departure Time (Platform) | e.g. `05 02 (9)` |
| Calling points | Every later passenger stop with its public arrival time, the destination in capitals; *Empty to ...* for empty stock; *The train divides at Purley / The front 5 coaches call at: ... / The rear 5 coaches call at: ...*; and *Runs Monday and Friday only* (etc.) where a row is not the same on every day of the sheet. |

Passenger trains (classes 1, 2 and 9) show public times as `HH MM`; other trains show working times as `HH+MM`. Checked against the TRACS-RS London Bridge 10-15 book from the same timetable: every train's inward working, attaching and dividing trains, stock, berthing and *RP* / *FP* portions came out in the same form; the differences were from the example being an earlier version of that timetable (a minute here, a platform there) and TRACS-RS's own location names (see below).

**The best input data.** One **Attune diagram XML export of the timetable, including the unit diagrams for every day the book covers** (Monday to Sunday for SX, SO and Su sheets). It holds everything the book needs: every train's times, public times, platforms and stops, and the unit diagrams - which units work each train (front to rear), the train each unit arrives on, where trains attach and divide, and where units stable. Export it from the same plan as the book, with **all operators' trains** you want shown (e.g. EMR at Bedford). The app warns if a day's unit diagrams are missing (the stock and inward workings are blank on those days). Seats and coach counts (for *the front 5 coaches*) come from the fleet data. Locations are named as in the XML; TRACS-RS uses its own location names (e.g. *Selhurst TRSMD* where Attune has *Selhurst T&R.S.M.D*, and sometimes a TIPLOC such as *STWTBS*), so names can differ slightly from older books.

Command line: `stationbook --xml PLAN.xml --station "London Kings Cross" [--platforms 10-15] [--book-operator TLGN|SNGX|GTR] [--operator "title text"] [--timetable Dec23] [--services "..."] [--label "..."] [--sheets SX,SO,Su] [--merge OTHER.xml|.vpt|.cif|F3.pdf ...] [--other-operators XC,SE]`.

### Berthing charts

Under *Berthing charts* on the Stock Tools tab (drop XMLs and charts on that box):

* **Create a berthing chart from an Attune XML**: where every unit berths each night at the outberth platforms and sidings. Choose the **Attune XML** (an export with every day's unit diagrams). The chart is laid out in the app's **built-in layout** (taken from the SNGX Dec 26 Proof 2 chart: 26 sheets, 131 berths, with each sheet's siding locations, capacities and notes); or choose an earlier chart under **Layout from chart (optional)** to follow that one instead. Its sheets, berths, capacities and notes are kept, the units come from the XML, and the old formulas, counting rows (*Start1* ... *Finish1*, *\*4 377\** rows) and damaged formatting are left out. *Issue on cover* (e.g. *Proof 1*) goes on the cover with the XML's dates. A new chart starts without highlights.
  * **The cover**: the title is the timetable the XML is for, from its start date (*December 2026 Berthing Chart*, *May 2027 Berthing Chart*), and the line under it is the issue: pick *Proof 1* ... *Proof 6* or *Final* from *Issue on cover*, type your own, or leave it blank for none (the built-in layout's own *Proof 2* is never copied onto a new chart). *Add a round of changes* keeps the chart's issue unless you choose another.
  * **Chart for: SNGX or TLGN.** *SNGX* uses the built-in layout (or a chart you choose). *TLGN* has no built-in layout: the chart gets a sheet for every place Thameslink / Great Northern units berth overnight in the XML, except depots (as the depot list and depot names say), with a berth for each platform or siding road the XML uses there, only TLGN units on it (the TLGN types in the fleet data), and a TLGN cover listing its own unit types.
  * **Other operators (optional)**: their Attune XML, VPT or Network Rail CIF files (use *Browse* to add several). Their units are put on the chart in **grey** wherever they berth at a location the chart has. An Attune XML with unit diagrams and next-day workings is followed like the chart's own XML (with its unit types). Any other file is **matched by place**: a train ending at a location forms the next train starting there (from the same platform or road where both say), and a pair that runs into another day is a stay; with **no unit type known, the headcodes are shown in its place** (*1X50 2300* ... *1X51 0600*). A round of changes uses the same files on both sides, so only the chart's own trains are compared. *Include other operators' trains* turns them off without emptying the box. Command line: `--others FILE ...`.
  * **Choose locations...**: untick a sheet to leave it off the chart, or press *Find berthing locations in the XML* to list every place units berth overnight, with how many stays, and tick one to add it (a TLGN chart lists them all ticked, depots unticked). A location can also be typed by name or TIPLOC. An added location gets its own sheet, laid out from the XML like a TLGN sheet, with a *TIPLOC* line at the top so later rounds of changes find it again. The choice is kept for each of SNGX and TLGN; the line under the button says how many are left out and added.
* **Layout**: the siding names and capacities are shaded light blue as on the original charts, and notes about the sidings (*NO ATTACH /DETACH Allowed*, *CE*, *4 car MAX*) are in **red bold**; long notes get a full-width row under their siding location. Every berth's box on a sheet is the same height (enough for the fullest berth on that sheet) and every day column the same width, whether or not stock is there. A darker line separates the nights and a thin one each night's FINISH and START, and a **dark blue line** separates the siding locations on a sheet (e.g. Brighton's platforms and Wall Siding; Three Bridges' Back Road, Up Horsham Siding, Up Siding North and Tilgate).
* **Show unit counts for each siding location** (option): under each siding location, the number of units of each type (e.g. *4 377*, *4 387*, *12 700*) every night's FINISH and START, and a **Cars** row against the location's capacity, filled red where there are more cars than it holds.
* **Location notes**: **Show location notes on the chart** (on by default) puts each location's notes on the chart; untick it (or `--no-notes`) to leave every note off. **Settings > Berthing notes** (or *Edit notes...*) changes them for a timetable: choose the **timetable** (the current one and the next five, e.g. *May 26*, *Dec 26*, *May 27* ...) and the **location** (every berth of the built-in layout), then edit the note beside its name (shown where the berth has no capacity) and its notes, one per line (*A | B* for the two columns; a long note goes across the day columns). *Remove notes* leaves that berth without notes for the timetable, *Back to built-in* uses the layout's own again and *Copy from previous timetable* starts from the timetable before. Every chart made for that timetable (from the XML's start date) uses them; a berth not changed keeps its notes. They are kept in `berth_notes.json` in the settings folder.
* **STP charts**: attach the **STP XML** as well. Each day's STP diagrams replace the LTP ones, and STP trains are shown **in bold on a lavender fill**.
* **Create a blank berthing chart**: a chart with no units, to fill in by hand. *SNGX* has every sheet, berth, capacity and note of the built-in layout (or of a chart chosen under *Layout from chart*) and the cover with all its notes; *TLGN* has a sheet for every place TLGN units berth overnight in an **Attune XML** if you choose one (not depots), or with no XML only the locations you add. **Choose locations...** leaves sheets off and adds any location by name or TIPLOC (found in the XML, else in the app's location list); an added location's berths come from the XML, else from the berth list (*Settings > Berthing locations*), else one berth with no road given. The cover's title and dates come from the XML; with no XML, type the timetable under *Timetable on cover* (*May 2027* gives *May 2027 Berthing Chart*) and the built-in chart's own issue and dates are left off. Saved as `Blank Berthing Chart <timetable> <issue>.xlsx` (`TLGN Blank Berthing Chart ...` for TLGN). Command line: `berthing --blank [--operator SNGX|TLGN] [--xml PLAN.xml] [--layout CHART.xlsx] [--leave-out SHEET ...] [--add LOCATION ...] [--issue "Proof 1"] [--timetable "May 2027"] [--from YYYY-MM-DD --to YYYY-MM-DD]` (`--timetable`, `--from` and `--to` only without `--xml`).
* **Add a round of changes to a berthing chart**: the chart, the **original XML** it was made from and the **updated XML** (for an STP chart, the LTP and STP XMLs separated by `;`). The chart is remade from the updated XML, every cell that differs is filled in the chosen colour, earlier highlights are kept, and a change report lists each change. The cover's *Updates highlighted in ...* line follows the colour.
* **Compare two berthing charts**: every unit or time in the newer chart that differs from the older one is highlighted, with a change report. Spacing slips (`(4 387) 00 45`), the old `L` marker and `12700` / `12 700` are not differences.

Each row is one unit's stay: its arrival in the night's **FINISH** column and its departure in the next **START** column (`02+02` an empty move, `0500` a passenger train), **Berth** on any day it stays put, and **RP** when it leaves as the rear portion of another train, attached to by a unit that moved onto it that day. Coupled units sit on consecutive rows in brackets, front first, with the time on the first row; the latest arrival is at the top. 387/2 (Gatwick Express) are in red, 387/3 (Southern) in green, and Thameslink 700s end `TLK`. The depot sheet (Lovers Walk) lists each unit type's arrivals and departures in time order.

**Berthing locations** (*Settings > Berthing locations*, or *Berthing locations...* on the main screen) are the sheets and berths each chart starts from, shown as rows of *Sheet / Berth / Capacity / TIPLOC / Codes*. *SNGX* starts from the app's built-in layout; change rows and *Save* to keep your own (*Back to default* returns to the built-in one). *TLGN* has no built-in set: press **Make from XML...**, choose a TLGN Attune XML, and every place TLGN units berth overnight (not depots) is listed with a berth for each platform or road used, the locations of one station or siding together on one sheet (a *Location* each, as on SNGX's charts); add capacities, rename or remove rows, then *Save*. From then on every TLGN chart (and blank TLGN chart, even without an XML) uses that set, in the same layout as SNGX's, and *Choose locations...* leaves some out or adds others for one chart. Until a TLGN set is saved, each TLGN chart takes its locations from its own XML, as before. Notes for TLGN locations are edited the same way in *Settings > Berthing notes* (choose *TLGN*).

Which XML location each berth is comes from the **berth list** (*Open berth list in Excel* on the Berthing locations page): sheet, berth as written on the chart, TIPLOC and the platform or road codes Attune uses (e.g. Brighton *Plat 7* = BRGHTN 7 / 7F, Eastbourne *No 3 Siding* = EBOUSID S3). Units berthing on a platform or road the sheet has no berth for are listed at the bottom of that sheet, and everything that needs checking is on the chart's **Notes** sheet. Command line: `TrainPlanningTools.exe berthing --xml LTP.xml [STP.xml] [--layout CHART.xlsx] [--counts] [--issue "Proof 1"] [--operator SNGX|TLGN] [--leave-out SHEET ...] [--add LOCATION ...] [--no-notes]` (`--leave-out` takes sheet names or TIPLOCs, `--add` location names or TIPLOCs from the XML; `--layout` is for SNGX only). The built-in layout can be remade from a newer chart with `python -m rstools.berthing.layout CHART.xlsx` (for a new release).

### Platform workings

The platform workings sent to Victoria, London Bridge and Brighton (one workbook per station: a Cover and a tab for each day, with the Thameslink trains at London Bridge and Brighton) work in the same tasks as CWNs:

* **Compare two CWNs or platform workings**, **Compare two folders of CWNs or workings (batch)** and **Add a new round to an earlier comparison** read them by their headings (Train, Time, Ln, Plat, Destination, cars, Stock, Op, Time, From, Pos, Ln, Due, Train). Trains are matched by headcode within each day's tab. As well as the changes listed above, a change of **line** (Ln), **number of cars** or **operator** (Op) is reported, and so is each line of a day's **Berthing Arrangements** (Platform 14, NO 2 CARRIAGE SIDING ...), shown highlighted with the old text struck through. The cover's *Updates highlighted in ...* line names the colour of each round. *Days to check* picks day tabs. Supplement numbers (*Supp 1*, *Supplement No 2*) are ignored when folders are paired.
* **Add berthing arrangements to platform workings** makes the *Berthing Arrangements* section under each day, which the CWN export does not make. Choose the workings (and, optionally, the Attune XML); a copy is saved as `... (berthing added).xlsx`, and the file itself is not touched.
  * **Platforms**: every unit that berths at a platform (the *Berth BI151 05.50TO (3)* lines) is added up by platform and by the train it works next, e.g. *12 377 for 05 50 TO*. Platforms 15 and 15F are one platform; longest wait first. The next day's tab is checked: the train must leave that platform from *Berth* (if the berthed unit leaves as the rear portion it reads *for RP 06 20 TO*), and a unit berthed for more than a night is added from the tab it leaves on. Anything that does not match is in the log as *CHECK*.
  * **Sidings** (Victoria and Battersea Pier carriage sidings, Brighton Wall Siding): units stand there from when they arrive until a train takes them out, carried across the days of the week; each is matched to the first train that leaves the siding (*8 377 for 05+28 TO*), looking on to the days after if none leaves the next day. The working does not say which road (No 1 / No 2, Rec / 2) a unit is on: give the **Attune XML** and the road comes from it; without one, groups are put on the roads in order and the log says *check the road*.
  * **Wording** follows each station: Victoria writes Sunday as *SUN*, London Bridge adds *TLK* to 700s (*8 700 TLK for 09 10 SuO*) and joins two lines on a platform with *&*, Brighton leaves *TLK* out. Platforms and sidings with nothing on them say *EMPTY*.
  * If a tab already has a hand-made section, it is replaced and every line that differs is in the log (*DIFFERENT: Monday Platform 14: was ..., now ...*), so the hand-made lines can be checked.
  * **Other operators (optional)**: their units berthed at the platforms are in the arrangements too, with the operator code in place of the unit type (*SE for 05 40 TO*). Give their Attune XML, VPT or CIF; their trains are added to a copy of the workings in memory (as *Add other operators' trains* would add them) and the arrangements made from that, so the workings' own rows are not changed. A platform the station's layout does not have (e.g. Southeastern's at Victoria) is added at the end. *Include other operators' trains* turns them off without emptying the box.
  * Command line: `workings-berthing --workings WORKINGS.xlsx [--xml PLAN.xml ...] [--others FILE ...] [--out FOLDER] [--name NAME]`.
* **Add other operators' trains to a CWN or platform workings** saves a copy (`... (other operators added).xlsx`) with other operators' trains added from their **Attune XML, VPT or Network Rail CIF** files (*Other operators' files*: use *Browse* to add several, or drop them on the box). The existing rows keep their text and formatting; the new rows go in among them in time order, in **grey italics**:
  * **Which station**: each tab's station comes from its name or the title above its headings (*Victoria*, *London Victoria*, *BRGHTN*), matched to the location names in the files. A tab whose station is not found is left as it is and says so.
  * **Each train leaving the station** gets a row: headcode, time (public times for passenger trains, *HH+MM* working times for empty stock), platform, destination, and the **operator code as the stock** (and in *Op*). Where it came from: the same train if it runs through; else the train that ended there and formed it (the last one to arrive before it, from the same platform where both say: these files have no unit diagrams); or *Berth* if that train arrived the day before.
  * **A train ending there overnight** gets a berth row naming the train it forms next: *Berth 1T05 05.40TO*.
  * **Days**: on platform workings, each day tab gets that day's trains; on a CWN each train has its days in the *DAYS* column (*SO*, *MX*, *MTWThFO*).
  * Running it again adds nothing twice (a train already there with the same headcode and time is skipped). Command line: `other-trains --file CWN.xlsx --others OTHER.cif [OTHER.vpt ...] [--out FOLDER] [--name NAME]`.

### Add a new round to an earlier comparison

Every comparison CWN stores a hidden data sheet containing the clean data it was built from. To add a further round:

1. Choose **Add a new round to an earlier comparison**.
2. Select the earlier comparison CWN as the first file, and the latest CWN as the updated file.
3. Choose a **different colour** for the new amendments. The app picks one automatically if you leave the colour that was already used.

The new output contains the earlier amendments in their **original colour** and the latest amendments in the **new colour**. If a value changed in both rounds, both old values are shown struck through above the current value. The report has a *Round* column and a colour key. You can repeat this for as many rounds as you need.

The first file can be a full comparison CWN or an ACWN.

### Change report contents

* **Summary.** Run details, the colour key for each round, counts by category, and counts by location tab.
* **All Changes.** One line per change, filterable: Tab, Train, Category, Field, Was, Now, Details. *Details* only says what the other columns don't (e.g. *now formed from 1W10BT (previously formed from 1W08BT)*, or a cancelled train's time and destination). A *Round* column is added when the report covers more than one round.
* **Changes by Train.** Each affected train with its change types, tabs and details.
* **New and Cancelled Trains.** One list in time order, with a Status column.

## Stats Pack

### Input files

You need **two files from the same plan**:

| File | Where it comes from |
|---|---|
| **Attune XML** | The rolling stock diagram export (`diagramExchange`) from Attune. LTP, STP and draft diagrams can all be read; where a train has an STP version for a day it is used instead of the LTP one. |
| **TRENT diagram print** | The TRENT **VehicleLayout29** unit diagram print, saved as Word (`.docx`): TIPLOCs, full headcodes (e.g. `1F93BT`), LTP/STP, platforms and the miles of each service. It covers SNGX and TLGN diagrams. Several VL29 prints can go in **one box** (*Browse* lets you pick several; dropping several onto the box adds them all), e.g. the LTP print with a week's STP print; a diagram in two prints is read once. Other TRENT layouts (VehicleLayout23 - also the TLGN unit diagram print - 11 and 05) are refused with a message saying to use VehicleLayout29. |

> **The Attune XML must be exported from the same plan as the TRENT diagram print.** The TRENT print gives the diagrams, formations and mileage; the XML adds calling points, passes, public times and seconds. If the two don't match, the app warns you and lists the trains it could not find in the XML. A train leaving after midnight in a diagram is found under the next day in the XML, as Attune files it. **Unit reports** can be made from the TRENT print alone (leave the XML blank).

### Using the Stats Pack tab

| Step | What to do |
|---|---|
| Task | **Stats packs**: **Create a stats pack**, **Compare two plans** (an original and an updated XML + TRENT print), or **Compare two stats pack files**; **Reports**: **Unit reports**, **Capacity report**. Only what the task needs is shown below. |
| 1. Input | Choose the files with *Browse*, or **drag and drop** them onto the boxes or anywhere on the tab: each file goes to the right box by its type (`.xml`, `.docx`, `.xlsx`). Dropping two XMLs or two TRENT prints switches to *Compare two plans*, with the older file as the original; dropping two stats packs switches to *Compare two stats pack files*. |
| 2. Options | For unit and capacity reports: which reports, the period, and comparing two timetables |
| 3. Output | Where to save, the name and the format |
| 4. Days, operators and fleets | Tick the **diagram days** (MO, TO, WO, ThO, FO, SO, Su), the **operators** and the **fleets**. Days missing from the chosen TRENT print or XML are listed straight away. **SNGX** is diagrams from depots **BI, SU and SL**; **TLGN** is depots **HE and TB** (any other depot counts under the operator of its stock in the fleet data, or *Other*). Each operator has a row of its fleets (SNGX: 171/7, 171/8, 377/x, 387/2, 387/3; TLGN: 379/0, 387/1, 700/0, 700/1, 717/0); ticking an operator ticks its fleets. Fleets that aren't in the TRENT print are greyed out, and MAINT is unticked by default. |
| Output choices | Choose **one workbook with the totals for the ticked days, then every day's tabs** (`MO Fleet`, `MO Service Miles`...), **one workbook with the totals only**, or **a separate workbook for each day**. A single ticked day always gives a single-day pack laid out like the TRACS-RS one. Leave the name blank for `Stats pack for DEC26` (comparisons: `DEC26 vs MAY27`). |
| 5. Run | Press **Create stats pack** (or *Compare plans* / *Compare stats packs*), then *Open output* or *Open folder*. Your choices (mode, days, operators, fleets, output type and folder) are remembered for next time. |

If a ticked day isn't in the TRENT print or the XML, you're told which ones before the pack is written. Days missing from the TRENT print are left out. Problems reading either file (wrong TRENT layout, damaged XML, a file open elsewhere) are shown as a message, and anything unusual is listed as a warning in the log.

Values the app can't work out (for example a fleet with no capacity data, or an unknown coupled diagram) are shown as `???`, as TRACS-RS does, and carry through to the totals.

### Mileage for a period

**Create mileage for a period** (Stats Pack task) adds up the stats pack's mileage tabs over **the whole timetable**, **one month** (picked from the months the TRENT print's diagrams run in, or typed, e.g. *January 2027*; a month the timetable starts or ends in is cut to the timetable's dates) or **any dates** (*From* ... *to*, DD/MM/YYYY). Each date counts the diagrams that run on it: those for its day of the week whose dates in the TRENT print cover it, with an **STP or draft version only on the dates it is valid for** (attach the week's STP print with the LTP one, separated by `;`). The operators and fleets ticked are used; the day ticks are not. The workbook (or PDF / Word) has:

* **Mileage by Date**: every date with its day, diagrams, STP / draft diagrams, unit miles (empty, in service, total) and vehicle miles, and a total row. A date with no diagrams (e.g. Christmas Day, or a day the print has no diagrams for) counts as no miles and is listed in the warnings.
* **Mileage by Formation**, **Mileage by Unit**, **Mileage by Vehicle**, **Formation / Unit / Vehicle Mileage by Service Code**: the stats pack's tabs added up over the period, titled with it.

Saved as `<timetable> Mileage <period>.xlsx`, e.g. `DEC26 Mileage January 2027.xlsx` or `DEC26 Mileage 13-12-2026 to 15-05-2027.xlsx`. Command line: `statspack --xml PLAN.xml --trent PRINT.docx --mileage-period timetable|month|custom [--month "January 2027"] [--period-from DD/MM/YYYY --period-to DD/MM/YYYY]`.

### Comparisons

* **Compare two plans** builds both stats packs with the same days, operators and fleets, then writes the updated plan's pack with every difference highlighted.
* **Compare two stats pack files** reads two stats packs (made by this app or by TRACS-RS) and compares them in the same way.

In both, changed cells are **amber**, rows only in the updated pack are **green**, and rows only in the original pack are added at the bottom of each tab in **red, struck through**. A **Differences** tab at the front has:

* a **summary of key figures**, original vs updated and the change: trains, train miles (loaded / empty / total), unit and vehicle miles, diagrammed and wheel-turning time, diagrams, and units and vehicles in use - the mileage impact of a plan at a glance;
* the number of differences on each tab;
* every difference with the old value, the new value and the change (e.g. `+12.40` miles or `+0:35:00`).

Comparison options (under *3. Output*): **Flag mileage increases over 10 miles** (on by default; change the number as needed), **Summary of key figures** (on by default), **Changed tabs only** (leave out tabs with no differences) and **Changed rows only** (on each tab, only rows that changed, plus totals) - the last two make large comparisons much smaller and quicker to review.

### Unit reports (washes and CETs, depot returns / swaps, captive units, fuel check)

Choose **Unit reports** under *Task*, tick the reports you want, the days, operators and fleets, then **Create unit reports** (`Unit report for DEC26`). Choose the period: **Whole week** (each unit is followed from day to day), **Show each day separately** (each diagram, and the totals by fleet for every day with a total for each day and for all the days) or **Entire timetable** (only the totals by fleet, all the ticked days together).

* **Washes** and **CETs** are separate reports with their own tabs (*Washes by Unit*, *Washes by Fleet*, *CETs by Unit*, *CETs by Fleet*, or *by Diagram* for each day separately). A unit followed through the week lists its diagrams (e.g. `MO BI105 > TO BI112 > ...`) and the **most days in a row without a wash**. A unit should not go **more than 3 days without a wash**: the *Washes by Unit* tab says which units do, and so do the log and the *Notes* tab. A summary by fleet shows the washes per unit and how many units get no wash (or no CET). The *Inferred Links* tab lists every link made by matching where a unit stabled to where a diagram starts: where it stabled, what it forms next, how it matched and why it had to be inferred. Tabs are in A-Z order.
* **Depot returns / swaps**: every diagram classed as a **Return** (starts and ends at the same depot, e.g. Lovers Walk to Lovers Walk), a **Swap** (e.g. Lovers Walk to Selhurst), *Leaves depot*, *Back to depot* or *Away from depot*, with a summary per day and a table of depot pairs.
* **Captive units**: units that never start or end a diagram at a depot all week, so they can't get back to one. Per day, it lists the diagrams that neither start nor end at a depot.
* **Fuel check (171s)**: every diesel unit (171/7, 171/8, and any fleet with a diesel power type in the fleet data) followed through the ticked days, checking it is fuelled **at least once every 48 hours**. Each unit shows its fuels, its longest gap between fuels (h:mm, from / to), and *OK*, *Over 48 hours* or *No fuel*; problems are listed first. A fuel's time is the arrival just before the FUEL line in the TRENT print. A unit followed for the whole week is taken to repeat weekly, so the gap from its last fuel to its first fuel the next week counts too; for a unit followed for part of the week, the time before its first fuel and after its last is measured from the start of its first diagram / to the end of its last (*Part week*), so check those across the week boundary. The check always looks across the ticked days, even with *Each ticked day on its own*, and is only as exact as the next-day links (see below).

How units are followed: each diagram's WASH / CET / FUEL lines and start and end locations come from the TRENT print; the **next-day working** of each diagram comes from the note at the end of its unit diagram in the Attune XML (e.g. `BI20 04+29ThO (F)`). For **exact** results the XML must contain the unit diagrams for **every day** you tick. For a day the XML doesn't cover, or a diagram that ends `Stabld`, the unit is matched to a diagram on the same fleet starting where it stabled (same place, then the same depot, then the same station area); those links are shown as `>?` and counted under *Linked by* as *inferred*, and the *Notes* tab says which days were inferred.

**Lovers Walk, Stewarts Lane and Selhurst end a unit's cycle.** Those depots do whatever the units need, so a unit stabling there could form anything the next day: no next-day working is inferred from them, and the unit's cycle ends there (shown as the end of its chain). A next-day working the XML or TRENT print states is still followed.

Which locations are depots: the depot list in **Settings > Depots** has every road of GTR's depots - **SNGX:** Lovers Walk, Selhurst, St Leonards and Stewarts Lane; **TLGN:** Hornsey, Three Bridges (with its Down Thameslink and Tilgate sidings), Bedford Cauldwell and Cricklewood - grouped by depot (so every road at Selhurst counts as Selhurst). Any other location named *T&RSMD*, *TMD*, *EMUD*, *Depot*, *Shed* or *Traincare* counts as a depot too. Add a TIPLOC with its depot name to make a location a depot.

**Stabling locations** (**Settings > Stabling locations**) are the sidings, yards and stations where units stable overnight that are not depots - Littlehampton and Streatham Hill, for example, though their names say *Shed*. A location listed here never counts as a depot. When a unit report or berthing chart finds units stabling somewhere that is in neither list, it is added here automatically, with the file and date it was found in, and the run log says so; change or remove rows as you like. (A depot list from an earlier version has its *not a depot* rows moved here the first time it is used.)

**Next-day numbers, berths and limits (3.35.0)**
* Where the XML and TRENT print give no next-day number, a unit is linked to the next day's diagram only if it is the **only** one it could form (same fleet, starting where it stabled, best match first: same place, same depot, same station area); it is marked *inferred* with the reason *next-day number missing*. If more than one could be formed, or another unit could form the same one, the unit is **not followed further**: it is listed on **Next-Day Checks** with the candidates. A unit that stands (berths) all day is followed to the diagram that leaves where it stands, on the days after; if it stands somewhere other than where it arrived (a different siding), or the diagram it forms starts somewhere else, that is flagged there too.
* **CETs by Unit**: *Days in service without a CET (most)* counts only days the unit works a passenger train (class 1, 2 or 9), and the limit is 3 days. **Fuel check**: a gap over 48 hours counts only if the unit moves for two hours or more on two or more days of it (*Days running in the gap*); otherwise it says *Over 48 hours, but mostly stationary*.
* **Possible Washes, CETs, Fuel** (whole-week reports): a stop at a location where the TRENT print does that activity (FUEL: diesel units only), at least as long as the shortest stop where it is done there (20 / 30 / 30 minutes for a WASH / CET / FUEL where that is not known), at which the unit does not do it. Each unit also has a *Could be added at* note. Choose *Every unit*, *Units over a limit only* or *Off* under the unit report options (`--possible every|over|off`). Check that the activity can really be done there before adding it.

### Output formats

Every Stats Pack output (stats packs, comparisons and unit reports) can be saved as **Excel** (the default), **PDF** or **Word**: choose under *Save as* in *3. Output*. PDF and Word use A4 landscape pages with the heading row repeated on each page and the same highlighting; very wide tabs are split into parts. A whole stats pack is long as a document (hundreds of pages per day) - choose *totals only*, fewer days or *Changed rows only* for something shorter. The Stock Tools change report can also be PDF or Word (*Create change report as*); the highlighted CWN itself is always Excel.

### Fleet data

Each fleet's operator, seats, vehicles per unit, fleet size and unit length (for the Fleet tab, the per-vehicle figures and formation lengths) come from a built-in table. Change it in **Settings > Fleet data** (or *Fleet data...* on the Stats Pack tab; your copy is `fleet.csv` in the settings folder); changes are used from the next run. New classes and columns from later versions are added to your copy automatically, and blank cells are filled from the built-in table, without changing anything you have entered.

The built-in table has no unit length for **379/0** or **717/0** (they aren't in the TRACS-RS pack it comes from), so their formation lengths show as `?` until you add them in *Settings > Fleet data*. The **379/0** seats are 20 First Class and 189 Standard Class (fixed seats; its 10 tip-up seats are not counted), with standing room for 136.

### Output files

The pack is written directly as a lightweight `.xlsx` (shared strings, a small set of styles, no formulas), so even a whole week opens quickly in Excel.

### Comparing two timetables (unit and capacity reports)

Tick **Compare two timetables (original and updated XML + TRENT print)** under the unit or capacity report options, and choose the original and updated XML and TRENT print. The report is made for both timetables and saved as one comparison:
* **Comparison Summary**: for each report, how many rows are in both timetables, how many changed, and how many are only in one of them.
* Summary tabs (*Capacity Summary*, *Capacity by Hour*, *Washes and CETs by Fleet*, *Depot Moves by Day*, *Depot Moves by Depot*) list **every figure side by side**: Original, Updated, Change and Change %.
* Detail tabs (*Capacity by Train*, *Washes and CETs by Unit* / *by Diagram*, *Depot Moves by Diagram*, *Captive Diagrams* / *Units*) list **only what changed**, plus rows found in only one timetable (*Only in the original* / *Only in the updated*). Trains are matched by day and headcode; diagrams by day and diagram number.
* Command line: add `--old-xml ORIGINAL.xml --old-trent ORIGINAL.docx` to a `--unit-reports` or `--capacity-...` run.

### Capacity report

Choose **Create a capacity report: by headcode group, corridor or station to station** under *Task*, with the Attune XML and the TRENT print. Choose the trains in one of three ways:
* **Service group**: a headcode group such as **1F**, **1W** or **2F** (the first two characters of the headcode). The drop-down lists every passenger headcode group in the chosen XML, with its main routes and number of trains, e.g. *1F   Eastbourne - London Victoria; London Victoria - Ore (73 trains)*.
* **Corridor**: one of our main routes (Brighton Main Line, the London approaches via Balham and via Forest Hill, Crystal Palace, Tulse Hill, Sutton and Mole Valley, Epsom Downs, Caterham, Tattenham Corner, the Oxted lines to Uckfield and East Grinstead, Redhill - Tonbridge, the Arun Valley, West and East Coastway, Portsmouth, Littlehampton, Bognor Regis, Seaford, Marshlink and the West London Line; for TLGN the Thameslink Core, Midland Main Line, East Coast Main Line, Kings Cross - Finsbury Park, Cambridge Line, Fen Line, Hertford Loop, Northern City Line, Thameslink via London Bridge, Wimbledon Loop, Catford Loop to Sevenoaks and London Bridge - Rainham), then **one direction or both** in the box underneath, e.g. *Brighton to Southampton Central*. Every passenger train running along the route counts, whatever its headcode; its direction is the order in which it reaches the route's stations.
* **Station to station**: any two stations on the network (every station in the XML where trains stop; type in a box to narrow the list). Counts the trains that stop at the first station and later at the second. Seats are the **smallest** formation between the two, since that limits the journey.

Then:
* **Whole week** gives one row per ticked day, the week total and the average per day; **Each ticked day on its own** leaves out the week figures. Untick days in *4.* to report only some days.
* **Only trains between** two times (24-hour) **arriving at**, **departing** or **arriving or departing** a station, e.g. *07:00 and 10:00, arriving at London Victoria* for the morning peak. For station to station, the times are the departure from the first station. Without it, the whole day is counted.
* **Show: Seating capacity / Standing room**: tick either or both. Seating capacity is First Class, Standard Class and total seats; standing room is the standing capacity; with both ticked, total capacity (seats + standing) is shown too, and the per-hour tab adds up whichever is chosen. All from the fleet data (*Settings > Fleet data*), added up over every unit in the formation.
* In a time window the formation at that station is used; otherwise the formation with the most seats while the train is on the route (station to station: the smallest between the stations). Empty stock moves are never counted.
* Output (Excel, PDF or Word): **Capacity Summary** (per day, week total and daily average), **Capacity by Hour** (a column per day), **Capacity by Train** (every train with its times, formation and seats) and **Notes** (exactly which trains were counted, and any stations or fleets that could not be found).

**The corridor list.** The XML and TRENT print don't record corridors, so each corridor is a list of its stations **in route order** (which sets the two directions). Check and correct the built-in list under *Settings > Corridors* (or *Edit corridors...* under the seats options), as a table in the app, and the drop-downs update once you save it and come back to the app. If you never edited the list from 3.6 - 3.9, it is replaced by the new one (with the TLGN routes) automatically (the old copy is kept as `groups.csv.old`). Each row has:

| Column | Meaning |
|---|---|
| Type | `Corridor` (a `Service group` row with a name such as `Gatwick Express` adds your own service group to the headcode list) |
| Name | As shown in the drop-down |
| Route stations | Stations (names as in Attune, or TIPLOCs) separated by `;`, **in route order**; other spellings of one station can be given with `\|`, e.g. `London Blackfriars\|Blackfriars`. A train is on the corridor if it calls at or passes at least *Minimum route stations* of them |
| Must also call or pass one of | Optional: the train must also call at or pass one of these, e.g. the stations only on this branch, so trains on a shared trunk line are not counted |
| Not via | Optional: trains calling at or passing any of these are left out |
| Fleets | Optional: only trains with one of these fleets in the formation; `-387/2` leaves that fleet out |
| Headcodes (start with) | Optional: e.g. `1W; 1G`; `-2T` leaves those headcodes out |
| Minimum route stations | Usually 2 |

## Timing Tools

Choose the **Task** at the top (the list is grouped: *Timetable checks*, *Train prints and lists*, *Section 4 and Planning Rules*). Under **1. Input** choose its files (or drag and drop them on that section, or anywhere on the tab: the comparison type and the boxes are picked from the files), then press **Compare** (or F5). The **Section 4 check** has its own boxes: the Attune XML, Network Rail's Section 4 PDF(s) and, optionally, VPTs (see [Section 4 check](#section-4-check)). Output can be Excel (default), PDF or Word.

### Check the GTR timetable against the Network Rail timetable

* **Inputs:** the GTR timetable check workbook (sheets such as *OT SNGX TT Checks K - OUT SX*) and the Network Rail timetable workbook (sheets such as *OUT_K_D26_SX_...* with their *_Notes* sheets). If they are chosen the wrong way round the app swaps them and says so.
* **Network Rail is the reference.** Only GTR operators (SN, TL, GX) are compared; other operators (e.g. LO) are counted as out of scope in *Audit Totals*. Only equivalent sections are compared (OUT/RTN x SX/SO/SuO).
* Times are read as HHMM whatever the footnote marks (`0634a`, `06a34`, `a0634`, `05 10`); blank location cells under a station mean the same station; passing / placeholder cells (`.....`, `. .`) are not times; GTR-only extra timings are ignored.
* **Matching** is one-to-one using all the information - times at shared locations (arrival and departure), headcode, calling pattern, start/end and days - never the headcode alone. Confidence 80%+ is a confident match; 50-79.9% is "possible - review" unless the match is unambiguous; below 50% is not a match.
* **Output** (`[NR timetable] Consolidated TT Comparison.xlsx`, e.g. `K_D26 Consolidated TT Comparison.xlsx`) uses the approved template: *Summary* (per section plus an all-sections total), *Issues* (matched trains only: time mismatch, time/location missing, arrival shown instead of departure and vice versa, with whether the rest of the train agrees), *Missing Trains* (whole NR trains missing from GTR, and isolated GTR gaps in an otherwise matched regular pattern), *Headcode Mismatches* (same timings, different headcode), *Service Group Review* (groups such as `9Rxx` when 5 or more trains, otherwise individual headcodes), *Match Audit* (every NR train, its match, confidence and status) and *Audit Totals* (NR timing cells in scope = compared + not compared; never "Complete" while any cell is not compared). Empty sheets say *None identified*.

### Check a timetable against train prints or an Attune train list

* **Half minutes**: a timetable that shows half minutes (`0634½`, `0634H` or 30 seconds in an Excel time) is a working timetable, so prints and lists are compared with it **to the half minute** using their working times (passing times included). Times are rounded to whole minutes **only** when one side is a public timetable (Network Rail / passenger) without half minutes: then the half-minute side is rounded the public way (departures down, arrivals up), and the *Notes* say so.
* **Check a timetable against train prints**: the reference is one or more Attune **Single Train Report** prints (PDF or Word). Each train's **public** arrival and departure times are checked against the timetable (GTR or Network Rail layout), using exactly the same matching rules, confidence levels and output as timetable against timetable. Passing points, working-only stops (signals, sidings) and empty-stock trains have no public times and are not compared (they are listed in *Audit Totals*). Only times the timetable has a row for are checked, so a table that shows one time at a station is not reported as missing the other.
* **Check a timetable against an Attune train list**: the reference is an Attune train list (heading row found automatically; columns such as *TrainID / SignalID, Days Pattern, Origin Loc, Origin Time, Destination Loc, Destination Time*). A list only has each train's origin departure and destination arrival, so only those two times are checked - use train prints to check every stop. Working half minutes become public times (departures round down, arrivals round up). Empty-stock and other non-passenger trains (headcode class 0, 3-8, or an Attune category starting with E) are left out. Location codes (TIPLOCs) are turned into station names from a built-in list plus every code seen in train prints read on your PC.
* Each train goes into the section(s) its days run in (SX / SO / SuO), in the direction (OUT / RTN) where the timetable has it (or whose table lists its stations in calling order). If the timetable clearly shows a train in another section - for example an after-midnight train on the next day's sheet, with the same headcode and times - it is compared there rather than reported missing, and a note says so.
* Output: `[reference] vs [timetable] Consolidated TT Comparison.xlsx`, with the headings naming the sides (e.g. *Print headcode* / *GTR headcode*).

### Compare two sets of train prints (PDF or Word) or Attune VPT exports

* **VPT exports** (`.vpt`, Attune's *Voyager plan train export*) can be used on either side, in any mix: **VPT against VPT**, **VPT against Attune *Single Train Report* prints** and **prints against a VPT**. A VPT is a plain text file, so it is read in about a second and exactly (no page layout to read): each train's ID, first and last dates, days run, and every location with its working times (arrival, departure or passing), platform, line and allowances. VPT against VPT compares all of that. Against a print, which lays out lines, dwells and allowances in its own way and has public times and activities that a VPT does not, only the **calls, working times, platforms, days run, train ID and dates** are compared (the report says so). *Passenger times only* against a print leaves out the stops that only the VPT has. The XML is still used wherever unit diagrams are needed (stats packs, unit reports, berthing charts, station books) and for the Section 4 check, which needs the remarks, RAR and MAINT diagrams that are in the XML only.
* Choose one or more files for each side (hold Ctrl in the file window). Each train is found by its heading line (headcode with a UID, or the word *Train* / *Headcode*); a heading repeated on the next page continues the same train. Page numbers, print dates and repeated column headings are ignored.
* Attune *Single Train Report* prints are read column by column (working, passing and public times, dwell, activity, platform, line, allowances and every heading field such as *Days Pattern* or *Timing Load*), so a change is named exactly, e.g. *Public departure time changed* or *Platform changed*. Other print layouts are read from their text.
* Trains are paired by headcode, UID and days (then train ID and days, headcode, days and first time), and compared location by location, so an added or removed call is reported once instead of shifting every line. Reported: trains added / removed, arrival / departure / passing times changed, added or removed, other call details (platform, line, path, activities) and heading details.
* **Passenger times only** (tickbox; command line `--passenger-only`): passing times and calls without a public time (timing points, working-only stops) are left out, for prints where one side does not show the intermediate timing points. The report's *Notes* say so.
* **Side by side, like the timetable comparison**: in the *Live View* and on the report's **Side by Side** sheet, each train is laid out a row per location and time (*Arr* / *Dep* / *Pass*) with both prints' times next to each other, then the print's own details for that call: public times, platform, line, activity codes, dwell and allowances (a value that differs shows as `old → new`). The train's **days run**, train ID, UID, dates, class, power type, timing load and other heading details are at the top. The report's sheet lists every train that changed, was added or was removed.
* **Speed**: Attune *Single Train Report* PDFs are read with PDFium, about ten times quicker than before (thousands of trains in well under a minute), with big files spread over several CPU cores. PDFium places every value by its position on the page, so narrow columns such as the allowances are read exactly; other PDFs are read as before. Scanned (image-only) PDFs cannot be read - save the print from the planning system as PDF or Word.

### Compare two Attune train list exports (Excel or CSV)

* The heading row is found automatically (extra title rows and column order don't matter). Trains are paired by UID, days, STP and start date when there is a UID column, otherwise by headcode, days and origin departure time. Without a UID, a retimed train is still paired (and its new time reported as a change) when it is the only train left on each side with its headcode, days and origin; where two or more are left, they are listed as added and removed rather than guessed. An LTP row and its STP twin with the same key keep to their own stage.
* Every column present in both lists is compared; times compare as HHMM (`05:10`, `0510` and an Excel time are equal) and numbers as numbers. Output: *Summary*, *Changes by Train*, *Trains Added*, *Trains Removed* and *What Was Compared* (which columns were compared and how trains were paired).

### Compare two sets of Section 4 documents (PDF)

* Choose the original and the updated Network Rail **Section 4** PDFs (several on each side for several routes). Each possession row is paired by **section number, night and what is blocked** (a section often has several possessions for a night, one for each line blocked, so the number and night alone repeat; a row whose blocked line was edited is still paired by its windows) and compared: the **section and its end locations**, the **periods and their dates**, the **possession windows** (times and days), **what is blocked**, and the **remarks**.
* **Notes are compared too**: each route's **NOTES** and **Timetable Construction Notes**, and other text outside the possession tables (such as the track patrolling plans), route by route and sentence by sentence, so an edited note shows as changed rather than as one removed and one added. Notes are read from the PDFs; a rule set saved in the app holds the possession rows only, so a comparison from saved rule sets does not include notes (the report says so).
* **Header details are not compared.** The running header and footer (version, date, page numbers, next issue date) are found by repetition and shown on *What Was Compared* for information, e.g. *Version 4.0; Date 10th July 2026*, so you can see which issues were compared.
* **Comparing two different issues** (or years): the dates always move, so possession dates are **not** compared, and dates in remarks and notes are ignored. Remarks and notes only count as changed when their **content** changed: capital letters, punctuation, spacing, abbreviations (*Jn* / *Junction*) and spelling slips do not. Times, numbers, line names and any other word still do. The same applies to the TPR comparison.
* Output: *Summary*, *Changes* (each changed item, what changed, original and updated), *Added*, *Removed* and *What Was Compared*. The **Book** column, left of *Where*, says which region the item is from (taken from the file name, e.g. `2027 EAS V4 S4 - EC.pdf` is *EC*). Tick **Also save the PDFs with the changes highlighted** to save a copy of the updated PDFs (changes yellow, additions green) and of the original PDFs (removals red), each highlight with a note saying what changed. Command line: `timetable --s4 OLD.pdf [...] --vs-s4 NEW.pdf [...] [--highlight-pdfs]`.

### Compare two sets of Timetable Planning Rules (PDF)

* Choose the original and the updated **TPR** PDFs (route TPRs, e.g. *TPR 2027 V4 EM.pdf*). **Every table** is read from its drawn grid (line-of-route tables, headways, junction margins and station planning rules, standages...) - a table carried on to the next page stays one table - and every **paragraph and note** between them.
* **Left out, and listed on *What Was Compared*:** Network Rail's **covering commentary** (the summary of changes at the front, before the rules start), the **contents pages**, the **running header and footer** (found by repetition on every page, whatever the page size; the version and date are shown for information), and any wording the issue **deleted** (green and struck through), so each document is compared as its final text. The thin change bars in the margin are not table lines.
* Sections are read from the numbered headings (e.g. *5 Running Times, Margins and Allowances > 5.3 Junction Margins and Station Planning Rules*), and a line-of-route title such as *LN3340 ALREWAS (INCLUSIVE) TO WICHNOR JN* names its table. Tables are paired by section and title (section numbers left out, so a renumbered section still pairs). **Rows are paired by lining the two versions of a table up**, not by their first column (which repeats a lot - platforms, movements - in the real tables): an inserted, deleted or edited row never shifts the others, and a row whose first cell is edited a little is still paired. Each cell is compared under its column heading; paragraphs are compared section by section, sentence by sentence.
* Tested on the six 2027 V4 route TPRs (AR, EM, KT, LNE, SX, WX) and five Section 4 PDFs: each compared with itself shows no differences, and known edits (a changed cell, an inserted row, a deleted row, an edited note) are each reported exactly once. The 399-page LNE TPR compares in under 10 seconds.
* Output as for Section 4 (including the *Book* column and the highlighted PDFs). Command line: `timetable --tpr OLD.pdf [...] --vs-tpr NEW.pdf [...] [--highlight-pdfs]`.

### Section 4 check

* **Inputs:** the Attune XML of the timetable, and Network Rail's Engineering Access Statement **Section 4 (Standard Possession Opportunities)** PDFs for the routes it runs on (e.g. *2027 EAS V4 S4 - KS*, *- EC*, *- EMR*). Add several PDFs to the box, or drop them with the XML on the Input section. Or leave the PDF box blank to check the **rule set in use**: the app has the **2027 EAS v4** Section 4 rules for Kent & Sussex, Anglia, East Coast, East Midlands and Wessex built in (13/12/2026 to 11/12/2027), so nothing needs adding. When Network Rail publishes newer Section 4 PDFs, add them once as a rule set in *Settings > Rules*; that set is then used instead (the built-in set can be chosen again there). The latest rules are on [Network Rail's operational rules page](https://www.networkrail.co.uk/industry-and-commercial/information-for-operators/operational-rules/).
* The PDFs' tables are read from their drawn cells: each section (e.g. *Shepherds Lane Jn and Herne Hill 110.3*), each night (*WEEK END*, *SUN/MON*, *MID WEEK*), each period's windows (e.g. *0140 T-F to 0350 T-F* is 01:40-03:50 on Tuesday to Friday mornings) and what is blocked.
* A train **clashes** when it calls at or passes both ends of a section at a time inside a window, on a day and in a period the possession applies to (only periods the XML's dates cover). Places are matched to the XML by name (Network Rail's and Attune's spellings, e.g. *Victoria Eastern* / *London Victoria*); sections whose places are not in the XML are listed under *Places Not Checked*.
* **Remarks are checked for each train.** The REMARKS column can except some trains or limit the possession, so it is applied to each clash:
  * **excepted train types** (e.g. *Except ECS*, *Not applicable to passenger trains*, *Freight only*), from the train's class (1, 2, 9 passenger; 0, 3, 5 empty; 4, 6, 7, 8 freight);
  * **named trains** (*1A23 excepted*, *Possession to be given up for the passage of 1A09*, *6D10 to be permitted to pass*, *after passage of 5E10*);
  * **depot access** (*Access to Selhurst Depot via Norwood Jn*): the train's routing and destination are checked - it must run to or from that depot and pass the route named;
  * **dates and weeks** (*Not 24/12*, *Only 01/06 to 30/06*, *Weeks 12-20*), **lines left open** (*Fast lines open*, *Trains to be timed over the Slow lines*), **routes to be kept** and **other possessions** (*Not when ... is taken*).
  
  A clash the remarks lift goes on the **Exempt** sheet with the reason; a remark that needs checking by hand (weeks, another possession, wording the app does not recognise) keeps the clash, shaded, and says what to check (*Remarks for this train*).
* **Trains not checked** (listed on *Trains Not Checked*): trains that **run as required** (the XML's runs-as-required marking) unless they are passenger trains, and every train worked by a **MAINT** diagram.
* **VPTs (optional): running lines and other operators.** Add a **VPT of the same timetable** (*GTR VPT*) and a clash where only some lines are blocked is settled by the **line each train runs on** through the section, which the XML does not have. Each XML train is matched to its VPT train by train ID, day and the time at the section's first end. A train on a blocked line stands as an *Every line blocked* clash; a train on a line that is not blocked (e.g. the Slow line when only the Fast lines are blocked, or the Up line when only the Down is) goes to **Exempt** with the reason; where the line is not known the clash stays *Some lines: check the line used*. The line is shown in the **Line used (VPT)** column. A line code gives its direction from the first letter (D Down, U Up) and its kind from the last letters: F Fast, S Slow, M / ML Main, R Relief, L Local, Q Quarry (e.g. `SL`, `FL`, `DBF`, `UBS`, `UML`, `QL`); anything else is unknown. **Other operators** add their trains to the check (all are checked: a VPT does not say RAR or MAINT) with an **Operator** column: a **VPT** is preferred, and an Attune **Single Train Report (F3) print** (PDF or Word) also works - its *Line* column gives the running lines and each train keeps the operator the print names. Command line: `--vpt OURS.vpt`, `--other-vpt A.vpt [B.pdf ...]` (or `--other`). Drop `.vpt` files on the Section 4 check: the first goes to *GTR VPT*, the rest to the other operators' box.
* **Command line:** the `section4` subcommand runs the same check (with no `--pdf`, the Section 4 rule set in use):

  ```
  TrainPlanningTools.exe section4 --xml "DEC26 LTP.xml" --pdf "2027 EAS V4 S4 - KS.pdf" "2027 EAS V4 S4 - EC.pdf"
                         --vpt "DEC26 LTP.vpt" --other-vpt "XC DEC26.vpt" --out "C:\Planning\Checks" --name "S4 check DEC26"
                         --format xlsx
  ```

  This saves *S4 check DEC26.xlsx* in that folder and prints a summary (trains in a possession window, clashes, how many the remarks lifted, trains not checked). `--format` takes `xlsx` (default), `pdf` or `docx`; `--out` must be a folder on this PC (default Downloads); `--name` defaults to a name taken from the XML. Missing files, a `--pdf` that is not a PDF and a `--vpt` / `--other-vpt` that is not an Attune VPT are reported straight away (exit code 2) before any file is read; a file that cannot be read stops the run with `ERROR:` (exit code 1). The older form `timetable --s4-check PLAN.xml [--s4 SECTION4.pdf ...] [--vpt OURS.vpt] [--other-vpt OTHER.vpt ...]` still works.
* Without a VPT, the XML has no running lines, so each clash says **Every line blocked** or **Some lines: check the line used**. Where only the Down (or Up) line is blocked, a train is taken as Down when it reaches the first-named place first, and trains the other way are left out. Midweek possessions available only some weeks show it (e.g. *8 weeks a year*).

## Saved settings, notifications and help

* **Load/Save** menu (Alt+L): *Save ... settings as...* stores the current tab's files and options under a name, e.g. *DEC26 Brighton CWN* or *AM peak seats*. Each tab keeps its own list, with as many saved settings as you like. The settings saved for the tab you are on are listed straight under it (click one to load it). Every tab also has a sub-menu listing its saved settings, where each one can be **loaded**, **loaded and run**, **replaced with the current settings**, **renamed** or **deleted** (the files themselves are never touched). If a file has been moved or deleted, the settings are loaded but not run, and the missing files are listed. Settings saved by earlier versions are kept.
* **Notification when a run finishes**: if the app is in the background when a run ends (e.g. you are working in Excel), its taskbar button flashes and a small notice appears in the bottom-right corner of the screen. Click the notice to bring the app to the front. Switch this off in *Settings > General*.
* **Stopping a run**: press **Stop** beside the progress bar (or **Esc**) to stop a long run at its next step. Nothing is saved from a stopped run.
* **Help on every control**: rest the mouse on any option, button or box for a short explanation.
* **Help > Error log...**: the log of unexpected errors, to send with a support request. It opens as a preview with **file paths**, your **user and computer names** (and any email address) and **text quoted from your files** hidden; untick any of these to show it. Only what the preview shows is copied (**Copy**) or saved (**Export...**, as *error log YYYY-MM-DD.txt* on this PC, never over an existing file). **Clear log** empties it. The log only ever holds error details, never the contents of your XML, workbook or PDF files: a line long enough to be file contents is cut short when it is written.
* **File size limits**: to stop a damaged or hostile file filling the PC's memory, the app refuses files far larger than any real one: an Attune XML over 4 GB, a VPT over 1 GB, a Network Rail CIF over 2 GB, a PDF over 500 MB or 20,000 pages, an Office file that unpacks to over 2 GB (or 512 MB in one part). XML with a document type declaration (`<!DOCTYPE` / `<!ENTITY`, never in Attune or Office files) is refused too, so it cannot expand or pull in other files. If a genuine file is ever refused, raise its limit in **Settings > File limits** (sizes in MB); *Back to default* undoes it. The limits are kept in **limits.json** in the data folder, which can also be edited by hand, e.g. `{"XML_MAX_BYTES": 8589934592}`: the names are `XML_MAX_BYTES`, `XML_PART_MAX_BYTES`, `VPT_MAX_BYTES`, `CIF_MAX_BYTES`, `PDF_MAX_BYTES`, `PDF_MAX_PAGES`, `XLS_MAX_BYTES`, `CSV_MAX_BYTES`, `ZIP_PART_LIMIT`, `ZIP_TOTAL_LIMIT`, `ZIP_RATIO_LIMIT`, `ZIP_RATIO_FROM`, `META_MAX_BYTES` (the comparison data kept inside a comparison CWN), `SETTINGS_CSV_MAX_BYTES` (fleet, depot, corridor and berth lists), `PROGRESS_MAX_BYTES` (Live View progress files), `BERTH_NOTES_MAX_BYTES` and `BERTH_NOTE_CHARS` (berthing chart notes), `BERTH_SET_MAX_BYTES` (berthing location sets) and `UPDATE_MAX_BYTES` (an update download) (whole numbers; anything else is ignored).

## Live View

The **Live View** tab shows any comparison in the app inside the window: CWNs, stats pack plans or files, GTR vs Network Rail timetables, train prints or an Attune list against a timetable, two sets of train prints or Attune lists, **two sets of Section 4 documents or TPRs**, the **Section 4 check** (watching the XML as you correct it), **two berthing charts**, a berthing chart filled from **two timetables** (as *Add changes to a chart* highlights them), the **unit reports of two plans**, the **capacity report of two plans** (for the group, corridor or stations and time window chosen on the Stats Pack tab) and **a new round** on an earlier comparison CWN (only what changed since that comparison).

1. Choose what to compare and the files (or drag them onto the tab), then press **Compare** (F5).
2. Every train (or stats row) is listed on the left. *Show* filters it (differences only, all, changed, issues, added, removed / missing, unchanged, or updated by the last refresh) and *Find* searches it.
3. Click a train to see it side by side with its match on the right, with differences coloured (yellow changed, green added, red removed / missing, orange issue, grey not compared) and described underneath. **Next >** / **< Previous** (F3 / Shift+F3) step through the trains with differences.
   * **Click a row** on the right to highlight it right across, original and updated side by side, with its full values (including any too long for the column) shown in the box underneath.
   * Train prints: the train's header details (days run, IDs, dates, class, power type...) sit under a **Train Header Details** heading at the top, folded away at first. Click it (or press Enter on it) to show them or fold them again; the app remembers your choice. Folded, the heading still turns yellow and says how many details differ.
   * The **Status** names the broad kind of change: *Timing*, *TID* (train ID), *UID*, *Days run*, *Header*, *Calling points*, *Platform/line*, *Activity*... e.g. *Timing, TID change*; the notes underneath give the detail.
4. With **Refresh when a file is saved** ticked, the files are watched. Save either one (e.g. after correcting a time in Excel) and the comparison re-runs, usually within a second or two. Only the saved file is read again. The selected train stays selected, and trains changed by the save are marked `*` in bold, with *Show: Updated by the last refresh* listing just those.

5. **Passenger times only** (CWNs, timetables and train prints): hides passing times and times shown in one file only, for comparing timetables where one does not show the intermediate timing points. **Check header differences** and **Check timing differences** (timetables and train prints, both on) can be unticked to ignore one kind: those differences are shown in grey and do not make a train count as changed.
6. **Confirm each train as you check it**: click the ✔ column (or press Space, or **✔ Confirm**). *Show: Not yet confirmed / Confirmed* lists what is left, and the count under the list shows your progress. Ticks are **saved automatically** for each pair of files and come back when the same files are compared again; **Save progress...** / **Load progress...** keep them in a file of your own (e.g. to carry on tomorrow or hand over), with the files and options. If a refresh changes a train after it was confirmed, its tick comes off and it is listed under *Changed since confirmed* (marked !).

7. **Two berthing charts**: each berth with a difference is listed (under its sheet and siding location), and its cells are shown side by side, *Column / Original chart / Updated chart*: a changed unit or time in yellow, a unit only in the newer chart in green, one only in the older chart in red, and the berth's unchanged cells between them in column order so each change is seen in context. Berths with no difference are not listed. It uses the same comparison as *Compare two berthing charts*.
8. **Section 4 check**: the trains are listed under *Clashes*, *Exempt* and *Not checked*; each shows its section, period and night, possession window, times at each end, what is blocked, the line used (with a VPT), the operator (other operators' trains) and the remarks. With *Refresh when a file is saved* the check re-runs as you correct the XML.
9. **Pop out** (Ctrl+Shift+P) puts **only the results** (the train list and the details) in **their own window**, to put them on another monitor or beside your work. The task, the files and the options stay in the main window: choose them and press **Compare** (F5) there and the window shows the comparison. The selected train, the ticks and a refresh in progress all carry on. In that window **Full screen** (F11; Esc leaves it) and **Always on top** are offered, and F5 compares again. **Bring back** (or closing the window) puts the results back in the tab. The window's size and place are remembered; if that place is no longer on a screen (a monitor was unplugged), it opens on the main screen.
10. **Display options** (above the results, in the tab and in the window; remembered):
    * **Layout**: *Side by side* (the list beside the details) or *Stacked* (the list above the details, for tall or narrow windows).
    * **Changed rows only**: the details show only the rows that differ.
    * **Text A- / A+**: the list and details are made smaller or bigger, whatever the rest of the window is set to. In a window on a display with other scaling the text follows that display.
    * **Hide train list**: the details only, full width; **< Previous** / **Next >** in the toolbar move through the trains.

**Export...** saves the trains currently listed (with the filter and search applied) to Excel, PDF or Word: a *What Was Compared* sheet, a *Trains Listed* sheet (each train's result and differences in words) and a *Differences in Detail* sheet (each differing call or field, coloured as on screen).

The Live View uses exactly the same reading and matching as the other tabs, so it always agrees with their reports. For CWNs it has the same day tickboxes (and the same *Ignore spacing* choice) as the Stock Tools tab. It never changes the files it compares: what it saves is your ticks (kept automatically in the data folder), progress files you save with **Save progress...**, and the lists you **Export...**.

### Track map view

**Track map view...** (on the Live View tab) shows the units at a station or siding on a track diagram, through the day or berthed overnight.

1. **Drop the files on the window** (or use **Add PDFs...** and **Browse...**): the route's **track diagram PDFs** once for each book, the route's **Timetable Planning Rules (TPR) PDFs** once for platform and siding lengths, and the **Attune XML**. The app tells a TPR from a track diagram by itself. Books read: the colour-coded books such as Sussex and Kent, the strip-diagram books such as East Midlands, LNE and Anglia (including pages stored turned and sidings drawn dashed), and the WCML (LNW) book (tracks drawn as filled bands, platforms as numbered red blocks). Only what is needed is kept in the data folder: the track layout of each map (a few hundred KB) and the platform and siding lengths of each TPR. The PDFs themselves are not copied, shipped or sent anywhere, so each user adds their own copies.
2. **Type or pick the station or siding**: the box lists the places units stand at in the XML, busiest first, and suggests names as you type. The page showing most of its platforms and roads is found in every book added and drawn straight away, zoomed to the place (**Fit to place** or Home / **Whole page**; scroll or + and - to zoom, drag to move). The **Page** box lists the other pages that show it, best first, as *Sussex 39 - HORSHAM: 10 of 12 here* (the book is named too when more than one is kept). Units on a platform or road not on the page shown are listed beside the map with the page they are on (*on Page 47 - CAMBRIDGE SIDINGS*): click it to go there.
3. Choose the **day** (or leave *(busiest)*) and the view:
   * **Through the day**: drag the **time slider**, step from one arrival or departure to the next (**<<** / **>>**, or the arrow keys), or press **Play** (Space) at 1, 5 or 15 minutes a second.
   * **Overnight berthing**: the units berthed after the day's last trains, each train labelled with the train it came in on and its **next day's working** - the headcode, the time it leaves and the diagram each unit works next (from Attune's next-day notes, as on the berthing charts; when the next day is not in the XML, from the note itself).
4. **Show** what is written beside each train: **Headcodes**, **Diagrams**, **Unit types**, **Times**, or **Train length only** (one bar and *8 cars (2x387/2)* instead of each unit). **All map text** brings back the drawing's own text. The choices are remembered.

Each train has one label, beside it and clear of the other trains and labels (with a line back to the train when it had to move further away): its headcodes once for the whole formation (*1W86BS > 1W51BS*), then its units with their type written once (*387/2 BI57+BI58*). Click a train (or its line in the list beside the map) for every unit's details.

Trains are drawn on their own platform or road: against the buffer stop at a terminus or in a bay, whatever the train's length (as trains stand there), and in the middle of the platform at a through station. A terminus is told from the drawing - most of its platforms end with their track - even where the diagram draws its platform roads apart from the throat; a line cut at the edge of a strip-diagram page is not taken for buffers. Trains go in the order units stand (the first to arrive nearest the stop, a train's units front first), following the track round its curves. With the TPR added, a train takes its true share of the platform (its units' lengths from Settings > Fleet against the platform's usable length in metres, or a siding's berthing capacity in cars), and a train longer than the platform or siding is shown in red with a note. Without it, a train is drawn at a fixed length per car but never past the end of the platform as drawn. A siding the XML names without its road (*Cambridge Carriage Sidings*) has its trains spread over the roads of that siding.

A map kept by an older version of the app may miss track on some pages: the window says which, and is read again by itself where its PDF is still in the same place, else drop the PDF again.

The map shows only what helps planning: station, platform, siding, depot and line names (not a signalling panel's name repeated round the page). Signal and points numbers, trap points, buffer stops and level crossings are shown only beside a platform or road a train is standing on, so you can see what protects it. Mileages and yardages, phone numbers, page references, grid references and the publisher's notes are left out (**All map text** shows them).

Each drawn track is one platform or road: two sidings, or two platforms along the same stretch, never share one (platforms claim their track first, then the label nearest its track; a siding is never put on a platform's track). Two platforms along one track with no platform drawn (Cambridge's 1 and 4) each take their own end. A platform's front and rear parts (*7F*, *7R*) share platform 7, the front part's train first, never drawn over each other. Units waiting at a signal (*Horsham T1401*) are drawn at the signal.

Platform labels are read however the book writes them: *Plat 7*, *P1*, *P 3*, *Platform 9*, *Platform A*, *Platform 4a* (platform 4A, not 4). A station's platform labels are those nearest its name, and the rest of the same row of labels further on (King's Cross's 0 to 3). Sidings are matched by their whole name (*Spital Sidings*, not *Spital Tamper Sidings*; *Up Siding W* is *UP SIDING WEST*; road 3 of *Hove Yard Sidings 3-6* is *No.3 Siding*), never by a bare number or *siding* alone. A station's platforms are only taken from a page that names the station itself (its heading, name or code), the ones nearest that name: a page that only points to it (*To Horsham, see 39*) or names a line after it (*Down Brighton Slow*) is not its page. *London Bridge (C)* is the Central side (*LONDON BRIDGE CTL*). Names are matched as maps write them: *London Victoria (C)* is *Victoria*, *Dn Sdgs* is *Down Sidings*, *C.H.S.* is a carriage siding. Junctions, signals, and stations that only share a name (*Streatham Common* at *Streatham*) are not counted as part of a place. A siding is listed under its station even where the XML shortens or cuts its name (*3Bdgs Down Thameslink Sdgs* and *Three BridgesTilgate Sdgs* at Three Bridges, *Hertford Nth C.H.S.* at Hertford North, *Bognor Middle Road* at Bognor Regis, *Streatham Hill Shed* at Streatham Hill, not Streatham), and even when no unit stands at the station itself.

The map's own text is drawn at its size on the page as zoomed, so names do not run into each other; a strip book's track circuit names (*AAAB*, *ABWR*) are left out. Train labels keep clear of the map's names where they can.

**Depots** (Settings > Depots) are not drawn road by road, because their roads are not planned: a badge on the depot shows how many units are there at the time shown.

**Coverage report** lists every place units stand at between trains on the day, with the page that shows it and any platforms or roads the maps do not show. It is saved as a workbook in the output folder.

## Licence

Train Planning Tools is free software under the [GNU General Public License v3.0](LICENSE): you may use, share and change it under the terms of that licence. It comes with no warranty; always check its results before relying on them.

## Third-party software

Train Planning Tools is built with open-source software (Python, Tcl/Tk, openpyxl, xlrd, pyxlsb, tkinterdnd2, ReportLab, pypdf, pypdfium2 / PDFium, Pillow and PyInstaller), each used under its own licence. The list and licences are under **Help > Third-party software and licences**, and in [`rstools/assets/THIRD_PARTY_NOTICES.txt`](rstools/assets/THIRD_PARTY_NOTICES.txt).

## Version history

**3.42.5** - Tidier download: smaller README, unused code removed
* **The README in the download is half the size**: its *Version history* keeps the last ten versions; earlier ones are in *CHANGELOG.md* in the repository.
* Unused code left behind by earlier track map and workbook changes is removed. Nothing the app does changes.

**3.42.4** - Track map view: better matching, no doubled trains, tidier map
* **Sidings under their station**: sidings whose names the XML shortens or cuts (*3Bdgs Down Thameslink Sdgs*, *Three BridgesTilgate Sdgs*, *Peterboro Nene C.H.S*, *Hertford Nth C.H.S.*, *Bognor Middle Road*, *Gillingham Reception Road*, *Letchworth C.S.D*, *Eastbourne C.S.*) are listed with their station instead of as places of their own: 22 fewer places in the list, and their units shown on the station's page.
* **More platforms and sidings found** (300 of the test XML's 369 platforms and roads, from 274): King's Cross 0 to 3, Peterborough 1, Streatham Hill's Up Siding West, Hove Yard's sidings 3 to 6, Orpington Down Sidings, Kings Lynn's stabling siding, Peterborough's washer road and more. A siding is matched by its whole name (*Spital Sidings*, not *Spital Tamper Sidings*), never by a bare number.
* **No more doubled trains**: two platforms or sidings are never put on one track (West Croydon 3 and 4, Horsham's carriage and Malthouse sidings, Peterborough 2 and 2A), a siding never on a platform's track, and the trains of a platform's front and rear parts (*7F*, *7R*) stand one behind the other instead of over each other. Units waiting at a signal are drawn at the signal.
* **Tidier map**: the drawing's text scales with the zoom so names no longer run into each other, track circuit names are left out of strip books, train labels keep off the map's names, a depot's count sits beside its name instead of repeating it, and the Page box names the station (*Page 9 - London Kings Cross*, not *ABWR* or a version stamp).

**3.42.3** - Track map view: trains at the buffers at a terminus
* **Trains stand against the buffers** at a terminus and in a bay, whatever their length, as they do there - not in the middle of the platform. Victoria, London Bridge 10 to 15, Brighton, Littlehampton, Bognor Regis, Eastbourne, King's Cross, Moorgate, Caterham, Tattenham Corner and more were drawn mid-platform because their diagrams draw the platform roads apart from the rest of the track.
* **Strip-diagram books**: a through platform cut at the edge of a strip is no longer taken for a bay, so its train is drawn beside its platform label, not at the edge of the page; and with no platform drawn, a train is drawn at the usual length per car instead of stretched along the whole line.
* The list beside the map gives platforms in number order (9 before 10).

**3.42.2** - Track map view: every track drawn, the right page for each station
* **Missing track drawn**: about 100 pages of the Sussex book and 80 of the Kent book drew most of their track in shades the app did not read (Horsham, Blackfriars, London Bridge's platforms 10 to 15 and many more); the Anglia book's black tracks (Cambridge platforms 7 and 8), its grey sidings and platform blocks, and the LNE book's dotted sidings (Spital, Eastfield) were missing too. Curves now follow the track instead of making steps. Signal heads, mileage posts, arrows and panel boundaries are no longer drawn as track.
* **Maps kept by an older version** are read again from their PDF where it still is; otherwise the window asks for the PDF to be dropped again.
* **The right page for each station**: a station's platforms are taken only from a page that names it, not one that points to it (*To Horsham, see 39*) or names a line after it (*Down Brighton Slow*). Horsham is now on Sussex 39 with 10 of its 12 platforms and roads (before: 4, from other stations' pages), Cambridge 5 of 8, Peterborough 5 of 8, London Bridge (C) 6 of 6.
* **Less confusing**: the Page box reads *Sussex 39 - HORSHAM: 10 of 12 here*, pages showing none of the place are left out, and units not on the page shown are listed with the page they are on - click it to go there. A signalling panel's name repeated round the page is no longer shown.

**3.42.1** - Track map view: signal numbers where trains are, quicker, tidier
* **Signal and points numbers** (and trap points, buffer stops and level crossings) are shown only beside the platforms and roads trains are standing on, and move with the time shown. Elsewhere the map stays clear. Mileage fragments (*28M*, *25CH*) and access points are never shown.
* **Quicker**: each book is read once while it is unchanged, so changing station or day redraws in a fraction of a second instead of over a second. Moving the map by dragging no longer redraws the whole page.
* **Fixes**: the TPR lengths are no longer counted as a seventh track map; a track map PDF named *lengths* can no longer replace the TPR lengths; two PDFs dropped at once can no longer lose each other's lengths; a damaged kept map gives a clear message. The list beside the map no longer repeats a road's car count or shows its yardage, the Page box no longer names a page after a mileage, and the status line's notes are separated properly.
* **Keys**: + and - zoom, Home fits the place again.

**3.42.0** - Track map view made easy to use
* **Drop the files on the track map window**: track diagram PDFs, Timetable Planning Rules PDFs and the Attune XML, all at once. The XML and station are remembered.
* **Pick the station from a list** (busiest first, suggestions as you type): the page showing most of it is found and drawn by itself, zoomed to the place. No more *Find pages* and *Show*.
* **Overnight berthing view**: the units berthed after the day's diagrams, each train with its arrival and its next day's working (headcode, time and next diagram).
* **One label per train**, clear of the other trains and labels: headcodes once for the formation, the unit type written once. **Show** tick boxes for headcodes, diagrams, unit types, times, and **train length only** (one bar per train with its cars).
* **Platform and siding lengths from the TPRs**: trains take their true share of the platform; trains too long for a platform or siding are shown in red.
* Trains stay on their platform (the middle of a through platform, the buffer stop end of a bay) and follow the track round curves; a siding named without its road spreads its trains over that siding's roads.
* **Tidier maps**: signal and points numbers, mileages, phone numbers, page references and notes are hidden.
* **Fixes**:
  * Littlehampton's shed and up sidings (drawn in a lighter green) and Cambridge's dashed carriage sidings are now read.
  * A siding road is matched by its number (*Shed S3* is *No. 3 Shed Road*).
  * The station's own page wins over another page that only mentions it.
  * Pages next to a station's page (its sidings) are searched as well.
  * *Cambridge North* is no longer counted as part of *Cambridge*.

**3.41.1** - The LNW track map
* The **track map view** reads the **WCML (LNW) book**, from Watford Junction south (tracks drawn as filled bands by track circuit, platforms as numbered red blocks). The West London Line is shown from the Sussex and Kent books.
* **Stations named "Junction"** (Watford Junction, Clapham Junction) are found; before, they were left out with real junctions.
* Names with brackets or apostrophes are found as maps write them (*Kensington (Olympia)*, *Shepherd's Bush*).

**3.41.0** - Track maps for every route book
* The **track map view** now reads the **East Midlands, LNE and Anglia** strip-diagram books (pages stored turned, tracks drawn by track circuit, stations by their codes) as well as Sussex and Kent. **All track maps** finds a place in any book added.
* Platforms are found whichever way a page labels them (*P1*, *Platform 9*, *Platform A*), and on pages with several stations the right station's platforms are used. Sidings and depots are found by the names the maps use (*Dn Sdgs*, *C.H.S.*, *T&RSMD*).
* **Depots show a total**: the number of units at the depot at the time shown, not each unit.
* **Coverage report**: every place units stand at between trains, with the page that shows it and what the maps do not show.

**3.40.0** - Track map view
* **Track map view** (Live View tab): the units at a station or siding drawn on a route track diagram, in their formations with their headcodes, at any time of the day - drag the time, step train by train or play the day. Add the track diagram PDF once; only its track layout is kept on this PC. See [Track map view](#track-map-view).

**3.39.1** - Three new Live View checks, and the rest of the full check
* **Live View** can now also show **a new round on a comparison CWN** (only what changed since that comparison), **a berthing chart filled from two timetables** (berth by berth, as *Add changes to a chart* highlights them) and **the capacity report of two plans** (for the group, corridor or stations and time window chosen on the Stats Pack tab). Each uses exactly the same comparison as its report.
* **One way of reading unit diagrams**: the Stats Pack, station books and berthing charts now read an Attune XML's unit diagrams in one shared way, so they always agree on depots, coupled units and notes.
* **Station books** match a unit's move at 23:55 with a departure at 00:05 (ten minutes apart, not 23 hours).
* **Location codes** learnt from prints keep names with commas and are added only once.
* **Plain messages** instead of *Unexpected error* for a damaged timetable workbook or a comparison CWN that cannot be opened safely; an output whose name is taken while saving is saved under the next free name.
* **Typing in a file box** never waits on a slow or offline drive to show recent files.

**3.39.0** - A full check of the app: stabling locations, quicker start, many fixes
* **Depots and stabling locations**: *Settings > Depots* now lists only depots. Sidings, yards and stations where units stable overnight (such as Littlehampton and Streatham Hill) are in the new **Settings > Stabling locations**, and never count as a depot. When a unit report or berthing chart finds units stabling somewhere new, it is added there automatically and the run log says so. A depot list from an earlier version is sorted out the first time it is used.
* **Quicker to open**: a *Starting...* picture appears as soon as the app is opened, the app itself is smaller and loads faster, and the fonts are looked up once.
* **Comparisons**: added notes are highlighted again with *Ignore spacing* on; a CWN saved as an Excel template gives an output Excel opens; comments and hidden rows stay with their trains; links follow their rows when other operators' trains are added; putting variants in order no longer stops on merged cells below the trains or text starting with '='. Pairs compared from two folders never clash with each other's or earlier outputs' names.
* **Live View**: no longer shows false changes after a damaged tab is repaired and re-read; follows the *Ignore spacing* tick box as shown.
* **Stats Pack**: a headcode used twice in a day counts as two trains; place names stay the same from run to run; saves that fail give a plain message.
* **Timing Tools**: train lists with differently named columns (*Headcode* / *Train ID*) are paired correctly; day codes such as *MTWThF* are read, and an unreadable one no longer puts a train in every section; times past 24:00 or with seconds are read.
* **Station books**: one station that cannot be made no longer makes every book again; the day sheets are checked before the XML is read.
* **Berthing charts**: a left-over change report never stops a chart being saved; text that Excel cannot hold is dropped instead of stopping the save; a sheet only counts as renamed when its berths match.
* **Safety and saving**: outputs are never written over, even when a file appears while saving; XML with a hidden document type declaration is refused; plain messages for a name taken while saving, a missing folder, too long a path or too large a workbook; helper processes stop with Stop or when the app closes.
* **Window**: every message opens over the app; dark mode covers lists, dialogs and grey hints; *Clear remembered inputs* also clears the notes about old files; Settings > Berthing locations asks before leaving unsaved changes; the update window warns when a run has started and keeps a download for later.
* **Command line**: a mistyped `--out` folder is refused instead of saving to Downloads; options a run would ignore are refused; `--colour` takes colour names; damaged files give an `ERROR:` line.
* **Settings > File limits** also covers Network Rail CIF files and update downloads.

Earlier versions (3.38.10 and before) are in [CHANGELOG.md](CHANGELOG.md).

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
TrainPlanningTools.exe statspack --xml PLAN.xml --trent VehicleLayout29.docx --unit-reports washes,cets,depots,captive,fuel [--possible every|over|off]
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
TrainPlanningTools.exe timetable --s4-check PLAN.xml [--s4 SECTION4.pdf ...]           (the same, older form)
TrainPlanningTools.exe stationbook --xml PLAN.xml --station "London Kings Cross" [--book-operator TLGN|SNGX|GTR]
               [--platforms 10-15] [--sheets SX,SO,Su] [--label NAME] [--operator TITLE] [--timetable Dec26]
               [--services TEXT] [--merge OTHER_OPERATOR.xml|.vpt|.cif|F3.pdf ...] [--other-operators XC,SE]
               (--merge-xml is another name for --merge)
TrainPlanningTools.exe stationbook --xml PLAN.xml --station "Cambridge; London Bridge [10-15]"   (a book each, on several cores)
TrainPlanningTools.exe berthing --xml LTP.xml [STP.xml] [--layout CHART.xlsx] [--counts] [--no-notes] [--issue "Proof 2"]
               [--operator SNGX|TLGN] [--leave-out SHEET ...] [--add LOCATION ...] [--others OTHER.cif ...]
               [--name NAME] [--out FOLDER]                                         (make a berthing chart)
TrainPlanningTools.exe berthing --blank [--xml LTP.xml] [--operator SNGX|TLGN] [--add LOCATION ...]
               [--timetable "May 2027"] [--from 2027-05-16 --to 2027-12-11]          (a blank chart to fill in)
TrainPlanningTools.exe berthing --chart CHART.xlsx --original OLD.xml --updated NEW.xml [--colour "Light green"|RRGGBB]
               [--issue "Proof 3"] [--counts]                                        (add a round of changes)
TrainPlanningTools.exe berthing --compare OLD_CHART.xlsx NEW_CHART.xlsx [--colour Yellow|RRGGBB]  (compare two charts)
TrainPlanningTools.exe workings-berthing --workings WORKINGS.xlsx [--xml PLAN.xml ...] [--others OTHER.cif ...] [--out FOLDER] [--name NAME]   (berthing arrangements for platform workings)
TrainPlanningTools.exe other-trains --file CWN_OR_WORKINGS.xlsx --others OTHER.xml|.vpt|.cif [...] [--out FOLDER] [--name NAME]   (add other operators' trains)
TrainPlanningTools.exe --original OLD_WORKINGS.xlsx --updated NEW_WORKINGS.xlsx    (platform workings are compared like CWNs)
TrainPlanningTools.exe selftest ATTUNE_PRINT.pdf     (checks a built exe: PDF reader, built-in rules and layout, drag and drop)
```

Option combinations that would be ignored are refused before any file is read (for example `--acwn` with `--highlight-only`, an unknown `--exclude` category or `--unit-reports` name, `--capacity-group` with `--capacity-corridor`, `berthing --compare` with `--layout`, `--old-pack` with `--xml` or `--old-xml`, `--nr` without `--gtr`, an unknown `--sheets` day, `--name` with several stations or with `--original-folder`), so a script never silently gets a different output from the one asked for. A capacity report's group or corridor is checked against the list before the plan is read. A run that fails exits with code 1 and an `ERROR:` line.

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
* **Checks** (all run in CI, and all must pass before finishing a change), with the pinned packages from `packaging/build-requirements.txt` (`pip install --no-deps -r packaging/build-requirements.txt`):
  * lint: `ruff check .`
  * type-check: `mypy` (settings in `pyproject.toml`: Python 3.14, Windows)
  * tests: `python -m pytest -q tests`. They generate synthetic CWNs, TRENT prints, XML, VPTs and PDFs, so no real data is needed. The window tests need a display (on Linux, run under `xvfb-run`).
  * coverage: `python -m pytest -q tests --cov --cov-report=term-missing` (for `cwn_compare` and `rstools`; the run fails under the `fail_under` floor in `pyproject.toml`, 75%; raise it as coverage grows).
  * dependency audit: `pip install -r packaging/audit-requirements.txt`, then `pip-audit --strict --disable-pip --no-deps -r packaging/build-requirements.txt`.
* **CI** (`.github/workflows/build-windows.yml`) runs separate jobs: **lint** and **typecheck** (Ubuntu), **test** with coverage (Windows, Python 3.14.6; `coverage.xml` is attached to the run) and **audit**; only when all four pass does **build** make the exe, run the smoke tests, make the SBOM and checksums and release; then **promote** merges into `main`. `.github/workflows/codeql.yml` runs **CodeQL** static analysis (security queries) on every push, pull request and weekly; results are under the repository's *Security* tab.
* The Windows exe is built by `.github/workflows/build-windows.yml` on every push, using PyInstaller and `packaging/TrainPlanningTools.spec`. The spec explains what is left out to keep the exe small. To build it locally on Windows, run `build_windows.bat` (needs Python 3.14 installed for the current user): it makes a clean virtual environment with the pinned packages, runs lint, type-check, the tests with coverage, builds the exe, runs smoke tests of the built exe (every subcommand and major mode: CWN comparisons, stats packs and unit / capacity reports, station books, timetable and train print checks, Section 4 and TPR comparisons, the Section 4 check, VPT comparison, berthing charts, day variants in order and `selftest`) and makes and checks the SBOM. It runs the same list of smoke tests as the CI build (every subcommand and major mode, including `selftest`). A new subcommand or mode needs a smoke test in both.
* **Release files and verification.** Each release has `TrainPlanningTools.exe`, `TrainPlanningTools-portable.zip`, **`TrainPlanningTools.cdx.json`** (a CycloneDX 1.6 SBOM made by `packaging/make_sbom.py`: the app, Python and every runtime package pinned in the `# the app` section of `build-requirements.txt`, with `pkg:pypi` purls; `packaging/check_sbom.py` fails the build if any pin is missing or differs, and `tests/test_release.py` checks the same) and **`SHA256SUMS.txt`** (SHA-256 of the exe, zip and SBOM; check one with `Get-FileHash TrainPlanningTools.exe`). Where the repository's plan supports it, a **build provenance attestation** is made for the exe, zip and SBOM (`gh attestation verify TrainPlanningTools.exe --repo OWNER/REPO`); where it does not, that step is skipped with a warning. Nothing from the data folder, settings, tokens or planning files is packaged: the spec bundles only the app's own assets under `rstools/`, and `tests/test_release.py` fails if any other kind of file (XML, workbooks, Word, PDF, VPT, logs) appears there.
* **Automatic merge to main and release.** Every push builds the portable exe (lint, type-check, tests, exe, smoke tests; the exe and zip are attached to the run as an artifact). When any branch other than `main` builds green, the workflow's `promote` job merges it into `main` (a fast-forward, or a merge commit if `main` has moved on, which is linted, type-checked and tested before it is pushed; a conflict, a failing check or a version lower than `main`'s stops it with a message and leaves `main` unchanged). This is the same for a branch pushed from any account; Dependabot branches are built and tested but not merged, then builds `main` and, for a new version, publishes the portable exe and zip as a GitHub release `vX.Y.Z`. A version is released once: bump `__version__` in `cwn_compare/__init__.py` for a new release.
  * It needs **Settings > Actions > General > Workflow permissions** to allow GitHub Actions to write to the repository (*Read and write permissions*), and **no branch protection rule on `main`** that blocks pushes (or a rule that lets GitHub Actions bypass it).
  * GitHub's own token cannot change files in `.github/workflows`, so a change to the workflow itself must be merged by hand (a pull request) once. To lift that limit and have the push to `main` start the build by itself, add a repository secret **`AUTO_MERGE_TOKEN`**: a fine-grained personal access token for this repository with *Contents* and *Workflows* read and write.
* Real CWN workbooks, TRENT prints and XML exports are git-ignored, so they are never committed.
