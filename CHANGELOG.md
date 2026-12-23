# Train Planning Tools - earlier versions

The latest versions are in the README's [Version history](README.md#version-history).

## The Qt 6 preview (0.1 to 0.14, before 4.0.0)

The new window was built as a preview beside the Tk window, downloaded from each branch build, before it became the app in 4.0.0. What each preview added:

**0.14** (one zip)
- The build's download is now this zip itself, not a zip holding it, so File Explorer opens it directly. Opened from
  inside GitHub's own zip, File Explorer could ask for a password, although neither zip had one.
- And the fixes in Train Planning Tools 3.42.161 (drag and drop on a busy PC), which the preview shares.

**0.13** (fixes from an audit)
- Live View's own window stands on its own (minimising the main window no longer hides it), and the keys work in
  it: F5 and Ctrl+Return to run, Esc to stop, F3 / Shift+F3 and Ctrl+F in the list, Ctrl+Shift+P to bring it back.
- The train route no longer shows the last train's route after moving on to a row that is not a train, and is
  cleared with the comparison.
- The track map's Regenerate, Trim and Include all pages again run one at a time (greyed while one runs, from any
  map); a map exported as PDF is checked before it is called saved.
- Settings > Rules updates the Section 4 note on the Timing Tools tab; the self-test writes no settings.
- And the fixes in Train Planning Tools 3.42.160 (Timing Tools drops, Stats Pack checks), which the preview shares.

**0.12** (screen readers)
- Every control on every tool page has a name Narrator can read: a test now builds every tool and checks each
  button, label, text box, drop-down, list, table and slider (the track map's side panel heading was the one
  without a name). Still to be tried with Narrator itself.

**0.11** (Live View's route, map and own window)
- Train route: the picked train's whole planned journey under the results - a strip of its timing points with the
  train where the plan has it, and every point's times, platform, line and path, junctions marked - at a time on
  the slider or in real time; Show on track map and Follow on track map open the map there.
- Right-click on a train: its route, show or follow it on the track map, compare its two versions on the map,
  confirm it, copy its name or its differences, step to the next or previous difference.
- Track map view... opens the track map with the XML compared.
- Pop out puts the results in a window of their own (e.g. on a second screen), with Full screen (F11) and Always on
  top; its place is kept, and closing it brings the results back.

**0.10** (Live View)
- Live View, with every task: the comparisons from Stock Tools, Stats Pack and Timing Tools, browsed train by train.
  The list filters and searches, Next and Previous (F3) step between differences, the details show both sides with
  the differences coloured and explained, and Changed rows only hides the rest.
- Confirm (Space) marks a train as checked; the marks are saved by themselves and come back for the same files, and
  Save progress... / Load progress... carry them to another PC. Export... saves the list as Excel, PDF or Word.
- Refresh when a file is saved runs the comparison again a moment after a compared file is saved.
- Not yet: the train route, the track map view inside Live View and its window of its own.

**0.9** (Timing Tools)
- Timing Tools, with every task: the timetable checks (against Network Rail, train prints or an Attune train list),
  comparing train prints or VPTs and Attune train lists, the Section 4 check, comparing Section 4 documents and
  TPRs, and the associations check. Files dropped on the tab go to the task and boxes they suit, PDFs read first to
  tell Section 4 documents from train prints.
- It makes the same files as Train Planning Tools: a test runs a timetable check, a train print comparison, the
  Section 4 check and the associations check through the preview and through the app's own engines, and compares
  them cell by cell.
- It keeps its choices in its own `timetable-qt.json`, which starts as a copy of your `timetable.json`.

**0.8** (Stats Pack)
- Stats Pack, with every task: create a stats pack, mileage for a period, compare two plans, compare two stats packs,
  unit reports and capacity reports. The days, operators and fleets are listed from the TRENT print chosen, files
  dropped on the tab go to the task and boxes they suit, and Saved settings work for it.
- It makes the same files as Train Planning Tools: a test runs every task through the preview and through the app's
  own Stats Pack engine and compares them cell by cell.
- It keeps its choices in its own `statspack-qt.json`, which starts as a copy of your `statspack.json`.

**0.7** (fixes from the first try)
- Adding track map PDFs no longer opens more copies of the preview over and over. The PDFs are read in a helper
  process, which the preview started as a whole new window; its self-test now starts one to make sure.
- Files dropped on the map itself are taken (the map area took no drops before).
- Stock Tools fits the window at its first size: the two columns sit side by side with nothing cut off, and on a
  narrower window the second column goes under the first instead of off the edge. The change types table shows its
  headings in full.
- The *Maps* and *Other operators' files...* buttons no longer draw their arrow over their text.

**0.6** (the gaps closed)
- The map's zoom eases over a few frames, and a drag let go while moving coasts on and slows to a stop; a click
  catches it. Both are at once when Windows' animation effects are turned off.
- A map in a window of its own has *Move to the main window*: the main window's map shows the same place, page,
  time and zoom, and the window closes.
- On opening, the map offers to read again the track maps an older version read, as Train Planning Tools does, and
  lists any whose PDF must be dropped again.
- The trains' bars, boxes and words keep their drawing from frame to frame: they are refilled, not made again.
- Settings > Berthing locations, Berthing notes and Rules are in the preview, so every Settings page is.

**0.5** (measured)
- Measured on the owner's PC (Ryzen 7 7800X3D, RTX 4070, 144 Hz screen), both apps built as exes:
  - the window shows in 0.45 s (0.55 s the first time), against 1.16 s (1.24 s) for Train Planning Tools;
  - left open, it uses no CPU at all (Train Planning Tools 0.2 %), and 95 MB of memory (101 MB), 43 MB of it its own
    (66 MB);
  - the map pans, zooms and plays a busy made-up page (15,000 track strokes, 600 names, 200 trains) at the screen's
    full 144 frames a second, on the graphics card and on Windows' software drawing alike;
  - the download is 50.7 MB.
- Still to be checked on a work laptop: the map on its built-in graphics, Narrator, high contrast and mixed screen
  scaling.

**0.4** (the track map)
- The track map as a tool of its own (Ctrl+M), drawn by the graphics card: drag to pan, the wheel to zoom about the
  pointer, the arrow keys to pan, + and - to zoom, Home for the place. Lines are smooth and names sharp at every zoom.
- Everything the map does in Train Planning Tools: the day, through the day or overnight, the place and its pages,
  the VPT and other operators' files, play, step, the speeds and real time, following and comparing a train, the
  Show ticks and the operator colours, picking a track by hand, and the Maps menu (Add PDFs, Coverage report,
  Regenerate maps, Trim maps).
- New: a tooltip over each train, a minimap of the whole page, a dark map in dark mode, export as a PNG picture or
  a PDF page (never over a file already there), printing, any number of maps side by side (Open in a new window),
  and a List beside the map that sorts and filters the trains at the place.
- If the graphics card cannot draw the map, it is drawn without it from the next start, and the error log says why.

**0.3** (Stock Tools)
- The whole Stock Tools tab: all 11 tasks, with the same checks, messages and outputs as Train Planning Tools (each
  task's files are checked to be the same, cell for cell).
- Reading in the background, as before: the days the CWNs cover, the pairs two folders give, earlier rounds, the
  station book's XML and the other operators' files.
- Drop files anywhere on the tab, or on a box; *Locations on this chart...* for berthing charts; Saved settings load
  and run Stock Tools settings.

**0.2** (the window's frame)
- The menus of Train Planning Tools: Settings, Saved settings, Recent outputs and Help, with the same shortcuts, and
  Ctrl+M for the track map.
- Settings: theme, text size, notices, recent files, file limits, and the fleet, depot, stabling, corridor and track
  map name lists. Berthing locations, berthing notes and rules are greyed until a later version.
- The user guide (F1, with a search), the error log, About, the licences, and the shortcuts list.
- The taskbar button shows a run's progress, its preview has a Stop button while a run goes, and a run that ends
  while you are in another window shows a Windows notification. Recent outputs are on the taskbar button's jump list.

**0.1** (first preview)
- The main window's frame: the tools rail, with Stats Pack, Timing Tools and Live View greyed out as they are not in
  the preview yet.
- Windows 11's own controls, light or dark as Windows is set.
- A first test of the GPU-drawn track map: a made-up busy page pans, zooms and plays at the screen's full refresh
  rate.

## Train Planning Tools 4.x

**5.0.23** - Berthing chart: tab colours and red tabs
* **Date split tabs** are in their part's colour, as on the Calendar, never one of the layout's tab colours (Summer was the same blue as most tabs); the base tab keeps the layout's.
* A date split tab whose trains, times and roads are the same as its base tab's, differing only in unit order or next-day workings, says the split may only be due to an error (May 27: Victoria's summer tab).
* **Red tabs:** a tab with a light orange next-day fault or a broken berthing rule is red, listed in the Notes; it is worked out each time, so the next chart of a plan put right shows the usual colour.

**5.0.22** - Berthing chart: rule checks made exact
* **Date splits:** a diagram version without CET or a wash that runs only in a later part no longer marks the main part's cell, whose own version has it; each part lists the versions it shows, under its own dates. May 2027: 12 lines moved to their own part, and one wrong line went.
* **Blocked roads:** a road is flagged as blocked only when a unit on it comes in or leaves while the other road holds too much, not whenever both are used on the same night (Horsham's No. 3 Down Siding: 2 false flags gone). Horsham's *8/4* likewise.
* A TPR named *TPR ...* is no longer called *TPR TPR ...* as a rule's source.

**5.0.21** - Berthing chart layouts and capacities, unit reports checked again
* **Berthing chart:** *Rows for each berth* (`--rows`): *As built*, *To each berth's capacity* (a row per 4 cars; 13 to 16 cars: 4 rows) or *To the units shown*; a note with no room becomes a hover note, its berth's name ending *(note)*. Victoria platform 15 holds 12 cars. At Horsham No 2 Carriage (*8/4*) another formation blocks Down Siding South. Preston Park's sidings hold their capacities together. A siding's road reads *road 2*, not *platform 2*.
* **Unit reports:** *Carry over the week* repeats only units followed Monday to Sunday (TLGN: 26 flagged, not 1,961); MAINT units and units that never run are not held to the limits.
* **Major depots:** *Assume units at the major depots get a wash, CET and fuel* (`--depot-acts`, off unless ticked), for unit reports and chart highlights.

**5.0.20** - Berthing chart: fewer false alerts, and Brighton's Down Sidings shown
* **Next-day checks:** a train that turns back at a signal just outside a station now counts as coming in from that signal's side (placed from Network Rail's TPS model), so Barnham's platform 1 is no longer flagged every night. One that turns back through a yard on its way in (Streatham Hill's Up Sidings) gives no end, as the yard may lead to either.
* **Worked out from the berths:** two units that leave together and do the same work all day can take each other's diagrams without being listed (East Grinstead). Where the XML names no road, a unit Attune's notes keep for a later working is left for it (St Leonards' depot, where each unit stands two nights). On the December 2026 timetable, 4 differences are listed, not 27.
* **Brighton Down Siding:** Down Sdg No 1 (roads 1N and 1S) and No 2 (road 2) now show the Thameslink units that stable there.
* **Date splits:** a note the main part already lists is no longer listed again for each part.

**5.0.19** - Unit reports: units followed by the siding or platform they stable on
* **Next-day workings without a number (most TLGN diagrams):** a unit is now followed by the siding road or platform where it stables, read from the TRENT print's AP and DP columns (S2, 10, and 8F / 8R for the front and rear of a platform), to the train that leaves that road the next day. Whole trains are matched together, and in a train of two or more units the unit at the front on arrival leaves at the rear, as against the buffers. These links show as *>* and *Siding or platform* under *Linked by*, not as inferred. On the SNGX plan with the XML's next-day numbers set aside, 437 of the 511 such links the XML also gives agreed with it; before, 78 were made.
* **Depots and sidings with no road shown:** a unit's cycle ends at the major depots' own roads, where units are sorted out on the ground (Lovers Walk, Selhurst, Stewarts Lane, Hornsey, Three Bridges Thameslink Up depot, Bedford Cauldwell depot), rather than the unit being listed as missing its next-day number. Their sidings are paired like any other. Where the print shows no road, a unit is paired only when its train is the only one of its kind there; otherwise its cycle ends there too, as at a depot. One that ends its cycle at a depot with no WASH, CET or FUEL shown there is listed on *Next-Day Checks*.
* **Next-Day Checks:** units that stood together on one road and could form the same diagrams share one row, with a *Location* column. The TLGN print of December 2026 now gives 29 rows, not 954. A stabled unit is matched to the nearest day first.

**5.0.18** - Live trains: Victoria's wrong signal lines taken out
* **Victoria (VC):** eleven of the signals in the Open Rail Data wiki's Victoria table (265 to 274, 266 and 4001) did not match the train describer: in two days of recordings their bits never changed as those signals, or any signal near them, would. Live no longer shows them from the table and learns those bits instead, as it does for any bit no table names. Victoria's routes were checked the same way and are right.
* **Weekly signalling job:** last week's file now sits under the app's own tables, so a table line corrected in a release is not put back by the following week's file.

**5.0.17** - Live trains: signalling tables for 15 more areas
* **Signalling tables:** Network Rail's signalling output lists for 15 more train describer areas, from the Open Rail Data wiki, are now built in: Ashford (A2 and AD), Stratford (Q1), Shenfield (Q2), Colchester (CC), Coventry (CV), East Hampshire (EH), East Kent (EK), Gloucester (G2), Norwich (NM), Bexley (BX), BP, W2, X3 and Sutton (SU). That makes 96 areas and about 8,400 signals that show red or green as soon as Live hears them, with no learning. Each list was checked against two days of recorded train describer messages before it was added; lists that no longer match the railway were left out.

**5.0.16** - Live trains: more signals coloured on the map
* **Signalling tables:** six more train describer areas come built in, read from the Open Rail Data wiki pages that set their tables out differently (Inverness, Liverpool, Crewe South, Crewe Independent Lines, Westbury and Bowesfield), so 81 areas in all. A saved page in any of those layouts can also be added in *Settings > Accounts and keys*.
* **Signals on the network:** a signal Live knows is matched to the map's signal of the same number up to 100 m away, not only within 30 m, so far fewer show as a second dot beside a plain one.
* **Shared signalling:** the GitHub job that learns signalling for every copy now listens three times a week for five and a half hours (a weekday morning peak, a weekday evening peak and a Saturday), not once for four.

**5.0.15** - Network map: signals no longer look red when Live does not know them
* **Track map:** a signal whose aspect Live trains has not learned is now drawn in the map's own ink, not red. Most signals are not learned, so the map looked as if most were at danger; red and green now mean only what Live has heard.

**5.0.14** - A polish and tidy of the change summary and the moved tasks
* **Summarise the changes between two timetables:** Side by side follows Timing Tools' Show and Service groups choices; a summary that leaves changes out no longer overwrites the kept change history; a VPT for one timetable only is refused on the command line and in Side by side as on the page; a train that now starts further back says its start changed, not a dwell; a diagram with no unit type no longer gives a blank formation; the unit type line no longer says *was* twice; the order is *Largest first*; a summary that finds nothing of the kind chosen says so, and counts only the trains shown.
* **STP macro workbook:** adding berthing to platform workings with an Attune XML works again; since 5.0.12 it stopped with *Index out of defined range*.
* **Dropping files:** a timetable's XML dropped after its VPT joins it in Old timetable.
* **Trains at chosen locations (Stock Tools):** the choices saved on Timing Tools before 5.0.8 come across once; a problem puts the cursor on the choice it is about.

**5.0.13** - Berthing chart: no order flag for units doing the same work
* **Unit order:** two units of one type that would leave in each other's places are no longer flagged when their diagrams do the same work all day (the same trains, end and activities, so they stay coupled): the train is the same whichever unit works which. The next-day list's *Unit order* sheet says so in its *Why*.

**5.0.12** - Berthing chart: MAINT units left off, fewer false notes
* **MAINT units** are left off the chart unless *Show MAINT units* is ticked (`--maint`), and are not checked for missing activities.
* **Stabled units:** a departure no next-day note leads to, which a unit of its type stabled at the same place (ending there with *Stabld*) can form, is no longer filled as a fault; the Notes list it apart.
* **Attach and detach:** an ATTACH or DETACH that a unit joining or leaving the train records counts, so a formation change Attune has is no longer listed as missing.
* **Next-day notes:** of two notes for the same day, the one naming a diagram that starts where the unit berths is followed (the chart, the next-day list and the STP macro workbook alike).

**5.0.11** - STP macro workbook: quicker in Excel, and it says how long each step took
* **Speed:** Excel no longer recalculates every open workbook after each cell a macro writes (each saved copy keeps the planner's own setting, its formulas worked out); the Data sheet's lists are looked up at once rather than read from the top each time; text with nothing to clean is no longer rebuilt.
* **Last run:** the Trial sheet's *Last run* row says how long each step of the last button's run took (reading, comparing, marking, saving; *Check RSIDs* too), to find what is slow on a planner's PC. A run that stops puts Excel's calculation and status bar back.

**5.0.10** - Change summary: each train's formation and seats
* **Summarise the changes between two timetables:** each train's row gives its formation now and before, unit by unit, with its cars and seats and the seats gained or lost; an added or removed train's row gives its formation.

**5.0.9** - Berthing chart: coupled units kept together, fewer false notes
* **Coupled units:** where units come in on one train and leave on others, the rows keep every train's units together, front first, wherever that can be done (another unit could stand between the two units of a train out, with its time on the rear one).
* **No unit linked:** a departure with no unit linked into it that leaves coupled to units on the chart goes beside them, not in the first empty cell on the road.
* **LTP and STP:** units of an LTP and an STP diagram on one train count as coupled, on one road (the STP's), in the chart and the next-day check alike; the check no longer says one is not at the end of the road.
* **Next-day notes:** where a diagram's soonest note names a diagram that does not run that day, its other note is followed, so the unit is not shown with no next working; a note whose day code names the day comes before one with none (the chart, Stats Pack and STP macro workbook alike).

**5.0.8** - RSID checks; change summary causes and options; two tasks moved
* **Timing Tools > Check every passenger train's RSID:** a VPT or RSID list (CSV or Excel) checked against the RSID process for the December 2027 timetable: no RSID, wrong brand or portion, a number used twice a day, odd/even, the range and its service group's stations, the same journey on other days and date ranges, Q paths, attaches and detaches, the STP rules (changes, replacements, new trains, cancelled RSIDs) and, against an earlier timetable, changed RSIDs and time bands. The workbook adds suggested RSIDs, a register and the changes since the earlier timetable. Also `rsid-check`.
* **STP macro workbook:** a sixth function, *Check RSIDs*, makes the same checks on the VPT or RSID list chosen on the front sheet.
* **Summarise the changes between two timetables:** each retime or section change says where the time comes from: start, dwell or running time, and with each timetable's VPT the engineering, pathing, performance and adjustment allowances and SRT. Formation changes give the whole formation with cars and seats. New options: passenger trains only, major changes only, chosen service groups, a simple layout (a line a service group), order by service group.
* **Two tasks moved to Stock Tools:** *Check unit diagrams and trains for possible merges* (from the Stats Pack) is beside *Check the date splits*; *List the trains at chosen locations* (from Timing Tools) is by *Station books*. Side by side too.

**5.0.7** - STP macro workbook: Compare no longer runs for hours
* **Compare two CWNs or platform workings:** the lookups it keeps grew slower with every train read, so a large CWN in 32-bit Excel could run for well over half an hour with nothing on screen; they now stay quick at any size, and steps only the app's own checks use are skipped. On test CWNs of 600 trains it is several times faster than 5.0.5 (the gap grows with the size). Add berthing's lookups are fixed the same way.
* **Progress:** every button shows what it is doing on Excel's status bar (the tab it is reading or marking), so a long run no longer looks frozen.

**5.0.6** - STP macro workbook: a review for safety, stability and the app's results
* **Safety:** planners' files open with their own macros switched off; text from a CWN, workings or XML goes into cells as text (never a formula or a number); text past what a cell holds is cut with a note; a copy is never saved over a file, hidden ones included, and the compare's working copy is the macro's own in the temporary folder.
* **Stability:** a protected tab is unprotected when it has no password, else left unmarked and named; a results sheet already there gets a new name; damaged numbers and times no longer stop a run; a too-large XML for 32-bit Excel, or Excel running out of memory, is said in plain words; the compare tidies up after an error and refuses the app's own comparison as the earlier file.
* **The app's results:** day tabs such as *SuO_13.12.26* are read; one tab a day is checked; times typed as *0550* or held as a date are read; a compared copy holds values, not formulas; a diagram crossing midnight is placed as the app places it; Add berthing keeps every check line on a *Berthing checks* sheet.
* **Checks:** the workbook's build makes Excel compile every module, so a fault stops the build, not a planner's button; tests refuse names and arguments Excel's compiler refuses.

**5.0.5** - STP macro workbook: made again in Excel
* **STP macro workbook:** Excel stopped with *Compile error: Expected variable or procedure, not module*, so the workbook was not made: the name of the front sheet clashed with the macro module called Front (Excel reads names without regard to case). Renamed, and a test now refuses any name spelt as a module's.

**5.0.4** - Clearer task lists and names
* **Timing Tools > Timetables:** the run button says what the ticks will run (*Run the 2 ticked checks*); *Check everything for this timetable* only when every check is ticked.
* **Task lists:** Stock Tools in four groups (*Compare*, *Platform workings*, *Make and arrange CWNs*, *Berthing charts*), *Check the date splits* beside the CWN tasks. Timing Tools has a *How the plan ran* group (running, delays, crowding, robustness); associations sit with the timetable checks, trains at locations with prints and lists. Stats Pack's names are shorter, the detail shown on hover; the merge check is under *Reports*.
* **STP macro workbook:** now a Stock Tools task, *Create the STP macro workbook*, in place of the Help menu item. *Check map speed* is on the track map's Reports menu only.
* **Names:** *Compare the stats packs of two plans*, *Compare two stats pack files you already have*, *Add a new round to an earlier CWN comparison*; run buttons *Check against Network Rail*, *Check against train prints*, *Check against train list*, *Check the changes worked*, *Compare two CWNs or platform workings*. Settings' *Rules* page is *Section 4 rules*, and the Settings menu also opens *Crew rules*. The station book's *Timetable name*; *VPT:* or *VPT (optional):* on every box that takes one; the delay check's name hint shows *[trains]* until trains are typed.

**5.0.3** - Berthing chart: fewer false flags, clearer hover notes
* **No unit linked:** a departure after a day the XML has no diagrams for (part of a week, or a new timetable's first morning) is not flagged. A unit standing several days shows *Berth* on each.
* **Date splits:** split diagrams on dates that never meet may both form one diagram (in the unit report too); a departure another date version forms is not flagged. Across a timetable change the new one's own workings win.
* **Next-day notes:** a note per day code (*MSX*, *SO*): the day's own is used in the chart, the Stats Pack's unit report and CWN from XML.
* **Hover notes:** the train out's cell names its units and the diagram the unit came in on (*Previous day BI109*). Trains show where they start or end, not a signal.
* **STP macro workbook:** if Excel stops at a message while making it (hidden, it waited up to five minutes, so nothing seemed to happen), the window now says at once what Excel said.

**5.0.2** - New map data, and the weekly speed restrictions job starts in time
* **Map data:** Network Rail's track model of 23 November 2026 (about 92 km more track, 300 more sets of points, 350 more buffer stops) and the BPLAN of the December 2026 timetable (newer running times and timing points). Help > About shows the new dates.
* **Weekly speed restrictions:** GitHub starts this project's scheduled jobs hours late, so the Friday job that collects the week's speed restrictions for Live missed 06:00 on 11 and 18 Dec. It now starts on Thursday and keeps itself going until it is listening at 06:00 on Friday.

**5.0.1** - A polish and tidy-up
* **Fixes:** a damaged rule book no longer stops a berthing chart; a typed break such as *PNB 30m* no longer stops the date splits report's crew tabs, whose times past midnight now read *25:10* as the crew lists do; *5.34+1* keeps its next day in the platform workings; stopping *Check this PC...* while it times the map puts the map back.
* **Change check:** changed trains are read on a weekday they run, so a Monday-only or Friday-only change is seen.
* **STP macro workbook:** a workbook already open is named rather than Excel's own error; a failed run closes what it opened; one 1,000 MB limit for the XML.
* **Words:** every Settings button reads *Open Settings...*; *Name the date splits...* on both pages; log lines start *Warning:* or *Note:*; *Compare with* names the timetable set.
* **Packaging:** only tracked files are bundled, and pip itself is installed from hashed pins.

**5.0.0** - A fifth audit, the platform workings check, timetable work and the STP macro workbook
* **The change check, change summary and delay check** measure real running at stations named by HSP or Live, keep a train's other journeys on STP days and match clock-change Sundays.
* **Berthing chart:** units of date splits that never run together count once (no needless ATTACH or DETACH), departures fill the gaps left by units with no next working, and a road change within one berth stays on one row. A chart for chosen dates now has missing activities, berthing rules, other operators' trains and the front page. The built-in chart has the rule book's and TPRs' capacities.
* **Crew:** the robustness check links crew reliefs from the prints; cancellations go by Great Britain's time.
* **Date splits report:** a headcode used twice is paired journey by journey.
* **Coupled units:** station book, CWN from XML, Stats Pack allowances and track map count only the units of Attune's coupled lists running together on the day. CWN from XML prints rows bold as TRENT does.
* **Platform workings check** (Stock Tools, `workings-check`): clashes, length, re-occupation margins.
* **Timetable work** (Timing Tools, `timetable-work`): trains, diagrams and crew turns changed at each timetable change, splits included, against the change before.
* **STP macro workbook** (Help, `stp-macro`): five of the app's tasks as Excel macros, for STP planners without the app.
* **Damaged files** (crew prints, timetable sets, the running record, backups, the file exchange) are refused in plain words.
* **CWN writers:** text starting with = stays text; files are never written over.
* **December change date:** the Sunday after the second Saturday.
* Small window and command line fixes.


**4.60.0** - Trains at chosen locations, and a berthing chart for chosen dates
* **Trains at chosen locations** (Timing Tools, Side by side, `trains-at`): every train at the locations named, a tab each, on a date or a range of dates, with times, dwell, platform, line, operator and stock. Filter by operator and by calls, stops, passing or empty stock; compare dates or timetables; add real dwells from Live and HSP.
* **Berthing chart for chosen dates** (Stock Tools, `berthing --period`): the chart over real dates, up to a whole timetable, with dated headings, a sheet for each location, each week or both. Each STP XML runs on its own dates; across a timetable change the old working ties to the new.

**4.59.0** - Berthing chart: CET and wash where they can be done, timed washes, capacity at one time, and no gap between portions
* **Missing activities:** CET is looked for only on a place's CET roads and a wash only where there is a washer; sidings with neither are no longer marked.
* **Timed washes:** each shunt into sidings is checked against the rule book's *Shunt Moves* time with a wash: *Wash* (the time but no WASH), *Wash without the time* (magenta) and *Wash could fit* (room for one, silver).
* **A cell is filled only for a problem at its own berth;** one elsewhere is listed in the Notes only.
* **Over capacity and blocked roads** count the cars on a road at one time.
* **No gap between portions:** a unit leaving a berth in place of one from another road shares its row.
* **Colour key:** a date split's own colour no longer says *Changed in an earlier round*.
* **Date splits report:** a train renumbered between two parts, the same journey at the same times, is compared call by call.

**4.58.0** - Crew turn splits moved to the date splits report and choosing the checks to run
* **Date splits report, Crew turn splits:** with the *Crew* tabs chosen, a new tab lists every crew turn printed as more than one version (by days, dates or both), compares each version's crew work with the first and says in words what differs. Line day codes, unit types and unit diagram numbers do not count. Versions that could be one get the merged version's days and dates, and the notes another version has.
* **Merge check:** its *Crew turn splits* tab, added in 4.57.0, is taken out; its crew turn merges are as before.
* **Timetables page, Checks:** tick the checks *Check everything for this timetable* runs for a set (kept with it). A line under the ticks names the files they still need. On the command line, `timetable-set save NAME --checks ...` and `timetable-set check NAME --checks ...`.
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

**4.54.0** - Track names, platform numbers, sample files and the window's parked gaps (stage 12, first part)
* **Track map:** zoomed in, hover over a track for its name (*Up main*, *Down slow*...), ELR and track ID, the mileage there and any third party's share; further in, platform numbers are written on the platforms.
* **Live trains:** the speed restrictions line names the route groups held and says when a group's are over a week old.
* **Try it with sample files** at the end of each page's Timetable line: made-up files in the task's boxes, to see what it does.
* **Parked gaps:** *Dates on cover* for a blank berthing chart; a round takes the first colour the chart does not use (window and command line alike); Left, Right, Home and End on the option pills; the Stats Pack refuses a negative mileage flag and a time window with the same two times, as the command line does.

**4.53.0** - Timetables page, the Timetable line and one menu for any train (stage 11, second part)
* **Timetables page** (first in the side list, Ctrl+T): make a timetable set, choose its files once, pick the earlier timetable, see its date split parts with their likely cause, name and colour them, and run *Check everything for this timetable*. The page keeps each set's last check.
* **Timetable line** under every tool page's title: choose a set once and every page fills its empty boxes from it; *Fill from the set again* replaces what is there.
* **One menu for any train**, in Side by side's list and on the track map's network: show it on the map or live, its unit diagram, its crew turns, compare it with the earlier timetable, or open the delay check for it. Greyed items say why.
* **Change history** sentence now also in the change summary's Word report, under the train's group; a retime is matched at the place it changed.

**4.52.0** - Timetable sets and checking everything at once (stage 11, first part)
* **Timetable sets** (`timetable-set`): a period's files chosen once (Attune XMLs, VPT, TRENT and crew prints, compendiums, CWNs, loadings, Section 4, the associations tracker), with its date split parts worked out once and again only when an XML changes. The window's page for them waits on your view of the mock-up.
* **Check everything** (`timetable-set check`): every check a set's files allow (date splits, merge check, Section 4, associations, and against the earlier set, the change summary and crew changes), into a new folder with one checklist saying what each found. A check that fails is noted and the rest still run.
* **Change history:** each change summary keeps its train changes on this PC, and *Did the changes work?* adds its verdicts. A later summary that adds a train back, removes it again or retimes it back says so in Details, with what the earlier check found.

**4.51.0** - A summary sheet and better printing
* **What was compared:** reports that had no summary now open on a *Summary* sheet: the files read and their dates, the choices that change the result, and what was found. This covers the changes sheet, the associations tracker, the Stats Pack (before its *Glossary*) and the unit reports, the delay, crowding and robustness checks, crew changes and crew cancellations. Reports that already open with a summary keep theirs, and the station working book has none.
* **Printing:** a sheet wider than an A4 page now prints landscape, one page wide, with its heading rows on every page; a narrower one repeats its heading rows. Excel still decides where pages break, and nothing changes on screen. A sheet with its own page set-up keeps it, so a planner's CWN copied into an output and the platform workings print as before. The Stats Pack comparison's *Differences* tab repeats its table heading.

**4.50.0** - Inputs and outputs
* **Files go where they belong:** dropped anywhere, a TRENT crew print or a crew diagram compendium opens *Settings > Crew rules* and is read there, and a Section 4 PDF dropped on a page with no box for one moves to Timing Tools. Each is known by what is in it, not its name.
* **Checks before a run:** the station working book checks its stations are in the XML before it starts, not part-way through.
* **One list of file types** behind every *Browse...* window, so each kind of file is offered the same way in every box.
* **The station working book takes a VPT** in the window, as it already did on the command line. A VPT has no unit diagrams, so the book has no stock or inward workings and keeps every train, whichever operator is chosen; the run says so. Other operators' Attune F3 prints (PDF or Word) can be added for berthing charts and platform workings.
* **Two timetable periods:** comparing train prints or VPTs of different periods (December against May) no longer shows every train with its *From* and *Until* dates changed; the report says the dates were left out.
* **Changes the Section 4 output:** *Places Not Checked* has a *Line of route* column and is sorted by it; a place on two lines of route is listed under each.
* **New in a file's layout:** when an Attune XML or VPT, a Network Rail CIF, a TRENT crew print, a compendium or GTR's loadings has something this version does not read, the run's Details (and the command line) end with a *Note:* naming it. Today's files give none.

**4.49.0** - Reports for crew diagrammers
* **Risky crew changeovers:** *Check how robust the plan is* (`robustness --check crew`) has a fifth check: each place where a crew leaves one train and joins another (from the crew prints read under *Settings > Crew rules*), measured against real running like a turnaround, worst first: how often the incoming train was too late for the walk, the knock-on minutes, the gap needed nine days in ten, and whether it follows a tight unit turnaround.
* **Changes for crew:** *Summarise the changes between two timetables* can also save a workbook for the crew diagrammers (`crew-changes`): by depot, the turns each changed train touches, connections and breaks cut, sign-on and sign-off moved, trains sent where a depot's turns do not go, and unit types its turns do not use.
* **Relief points and walking** (`crew-reliefs`): where units stand at the relief points long enough for a crew change, by station and hour, with the walk between platforms and to signing on (the compendium's walking times, the sign-on allowance, or an estimate from the map, and which it is).
* **Crew cancellations** (`crew-cancellations`): trains cancelled for a crew reason in the running record kept while Live was on, traced to the crew prints' turns and depots, by turn, depot, day and hour, and whether each was cancelled before it ran.
* **Compendiums:** a compendium only in PDF (the GN/TL drivers' compendium) gives its walking times; the route codes file (D006-B) gives the route codes and what keeps each up, and the Route Knowledge tab counts a place as known to a depot when a route code its turns sign names it.

**4.48.0** - Combine the CWNs of timetable periods
* **A new task, *Combine the CWNs of timetable periods*** (Stock Tools; on the command line `cwn-periods`), lays out the CWN of the first timetable period with each later period's: the trains a period changes, adds or no longer runs, compared day by day, so day versions grouped differently are not a change. Each period's name and dates come from its cover.
* **Merged** puts a period's version of a changed train under the first one's, with its days, and an added train at its time; **separate** adds a tab for each period beside each location tab, with its whole working or only its changes. Changes are highlighted in each period's colour (the cells, the whole rows or none), and a note says what changed, in full or in a few words. A change to unit diagram numbers alone can be left out.
* **Platform workings** are combined the same way, each day's tab with the same day's. **Create a CWN from an Attune XML** (4.47.0's `cwn-build`) is now a Stock Tools task too.
* **From the XML** (`--xml`): with only the first week's CWN from TRENT, each date-split part of the Attune XML is built for one week and compared with the first week built the same way, and what changes is laid onto TRENT's own rows.
* **Every change** (`--all-changes`): a train that changes only where the CWN does not show (its other calls, lines, allowances, activities...) has its headcode marked and a note, from each period's VPT or the XML's parts.

**4.47.0** - Create a CWN from the XML
* **A new command, `cwn-build`,** makes a CWN from the Attune XML for one week of the timetable, in TRENT's layout: a tab for each location with every train that starts, calls or passes there, its units (coupled units in brackets, each portion's end in square brackets where the train divides), PM, its inward working and S, C or P. Units whose diagram ends there get a Berth row with their next working, and days alike share one row with its DAYS code.
* **With the VPT** (`--vpt`), its activities show where a train reverses, attaches or detaches, as TRENT marks them. **With an earlier CWN** (`--learn-from`), its place names, tabs and route lines are used: a train takes the *(via ...)* lines of a train on the same route.
* Against May 27's SX CWN, on the trains both have: start, call or pass, platform, inward ID and route lines agree on over 99% of rows, times and destinations on 97%. Most of the rest are changes made to the plan since. The AM column, berth positions, joined portions in FROM and activity notes are not made yet.

**4.46.1** - Date-split highlights no longer share a colour with rule and activity marks
* **Each date split now has a colour of its own** on the berthing chart. The first ones were turquoise, lavender and pink, the same as *Blocked*, *Over capacity* and *Stabled*, so a split's changes and those marks could not be told apart. A split still on one of the old colours that a mark uses is moved to a colour of its own; one you chose yourself is kept.
* **The colour key** no longer counts a broken berthing rule as a change: a base tab with rule marks no longer says *Changed in* a date split.
* A run warns when a date split's colour, chosen under *Name the date splits...*, is also a rule's or a missing activity's.

**4.46.0** - The order of coupled units as they leave a berth
* **Unit order** (new sheet in the next-day list): every train that leaves a berth with two or more units, with Attune's order (front first), the order the units stand in on the road and *Same*, *Reversed* or *Other* (red) or *Not confirmed* (grey). The week is played out on each road, so units that stand for several nights keep their order, and each date split has its own rows.
* **Nothing is guessed:** an order counts only where the road's ends are set by you in *Road ends...* or given alike by two sources with none saying otherwise: the berthing chart's LE / CE notes, Network Rail's TPS track model, buffer stops in Network Rail's network model, and the ends the trains use. A stay the XML gives no platform or road for takes the chart's road where it has only one there.
* **Roads to confirm** lists every road that would settle an order, with each source's answer and a map link. Set it once in *Road ends...*; it is kept for every run.
* **Formations to check** lists trains whose diagrams give their units in different orders, and units kept coupled through a turnround whose order does not swap exactly when the train reverses.
* Checked on the real timetables (departures of two or more units: same, reversed, other, not confirmed): May 2027 60, 9, 2, 489; Week 37 49, 5, 3, 525; December 2026 76, 3, 0, 493; May 2026 62, 7, 1, 500. Most not confirmed are stays the XML gives no road for at places with several roads.

**4.45.1** - The berthing chart shows the plan as Attune has it
* **Units are paired as Attune's notes pair them,** whatever *Next-day workings from* is set to. With *The berths*, the units are also worked out from the berths, and the Notes list each one that would pair differently; the chart itself no longer changes. A chart made to check the plan now shows the plan, even where it does not work.
* **Each end on its own road:** a unit that Attune has leaving from another road than the one it berthed on is shown arriving on its road and leaving from the other, both filled light orange and listed in the Notes.
* **Departures no unit is linked into** (no diagram's next-working note leads to them, such as a maintenance move out of the sidings) are shown on the road they leave from, with *Berth* for any days the unit stands there first, filled light orange and listed in the Notes under *Departures no unit is linked into*. Maintenance moves of this kind were left off before.
* **Hover notes** (*Notes on each cell*): *Show unit numbers* now also names the diagram the unit works next (*Next day BI20*), or both diagrams where the berths and Attune's notes give different ones. The trains line marks its times *in* and *out* (*1A23 Brighton in 22:28 → 2B05 London Victoria out 05:42*), and a light orange cell's note says why it is filled.
* **Add a colour key to each sheet** (new option for a new chart, a round or a comparison; `--colour-key`): beside each sheet's grid, a key to the colours used on that sheet only, from unit types' text colours to each round's changes.
* **Checked against the XML:** on the May 2027 XML, every one of the 966 overnight arrivals and 966 departures at a chart's locations is on its own road, day and time, with either *Next-day workings from* choice.

**4.45.0** - Check how robust the plan is
* **A new Timing Tools task** (*Timetable changes > Check how robust the plan is*) and the `robustness` command: give the Attune XML of the plan that ran, choose a check and where real running comes from, and it saves a Word report and a workbook. Give a new plan's XML too and each check shows how the same running would treat it.
* **Tight turnarounds:** each unit's arrival and next working, how often it came in too late to leave on time, the minutes it passed on, and the margin that would have worked nine days in ten. The TPRs give each station's minimum turnaround, else 4 minutes.
* **Connections:** at the stations in the data folder's `robustness_rules` interchanges list (drafted with GTR's main interchanges, 5 minutes to change and 30 minutes' longest wait, for you to change), how often each booked connection was missed and how long people waited instead.
* **Platform use** (Live records): trains that stayed longer than booked, the trains held outside while a platform was taken, and pairs booked into one platform close together.
* **Replay delays** (Live records): last rail period's estimated first-cause delays carried through the unit diagrams and, with the crew prints read in Settings, the crew reliefs; each incident counts up to 30 minutes and days of widespread disruption are counted, not replayed. The report first shows how close the replay comes to what really happened.
* **Side by side** lists the chosen check's rows, the worst first. The guide has a section for each.
* **Train describer recordings** are kept for 8 weeks (about 2.7 GB), not 14 days.
* Checked on the May and December 2026 timetables with six days of Live records: 8,371 unit links, and the replay of the plan that ran within 3 minutes of what happened for 81% of trains.

**4.44.0** - The network view on Network Rail's 2025 track model
* **Tracks from the 2025 track model:** every track now keeps its ELR, track ID, direction, owner and mileage. Track owned mostly by others (a port, a depot owner) is drawn faint. One command rebuilds the tracks, mileages, points and mileposts from the track model's shapefiles (`python -m rstools.network.trackmodel`), says what changed and moves the reviewed tracks across.
* **One dot a signal:** Network Rail's numbered signals (TPS) first, OpenStreetMap's only where TPS has none, each red or green where Live trains knows its aspect. Signals on a track of the other direction were moved to their own.
* **Live trains keep to their own way:** between timing points a train is put on a track of the direction it runs first, where the line's Up is known.
* **Fewer labels:** only whole mileposts are written until well zoomed in.
* **How new the map data is:** Help > About lists each kind of map data and its date. Station places are refreshed from NaPTAN (16 December 2026), OpenStreetMap's details are tidied onto the new tracks and TPS is matched to them again.
* **A weekly data watcher** offers NaPTAN's changes as a pull request and opens one issue when other map data is due for a refresh.
* Every output is the same as in 4.43.0.

**4.43.0** - Check crowding and performance
* **A new Timing Tools task** (*Timetable changes > Check crowding and performance*) and the `crowding` command: give the Attune XML, GTR's loading files for one or more periods, the days and where real running comes from (the Live records on this PC, HSP, both or none), and it saves a Word report and a workbook of every train.
* **The worst trains:** each train is ranked on crowding (capacity used at its busiest point, days full, minutes with people standing), on delays (minutes late at the destination, minutes lost on the way) and on runs with no arrival recorded, and on all three together. Each count is matched to the part of the timetable its date falls in. The Department for Transport's crowding measure is given by city and peak where it applies.
* **Suspected reasons, as evidence:** fewer units than planned, the train before cancelled or late, a long gap in front, busy stations neighbouring trains skip, loads grown and long stops at crowded stations.
* **Fixes:** lengthen, swap units, add a stop or retime, each checked against the unit diagrams, platform lengths and the compendium's attach allowances, with the crew turns it touches and what was not checked. Fixes wait on the unit formations and platform lengths you confirm in the data folder's `crowding_rules` lists.
* **Headways and turn-rounds from the TPRs:** give the routes' Timetable Planning Rules (optional) and a retimed train keeps each place's headway, and units each station's minimum turn-round for their class and length. Where the TPRs give none, 3 and 4 minutes are kept and the report's notes list those places and why.
* **Also:** Side by side lists the worst trains; the network view can colour the plan's trains by how full they were in the last check (Show > Network: colour the plan's trains by how full they are; only each train's percentage is kept on this PC); a guide section, and the check in Help > Check this PC.
* Checked on the May 2027 SNGX timetable with the 2026-27 P08 loadings and four routes' TPRs: 4,325 trains, 3,682 counted, about 70 seconds.
* Every other output is the same as in 4.42.1.

**4.42.1** - HSP answers again for times that end on the hour
* **Check running against the plan and Delays for chosen services:** a time range was asked of HSP in pieces of an hour, and one ending on the hour (07:00 to 08:00) left a last piece of one minute, which HSP refuses. The check then stopped with *HSP did not answer (error 400). It is sometimes busy*. The last minute now goes with the piece before, and an error 400 says HSP refused the question.
* HSP's records on the Rail Data Marketplace start on 1 June 2026: an earlier date finds no trains.
* Every output is the same as in 4.42.0.

**4.42.0** - Did the changes work?
* **A new Timing Tools task** (*Timetable changes > Check whether timetable changes worked*) and the `change-check` command: give a change summary with its Reason lines filled in, the two timetables, dates before and after the change and where the runs come from (HSP, the Live records on this PC, or both), and it writes a Word document with a verdict for each reason on each kind of day: *Improved*, *Worse*, *No clear change* or *Not enough data yet*, with its likely range.
* **How it judges:** the changed trains against similar unchanged trains (the same way through the same place at nearby times) before and after the change, so the season, the weather and disruption on the route cancel out. Bank holidays and Christmas are left out, and days of major disruption are left out of the headline with a line giving the result with every day kept. At least 4 weeks of each kind of day after the change are needed, and the report says how many more days would settle it.
* **Beside each verdict:** Time to 3 at the place, the trains' journey and arrival times as run (so time added to the plan shows), knock-on to the trains just ahead and behind, the first two weeks after the change, the runs recorded, and a warning when the changed trains were at their worst just before the change. Reasons it cannot read are listed with the wordings that work; crowding reasons show the loads before and after from GTR's loading files.
* **Side by side** lists the same verdicts. The guide has a section for each.
* Release checks: the output check opens Word files through PDF in LibreOffice (its text export looped and filled the disk) and cleans up after each file. Every other output is the same as in 4.41.0.

**4.41.0** - Summarise the changes between two timetables
* **A new Timing Tools task** (*Timetable changes > Summarise the changes between two timetables*) and the `change-summary` command: give the old and new timetables' Attune XMLs and it writes a Word document that groups the changes by what they share, largest first: the same retime from the same place across a service group, a section's running time, calls added or dropped, a station's platforms, trains added or removed in a time band, renumbering and routes, formations and unit types.
* **Followed through to the unit diagrams:** how many diagrams work each group's trains and how many changed, and the units whose next working changes or whose turnround gets tight. A one-train pathing tweak is listed under *Smaller changes* unless it squeezes its unit. Figures before and after give the trains, unit diagrams and most units out at once on a Monday, Saturday and Sunday.
* **Evidence,** each optional and always labelled: both issues of the TPRs and of Section 4, real running in the old timetable from the Live records on this PC, and GTR's loading files. A group with none says so.
* **Reason lines:** each group has one to fill in. Give a finished summary next time (*Earlier change summaries*, `--reasons-from`) and its reasons are suggested wherever the same change turns up again.
* **Side by side** has a read-only list of the same groups. The guide has a section for each.
* Checked on two real timetables, May and December 2026: 552 groups, crowding evidence on 275 of them, and the document opens in LibreOffice (230 pages).

**4.40.1** - Help > Check this PC... measures the same map on every PC
* **Map speed:** the check now always measures the network view over London and the South East at one zoom, whatever the track map showed, waits until it has finished loading, and puts your map back afterwards. The report line says which map it measured, so a home and a work report compare (a local track map at home and the whole network at work did not).
* A part of the map check with almost nothing to draw (playing with no plan open) is left out of the line rather than shown as 0 frames a second.
* GitHub's refusals to the file exchange or to *Share what Live learns* name the repository they mean (sharing's once said *the exchange repository*), and the report's error log summary no longer counts them as faults in the app.
* Every output is the same as in 4.40.0.

**4.40.0** - Connected copies: a file exchange between home and work, shared Live learning, two years of real running and daily backups
* **File exchange with your other PC** (Settings > Accounts and keys, off until set up): send files between your home and work copies through a private GitHub repository of your own, each encrypted on the PC that sends it (AES-256 with a passphrase only your two PCs know; the name hidden too). *Recent outputs > Send to my other PC...*, *Send to my other PC* on a tool's Open menu and in Help > Check this PC...; the app looks every minute while open, saves arrivals in *From my other PC* beside your outputs with a Windows notification, and asks before deleting them from GitHub. Until you confirm your employer allows work files, only check reports and error logs can be sent. Command line: `exchange send / get / list`.
* **Share what Live learns** (off until ticked): once a day, the signalling Live trains has learned (no trains, messages or files of yours) goes to a public repository of yours, and the weekly signalling update adds it for every copy, checking each line and leaving out anything its own listening heard otherwise; the weekly file now keeps dated copies of the last eight weeks.
* **Running record:** once a day has ended, its GTR trains' real times and cancellations (with TRUST's reason code) are kept for two years in a compact record beside HSP's answers; Settings shows its size, and Delays for chosen services reads it for days Live no longer keeps.
* **Backups** (Settings > General): once a day, your settings and lists, the signalling Live trains has learned and the running record are copied to a folder you choose, the last 7 kept, never with passwords or keys. *Restore from a backup...* brings back all or chosen parts, on this PC or your other one.
* A daily GitHub check of the feeds Live trains uses (TD, TRUST and the weekly speed restrictions) opens an issue when something changes.
* Help > Check this PC...'s report says *under 0.1 s* for very quick times, and its error log summary leaves out Python's error names.
* Every other output is the same as in 4.39.0.

**4.39.0** - Help > Check this PC..., sample files built in, and quicker releases
* **Help > Check this PC...** (and `check-pc` on the command line) checks the app on a PC nobody else can watch, such as a work PC: the sample files built into the app go through every tool and each output is compared with its expected result; the workbooks and Word files made are opened in Excel and Word (noting repair prompts, and how long the berthing chart with every option on takes to open); start-up, a save and the map's speed are timed; the network addresses Live, updates and the delay check use are tried; and the error log is summed up by kind. One dated report, with no user name, PC name, file name or file contents, is saved where outputs go, to send home by email or OneDrive. Your own files can be added (an Attune XML, its VPT and TRENT print, two CWNs): the report then gives only pass or fail, counts, times and a fingerprint of each output, and `check-pc --compare` lists the outputs whose fingerprints differ between two reports.
* Every tool's outputs are the same as in 4.38.0.
* Quicker releases: `main` reuses the branch's checked build again (4.38.0 rebuilt it for 8 minutes), the two test runners now get even shares (the tests' times were never committed), and the build checks the sample files with the built exe. `run_tests.py --changed` runs only the tests a change touches, and a weekly job hunts for window tests that fail only sometimes.

**4.38.0** - Safeguards: saved checks of every output, the map and Live, and one merge check
* **Stats Pack's merge check** takes the VPT of the same plan too (optional; `merge-check --vpt`), comparing the trains in full (lines, allowances, timing load and the rest), and has a new *Nearly the same* tab: weekday versions of a train or diagram that differ in one thing only. Timing Tools' older *Check which day-only trains and diagrams could be merged* is retired, with its Side by side task and `day-merge`; weekend versions are not merged. A VPT dropped on the Stats Pack goes to the merge check.
* Every other output is the same as in 4.37.31: checked on the real test files, every tool with its newer choices off and on, cell by cell, and every workbook and Word file opened in LibreOffice.
* For later changes: saved checks of every output (`packaging/output_check.py`), of Live's train and signal placing on two recorded days (`live_check.py`), fixed pictures of the network map (`map_pictures.py`), and the track map against the real books, each compared with its accepted result.
* Steadier tests: window tests wait for what they need, the test order's seed is shown, the coverage floor is 88%, `run_tests.py --repeat 20 --busy` runs a new test 20 times on a loaded PC, and `prepush.py` runs the command line's smoke list from source (`--quick` and a pre-push hook too). GitHub's runner is pinned to Windows Server 2025; each release's summary gives the tests, coverage and zip size, and the published zip is downloaded, checked and started after release.

**4.37.31** - Operators, highlights on only what changed, hover notes and the calendar in more tools
* Each new choice is off until chosen; with all of them off, every output is as in 4.37.30.
* **Operators** on the next-day list and the delay check (`--operators`).
* **Highlight only what changed** on the CWN comparison, a CWN split by date and the Stats Pack comparison in Excel: changed words in bold in a darker shade, in place of a filled cell (`--only-changed`).
* **Hover notes** on the next-day list, the platform workings' berthing lines and the station book (*Notes on each train*) (`--cell-notes`).
* **Add a calendar of the date splits**: a Calendar tab on the berthing chart and a split CWN (`--calendar`).
* Checked against 4.37.30 on the real files: with the choices off every cell is the same; with them on, only the intended marks, notes, rows and tabs differ.

**4.37.30** - Delays for chosen services: how chosen trains really ran, from HSP and Live records
* **Timing Tools** has a new task, *Check delays for chosen services* (Timetable checks). Choose the Attune XML of the timetable that ran, the trains (headcodes such as 1F23, service groups such as 1F or 2H, or corridors from Settings > Corridors), the dates and days of the week, and where the running comes from: HSP (needs the key in Settings > Accounts and keys), Live records kept on this PC, or both.
* The workbook gives each train and each service group On Time, Time to 3, Time to 15, PPM and CaSL, the average and most minutes late, and the days with no arrival recorded (left out of PPM and CaSL), with minutes lost by section and the delay reasons. Where both sources hold a run, HSP's is used and the two are compared on a tab of their own.
* Options, each off until ticked: *Late day after day* (trains late at the same place on most days), *Section running against the plan*, and *Compare with a second range of dates* (a train retimed between the two ranges is paired, with what changed in its timetable).
* HSP's answers are kept on this PC, so a later check asks HSP only for the weeks it has not asked before.
* The same check is in Side by side, and on the command line as `delays`.
* Checked on the real files: Live records for 7 to 13 December against the May 26 and Dec 26 XMLs (three service groups) give 303 and 67 trains; no other task's output changes. HSP is checked with made-up answers only.

**4.37.29** - Merge check: weekday diagrams, trains and crew turns that could be one version
* **Stats Pack** has a new task, *Check unit diagrams and trains for possible merges* (Reports, *Unit diagrams*). Given a whole-week Attune XML, it finds the weekday versions (MO, TO, WO, ThO, FO) that could be held as one: diagrams that are identical, that would be once their trains are merged, that differ only in unit numbers, or only in the next-day number where the next-day diagrams match; trains that differ only in their days; and crew turns from the crew prints that differ only in their days. Saturday and Sunday are never merged into weekdays, LTP is compared with LTP and STP with STP, and each version only within its own dates.
* It also suggests a renumbering of each weekday's diagrams (within each depot and unit type, using only that day's own numbers) that lets more diagrams merge, and lists the steps in the order to make them in Attune.
* *Day groups* chooses neighbouring days only (SX, MTWO...) or any days (MWFO...). Choose the XML after the merges too, and the check confirms every train and diagram still runs the same on every date.
* The same check is in Side by side, and on the command line as `merge-check`.
* **Settings > Crew rules > Read crew prints...** now also keeps a list of each crew turn version with a fingerprint of its work, for the merge check. It stays on this PC.

**4.37.28** - Date splits report: one Parts tab, two causes, an operator choice and tabs to add
* **Check the date splits** report: the Parts and Changes tabs are now one Parts tab, a row per part with its dates, days and kind once, then what it changes *Against the main part* and *Against the part before* side by side.
* A staggered change (a few diagrams moving a week or so before the rest) is now shown in the part it belongs to, in the report, the chart, the next-day list and the CWN split. Tick *Show staggered changes as their own part* (command line: `--show-staggers`) to see it as a part of its own, as before.
* Causes: a part is now named only *Summer timetable* (fewer or shorter trains between mid-July and mid-September) or *Leaf fall* (longer running times between mid-September and mid-December), else left blank; *Back to the main part* stays. This reaches the chart's notes, the next-day list, the CWN split's notes, Side by side and the Stats Pack's mileage by date split.
* **Operators**: the report can cover one operator's diagrams only (SNGX, TLGN or Other; command line: `--operators`), and Side by side follows the same choice.
* **Add tabs** (none until chosen; command line: `--tabs`): *Train changes* (each train added, removed, renumbered, retimed, rerouted, turned short, with other platforms, calls, formation or unit type); six *Crew* tabs (parts crews can share, what splits a crew diagram, unit starts and finishes, the crew turns each change touches, crew rules after the change, route knowledge); *Stations and platforms*, *Stock and stabling*, *Calendar* and *Service groups*.
* **Settings > Crew rules**: *Work out relief points...* is now *Read crew prints...*, and also keeps each turn's trains worked (with its breaks) in the data folder for the crew tabs. Like the other crew lists, it stays on this PC.
* Checked on the real files against 4.37.27: the chart notes change only in their cause words (4 of 6 XMLs), the Stats Pack's mileage by date split in its note and one cause now left blank; the next-day lists and CWN splits are the same cell for cell.

**4.37.27** - Crew diagram compendium rules: berthing chart checks, an attach and change-ends check, and the shared PC lock
* **Settings > Crew rules** reads your crew diagram compendium (Word: the compendium, its taxi times and the walking times file) into lists kept in the data folder on this PC only, never in the app or its releases: full berth locations, trains prepped by depot staff, sidings signed by association, running lines trains may berth on, platforms where units may be left for up to two hours, restricted waiting, relief on buffer stops, the prep, dispose, change-ends, attach and detach allowances, sign on and off allowances, walking times and taxi times. *Open list in Excel* checks or edits one; read the next issue the same way. Command line: `crew-rules`.
* **Berthing charts**: with a compendium read, the berthing rules check also marks a unit of a class the compendium does not allow on a running line it berths on (*Class not allowed to berth here*), and notes units at full berth locations, at depots whose staff prep them and in sidings signed by association, each listed in the chart's Notes. Without a compendium the charts are as before.
* **Stats Pack, unit reports**: a new *Attach, detach and change-ends times* tick (off until chosen) lists each attach, detach and change of ends in the Attune XML's unit diagrams with less time than the compendium allows. Command line: `--unit-reports allowances`.
* **Work out relief points...** (Settings > Crew rules) reads TRENT's crew diagram prints saved as Word (SNGX drivers and on-board staff, TLGN drivers) and lists every place a crew takes over or hands over a train, linked to the Attune XML's places by headcode and time; rows you add yourself are kept. Command line: `crew-rules --prints PRINT.docx --xml PLAN.xml`. The date split report and the merge check will use them.
* The test and pre-push scripts now share the PC with other projects' heavy runs: a full test run waits while another project's full suite or build runs, and runs at below-normal priority. When the PC is busy, `packaging/prepush.py` leaves the full suite to GitHub and runs the changed code's tests here (`--wait` waits instead).
* Checked on the real files: every crew print version matches its schedule card (1,530 SNGX driver, 828 OBS and 1,326 TLGN versions, none missing either way); 92% of the SNGX drivers' train times are found in the May 27 XML; every berthing chart is the same as 4.37.26 cell for cell without a compendium.

**4.37.26** - Berthing chart: cells a unit has left, notes on each cell, and highlights on only what changed
* **Cells a unit has left** are now filled in the round's colour (or the part's, on a date split's tabs), with a note saying what was there, its units and the train it came in on (*Vacated: was 4 387 02+02 (BI1, in on 5H73BV)*), and listed in the chart's Notes. *Compare two berthing charts* fills them too; its change report lists them as before. A vacated cell never adds a row: where a box has no free row, the note goes on a cell already there.
* **Notes on each cell** (new options for a new chart and a round, off by default): *Show unit numbers* (*BI8 + BI12*), *Show activities* (*CET 22:40, WASH*; STABLD is left out) and *Show trains in and out* (*1A23 Brighton 22:28 → 2B05 London Victoria 05:42*; a train that divides names where each unit goes). Hover over a unit's cell in Excel to see them. Command line: `--cell-notes units acts trains`.
* **Highlight only what changed** (new option for a round, a comparison and a date split's marks, off by default): only the changed words are marked, in bold in a darker shade of the highlight colour, in place of filling the cell. Broken berthing rules are marked the same way; STP, missing activities and next-day workings that do not work stay fills. The marks are read back from the chart, so a later round keeps them. Command line: `--only-changed`.
* **Before every push** `packaging/prepush.py` runs what GitHub's build runs (lint, types, the suite with coverage, pip-audit and the oldest versions), and speed tests now report their times instead of failing on a busy PC.
* Checked against 4.37.25 on every real XML and chart: with the new options off, the only differences are the cells a unit has left and their Notes lines. With every option on, the biggest chart (2,324 notes) opens in LibreOffice as quickly as without them (Excel's open time is not measured: no Excel on this PC).

**4.37.25** - Date splits: base timetable first, matching periods merged; quicker map overlays
* **Berthing chart, Split tabs by date**: each location that a date split changes now has its base tab first, under the location's own name, listing every period that shows it as the base timetable does, such as a return to the base timetable after the summer. Each other part that shows it differently has a tab after it; parts that show it alike share one tab, which lists all their dates. A part whose diagrams differ only in their dates still makes no tab, and a location no part changes keeps its one tab. The run's note lists the base timetable first.
* **The same for every date-split output.** *Split CWN by date*: the CWN's own tab is the base tab. It keeps its name (links to it still work) and its title lists every part that runs it as the base timetable does. Parts that change a tab in the same way share one copy, whose title lists all their dates. With *Save each date split as its own file*, there is one copy for the base timetable and one for each other way the parts run it. *Next-day diagram numbers*: the base timetable's sheet comes first, named by its first dates and listing every part whose list is the same. Parts whose lists are alike share a sheet. *Stats Pack, Mileage by Date Split*: the main part's row comes first. A return to the main part's timetable is added to its row, with both ranges named, and parts whose diagrams run alike share a row.
* The track map's line speed, gradient, electrified line and curve overlays show sooner the first time: their pieces are now worked out when the app is built, not each time. Line speeds take about 1 second, was 6; electrified lines 0.4 seconds, was 3.
* The network view's map data is stored with Zstandard instead of gzip: 1.4 MB smaller, which pays for most of those overlays (the download is 0.5 MB larger in all).
* The app's own code now loads each part only when it is first used (Python 3.15's lazy imports), so the window opens a little sooner.
* Updated: pip 26.3.1, the audit tools' packages and GitHub's CodeQL check. Python 3.15.3 and the app's own packages were already the newest.

**4.37.24** - Quicker builds: the app's checks run side by side
* Each release builds about a minute sooner. After the app is built, every subcommand and main mode is run once with the real app to check it saves what it should. Those 79 runs now go several at a time (four on GitHub's runner), each waiting only for the runs whose files it reads: 15 seconds here with four at once, was 45 one at a time (99 seconds on the runner).
* The release build and `build_windows.bat` now run one shared list of these checks (`packaging/smoke.py`), where each kept its own copy before.

**4.37.23** - Python 3.15, a quicker first zoom-in, and new errors counted in the Help menu
* The app is now built on Python 3.15.3 (was 3.14.11). Every check and test passes on it, and its own work runs faster: sorting the track map's details takes 18% less time. Start-up and the download's size are unchanged.
* The first zoom-in on the network view is quicker: the few shipped details that are not near a track (354 of about 93,000) are listed when the data is built, so the map no longer checks every detail against every track of Great Britain the first time (0.4 s in place of 1.6 s).
* **Help > Error log** says how many entries are new since you last opened it, as *Error log (2 new)...*.
* An Attune XML read that stops early now closes the file at once.
* Running from source needs PySide6 6.12.1 or later (`requirements.txt`): 6.12.0 breaks Python 3.15's lazy imports, which the app's helper threads use.

**4.37.22** - Error log by kind, quicker releases, and the track map stops its work when closed
* **Help > Error log** lists each kind of error once, the latest first, with how many times it happened, when and in which version. Choose one to see what it means (a fault in the app, perhaps mended since, or a network, account or file problem, with what to do) and its latest entry in the log. The list follows the privacy ticks.
* Closing the track map now stops the network view's background work (the background map's shapes and the trains' booked tracks) where it is, rather than letting it run for up to 11 seconds after the window has gone.
* Releases take about 4 minutes less: the tests run on two GitHub runners side by side, each with half the test files by time, and the final merge sets up Python only when the merge needs checking.

**4.37.21** - A smaller download, date splits in Side by side, and a map speed check
* The release zip is 7.3 MB smaller (60.5 MB, was 67.8 MB). `TrainPlanningTools-cli.exe` was a second copy of the whole app; it is now a small launcher that runs `TrainPlanningTools.exe` with the same options. It still waits, prints as the app runs, can be piped or sent to a file, keeps the exit code, and Ctrl+C stops it with its helper processes.
* **Side by side** has *Check the date splits* (under Stock Tools): each part of the timetable with what it changes, what needs checking, and every diagram that changes with what it does in each part. It reads the XML the same way as Stock Tools' report of the same name, so the two agree.
* Switching Live off while its helper process was placing the trains no longer writes an error to the error log.
* Stock Tools, the Stats Pack and Timing Tools now share one copy of their run, Stop and progress code, so all three now explain why their greyed buttons are greyed, as Stock Tools already did.
* Every build now checks the track map's speed on a busy page (15,000 lines, moving trains): how long it takes to build, the Python each frame takes and the time between frames.

**4.37.20** - Clean-up: old upgrade code and pre-4.0 releases removed, a dead-code check, newer tools
* The code that upgraded 3.42.x copies and the 4.0 preview is gone (the preview's settings file, the old window-size setting, files only those versions shipped). Copies from 4.0 on update as before.
* The 231 releases before 4.0 were removed from GitHub; their tags stay. Train Planning Tools Classic's releases are kept.
* A dead-code check (vulture) now runs with the tests and fails on any code nothing uses. What it found is removed: two window values stored but never read, three unused constants (the map's zoom limits and a narrow side bar width), a file-type list, a map focus helper only a test called, and an association field never read.
* pypdf 7.4.0, pytest-xdist 3.9.0 and ruff 0.17.7. Checked the built app: it opens in half a second and uses 106 MB and under 1% CPU while idle.

**4.37.19** - Code clean-up: dead code removed, shared helpers used once
* Six functions the app no longer called were removed with their tests: a path shortener from the Tk window's Recent menu, an is-it-dark check, a scan clean-up wrapper, an XML operators reader the tracker report reads round, a TPS track finder and a signal finder. Their tests now check the code the app does use.
* Ending a stuck helper process is done one way everywhere (pools.stop_now). The PDF print reader's own copy could fail with an error of its own when the helpers had already shut down.
* Line length, repeated points and a point's distance to a segment are worked out by one helper each (rstools/network/paths.py), not four, two and two copies; the track map window uses the shared colour reader. The shipped zoomed-out railway rebuilds byte for byte the same, and the OpenStreetMap layer's check finds nothing to change.

**4.37.18** - Track map: trains' booked tracks no longer wait 15 seconds for a background that is not coming
* On the network view, each train's booked tracks wait for the background map to be made first, so the two do not slow each other. When the background could not be read, or was never asked for (the map page not yet laid out), they waited the full 15 seconds; they now wait only while the background is being made, and at most 2 seconds for it to be asked for.
* A message from a helper thread that arrives after its window or page was closed is now dropped, never handed to the closed window. One from a track map window could corrupt memory and end the app (found by the build's tests once the 15-second wait above was gone).
* Tests: the network view's tests no longer wait 15 seconds each at the end for that helper, and a window-styling test no longer gives 3 warnings.

**4.37.17** - Date splits: names follow their part, CWN split matched on the CWN's days
* **Names and colours follow their part**: a name or colour given under *Name the date splits...* stays with its part when the dates move (a new export, or a staggered change or small split taken in): the part that shares most of the old dates takes it. Renaming or clearing it there replaces the old one. This covers the chart, next-day list, CWN split, *Check the date splits* report and the Stats Pack.
* **Split a CWN by date**: the CWN's days come from its wording, file name or day codes. Where diagrams on different days share a number, each row is matched to the one running on those days, so a weekday diagram can no longer split a Saturday CWN's tab, and the likely causes name the CWN's days (a Saturday CWN was said to be for Wednesday).
* Checked against 4.37.16 on every real XML and CWN: every output is the same except the Saturday CWN's cause note, which now says Saturday.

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

**4.37.6** - The network view's details drawn on the tracks, with fresh OpenStreetMap data
* **Tunnels, bridges, signals and level crossings** are now drawn on the track they belong to. OpenStreetMap maps them along its own copy of the railway, up to 30 m from Network Rail's, so a tunnel or bridge looked like another track (four at Moorgate, where there are two) and some signals floated off the line.
* **Platforms**: one with no track within 8 m is left out (one sat on its own at Gospel Oak), and so are Underground platforms OpenStreetMap does not mark as such (Moorgate 1 to 4).
* **Live trains**: a learned signal TPS does not place exactly is now put on the nearest track, not beside the railway.
* **Show > Signals, points and crossings** now works on the network view too; it worked on track diagram pages only.
* The Taff Bargoed branch near Nelson (out of use, still in Network Rail's model) is drawn faint rather than hidden, as the line speeds overlay draws it.
* OpenStreetMap's details rebuilt from Geofabrik's extracts of 13 December 2026.

**4.37.5** - The network view draws only the tracks trains follow, and speed restrictions collected more reliably
* **Network view, zoomed in**: OpenStreetMap's own tracks are no longer drawn. Most were copies beside Network Rail's (such as a second set of depot sidings at Brighton) or short stubs to nowhere; the tracks drawn are now Network Rail's only, the same ones the trains follow. Level crossings, tunnels and bridges that lay only on those tracks go with them. The 18 short gaps where two of Network Rail's track ends face each other are joined.
* **Network view, zoomed out**: the railway is now drawn from those same tracks, with tracks side by side shown as one line, in place of one line per route code. Lines no longer run side by side into termini or carry on past the end of the track.
* **Speed restrictions**: Network Rail sends the week's restrictions once, at 06:00 on Friday. The job that collects them for every copy of the app did not start on 12 December, so only the routes a PC heard itself were shown (Kent and Sussex). The job is now asked to start four times before 06:00, so a late or skipped start no longer loses the week.

**4.37.4** - Closed and out-of-use lines sorted on the network view
* **Network view**: every stretch of Network Rail track with nothing else on the map to back it up was checked against OpenStreetMap. Lines that have been lifted, are now tram lines (Rochdale to Oldham) or lie in France (the Coquelles terminal) are left out. Lines out of use (Anglesey to Amlwch, Blaenau Ffestiniog to Trawsfynydd, the Garw Valley, Ironbridge and others) and heritage lines joined to the railway are drawn in a lighter grey. Of OpenStreetMap's own extra tracks, four lifted ones are left out and two heritage lines drawn faint.

**4.37.3** - Platforms lined up with the tracks on the network view
* **Network view**: platforms now sit beside the tracks they serve. OpenStreetMap draws them against its own tracks, which can lie a few metres from Network Rail's, so tracks ran through 1,609 platforms (148 km of track in all). Each platform is now moved to 1.6 m from the track beside it and follows its curve; about 2 km is left, mostly where points cross a platform's end.

**4.37.2** - Fewer stray lines on the network view, and a polish of the window
* **Network view**: tracks OpenStreetMap draws a little away from Network Rail's own, mostly in tunnels, are no longer drawn as extra lines (71 of them, 12 km, such as the Northern City Line by Old Street, Totley and the Heathrow tunnels). Platforms, tunnels and bridges away from every track drawn (the Metro's, the DLR's, Metrolink's, heritage lines') no longer float on their own.
* **Track map**: the Play icon stays visible while Play is greyed out.
* **High contrast**: the *Follow a train* box no longer runs into its button, and number boxes show their up and down arrows instead of empty squares.
* Behind the scenes: code left over from before 4.37 removed, and comments say *Side by side* and *Accounts and keys*.

**4.37.1** - En dashes in output file names and the TOVR sheet
* **Output file names** now use an en dash like the text inside them: *Section 4 check – ...*, *... – TOVR*, *... – updated*, *... – Change Report*, *[operator] [timetable] Station Working Book – [station]*, *Timetable summary – ...*, *... – highlighted* and the rest. The TOVR sheet says *Cancelled – replaced by ...*.
* **The last hyphens used as dashes** in messages, Side by side's groups and the user guide are en dashes too (*Cannot open ... – it may be open in Excel*). Window title bars keep Windows' own hyphen.
* **Older files still work**: a TOVR tracker, berthing chart or batch folder written by an earlier version is read as before, so a row already on the tracker is not added twice and old change reports are still left out of a batch.

**4.37.0** - The owner's choices after the overhaul: Side by side, one output folder, shared other operators' files and tidier menus
* **Live View is now *Side by side***, which says what it does: two sets of files compared item by item. Tool pages' buttons say *Browse side by side*, its run buttons use each tool's own words (*Check timetable*, *Compare plans*), and the *Train route* tick shows only where the items are trains. Two new tasks: *Check running against the plan* (each train's booked and actual times, minutes late and delay reasons, from HSP) and *Create next-day diagram numbers from an Attune XML*. *Live trains* on the track map keeps its name.
* **One output folder**: Settings > General has *Save outputs to* (Downloads when blank). Each tool's *Save to folder* is now an override, and when left blank its hint shows the default folder's name. The track map's reports and exports, Side by side's export and the error log save there too. A folder chosen on Stock Tools before moves across as the default.
* **One list of other operators' files**, shared by berthing charts, platform workings, *Add other operators' trains*, the Section 4 check, the track map and Side by side: a change on one page shows on the others. Lists kept by older versions are joined into it.
* **Settings > Accounts and keys** (was *Live data*) has three cards: the Network Rail open data account, the HSP key and the Knowledgebase keys. The SMART, CORPUS and service code files are chosen in Help > Data updates. Settings pages apply a change at once, apart from passwords, keys and the list editors, which keep Save.
* **Open** is one button with a menu on every page: *Open output*, *Open report*, *Open folder* and a ticked *Open outputs when finished*. A typed output name is used for one run, then the box clears.
* **Track map menus**: *Maps* holds only keeping the maps up to date (with a new *Track map names...*), the data layers are under *Show > Data on the network*, and a new *Reports* menu has *Track map coverage report*, *Late running report*, *Seats on a stretch...*, the Timetable Planning Rules check and *Check map speed*.
* **Stats Pack**: the *Compare two plans* tick is now two tasks, *Compare the unit reports of two plans* and *Compare the capacity report of two plans*. Ticked days missing from the files are listed after the run instead of in a box. *Carry wash gaps over into the next week* is the washes tick's new name.
* **Stock Tools**: *Changes to include* is one line that opens with *Edit...*; a batch no longer asks before it runs and lists its pairs, and any file left unpaired, after the run; *Locations: the usual set*.
* **Fewer boxes**: the new-timetable rules reminder is a banner. Dropping files on a TRENT print box replaces the prints; every other box that takes several files adds them. The app opens on the tool used last.
* **Output wording** (approved): dashes in sheet titles, headings and notes are en dashes (*Carriage Working Notice – Change Report*, *Train miles – loaded*, *Possible match – review*) and *train prints* replaces *train print(s)*. Tab names and file names are unchanged, and the Stats Pack comparison still reads packs made by older versions. Log lines start *Warning:*, *Error:* or *Note:* in the window and on the command line.

**4.36.0** - A full overhaul of the window: one layout on every page, problems said on the page, tools linked to Live View, and a quicker, steadier app
* **Every page** now follows one layout: a page header, the files first, then the options, then one Output section in the same place, with labels lined up and optional boxes marked *(optional)*. Boxes that take several files say *Add...*; each box has its own clear button and offers recent files of its own type. Enter or F5 runs the task, and a greyed control says why it is greyed.
* **Problems and failures are said on the page**, in the bar under the run button, with the box at fault picked out, instead of a message box (a question you have to answer still asks). After a run the bar names the task (*Capacity report finished*) and offers Open and Open folder; where a message names a Settings page it offers *Open Settings*.
* **Tools and Live View linked**: after a comparison Live View also has, *Browse train by train in Live View* opens it there with the same files; Live View's *Make the report in Stock Tools...* (or Stats Pack, Timing Tools) goes the other way. Nothing runs until you press F5.
* **Stock Tools**: cards in a set order, two columns at 1,240 px, one Open button with a menu, other operators' files in a box of their own, *Berthing locations...* and *Berthing notes...* open Settings at their page.
* **Stats Pack**: the capacity report's optional loadings and PTAC files are in the files section (one PTAC box), and dropped loadings, stats packs and PTAC days go to their own boxes.
* **Timing Tools**: *Check running against the plan* shows whether the HSP key is added, with a link to add it; dates are date boxes, days are buttons, and the station boxes find a station by name or code. The Section 4 card links to its rule sets.
* **Live View**: the same footer as the other tools, a tidier results toolbar, and panes that say what to do before a run or when nothing matches; a CWN's days can be picked before Compare; Timing tasks are in Timing Tools' order.
* **Track map**: a page header with Find at its right (the bar no longer overlaps in a 1,280 px window), file boxes for the XML and VPT, and messages on the status line instead of message boxes. The hover card says *Right-click for more*.
* **Settings** is in cards with Save at the foot and fits a 1080p screen at 150%; F1 there opens the guide at the page shown. Data updates, updates, About, licences and the error log share one layout.
* **Plainer words** everywhere: one name for each thing (*Live trains*, *Network Rail open data account*, *Train route*), no hyphens used as dashes, tooltips as sentences. The user guide was read through against the window; the track map chapter is in sections, so F1 opens the right one.
* **Web problems in plain words**: Network Rail, GitHub, flood and weather fetches that are refused or can't connect say so plainly instead of *Unexpected error*, and give up at once when the PC is offline. Data updates has Stop.
* **Quicker**: the window opens about a fifth sooner, a change of theme takes half the time, a file box no longer freezes the window for over a second when a recent file is on a server that can't be reached, and the guide opens and searches faster.
* **Fixes**: a train list or associations tracker time past 24:00 (Excel's [h]:mm) is read as 00:30, not "1 day, 0:30:00"; the built-in data files are the same bytes on every build; a highlighted Section 4 or TPR PDF is made in a helper process; an update's files are written to disk before they replace the app's.

**4.35.61** - The owner's decisions from the full check: running figures, updates on a share, Live storage and credits
* **Check running against the plan**: a stretch's booked and actual times now both run from departure to arrival, so *Lost* no longer includes the dwell. A run whose arrival HSP didn't record is left out of that stretch. A date range with none of the chosen days is explained ("There is no Saturday between those dates.") before HSP is asked. If HSP is lost part way, the runs read by then are kept and the rest count as no arrival recorded; Notes and the message after the run say how many.
* **Live View**: *Check which day-only trains and diagrams could be merged* is now in Live View under Timing Tools.
* **Updates**: a copy run from a network share is no longer updated in place, as colleagues may be using it. The update is saved to your Downloads folder instead, for whoever looks after the shared copy.
* **Live**: kept TRUST times are stored gzipped, in much less space (days kept by earlier versions are still read). Live View's saved progress for a comparison not opened for a year is removed.
* **Berthing chart**: the Notes line leaves out counts of 0 and reads "716 agree with Attune's notes, 68 differ from Attune's notes".
* **Credits**: the network view credits OpenStreetMap and Ordnance Survey while their data is drawn. *Help > Third-party software* credits the built-in Section 4 rules (Network Rail's Engineering Access Statement) and Historical Service Performance.
* **Quicker**: a small CWN is compared in about a fifth of the time, and a station book reads its XML once (a 48 MB XML takes about 3 seconds, not 4.5). A track map page's track network is built once, not up to four times.
* **Builds**: a merge into `main` whose checks failed was still pushed when `main` had moved on; it is now stopped. The job that merges and checks no longer holds the token that pushes.
* Behind the scenes: one reader each for GeoPackage files, track cells and past-midnight times; closed update windows are freed.

**4.35.60** - A full check of the app: fixes across every tool, Live and the updater
* **Outputs that change** (they were wrong before):
  * **Capacity report**: loads and formations run for trains leaving after midnight now come from the night they run, not the day before.
  * **Diagrams run**: last night's work after midnight no longer shows as a unit swap on today's diagram of the same number.
  * **Train list comparison**: a time with 30 seconds now reads as the half minute (0634½) whether the cell holds text or an Excel time, so it no longer shows as a change.
  * **Associations tracker**: a time stored as a whole number (1510) is read as 15:10, and day codes such as SuX are read as the days they mean (SuX was read as Sunday).
  * **Station book**: platform 7 now includes departures from 7F, and long station names keep their SX, SO or Su on the tab.
  * **CWN comparison**: the change report's *No longer runs on* and *Now also runs on* name only the days the CWN covers. Tabs made by *Split a CWN into its date splits* keep their frozen headings, print titles, filter, drop-downs and colour rules, and their links follow only their own tab.
  * **Berthing**: siding roads in the berthing arrangements are the same every run, and the unit stays count no longer counts Friday-night arrivals twice.
  * Times held in Excel as [h]:mm past midnight (24:30) are now read in timetable checks and CWNs.
* **Stopping**: a Stop pressed after a CWN is saved no longer loses its change report, and a batch reports every pair it finished.
* **Live**: a download cut short is never kept as complete, and a damaged SMART or CORPUS file is fetched again. Reconnecting slows down properly when the feed refuses straight after connecting. The helper process starts again after a failure. Memory no longer grows when nothing is reading the trains. Check running against the plan gives up within about 45 seconds when HSP cannot be reached (it could take 7 minutes). A damaged minute of a recording no longer hides the rest of that day.
* **Keys and updates**: your HSP and Knowledgebase keys, and the GitHub token, are never passed on to a site a request is redirected to. An update larger than the File limits is refused before it downloads. Updates now install into folders whose names contain !, %, & or accents.
* **Track map**: map windows close with the main window, so the app ends and a downloaded update goes in. Closing a map window during a Maps job no longer greys the Maps jobs out until restart. Space and the arrow keys reach a focused button, box or list. Files dropped on the network view are used. Reading delay files shows its progress and has its own Stop. A printed map is headed with the time as 08:30. A map read again from its Imported files copy is no longer kept twice.
* **Messages**: errors are shown in plain words, never as internal error names, and unexpected ones are saved to the error log. Station book messages say what to do next.
* **Command line**: `--report-format` with `--no-report`, `--flag-miles` without a comparison, and an empty `--days` are now refused, as other mistakes are. `statspack --days` and `stationbook --sheets` take day codes in any case, SuO included.
* **Safety**: an edited rules.json can no longer make the app read or delete a file outside its rules folder. Network Rail files, delay zips and other inputs are size-checked before they are read, and a Sectional Appendix page that cannot be read no longer stops the rest of the book.
* Smaller fixes: the taskbar preview's Stop stops every run; Enter in *Add a location* keeps the dialog open; Help > Error log opens one window; the user guide says which tool the app opens on. The built app's smoke tests cover seven more modes.

**4.35.59** - Running against the plan ends at once when the connection drops
* **Check running against the plan**: if the connection to HSP went part way through reading the runs, every run still queued waited out its own tries (about a minute each) before the report gave up, so a large query could hang for a long time. Now the first failure ends the rest at once and says what went wrong, and Stop is noticed during a wait too.
* **User guide**: the running report's Notes are described as listing runs HSP gave no details for (it said days).
* Small tidy-ups in the open-data code; outputs are unchanged.

**4.35.58** - More of Live's signals and track sections placed
* **Signals and track circuits with no place of their own** now go where the trains stepping through their berth say: between the berths trains step to it from and on to from it (as far as six steps each way), or just past the one berth placed beside it, the way trains pass its signal. The signals numbered either side of a table's signal are then looked for again, up to eight numbers away. Each card says how it was placed. On the real data, signals placed rose from 7,324 to 7,795 of 8,476, and track circuits from 1,447 to 1,641 of 1,841.
* **Track sections**: one whose own counts are not clear enough now takes a berth beside those of the sections listed next to it in the table, when the counts there point clearly to one (on the sections already placed, this agrees 995 times in 1,000). On the same six days of recordings, 1,404 of the 1,680 sections heard are now placed (was 1,308).
* **Shared signalling** now also holds the order trains step through each area's berths, so every copy places these from the start.
* Still not placed: 409 table signals whose berth never shows in the train describers, and the few whose neighbours are not placed either.

**4.35.57** - More track sections placed, and the signalling every copy learns shared with all of them
* **Track sections**: a section is now placed when its berth stands out clearly enough, even if a train sometimes moves through it without a berth step, and a section used by the trains of two routes (points at a junction) shows as the track of both berths. On the same six days of real recordings, 1,308 of the 1,680 sections heard are now placed (was 1,138), 40 of them on two routes.
* **Shared signalling**: the app now comes with what has been learned so far: the meanings of 4,292 signalling bits, 1,308 placed track sections and the signalling tables of 75 areas. Live starts with them at once, before it has learned anything itself.
* **Learned each week on GitHub**: a weekly job listens to the train describers through a morning peak, learns more, and publishes it for every copy. Live fetches it while it is on, at most once every six hours, and sends nothing of yours. Only meanings are shared, never the messages heard. What your own PC learns, and any tables you add, always win over what is shared. The shared file contains Network Rail data under its data feeds licence and the Open Rail Data wiki's tables under CC BY-SA 4.0, both credited in the notices.

**4.35.56** - More of Live's signals in place, and the signalling tables' track sections drawn
* **Signals from the signalling tables**: each is now found by its own plate, letters included (S(TW)103 is signal TW103), as far as 10 km from its area's berths, and in OpenStreetMap's numbered signals when Network Rail's list has none. One found in neither goes halfway between the signals numbered either side of it, and its card says so. On the real tables, signals drawn at their own place rose from 5,454 to 6,724 of 8,476, and those not drawn fell from 2,306 to 1,073.
* **Track sections**: a table's track sections (TCEN) are placed in the berth a train has just entered whenever the section occupies, and shown with *Occupied track circuits* as that berth's track. The first time Live trains is on, they are counted from the recordings kept on this PC, in the background; after that, as Live hears them. On six days of real recordings, 1,138 of the 1,680 sections heard were placed. `live-learn --work-out` places them too.

**4.35.55** - A narrower Live data page
* **Settings > Live data**: the signalling tables line counted every area by name on one line, which made the page far too wide once many tables were added. It now names up to four areas and counts any more (e.g. *26,357 bits for 75 areas*), with every area listed in its tooltip. The message after adding tables is one sentence for them all.

**4.35.54** - Merging day variants in two parts, weekdays only, and coupled units lined up
* **Merging day variants** (*Put each train's day variants in order*): the merge option is now in two parts. The timings side (individual trains) is the train itself: its times, platforms, route and notes. The diagramming side (unit diagrams) is its units, diagram numbers, berths and inward working, with the three *Also when...* options. A note asks you to check the timings side first, since a variant whose timings differ never merges. The run log lists the variants kept apart under each side, timings first, and the closing message counts each.
* **Weekdays only**: a Saturday or Sunday variant is never merged into the week, and nor is a berth line for a Saturday or Sunday working. The option now reads *Merge weekday variants that are the same apart from their days*.
* **Berthing charts**: the later units of a coupled arrival now sit right under the first unit, though arrivals are aligned to the right: the cell keeps blank room on the right as wide as the first unit's time.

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

**4.35.43** - Live on every map, and maps that open faster
* **Live on the track diagrams**: switching Live trains on keeps the track diagram you are looking at, and the Page box stays, so the place's other pages are a click away. A real train drawn on a page now has a card when you hover over it; click it for its journey on the network, or right-click it. A place's track diagram opens without an Attune XML: type any station in Place, or right-click a place on the network and choose *Open its track diagram*.
* **Live on the network**: type a headcode in Find to go straight to that real train, with its journey beside the map and the map keeping it in view; Find suggests the headcodes running now. A real train's right-click menu adds *Keep it in view* and *Show it on its track diagram*, which opens the page that draws its berth's signal.
* **Loading bar**: while the Attune XML is read, a bar above the map fills as the file is read. Opening the network shows each piece still being made: the network and its trains, the background map, and the trains' booked tracks.
* **Faster start**: measured with a 48 MB Attune XML. The XML is read in 7.1 seconds instead of 9.4, and the window no longer pauses for up to 0.3 seconds at a time while it is read. The network's railway shows in 1.0 seconds instead of 3.8: it was made twice, and drawing the overview corner held the window for 0.9 seconds. The background map follows 1.8 seconds later instead of 7 to 9, because it is now drawn before the trains are put on their booked tracks, which takes about 7 seconds.

**4.35.42** - Every processor thread put to work
* **One rule for helpers**: the app now reads how many processor cores and threads Windows gives it, and how much memory is free, and every tool that works in parallel follows the same rule: one helper for every thread but one, which is left for the window. The helpers run below normal priority, so the PC stays easy to use while they work. Where a helper needs a lot of memory, only as many start as free memory holds. Before, each tool had its own rule, and some used only half the threads.
* **Track maps**: reading track diagram books uses up to every thread but one (was half) and reads four books at once on a 16-thread processor (was three). Reading seven real books again took 16 seconds instead of 19 on a Ryzen 7 7800X3D.
* **Saving large workbooks** compresses their tabs on every thread but one (was eight at most).
* **Help > Check map speed** names the processor's cores and threads (*8 cores, 16 threads*), not only its logical processors.

**4.35.41** - Live trains that move smoothly, and a faster Live map
* **Movement**: real trains no longer leap ahead, slide back or stand still and then jump. Each train now runs on along the rails from where it is drawn to where it is placed, at the pace it has been moving, and makes up any gap over a few seconds rather than at once. A train placed a little behind where it is drawn waits for its place to catch up instead of going backwards. Only a train placed more than 2 km away is put there at once.
* **Berths and timetables**: whether a train is drawn at its berth's signal or where its timetable puts it is now decided once for each berth it enters. Before, it was decided afresh several times a second, so a train waiting at a signal flicked between the two, often kilometres apart.
* **Lateness**: when a train's lateness changes, it slows down or hurries for a minute or two instead of jumping back or forward by a minute's running. A train running between two signals slows as it nears the next one and creeps on until the train describer says it has passed, rather than stopping dead.
* **Speed**: over 50 seconds of a replay of 8 December's train describer messages, across Great Britain, trains turning back fell from 396 to 144 and jumps of more than 300 m from 367 to 42. Playing the Live map in London now runs at the screen's own rate (129 frames a second on a 144 Hz screen, up from about 45). The window works out each train's colour and screen place once a placing instead of every frame, and no longer compares the whole map's lines on every frame. A second copy of the national timetable is now kept out of Python's memory sweeps, which held the window for up to 0.2 seconds several times a minute.

**4.35.40** - Data updates
* **Help > Data updates**: Network Rail's reference lists are kept up to date on each PC, without waiting for a new version of the app. Location codes (CORPUS) and train describer berths (SMART) are fetched with your Network Rail open data account. Train service codes are taken from the newest TSC file in your Downloads folder: the Rail Data Marketplace lets its files be downloaded only from its website, and *Train service codes on the Marketplace* opens the page.
* About once a day at start-up the app checks for newer lists (Settings > Updates can turn this off). A newer list is mentioned at the top of the window and marked on the Help menu. *Update* reads each one before putting it in place, then lists what changed: locations, berths or codes added, removed or changed. A list that cannot be read is left as it was.
* The capacity report's station codes (for GTR's loadings) are made again from the newer CORPUS, as the built-in list is made. Live uses the new lists the next time it is switched on.

**4.35.39** - Map text that stays put when the map stops
* **Track diagram pages**: the page's own names no longer grow and shrink while zooming and then jump back to their reading size when the zoom stops. Each name stays at its place, taking the size it will settle at as the zoom goes.
* **Train labels**: a label keeps its spot beside its train while that spot is clear, so labels no longer hop to the other side of a train after a zoom, a pan or as the time plays. A label's box, words and leader line stay with the train while zooming.
* **Panning**: trains, labels, station dots, signals and mileposts just off the screen are drawn too, so a pan shows them already in place rather than popping in once the map stops. A train off the screen keeps its label beside it instead of pulling it in to the edge.
* **Network view**: signal numbers and mileposts are thinned in a fixed order, so the same ones show wherever the view is.

**4.35.38** - Live's times from earlier, steady map text, and Export that never freezes
* **Live times**: Live reads back the times Network Rail reported earlier today (kept while Live was on) when it is switched on again, so a train already running shows its actual times and lateness at once, not after its next report.
* **Next stop**: a real train's card and panel say where it calls next, when it is booked there and, when it is running late or early, when it is expected.
* **Map text**: while the map zooms, names, headcodes, train markers and labels keep their size and stay at their places (a station's name beside its dot); they grew and shrank with the map and jumped back when it stopped. Names just off the screen keep their room, so a pan no longer changes which names are shown at the edges.
* **Live labels**: headcodes are chosen once for each placing, so they no longer come and go as trains glide; they give way to station names and to other trains (the picked train's always shows). On track diagram pages the real trains' labels are placed first and the plan's labels keep clear of them.
* **Export and Print**: they could freeze the app for good while Live was on or the map was playing. The map is now pictured without waiting on the graphics thread.
* **Train panel**: wide enough for each place's name, its arrival and departure times and how late it was (*3 min late*).
* **Overview corner**: only an outline, not a tint over the whole picture, when most of the page is in view.

**4.35.37** - Stats Packs no longer flagged by Excel as unoptimized
* **Stats Pack**: Excel's *Check Performance* counts every blank cell that carries formatting, and calls a workbook with very many of them unoptimized. The Stats Pack gave a font and alignment to every blank cell of its lists, mostly in the columns of *Formation Data* and *Diagram Data* that are empty on every row: 420,883 of them in a Stats Pack for the May 27 SNGX diagrams. Blank cells are now left out unless they have a fill or a border, so the same Stats Pack has 2,471 (each a bordered blank) and is 13% smaller (10.1 MB to 8.8 MB). Every value and everything that shows on screen or in print is the same as before.

**4.35.36** - Tidier maps and a steadier Live helper
* **Key under the map**: each colour square now stays with its operator's name, and the key wraps only between operators (it split *Great Northern* over two lines). With Live trains on, it shows the lateness colours the trains are drawn in (*On time*, *Up to 5 minutes late*, *More than 5 minutes late*, *Early*), unless they are coloured by operator.
* **Show**: its headings (*Every map*, *Track diagram pages*, *Network*, *Live trains*) now show in the menu; Windows 11 drew them as bare lines.
* **Network view**: the whole network now opens with a margin round it, and is fitted again when the window is resized (the lines ran to the window's edges). Zoomed in, signal numbers and mileposts that would be written over one another are left out, so junctions are readable.
* **Live**: *Follow a train* is put away with its box, and Show, Export and Print keep their size. The helper process that places the trains stays ended once Live is off, starts afresh after any failure, and gives a train matched to its timetable by headcode the same timetable as before (operator colour and journey panel). Signals no longer jump when the helper takes over, and the trains glide at their usual pace after a pause.
* **Words**: the Timing Tools and Stats Pack pages now describe themselves as the others do, and the trains list's hint is no longer cut off.
* **Builds**: the app is built with Python 3.14.11 (was 3.14.10). Every package was already at its latest version.

**4.35.35** - Smoother Live and network maps
* **Live trains are placed in a separate process**: working out where every train in Great Britain is along the rails now runs in a helper process at below-normal priority, so the window no longer waits on it. It starts when Live is turned on, takes a few seconds to get ready (the app places the trains itself meanwhile, as before) and ends with Live. Measured on a replay of 8 December's train describer messages with the whole country in view, the window's pauses over 50 ms fell from about 17 to about 4 in ten seconds.
* **Steadier gliding**: new train places do not arrive at even intervals, and a glide sized to the last gap could end early, leaving the trains standing until the next places came. Each glide now runs a little longer than the average gap. With the whole country in view, the slowest 5% of frames now take about 40 ms (was about 100 ms).
* **Points, signals and other details**: the first zoom far enough in for them sorts Great Britain's details in a separate process too. Before, this held the window for 50 to 100 ms at a time over a few seconds.
* **Labels and lines**: trains' headcodes are laid out once and then only moved. A new zoom level's lines are built in the background while the old ones stay on screen, so the first zoom in no longer pauses. Large data loads also keep Python's memory clean-up from pausing the map later (one pause of 0.28 s seen during Live). The network view in London plays at about 140 frames a second with a graphics card (was about 80).

**4.35.34** - Map speed check
* **Help > Check map speed**: for a PC where the map lags. Show the place or the network that is slow and choose it: for about 15 seconds the map plays, moves and zooms by itself, then a short report opens saying what the PC is, how the map is drawn (the graphics card, or without it), how smoothly it kept up and what slows it. Send it with a support request.

**4.35.33** - Smoother Live map
* **Live**: as Live trains glide to their new places, only the trains themselves are worked out again for each frame; the stations, lines, words and the plan's trains are kept from the last full drawing, and the map's overlay remakes only the parts that changed. Measured on a replay of 8 December's train describer messages with a graphics card: London in view went from about 25 to about 42 frames a second, and the whole country from about 30 to 35, with frames slower than a tenth of a second falling from 24 to 3.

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

**4.35.22** - Delay reasons in words
* **Check running against the plan**: the *Delay Reasons* tab now gives each Darwin reason code its reason in words beside it (832 is *A fault with the signalling system*, 841 *A speed restriction*), in a new *Reason* column between the code and the count. A code not in the list is left with its number alone.
* The app has its own copy of Darwin's 502 late running reasons, taken from the Open Rail Data wiki's list of National Rail's Darwin reference data. The late running and cancellation lists use the same codes for the same causes, so one name serves both. The list is shared under the wiki's CC BY-SA 4.0 licence, credited in the third-party notices.

**4.35.21** - Dwells in the running report counted from the booked arrival
* **Check running against the plan**: on the *Dwells* tab, a train that arrived early and then waited for its booked departure was counted as standing over its dwell. It is now counted from its booked arrival, so only time it leaves later than it came in counts as over. Found on the first real run (Brighton to Victoria, 1 to 7 December 2026): Preston Park, Hassocks and Burgess Hill had shown 1.1 to 1.3 minutes over on average; counted this way it is 0.1 to 0.3. The other tabs are unchanged.

**4.35.20** - Trains named by their service
* **Train service codes**: Live trains' details and the hover card of another operator's train on the track map (from a CIF or Network Rail's timetable) now show the train's service code and what Network Rail calls the service, e.g. *Service 24747000: LONDON - BRIGHTON (SOUTHERN)*. Freight trains, which Network Rail's timetable gives only as operator ZZ, show their company and flow, e.g. *DBC UK: TUNSTEAD - WASHWOOD HEATH*. Checked against Network Rail's timetable for 9 December 2026: all 37,021 trains have a code, and the list names every one.
* The app has its own copy of Network Rail's list (CORPUS Train Service Codes on the Rail Data Marketplace, 4 December 2026, 2,185 codes). To use a newer one, choose its file (TSCyyyymmdd.xml.gz) as the new *Service codes file* in Settings > Live data.

**4.35.19** - 377/1s shown as the 377/4s they are diagrammed as
* **Fleet data**: GTR doesn't diagram its 377/1s as a fleet of their own, so the 377/1 row added in 4.35.16 is taken out again, and a fleet list still holding it as the app shipped it loses it. A row you edited is kept.
* **Capacity report**: a 377/1 in GTR's loading counts or in the PTAC archive is read as a 377/4, so it shows as the planned fleet, not as another one. A 377/1 has a 377/4's seats and standing room, so no figure changes.

**4.35.18** - Running against the plan, from HSP
* **Check running against the plan**: a new Timing Tools task (under *Timetable checks*; `running` on the command line). For two stations, a span of booked departure times and up to a year of past days, it shows how the trains really ran against their booked times. *Running by Train* gives each train's arrivals on time, up to 5 minutes late and more than 5 minutes late, its average and most minutes late, and the runs with no arrival recorded. *Time Lost Between Stations* gives each stretch between calling stations, in line order, with its booked and average actual running time and the minutes gained or lost, so running times that are too tight in the plan stand out. *Dwells* does the same for the time stood at stations, and *Delay Reasons* counts Darwin's delay codes.
* The times come from Historical Service Performance (HSP) on the Rail Data Marketplace, with your own free key: subscribe to HSP at raildata.org.uk and paste its Consumer key into the new *HSP key* box in Settings > Live data. The key is kept protected for your Windows login, and *Forget the account* removes it too. The data may be shared, but not resold as it is; the report's Notes say where it came from.

**4.35.17** - 377/1 units available
* **Fleet data**: 377/1 now has 64 units available, so the Stats Pack's Fleet tab counts its units in use against them. A fleet list that left the figure blank takes it; one where a planner entered a figure keeps theirs.

**4.35.16** - Seats and standing room from GTR's booked capacities
* **Fleet data**: the built-in seats and standing room now follow GTR's booked capacities, as used in the 2026-27 P08 passenger loading counts. 377/1 is added. 377/2 has 20 First Class seats. 377/6 and 377/7 have 24 First Class seats, 276 Standard Class seats and room for 176 standing. The 387s have room for 141 standing. 700/0 has 26 and 403 seats with room for 575 standing, and 700/1 has 26 and 642 seats with room for 902. 377/3, 377/4, 379/0 and 717/0 already agreed. A fleet list you have edited keeps your own figures: a class takes the new ones only if all four of its seat and standing figures are still the old built-in ones. Seat and capacity outputs change to match.

**4.35.15** - Rail periods
* **Mileage by rail period**: *Create mileage for a period* can now add up one rail period (*One rail period*, picked from the timetable's periods or typed, e.g. 2026-27 P10; `--mileage-period rail_period --rail-period "2026-27 P10"`). A period the timetable starts or ends in is cut to its dates. Mileage for the whole timetable also has a new *Mileage by Rail Period* tab with each period's days and miles.
* **Rail periods on PTAC reports**: *Diagrams Run*, *Unit Swaps* and *Diagrams Run Summary* have a *Rail period* column (e.g. 2026-27 P09 day 19), and the capacity report's Notes give the rail periods of the archive's days.
* The app works out the railway calendar itself, with no internet needed: 13 periods a year from 1 April, period 1 ending on the first Saturday on or after 26 April, periods 2 to 12 four weeks each and period 13 ending on 31 March. The rule was checked against OpenTrainTimes' Rail Date API (Rail Data Marketplace) on 17 dates from 1996 to 2034; nothing from the API is kept in the app.

**4.35.14** - Which unit worked each diagram, from the PTAC archive
* **Diagrams run**: a new unit report, *Diagrams run (PTAC archive)* (`--unit-reports ran --consists FILE...` on the command line), reads days of the PTAC archive and shows which unit actually worked each unit diagram of the plan. *Diagrams Run* lists the units in the order they worked it, the fleet run and the result: As planned, Unit swapped, Other fleet, Not in the archive, or Not in the plan for a diagram of the plan's depots that the plan does not have that day. *Unit Swaps* lists each change of unit with its train and time, and *Diagrams Run Summary* counts each day. Diagrams are matched by their number (e.g. BI117), so the archive's days should be from the plan's timetable; the Notes tab says when they are not. Checked on 3 December 2026 against the May 27 Thursday diagrams: 241 of 268 diagrams found, 62 with a unit swap.

**4.35.13** - The formations trains actually ran, in the capacity report
* **PTAC archive**: the capacity report can now read days of the Passenger Train Allocation and Consist archive from the Rail Data Marketplace (*PTAC archive* in its options, or `--consists` on the command line). It records which units formed each GTR train as it ran. Capacity by Train then shows, for each train, the days its formation is known, the days it ran short-formed (fewer cars than planned), the fewest cars it ran with and the formation run. A new *Short-formed Trains* tab lists every train that ran short on any day, the most days first. Trains are matched by headcode, day of the week, the stations they start from and end at and the time they leave (within 2 minutes), so a headcode reused for another journey in a later timetable is not matched by mistake. A day's file takes about 2 seconds to read. Checked against May 27 SNGX: 304 of the Brighton Main Line's 377 trains matched a weekday of the archive.
* **GTR loadings**: matching stations to their codes is quicker when many trains are looked up.

**4.35.12** - GTR's counted passenger loads in the capacity report
* **GTR loadings**: the capacity report can now read GTR's passenger loading files from the Rail Data Marketplace (*GTR loadings* in its options, or `--loadings` on the command line). Capacity by Train then shows, for each train, the days counted, its average and busiest load at its busiest point, the average as a % of the planned capacity, the station where it is usually busiest and the formation GTR counted. A new *Busiest Trains* tab lists every counted train, the fullest first. Trains are matched by headcode, day of the week, station and booked time (within 2 minutes); a train counted in two portions has both added together. Checked against May 27 SNGX and period 8: 314 of the Brighton Main Line's 377 Wednesday trains matched. A period's file takes about a minute and a quarter to read. The data is for internal use only and is never shipped with the app.

**4.35.11** - MAINT diagrams in the Stats Pack
* **Stats Pack**: checked against a real VehicleLayout29 print. Units in use, unit and vehicle miles and the service miles counts all agree with the print. MAINT diagrams (runs to and from maintenance) still count in the unit miles and times, but they have no vehicles. They no longer get a row in the vehicle tabs or turn the vehicle totals into ???. The run says so once.

**4.35.10** - The local build script runs again
* **build_windows.bat**: with Unix line endings, Windows' command prompt misread the script's jumps, so it ran its smoke tests out of order and stopped with *file not found*. Batch files are now always checked out with Windows line endings (.gitattributes), and a test checks it. The app itself is unchanged.

**4.35.9** - Outputs that print and read better, a quicker network view, and the rules reminder back
* **Printing**: every Excel output now has the sheet's name and *Page N of M* at the foot of each page, and so do the PDF and Word reports. A sheet too wide for A4 prints on A3, fitted to the page width down to about 60%; a wider one prints at 60% over several pages across, its key columns repeated on each. Before, some Stats Pack tabs printed at Excel's 10% minimum.
* **Report headings**: the Excel versions of the seats, late running and Timetable Planning Rules check reports now start with a title and a note on what they cover, as their PDF and Word versions do.
* **Numbers kept as numbers**: berthing chart capacities and the Stats Pack's depot move times are stored as numbers and times, so they sort and add up in Excel. The Stats Pack's Service Miles tabs have a filter, with the side totals moved above it so filtering never hides them; the Stats Pack comparison reads both the old and the new layout.
* **CWN Change Report PDF and Word**: the first summary row is no longer shown as a table heading, and notes are no longer shown as empty tables.
* **New timetable reminder**: the first time a timetable from December 2027 on is used, the app again offers to check that the latest Network Rail rules are loaded (Settings > Rules), once for each timetable.
* **Stats Pack comparison**: a changed depot move time now says *Changed*, not a number of seconds.
* **Track map**: the kept track maps are read in the background when the Track map page is first opened, so the first place looked for shows as quickly as the next.
* **Network view**: a full day's network (2,000 trains and more) is made in a helper thread, so the window no longer freezes for up to a second when the day or the plans change. *Show it on the network*, *Details...*, Live View's marks and the rules check wait for it. When no track map has been shown for two minutes, the network's larger data (about 400 MB) is let go and read again when next needed. The route mileages file is 200 KB smaller.
* **Words in outputs**: *(s)* plurals now follow the count (*Line used*, *Lines used*, *the chosen day*). The timetable comparison is named *Consolidated Timetable Comparison*. The late running report's days read 01/12/2026. Every empty table says *None identified* (a Stats Pack tab keeps *None*, as its comparison reads the tabs back), and the CWN report says *Created* for when it was made.

**4.35.8** - Fixes from a full check of speed, safety, outputs and words
* **Stability**: an error on a helper thread is now written to the error log, where before it vanished, and the background map, line overlays and signal plates no longer stay stuck when one fails. The late running report reads the kept days one at a time, so weeks of Live times no longer fill the memory. Reading the app's own data files no longer sets aside their whole size limit in memory first.
* **Live trains**: the feed's heart-beat is now sent on a busy feed too, so Network Rail no longer drops the connection again and again. Switching Live off while it connects no longer sends the login. An old session's timetable or SMART and CORPUS download stops, and no longer switches off a newer one. Settings > Live data says the feed connects without encryption.
* **Speed**: the app opens about 50 ms sooner. On the network view, points, signals and crossings are worked out once for the railway, not again (about 2 seconds) for every day or plan change, and a zoom builds the lines once rather than twice.
* **CWNs**: a highlight rule now keeps testing its own row when rows are put in or reordered. Before, it tested the row it used to be on.
* **Outputs**: the seats, late running and Timetable Planning Rules check reports keep counts and minutes as numbers, so they sort and add up in Excel. The station working book keeps its heading in view as it scrolls. A map exported to a network folder is refused, as other outputs are; a map that cannot be saved says so, and it never overwrites a file. The map prints landscape, as its PDF is.
* **Tables**: the settings lists and the track map's train list sort numbers as numbers (4, 8, 12, 100; Plat 2 before Plat 10).
* **Words**: *Open outputs when finished* is one name on every page and in Settings. Stock Tools' name hint shows its parts before files are chosen. The guide has clearer table lines and a rewritten Input step. The window says *the track map* everywhere and *Timetable Planning Rules* in full in the map's menu. *Drop a file here* is on every page, and the picked train uses the theme's own highlight, high contrast included.
* **Tidy-up**: a settings list saved from Excel in Windows' own encoding keeps its extra columns. A rule set's file never gets a name Windows reserves (CON, NUL...). Unused code is gone. pypdf 7.3.1 (a security fix) and pyinstaller-hooks-contrib 2026.11.

**4.35.7** - Fewer trains drawn over each other, a leak fixed, and fixes from the run-through
* **Depot moves on the track maps**: where a page names a station but does not draw its depot (Selhurst on Sussex 44), each shunt between the depot's roads was drawn on the station's one spot, every train on top of every other. Those moves are now left off that page (the depot's own page still shows them), and a train is shown as it comes out to the station. Trains drawn over each other in the real books' check fell from 2,019 to 308, with nothing else moved.
* **Memory**: the picture under the network (the background map) and the text the map writes were never freed when replaced, so each repaint of the background kept another picture in memory. They are freed now. Live's Network Rail track model takes about 16 MB less.
* **Changing the day on the track map**: no longer refills the list of trains to follow and the list of places when they have not changed (2,400 trains, a stall at each change).
* **Screen readers**: Browse buttons are named for their box after a task changes (*Browse for updated CWN folder*, not *Browse for original CWN*), in Stock Tools and Timing Tools.
* **Station working book**: a platform list with something that is not a platform in it (*plat 4*, *2+*) is refused with a message, in place of being taken as a platform no train uses. Two messages no longer say *file(s)* and *station(s)*.
* **Stop**: its tooltip and the user guide now say that files a run had already finished are kept; only the one it was making is not saved.

**4.35.6** - Other operators from Network Rail's timetable, as an option
* **Other operators without files**: the Other operators' files menu on the track map has a new choice, *Use Network Rail's timetable when no files are added*. It draws freight and other operators' trains from the day's timetable that Live trains fetches, on the same day of the week only, and only those running through the plan's places. GTR's own trains are left out. It is off until chosen, and the choice is remembered.

**4.35.5** - Other operators' live trains on the track diagrams, and a lighter network view
* **Other operators on the map**: with Live trains on, freight and other operators' trains now show on the track diagram pages at their own signals. A berth is matched to a signal by its full plate (*T273*), not its number alone, so trains are no longer put on pages of another area. On the network, trains at junctions and yards that have no timing point place are placed from Network Rail's track model, so more of them show.
* **Memory**: the network view no longer keeps the background map's raw shapes once they are drawn, so the window uses about 150 MB less after the network has been shown.

**4.35.4** - Fixes from using every part of the app as a planner would
* **Stop and closing**: a run stopped just before saving now says nothing was saved, and long writes stop too. Stop reaches a Stock Tools batch, and pressing Run twice starts one batch. Closing the window mid-run stops the reads in progress, so they don't carry on inside the window.
* **Settings**: a run in one tool no longer resets another tool's settings. Esc and the close button ask about unsaved changes, and Enter no longer saves without asking. A damaged settings file or list is kept aside, not saved over, and a folder that can't be written says so rather than "saved". *Open when finished*, the theme and the text size show the same everywhere. Settings > File limits lists every limit a message can name (the usual ones first, then *More limits*). The Live account test ends when Settings closes.
* **Stock Tools**: *Load and run* with chosen days runs. A new round reads its earlier rounds when the file is typed or chosen. A batch shows only the choices it uses. The station book refuses platforms the station doesn't have and names the real ones. Default output names are cut at a word break, with platform runs as ranges. Dropped files go to the right boxes, and the cards have no numbers.
* **Stats Pack and Timing Tools**: saved choices are kept, and runs wait for the TRENT print. Missing days and every refused print are named. The TPR check's warnings appear in the log and in Live View, and wrong PDFs are said plainly.
* **Track map**: Live trains puts the planner's day and time back when it goes off. One unreadable other operator's file no longer hides the rest. The page fits a small screen. Full screen and back keep a fitted map fitted. Export and Print leave out the overview corner and hover card, and a PDF or printed page has a title. Results of Add PDFs, *Read maps again* and Trim stay on the status line. A place's *Details...* opens the network for it.
* **Words and access**: counts use the right plural everywhere ("1 car", "2 platforms or roads"). Menus show a name's "&", and Ctrl+Enter on the number pad runs the task. Screen-reader names keep names' capitals (*Attune XML*), and Live View's boxes are named by their labels. The guide matches the window.
* **CWN reading**: a row cleared of its values but still holding a link is no longer read as a train. A changed CWN that kept only a link in an empty cell no longer gets the link address written in as text.

**4.35.3** - Live trains kept as one train where the describers can't see them
* **Live trains out of reach**: a train silent for up to an hour, on a line with no train describer (often a freight train), was shown as a new train when it was heard of again far on, and the old one stayed where it was last seen. Where one of Network Rail's booked journeys for its headcode passes both places at about those times, it is now the same train. A train heard of again first in a berth with no known place is joined once it reaches a timing point. On a recorded day this took the trains split in two from 12 to 3 out of about 1,050 new trains, with none wrongly joined.

**4.35.2** - One name for each thing in the window and the guide
* **Live trains**: the track map's Live button is now *Live trains*, and the messages, the *Show* menu's section, Settings and the guide all use that name. Settings' page is still *Live data*, and *Live View* is unchanged.
* **Service group**: the capacity report's first choice is *Service group* again, in the task's name, the choice itself, its messages and the guide, matching the team's own word.
* **Stats Pack options**: the unit reports' period is *Whole timetable (totals by fleet only)*, matching mileage's *Whole timetable*, and *Each day separately* is now the wording for both the unit and capacity reports.
* **File boxes and task names**: box labels say *TRENT VL29 prints:*, *Original Attune XMLs:*, *Section 4 PDFs:* and so on in place of *print(s)*, and task names say *XML and TRENT print* in place of *XML + TRENT print*. Messages that name a box still read in the singular.
* **User guide**: the tools are called tools, not tabs (*Stock Tools*, *Stats Pack*, *Timing Tools*, *Live View*), as in the side navigation.

**4.35.1** - Other operators' live trains back on their routes; a smaller download and clearer words
* **Live: other operators' trains back**: since 4.22 the map left out any timing point whose neighbours in the timetable were usually more than 15 km away, taking it to be placed wrongly. On rural and main lines timing points really are that far apart, so 55 points were left out (Alnmouth, Chippenham, Diss, Kemble, Elgin, Wick and others), and live trains running to or from them could not be placed. Mostly other operators' trains (GWR, Transport for Wales, Northern, LNER, freight) went missing or cut across the map. A point is now left out only when no train could reach it from its neighbours at a sensible speed: 13 junctions and loops, each truly misplaced in Network Rail's data.
* **Smaller download**: the network view's platforms, running lines, signals, electrification and track lines are stored more compactly (about 1.8 MB less, read back exactly the same), and two parts of Python the app never uses are left out.
* **Quicker**: the network data is read about a third faster when the network view or Live first opens.
* **Clearer words**: Maps > *Read maps again...*, *Late running report* and *Forget the Sectional Appendix...*; the Help items that open a window end in "..."; a refused Network Rail account says to check the email and password; a failed update gives a plain reason; run logs say *Warning:* and *Missing day:* rather than shouting, and *Stopped: nothing was saved.* everywhere; Live View names the comparison CWNs as Stock Tools does and uses a plain check mark. Settings: *Show a notification when a run finishes in the background* and *Show full paths in the file boxes' lists*.
* **Fixed**: closing the window again ends any helper processes still reading PDFs.
* **Tidied**: code and settings left over from the old Tk window are removed, and the README and guide no longer describe options that no longer exist.

**4.35.0** - Live trains told apart by region
* **Live**: headcodes repeat across Great Britain, and Live used to treat every train with the same headcode as one train, so a 2C12 in Scotland and a 2C12 in the south took each other's places and times. Each train is now kept apart by the region it is in (Network Rail's location areas, from the signalling areas' places in SMART), and Network Rail's train movement reports go to the train they are about by its train ID. A train crossing from one signalling area into the next, or shown by two areas at once at their boundary, stays one train. In a day of recorded feed about 4,200 headcodes turned out to be about 6,100 trains. Trains not heard of for six hours are let go, so Live no longer holds every train of the day in memory.

**4.34.1** - Fixes from a full audit of 4.2.1 to 4.34.0
* **Live**: the clock correction for train describer messages dated the wrong day is judged against this PC's clock, so a long gap in the feed (a PC asleep overnight) no longer leaves every train a day out. Signalling learning is no longer stalled for a day by one message with a wrong date. Trains running past midnight keep their timetable, and the new day's timetable is read at midnight while Live stays on. A refused Network Rail account is recognised, rather than tried again for ever, and after a dropped connection Live reconnects at once if it had been connected. Live's reference files, account file and feed messages are size-checked, and an account that could not be saved now says so.
* **Network**: line speeds, gradients and signalling now cover short stretches through junctions and stations too (96% of the track, up from 90%). Hovering a train before the line speeds are read no longer pauses the window. Trains' routes along the rails can no longer reverse through a set of points. Each unit is shown with its own fleet (a three-unit 377 + 387 train showed the wrong classes), and seats count every unit.
* **Track map window**: a unit's day no longer shows another train's day (or fails) after the day or plan changes. Space and the arrow keys no longer start play while Live is on. Switching Live off clears its speed restrictions and panels. Units stabled overnight and Section 4 possessions follow a change of day or plan. The late running report is made in the background, and a folder that cannot be saved to is said plainly. The track map no longer reads its saved timetable at every start-up, only when the page is first opened. Panning the network with the background map on is quicker.
* **Timetable Planning Rules check**: a section with one direction given in words is still checked the other way; only one version of a train (STP over LTP) is checked on a day; trains either side of midnight are compared; headways given by line take the smaller, as the guide says; each breach lists every day it happens (the report's column is now *Days*); and the running-time check no longer depends on which headways were found.
* **Other fixes**: *Add other operators' trains* asks for the other operators' files before it starts. The command line refuses flags a task would ignore. A Sectional Appendix that cannot be read is no longer replaced when another book is added. The builders of the shipped network data refuse damaged files plainly.

**4.34.0** - Electrification, signalling and curves on the network
* **Electrified lines** (*Show > Network*): colours the lines electrified by overhead line, third rail or fourth rail, from OpenStreetMap. Hover a line for how it is electrified and its voltage where given.
* **Signalling** (*Show > Network*): colours the lines signalled both ways and those signalled one way, from the numbered signals in Network Rail's Train Planning System (TPS, built in).
* **Signal spacing** (*Show > Network*): colours each signal by the distance to the next signal ahead on its line. Hover a signal for its number and the distance; zoom in to see every signal.
* **Curves** (*Show > Network*): colours the lines by how tight their curves are, from up to 300 m radius to gentle. Radii are worked out from the shape of the tracks, so they are a guide, not survey figures.
* **Quicker, and a truer background map**: the background map now paints only what is in view, so moving and zooming the network no longer stalls for up to a third of a second each time it settles (now a hundredth of a second or so). Built-up areas, lakes and rivers that overlap one another in Ordnance Survey's data are now all drawn; before, they cancelled out and left gaps, so most of London showed as open country.

**4.33.0** - Line speeds and gradients on the network, train speeds and booked stock
* **Line speeds** (*Show > Network*): colours every running line in Great Britain by its line speed, from Network Rail's Train Planning System (TPS, built in). Choose the line speed for most trains, for EMUs, or for tilting trains (EPS). Hover a line for its line speed, any differential speeds and the kinds of train they are for (such as 125 mph for Class 221 and 390 where the line speed is 110 mph), and its gradient. Each track is drawn on its own, so fast and slow lines, and up and down lines, show apart when zoomed in.
* **Gradients** (*Show > Network*): colours the lines by gradient, from level to steeper than 1 in 70.
* **Train speeds**: a train's card and side panel now give its speed. For a train of the plan it is its average speed between the two places it is running between; for a Live train it is how fast it went through its last signal berth. Both give the line speed where the train is.
* **Booked stock**: a Live train's card and panel say what Network Rail's timetable books it as (for example *Class 377, timed at 100 mph*), from the next fetch of the timetable. Network Rail's open feeds give the class a train is timed for, not which units work it.
* **Quicker**: the network no longer redraws its overview picture each time the map changes (a third of a second each time), so turning Show options on and off and zooming past the point where every track is drawn are much quicker. Live works out each timetable's places once, and finds its trains' ways along the rails faster just after it is turned on.

**4.32.0** - Trains easier to see on the map
* **Clearer train markers**: trains on the network are now solid markers with a point showing the way they go, in place of thin arrows, with a thin ring round them so they stand out on lines of any colour. They grow as you zoom in and stay small zoomed right out, so they do not pile up.
* **Larger trains** (*Show > Every map*): makes the markers bigger still, and the trains on the track diagram pages wider.

**4.31.0** - Diverted trains and new headcodes in Live
* **Diverted trains**: when TRUST reports a train at a place not in its timetable, Live shows it where it was reported instead of where its timetable would put it, and its card says it is diverted.
* **New headcodes**: a freight or engineering train that TRUST gives a new headcode part way (a change of identity) keeps its timetable, lateness and journey under the new headcode.
* **Line and direction**: TRUST's line for a report (fast or slow) helps put the train on the right track, and the card says whether it is running in the up or down direction (from TRUST, or from SMART for a berth step).

**4.30.0** - Live trains to the end of their run, and Network Rail's known faults handled
* **Cancelled part way**: a train TRUST cancels en route now runs as far as the place it is cancelled from, instead of disappearing from the map. One cancelled off its route ends where it is.
* **Finished trains go**: a train TRUST reports as terminated leaves the map 2 minutes after it arrives, not 20 minutes later. A new train later in the day with the same headcode starts afresh.
* **Corrected times**: when TRUST corrects a report, the correction replaces the first report in the train's journey, the kept times and the late-running report, so a time is no longer counted twice.
* **Between reports**: a train with no timetable now runs on towards the next place TRUST expects it, at the running time TRUST gives, instead of waiting at its last report.
* **Network Rail's known faults**: a train describer message dated a day out around midnight is put right, and the test train describer (area Z1) is left out. A speed restriction Network Rail dates to the year 3999 now reads *until further notice*. A connection lost during Network Rail's weekly break (early on Sunday, about 02:00 to 02:15) now says so.

**4.29.0** - Live trains where they really run
* **Changes Network Rail makes on the day**: a Live train now follows TRUST's reinstatements (a cancelled train running again), changes of origin (starting from somewhere other than its timetable says) and changes of location (calling at another place). Its route on the map and its journey in its card follow the change.
* **Summer time**: in British Summer Time several of TRUST's times arrive an hour fast. Live now takes the hour off, so lateness, the journey's actual times and when a train was last heard of are right from the end of March. It checks each report against the time Network Rail sent it, so nothing changes if Network Rail puts the fault right.
* **The platform and line it is really on**: a train is drawn on the platform and line it was last reported on (TRUST's platform, or the line SMART gives for its berth step) where they differ from its timetable. Arriving, a timetabled train is put on the line it arrives by, not the one it leaves by. The arrival lines come with the next fetch of Network Rail's timetable (once a day).
* A train's platform from one place is no longer carried on to the next place it is reported at.

**4.28.0** - Signalling tables straight from the Open Rail Data wiki
* **Wiki pages as signalling tables**: *Settings > Live data > Add tables...* now reads a train describer area's Open Rail Data wiki page saved from the browser (a web page, .html), or its table copied into a text file, as well as the typed lines it read before. The wiki has tables for over 50 areas, among them Three Bridges (TB), Victoria (VC), the Sussex WestCAD (XA, XB), X8 and Chichester (CH): over 4,000 bits for GTR's areas, so their signals and routes show at once without learning. Routes written with their kind before their letter, as XA's page writes them, now read as routes too. The tables stay on this PC; the wiki's pages are under a Creative Commons licence (CC BY-SA).

**4.27.0** - Show followed on the network, more trains with their timetable
* **Show on every map**: *Show* is now in sections (*Every map*, *Track diagram pages*, *Network*, *Live*), and the choices for every map are followed on the network too: headcodes, operators' colours, trains between stations, tails and the overview.
* **More trains with their timetable**: a Live train whose start Live did not hear (it set off before Live was turned on) is now matched to Network Rail's timetable by its headcode, the time and where it was reported, so it runs along its route with its calls and lateness rather than sitting at its last report.
* **Less waiting**: the network opens in about half a second instead of up to three; Network Rail's timetable for the day is read, and the railway's lines prepared, in helper threads; and Live's signals are worked out with the trains, away from the window.

**4.26.0** - Live trains through each berth at line speed
* **Timed by line speed**: a Live train between two train describer berths now runs at the line speeds Network Rail's Train Planning System (TPS, built in) gives along the way (an electric unit's where TPS has one), slowed as much as it was through the berth before, rather than at one steady speed. So it slows for a junction or a station and picks up again after it, and waits just before the next signal until it steps on, as before.

**4.25.0** - Live without the lag
* **Smoother Live**: the live trains are now placed in a helper thread, so the window only draws them; their updates wait while you drag or zoom the map and catch up as soon as it stops; and the network is drawn once a tick instead of twice.
* **Fixed**: after quick zooms, two background maps could be painted at once from the same shapes, which could corrupt memory and end the app; they are now painted one at a time, the latest view next.

**4.24.0** - Live trains on TPS's route the whole way
* **The whole leg on its own track**: between timing points a Live train now follows the route Network Rail's Train Planning System (TPS, built in) gives it all the way, placed on its own track every 250 m or so, not only at the timing points and the middle of long stretches. Where a point of the route cannot be reached on the map without going the long way round, it is passed by; where the route cannot be followed at all, the train keeps to the tracks nearest its timing points as before.

**4.23.0** - Train describer berths at their signals
* **Berths at their signals**: a Live train in a train describer berth now runs smoothly along the track from the signal it last passed toward the signal the berth is named after (berth 0273 in Three Bridges' area is signal T273), at the speed it made through the berth before, and waits just before that signal until it steps on. So it shows where it really is rather than where its timetable and lateness put it, or round the station. Learned signals on the network are drawn at the signal too. Where each signal is comes from Network Rail's Train Planning System network model (TPS, built in). A berth with no signal found, or one more than 3 km from where the train's timetable puts it, is not used: the train is drawn by its timetable, or at its station, as before.

**4.22.0** - Live quick and steady, and the map back in shape
* **No more hang**: with every train in Great Britain on the map, each frame of Live took over half a second, four times a second, so the window stopped answering and Windows closed it. A frame now takes about a twentieth of a second, the trains are moved every 0.4 seconds, the background map and the track index are made in helper threads, and working out ways along the rails takes at most 15 ms in every 100.
* **Lines across the country gone**: Network Rail's BPLAN puts about one timing point in six in the wrong place (Amington Jn in the Highlands). Those off every track, and those far from their neighbours in the timetable, are now left out, so routes and live trains stay on the railway.
* **A clearer Live**: while Live is on, the controls for the plan's time (page, day, play, the time bar, following a train, more plans) are put away, the time reads *Live*, and the plan's trains are left off unless *Show > Live: the plan's trains too* is ticked. Headcodes are written only where there is room.
* **New Show choices**: *Network: trains' tails*, and *Live: occupied track circuits in red*, which now covers the track diagrams as well as the network (off at first). *Every route coloured by trains in its busiest hour* is off at first.
* **The feed's refusals in words**: Network Rail's server failing to open a session (AMQ339009) now says so, and that it may mean the account is connected elsewhere, such as live-learn or another copy of the app; Live keeps trying.

**4.21.0** - Live trains keep to their line between timing points
* **Along the booked line**: between timing points a Live train now follows the tracks Network Rail's Train Planning System (TPS, built in) routes it along: the way the signals face, straight on rather than over a crossover, onto its next booked platform or line. So a train on the fast line stays on the fast line all the way, not just at the timing points. Where TPS has no route, or its route cannot be followed on the map, the train keeps to the tracks nearest its timing points as before.

**4.20.0** - Every route's detail on the network
* **Every station**: the network has every station of Great Britain, with or without an Attune XML; those no train of the plan calls at show once zoomed in, and the first view still fits the plan's own area.
* **Every route by its busiest hour**: once Live has fetched Network Rail's timetable for the day, each route's stretches are coloured by their trains in the busiest hour, all operators (*Show > Network: every route coloured...*), along the rails when zoomed in.
* **Any station's trains**: a station's card gives its calls today, and its Details add Network Rail's timetable: calls and passes, operators, first and last call, the busiest hour, platforms and the next departures.
* **A real train's planned route**: right-click any live train for *Show its planned route*, drawn along the rails from Network Rail's timetable.

**4.19.0** - Signals worked out from recordings
* **Recordings**: while Live is on, the train describer's berth steps and signalling are kept on this PC, one file a day for 14 days, so the signalling can be worked out again at any time.
* **live-learn** (command line): `live-learn --hours 14` listens with your saved account without the window, learning and recording as it goes (Ctrl+C stops it). `live-learn --work-out` tries every answer for every bit over the recordings: each nearby berth, as its signal or its track circuit, either way round, at every steady timing. It keeps an answer only when it stands clear of the next best and holds in each half of the recording. The answers are kept for Live, and a CSV report lists each one. Where signalling tables are added, it says how many answers agree with them.
* **Signal cards** say when a meaning was worked out from the recordings.

**4.18.0** - Live trains on their own platform and line
* **Platforms and lines in Live**: a train now stands at the platform its timetable books and runs on its booked line between timing points (fast or slow, up or down), not on whichever track is nearest. Where each platform and line lies across the railway comes from Network Rail's Train Planning System network model (TPS), built in. Where TPS does not know the platform or line, the train is put on the nearest track as before.

**4.16.0** - Speed restrictions, punctuality and Live that stays on
* **Temporary speed restrictions**: Network Rail's restrictions in force (the TSR feed) are drawn in red along the rails with their speed; hover one for its line, dates and reason. They are kept on this PC, as Network Rail publishes them weekly. *Show > Live: temporary speed restrictions* takes them away.
* **Punctuality today**: right-click the network for Network Rail's live punctuality (the RTPPM feed) in the panel: the country's and each operator's PPM, with GTR's service groups, the last hour's figure and the trains late or cancelled, refreshed each minute.
* **SMART and CORPUS fetched for you**: Live downloads Network Rail's reference files with your account each week, so they no longer need choosing in Settings > Live data.
* **Fixed: Live turning itself off**: a refusal from Network Rail that is not about the account (a connection it still held from before a drop, say) is now tried again instead of switching Live off; each connection has a name of its own, so a reconnection no longer clashes with the last one.
* **Fixed: the timetable download** (error 400): the account's login went on with Network Rail's redirect to the file store, which refused it. It now goes to Network Rail only, so every train in Great Britain gets its timetable.

**4.15.0** - Network Rail's signalling tables in Live
* **Signalling tables** (*Settings > Live data > Add tables...*): an area's S-class definitions, as the Open Rail Data wiki lists them (one line a bit, such as *XA0D:3 R505A(M)*), give its signals at once without learning. The signal's card names any route set from it and says the meaning is from the table; bits a table leaves out are still learned. The tables are kept in the Live data folder and are not shipped with the app.

**4.14.0** - Signals and track circuits in Live
* **Signals in Live**: the train describer's signalling data (S-class) is now read. Network Rail does not publish what each bit means, so Live learns it on your PC from the trains' berth steps: a bit that changes just after a train steps past a signal, and back before the next one does, is that signal; one that changes as a train enters a berth and back as it leaves, its track circuit. Learned signals show red (on) or green (off) at the signal on track diagram pages, and occupied track circuits as a red stretch of track; hover over a signal for its state, when it last changed and how sure the meaning is. On the network they show when zoomed in (*Show > Live: signals on the network*, on; *Show > Live: occupied track circuits on the network*, off). What is learned is kept in the Live data folder and grows each time Live is on; a meaning that stops fitting, after resignalling say, is learned again.

**4.13.1** - The background map without a pause
* **Smoother zooming**: the background map is painted in a helper thread after each zoom or move, so the map no longer pauses for it (about a third of a second at a time); until it is ready the last picture is scaled.

**4.13.0** - A background map, and the railway's detail across Great Britain
* **Background map** (network and Live): land and sea, towns, lakes, national parks, rivers, motorways, main roads and place names under the railway, made from Ordnance Survey's OS Open Zoomstack (OGL), in the theme's light or dark colours. *Show > Network: background map* takes it away; it is off in high contrast.
* **Great Britain in detail**: signals, level crossings, platforms, bridges and tunnels from OpenStreetMap now show across the whole country when zoomed in, and the tracks Network Rail's data leaves out are drawn there too.
* **Fixed**: a picture under the map (the background, or the page as drawn) could end the app some time after its window was closed; its graphics are now let go while the window's graphics are still there.
* The release download is about 3 MB larger (the build's limit is raised from 60 MB to 70 MB).

**4.12.0** - Every train in Great Britain, live, with its whole journey
* **Every train**: Live shows every train Network Rail reports across Great Britain, with or without an Attune XML. Once a day it fetches Network Rail's whole timetable (the SCHEDULE feed, with each planner's own account) and adds short-notice trains (VSTP) as they come, so each train moves smoothly along the rails between reports, where its timetable and lateness put it now.
* **Arrows by lateness**: trains are arrows pointing the way they go, green on time, amber up to 5 minutes late, red later, blue early; *Show > Live: colour the trains by operator* colours them by operator instead.
* **The train's panel**: click a train for every timing point of its journey on the right, with its planned time, the time Network Rail reported and how late, its operator and last report; *Keep in view* follows it. A train of the plan shows its journey there too.
* **Timing points of Great Britain** ship with the app (Network Rail's BPLAN, OGL), so train movements are placed without the CORPUS file.

**4.11.0** - The whole railway of Great Britain on the network
* **Great Britain**: the network now covers every track, points, buffer stop, milepost and route mileage of Network Rail's network across Great Britain, not only GTR's area (Network Rail's Infrastructure Network Model, OGL). Zoomed out it draws a line for each route; zoomed in, every track round the view, so it stays quick.
* **No XML needed**: Network and Live open before an Attune XML is chosen, showing the railway alone (or Live's real trains on it); choose the XML to add its trains.

**4.10.1** - The network without the plan's lines
* **Show > Network: the plan's lines (wide where busy)**: untick it to take off the wide lines the plan's trains run on (on the network and in Live). Every track is then drawn plainly at any zoom, so the railway's own detail shows under the trains.

**4.10.0** - Other tools' results, stabling and diagrams on the network
* **Live View on the network**: right-click a row for *Show where the differences are on the network*. Each place with differences is marked in its colour (red an issue, purple removed, amber changed, green added) with how many are there, and hovering a mark lists them. It works for CWN comparisons (by location tab), the Section 4 check, associations and the TPR check; the task's Attune XML is read for the map when it has none.
* **Units stabled overnight** (*Show > Network*): each place's count of unit diagrams whose last train of the day ends there, with the diagrams in its card.
* **A diagram's day**: right-click a train on the network for *Show diagram ...'s day*. Every train it works is drawn, the one it is on is picked as the time moves, and the map keeps it in view while it plays.
* **Checked**: every output is the same as 4.9.2's.

**4.9.2** - The network view drawn cleanly at every zoom
* **No more grey wedges or stray lines**: zoomed in, the network drew large grey wedges and long straight lines across the map (since 4.6.0). Each colour is now drawn in parts small enough for the graphics card's numbering, and thin tracks stay whole at full zoom.
* **Zoom stays on the network**: zooming in, or double-clicking, no longer opens a place's track diagram, and the network now zooms in to about four pixels a metre, where each track and platform can be told apart. Right-click a place and choose *Open its track diagram* to open it. (*Show > Network: open the track diagram when zoomed right in* has gone.)
* **Only the railway's own details**: tram and Underground platforms, and details far from any track (such as mileposts of the old Wimbledon line, now the tramway), are left out. Dense platforms are drawn thinner until you zoom in.
* **Tracks Network Rail's data leaves out** (some depots, sidings and High Speed 1) are drawn from OpenStreetMap; heritage railways are not.
* **Stations on the rails**: each station sits on the track beside it, so a line through it no longer steps off the rails to the station's dot.

**4.9.1** - Network and Live open in the app again
* **Network and Live**: in the downloaded app both stopped with *No module named 'sqlite3'* (since 4.3.0): the network's track reader asked for a module the app leaves out, needed only to rebuild its data. It now asks for it only then.
* **Checked**: a new test imports every part of the app and fails if any of them needs a module the app leaves out, so a fault like this is caught before a release.

**4.9.0** - Live trains from Network Rail's feeds
* **Live** (track map): the real trains now on the network, over the plan's trains, coloured by lateness (green on time, amber up to 5 minutes late, red later, blue early), with a hover card (last reported place, lateness, planned journey) and a menu of their own; on a track diagram page a real train is shown at the signal its berth is named after. From Network Rail's train describer and train movements feeds, with each planner's own free account; Live connects only while it is on.
* **Settings > Live data**: the account (the password kept protected for the Windows login), Test the connection, Network Rail's SMART and CORPUS reference files, and how many days of real times to keep (90 by default).
* **Late running**: the real times are kept on this PC while Live is on, one file a day; *Maps > Late running from the live times kept* saves each place's and each hour's late running to Excel.
* **Checked**: a fake feed on this PC tests the connection (reconnecting, a wrong password not tried again), the messages, the account and the kept times; every output is the same as 4.8.0's.

**4.8.0** - The timetable checked against the Timetable Planning Rules
* **Check an Attune XML against the Timetable Planning Rules** (Timing Tools): reads the headway tables of the route TPR PDFs and lists every pair of trains following each other through a section closer than its headway (the stopping headway behind a train that stops in the section), with the rule and the page it is on; trains on different platforms or lines are not a following pair. Each leg is also checked against Network Rail's sectional running times (BPLAN) for the train's unit type and listed to check where it is faster. Excel, PDF or Word, Live View, the command line (`timetable --tpr-check PLAN.xml --tpr-pdf TPR.pdf`), and *Maps > Check the trains against the TPRs...* marks the places on the network in red. Junction margins, dwells and turnrounds are not checked yet.

**4.7.0** - Seats and Section 4 on the map
* **Seats on a stretch**: on the network, right-click a place for *Seats from here to...*, then another place for *Seats between...*: the trains, seats and standing room each way in each hour between two times you choose, saved to Excel, PDF or Word. A train's seats come from its units in the Attune XML and the fleet list (Settings > Fleet data); a train that splits or joins on the way is counted with its whole formation.
* **Seats on the lines**: *Show > Network: colour the lines by seats through the day*. A moving train's hover card gives its seats and standing room.
* **Section 4 possessions**: *Show > Network: Section 4 possessions* checks the plan against the Section 4 rule set in use (Settings > Rules) and draws each section along the rails: amber while a possession is in force at the time shown, red while one of the plan's trains runs through it.

**4.6.0** - The network view in full detail
* **Every track**: zoom in on the network and every track of the railway is drawn, faint, under the lines the day's trains run on (Network Rail's own track data; tracks it marked out of use were being left out at random, as that marking is muddled in its published copy, so every track is now kept).
* **The railway's details**: closer in, Network Rail's points and diamond crossings, buffer stops and quarter-mile posts with their ELR and mileage; and from OpenStreetMap, signals with their numbers where mapped, level crossings, platform outlines, tunnels and bridges.
* **Busiest hour**: *Show > Network: colour the lines by trains in their busiest hour* colours each line by its trains in its busiest hour (up to 2, 3 to 4, 5 to 8, more than 8).
* **Stay on the network**: *Show > Network: open the track diagram when zoomed right in* can be turned off, to look closely at a place without its track diagram opening.

**4.5.0** - The track map in more detail
* **The page as drawn**: *Show > The page as drawn, under the map* lays Network Rail's own PDF page under the map (drawn by the graphics card), with the map's lines faded over it; right-click the map for *Show the page as drawn...* to open it in a window of its own, in colour.
* **Signals, points and level crossings**: zoom in to see every signal, set of points and level crossing the page names, each marked on its track; hover over one for its number and the line it is on (*Show > Signals, points and crossings*). Find takes a signal's number too.
* **Right-click a place** on the track map: the page as drawn, the place on the network and its details, live trains there on Realtime Trains, OpenTrainTimes or Traksy (opened in your browser), and copy its name or TIPLOC. The network's place menu offers the live sites and the TIPLOC too.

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

## Train Planning Tools 3.x

**3.42.161** - Drag and drop on a busy PC, and the tests' clipboard and stuck tests
* **Drag and drop**: on a busy PC Windows could, for a moment, report drag and drop's own start-up file as missing although it was there, and the window then opened without drag and drop. The file is now read again in that case, as it already was when Windows refused it for a moment; a file that is really missing is still reported at once.
* **For developers**: the tests copy to a clipboard of their own, so a test run no longer replaces what you had copied (Windows has one clipboard for the whole session, the tests' private desktop included). A test that is stuck now also reports what it was waiting for inside Windows (its native call stack, the windows not responding and who holds the clipboard), so the next rare stuck window test on the build can be traced.
* **Checked**: the full test suite passes, with tests for each change.

**3.42.160** - Fixes from an audit of the Qt 6 groundwork
* **Timing Tools**: one train print, VPT or train list dropped on the window goes in the right box again. Since 3.42.157 it could go in the second box, or leave the first empty, when the drop also switched the comparison.
* **Stats Pack**: a TRENT print dropped again after it was saved is read again (its fleets and days updated); the output folder is offered (when it does not exist) before the options are checked, as before 3.42.156; loading saved settings starts Browse from the usual folder again.
* **Builds**: a push that changes only notes can no longer skip the checks by changing the rules that decide what a push needs, or by renaming code to a notes file; such a push also runs the checks that read the notes; a version whose release did not finish is still released by the next push; an exe is reused for a release only when every check of its build passed.
* **Checked**: the full test suite passes, with tests for each fix; every output is the same, cell for cell, as 3.42.150's, and the window looks the same apart from the version number.

**3.42.159** - Live View's train route and own window: groundwork for the Qt 6 window
* **No change in use**: Live View's train route, its right-click menu and its window of its own look and work as before. Their rules (which XML a route is read from, the route's rows, where the train is drawn on the strip, stepping along the route, the menu and where the window opens) are now in shared code, so the Qt 6 window follows them too.
* **Checked**: the full test suite passes, with tests for the shared rules.

**3.42.158** - Live View's groundwork for the Qt 6 window
* **No change in use**: the Live View tab looks and works as before. Its rules (where dropped files go, the files a run needs, saved settings, the days of a CWN comparison, a run's options, the status and note texts and the detail columns' widths) are now in shared code, so the Qt 6 window's Live View follows them too.
* **Quicker**: a Live View run no longer builds the Stats Pack tab when the task does not use its choices.
* **Checked**: the full test suite passes, with tests for the shared rules. The Qt 6 preview's Live View lists the same trains, with the same results, as the app's comparisons.

**3.42.157** - Timing Tools' groundwork for the Qt 6 window
* **No change in use**: the Timing Tools tab looks and works as before, and every output is the same. Its rules (which boxes each task shows, where dropped files go, the output name hint, the Section 4 rule set note, the checks before a run, the run summaries and its settings) are now in shared code, so the Qt 6 window's Timing Tools follows them too.
* **Checked**: the full test suite passes, with tests for the shared rules. The Qt 6 preview's Timing Tools makes the same files, cell for cell, as the app's engines.

**3.42.156** - Stats Pack's groundwork for the Qt 6 window
* **No change in use**: the Stats Pack tab looks and works as before, and every output is the same. Its rules (which boxes and choices each task shows, the output name hint, where dropped files go, the fleet list, the notes, the checks before a run and its settings) are now in shared code, so the Qt 6 window's Stats Pack follows them too.
* **Checked**: the full test suite passes, with tests for the shared rules. The Qt 6 preview's Stats Pack makes every task's files the same, cell for cell, as the app's Stats Pack engine.

**3.42.155** - The empty track map's hint stays in the middle
* **Track map**: the words on the empty map (what to drop or choose next) could stay too high and too narrow when the window opened, if they were drawn before the map had its size, and resizing the window never moved them. They are now drawn again in the middle whenever the map changes size.
* **Checked**: the full test suite passes, with a test that the hint is moved to the middle.

**3.42.154** - The berthing and rules Settings pages' words shared with the Qt 6 window
* **No change in use**: Settings > Berthing locations, Berthing notes and Rules look and work as before. Their words (what each page says about the locations, notes and rule sets shown, and their questions) and the rows made from an XML are now in shared code, so the same pages in the Qt 6 window say the same.
* **Checked**: the full test suite passes, with new tests for the shared words.

**3.42.153** - The track map's groundwork for the Qt 6 window
* **No change in use**: the track map looks and works as before. Its colours, speeds and Show ticks, the side panel's list, the clock that plays the day, the reading of the XML and pages in the background and the rule for picking a track by hand are now in shared code, so the Qt 6 window's track map follows the same rules.
* **Steadier**: the page's track network, made in the background when a place is shown, can no longer be made twice at once by two parts of the window.
* **Checked**: the full test suite passes, with tests for each part moved.

**3.42.152** - More groundwork for the Qt 6 window
* **No change in use**: the app looks and works as before, and every output is the same. More of Stock Tools' rules moved into shared code, so the Qt 6 window's Stock Tools tab follows them too: which berthing chart options each task shows, how saved settings fill the boxes, the station book's lists and notes, the *Locations on this chart...* window's rules, and the status line's words.
* **Checked**: the full test suite passes. The Qt 6 preview's Stock Tools tab makes every one of the 11 tasks' files the same, cell for cell, as the app.

**3.42.151** - Groundwork for the Qt 6 window
* **No change in use**: the app looks and works as before, and every output is the same. Rules that lived inside the window's own code are now in shared code, so the Qt 6 window being built beside it makes exactly the same decisions: Stock Tools' checks before a run and their messages, which boxes each task shows, the output name hint, the days the CWNs cover, batch pairs, where dropped files go, saved settings names, recent-file suggestions, the taskbar button and the colour palettes.
* **Builds**: each branch build now also makes a separate *Train Planning Tools Qt 6 (preview)* download for trying the new window. It is not part of this release, and the app you download is still the one you know. The build also checks that nothing from the Qt window ends up in the released app.
* **Checked**: the full test suite passes, with new tests for each shared rule. The window's own tests are unchanged.

**3.42.150** - Final checks of the folder app's changes
* **Dragging files**: dragging files over the window now really leaves the keyboard focus where it was. The fix in 3.42.149 covered only part of the drag-and-drop code, and on Windows the focus still moved to each box or button the files passed over.
* **Updates**: *Install* no longer reports another copy of the app while a long run's helper processes are working. If the new version is in place but cannot be started, the message now says so instead of saying the update was not installed. If an old copy left from an earlier update cannot be removed, the update script now waits for it instead of moving the app inside it.
* **Smaller fixes**: closing Settings while a shortcut is being made no longer leaves an error behind. The app's start-up code that closed the old "Starting..." picture is gone; the folder app has not shown one since 3.42.143.
* **Checked**: 3.42.148 updated itself to 3.42.149 from the real release, keeping its settings. Every command-line output matches 3.42.148, and 82 of 90 window pictures are identical to the earlier set; the others differ only in the version number and the title bar's colour.

**3.42.149** - Audit of 3.42.140 to 3.42.148: updates and the taskbar made safer
* **Updates**: if Windows still holds a file when the update is put in place, the small script that finishes it now tries again without moving anything twice. If it has to give up, it puts the old version back and opens it. An update now waits while another copy of the app is open from the same folder. When a signing certificate is used, both exes are signed. A new version that is in place but could not be started is reported as such.
* **Taskbar button**: it no longer stays full and green after a run that went well. A red (failed) button now stays until you come back to the app, even if a Live View refresh ends meanwhile. The preview's Stop button stops the run the button shows, not a Live View refresh as well.
* **Dragging files**: dragging files over the window no longer moves the keyboard focus to the box or button they pass over.
* **Recent outputs**: a batch comparison now lists its CWNs, not their folder. One run keeps at most 6 of its outputs in the list, so a run that saves many (20 station books, say) leaves the outputs of other tools listed. A damaged list in the settings file can no longer stop the window opening.
* **Menus**: the dark menu frame is now only on the app's own menus. The window's system menu (Alt+Space) and the right-click menus in the file dialogs keep Windows' own look.
* **Smaller fixes**: notifications work again after Explorer restarts. Start menu and desktop shortcuts can be made in folders named with accents, and the window stays usable while one is made. The taskbar's Stop button is drawn at the right size after the window moves to a screen with other scaling.
* **Checked**: every output of the command line matches 3.42.139. A real update from 3.42.147 to 3.42.148 kept the settings and tidied up after itself. New tests run the real update script with a file held open, and run another copy of the app from the same folder.

**3.42.148** - Recent outputs, a jump list, Stop from the taskbar and Windows notifications
* **Recent outputs menu**: a new menu (Alt+R) lists the outputs saved lately by any tool, newest first. Click one to open it. One moved or deleted since is greyed, and *Clear list* empties it (as *Clear remembered inputs* does).
* **Jump list**: right-click the app's taskbar button, or the app pinned to the taskbar or Start, for the same *Recent outputs*, each opening in its own program.
* **Stop from the taskbar**: hover over the taskbar button while a run goes, and the window's preview has a Stop button. It stops the run as the tool's own Stop button does.
* **Windows notifications**: a run that finishes while you are in another window now shows a Windows notification in place of the app's own corner notice. It stays in the notification centre, follows Do not disturb, and brings the app to the front when clicked. Where Windows cannot show one, the corner notice is used as before. *Settings > General > Notify me when a run finishes in the background* still turns it off.
* **Checked**: on the real taskbar, the Stop button's click reached the app, the notification showed, and a jump list was written with an output in it and removed again. The tests check each part, the jump list included.

**3.42.147** - Progress on the taskbar, a cue for dragged files
* **Taskbar progress**: while a run goes on Stock Tools, Stats Pack or Timing Tools, the app's taskbar button fills green as the run does, as Windows' own programs show a copy or a download. A long run can be followed with the window minimised or behind others. If a run fails while you are in another window, the button turns red until you come back to the app. Live View's refreshes, which run whenever a file is saved, leave the button alone.
* **Dragged files**: while files are dragged over a file box (or its label or Browse button), the box shows the accent line it has when typed in, so it is plain where they will go.
* **Release files**: each release is now the zip, the software bill of materials and the checksums. The single `TrainPlanningTools.exe` that moved copies from before 3.42.143 to the folder app is no longer published, so such a copy is updated once by hand (see [Updates](README.md#updates)).

**3.42.146** - Start-up loads only what the window needs
* **Start-up**: opening the window no longer loads the station book, Stats Pack, berthing chart or XML readers, which nothing uses until a file is chosen or a run starts. The list of berthing chart cover issues, the station book's operators and the check for comparison CWNs had each pulled in that code, 16 modules in all, as the window was built. They now load when a tool first needs them. The window shows a little sooner (about 0.03 s on a fast PC, more on a slower one) and starts with less memory in use. A test opens the window in a fresh Python and checks those readers stay unloaded.

**3.42.145** - A console exe for the command line, and Start menu shortcuts
* **`TrainPlanningTools-cli.exe`**: the app now comes with a console version beside `TrainPlanningTools.exe`, for the command line. A Command Prompt or PowerShell waits for it, its output can be piped or sent to a file, **Ctrl+C** stops it and its exit code is kept, with no wrapper. Started with no options, it lists them. It takes the place of `TrainPlanningTools-cli.cmd`, and scripts that call `TrainPlanningTools-cli` keep working. The download is about 7 MB larger: each exe carries its own copy of the app's code, as sharing it slowed the app's start and its updates.
* **`--version`** prints the app's version, for IT and scripts.
* **Start menu and desktop**: *Settings > General > Add to Start menu* and *Add to desktop* make a shortcut to the app, so it can be found by typing its name in Start.
* **A tidier folder**: beside the app are only `TrainPlanningTools.exe`, `TrainPlanningTools-cli.exe`, its *TrainPlanningTools-app* folder and the README (and your *TrainPlanningTools-data*). The licence and third-party notices are in *TrainPlanningTools-app*, and *Help > Third-party software and licences* shows them as before. Updating from 3.42.143 or 3.42.144 removes the copies those versions left beside the exe.

**3.42.144** - Drag and drop always loads
* **Drag and drop**: now and then (seen on busy test PCs) drag and drop did not load when the app opened. To load it, Tcl reads a small index file, and if Windows would not open that file at that moment (another program reading it just then, such as antivirus), Tcl skipped it without saying why and reported drag and drop as not found. The app now reads that file itself and tries again for up to half a second. If it still cannot, the error log says why. The test that failed now and then for this reason holds the file locked to show both the old fault and the fix.

**3.42.143** - The app is now a folder: it opens and runs about twice as fast
* **A folder, not one exe**: the app is now the *Train Planning Tools* folder: `TrainPlanningTools.exe` with its *TrainPlanningTools-app* folder beside it, next to the *TrainPlanningTools-data* folder it already kept there. The window shows in about 1.2 seconds, where the single exe took about 2 (and up to 4 when antivirus checked it again). A single exe had to unpack itself into a temporary folder at every start, and antivirus checked those files each time. Commands from the command line take about half as long (a blank berthing chart 1.0 s, not 1.9 s), and so do the jobs the app shares out over the PC's cores (four station books at once 0.7 s, not 1.6 s). The app now also runs on PCs where IT does not allow programs to start from the temporary folder, and leaves nothing behind there. The download is a little smaller (23 MB).
* **Updates**: *Help > Check for updates* downloads the zip, checks it against GitHub's checksum and unpacks it beside the app. Once the window has closed it puts the new version in place in a moment, by renaming. If any step fails, the version you had is put back as it was. The settings folder is never touched.
* **Copies from before this version** move to the folder app by themselves at their next update, with their settings kept. *TrainPlanningTools.exe* on the release page is now what does this: run in a folder, it sets the folder app up there. To start from scratch, download *TrainPlanningTools-portable.zip* and unzip it.
* **Command line**: `TrainPlanningTools-cli.cmd` is beside the exe as before, and now runs one process instead of two.
* **Checked**: the folder app, its zip and the mover were built and run as the release build does. An older one-file copy was moved to the folder app with its settings kept, and the command passed on to it ran. The folder was renamed while the app was open, as an update does.

**3.42.142** - Menus: darker dividers, and no light strip
* **Dividers**: the line between groups of menu items is now one thin line in the menu edge's colour, set in from the sides as in Windows 11's own menus. It was two lines, one of them bright grey in dark mode.
* **Light strip**: in most menus opened on Windows 11 with 3.42.141, a 2-pixel strip at the top of the menu was still Windows' light grey, even in dark mode. Windows drew that part of the frame again after the app had painted it; the app now paints it after Windows each time.

**3.42.141** - Windows 11 look for menus and pop-ups
* **Menus**: on Windows 11 the menu bar's lists and the right-click menus have small rounded corners, an edge in the theme's colour and Windows' soft shadow, like Windows' own menus. In dark mode they had a bright white square frame. High contrast keeps Windows' own frame.
* **Pop-ups**: tooltips, a box's list of suggestions and its path tips, drop-down lists and the corner notice shown when a run finishes have the same rounded corners, edge and shadow. Older Windows keeps the square pop-ups with their own edge.
* **Speed**: the menu look costs under 1 ms at start-up and nothing while a menu is open.

**3.42.140** - File boxes drawn properly at start-up
* **Cut-off paths**: when the app opened with a file already in a box (the last file used, e.g. the berthing chart's Attune XML), the start of the box was left partly undrawn: the tops of the path's first letters were cut off, and sometimes a piece of another control (the *SNGX* button) was left over the box. The box's *Drop a file here* hint was being placed before the box was drawn, sticking out above it, and Windows left that strip undrawn once the hint went. Hints are now placed only once their box is on the screen.
* **Hint over a chosen file**: a file chosen with *Browse...*, dropped on a box or restored from saved settings could stay under the *Drop a file here* hint until something redrew the box. The hint now goes as soon as the box has a file.
* **Checked**: every hint in the main window and its other windows (88 in all) shows only in an empty box and stays inside it, and no control that the app has hidden is left showing, whichever task or tab the app opens on.

**3.42.139** - Berthing chart: Wall Sidings, and siding location names checked
* **Brighton – Wall Sidings**: Brighton's second siding location is now *Wall Sidings* (was *Brighton Wall Siding*), as it holds two sidings.
* **Charts made from an XML (TLGN)**: 3.42.138 wrote out a siding location's short name when a chart was read back (*Orpington Down Sdgs* became *Orpington Down Sidings*), which then no longer matched its TIPLOC line, so a round of changes could put that siding's units under the wrong TIPLOC. It matches again, and new charts write the name out in full in both places.
* **Two siding locations of one name**: where two TIPLOCs on a sheet have the same name (Cambridge's two *Cambridge Carriage Sidings*), the second now has its TIPLOC after its name. Before, reading such a chart back for a round of changes lost both names and moved Cambridge's rows. Names made from berths never clash either: where two would both be *Sidings*, each keeps its range (*Siding 1 to Siding 2*).
* **Checked**: every command-line output, run on the real timetable files, matches 3.42.136 apart from these names and the front page. Every front page (December 2026, May 2026, a round of changes, blank, and a TLGN chart) agrees, location by location and day by day, with a count made separately from the sheets' cells, and a round on a TLGN chart made by 3.42.136 gives the same units as 3.42.136 does.

**3.42.138** - Berthing chart: clearer names for siding locations
* **Names written out**: where a sheet holds more than one siding location, each now has a plain name instead of a list of its berths or the chart's short forms: *Bognor – Platforms*, *Sidings* and *Middle Road* (were *Plat1 to Plat 4*, *Sdg 1 to Sdg 3* and *Middle Rd*), Horsham's *Down North Sidings* and *Carriage Sidings*, Littlehampton's *Up Sidings* and *Shed*, *Streatham Down Sidings*, *Battersea Pier Sidings* and so on. The same names are used on the front page, in the banner above each siding location on its sheet, in the unit counts and in a comparison's list of changes. Berth names and tab names are unchanged.
* **Charts you open**: a chart made by an earlier version keeps its own banners; where a sheet's siding locations have no banner, their names are made the same way.

**3.42.137** - Berthing front page: Stabled, and a row for every siding location
* **Stabled instead of Night**: the front page's third count is now *Stabled*, the units that stay at the location all day without moving. Night counted every unit there overnight, which In and Stabled together already give. This changes the text and figures on the Summary sheet; nothing else in the chart changes.
* **Every siding location on its own row**: a sheet that holds more than one siding location now has a row for each, so Streatham Shed and Streatham Dn Sdgs, Bognor's platforms and sidings, or Horsham's five groups are counted and checked apart. Each name links to that siding location on its sheet, and a grey line marks where one sheet's rows end. The totals row is *All siding locations*.
* **Clearer page**: full day names, a key that says what each count and colour means, and In (not Night) turns red when a siding location holds more cars than its sidings and platforms. The user guide, the tick box's help tip and `--summary` use the same words.

**3.42.136** - Berthing front page: tidied, and checked further
* **Tidier code** behind the front page, and the unit types and location names on it are cleaned as all other text from the inputs is. The front page itself is unchanged.
* **More checks**: new tests cover the tick box (shown for the four tasks that save a chart, kept with the saved settings, and used when the chart is made), a location sheet whose name has an apostrophe, the *All locations* totals and the units of each type against the diagrams.
* **Outputs unchanged**: every command-line output, run on real timetable files, matches 3.42.133 cell for cell.

**3.42.135** - Berthing front page: audit fixes
* **Unit counts and the front page together**: with *Show unit counts for each siding location* also ticked, the count rows under each siding location were read as units on sheets with more than one location (Brighton's platforms and Wall Siding, for example), so the front page's figures there were too high. Only the sidings' and platforms' own rows are read now.
* **Saturday** is read from the pair of columns at the end of the week, where every Saturday departure is shown. A unit that arrived before Friday night and left on Saturday made the week-opening pair look a unit short.
* **Capacity**: Night was red where some of a location's sidings have a note instead of a number for their capacity (Tilgate's *NO ATTACH*, for example), as their units were counted against the others' capacity. Only the sidings with a capacity are added up now, and a capacity changed to a note in Excel no longer shows an error.
* **Reading units**: a unit written *L 5 377* (with a space after the L) is counted, a note such as *3 car max* in a day column is not, and the first row of a siding no longer takes *Berth* from the siding above it.
* **Checked on the real charts**: the front pages of the December 2026, May 2026 and STP charts and of your May 27 charts now agree, location by location and day by day, with a count made separately from the sheets' cells. Every other output is unchanged.

**3.42.134** - Berthing chart: a front page with each location's counts
* **New option, *Add a front page with each location's counts*** (or `--summary`), for every berthing chart the app saves (new, blank, a round of changes, a comparison). A *Summary* sheet after the cover lists every location with its capacity in cars and, for each day of the week, the units leaving in the morning (Out), arriving at night (In) and there overnight (Night), and how many of its sidings and platforms are over their capacity that night (Full).
* **Highlights**: Night is red when the location's cars are more than its sidings and platforms hold together; Full is red when one of them is over, and that siding's cells are red on its own sheet too; Out is amber when the units there in the morning are not the units that were there the night before.
* **Against the diagrams**: below the locations, each unit type's units on the chart each night against the most diagrams it has on any day in the XML, red where the chart has more.
* **Follows your changes**: the counts are Excel formulas, so they change as you change the chart in Excel. On the December 2026 chart every location's arrivals match the XML, night by night. These are the only live formulas the app writes; any other text that looks like a formula is still saved as plain text.

**3.42.133** - Third code audit closed
* **Audit closed**: the third code audit (3.42.129 to 3.42.132) is finished. What was left open, the outputs that still need real files to check them, two checks on screen and the improvements suggested, is listed under *Parked for later* in CHANGELOG.md. Nothing in the app changes in this version.

**3.42.132** - CWN compare: a day that stops running is reported as such; Shift+Tab works again
* **Changes the CWN compare output**: when one day variant of a train stopped running and the others carried on (say the Thursday variant gone, Monday and Friday unchanged), the compare took Thursday's entry as merged into Friday's. It marked the unchanged Friday row with Thursday's platform and times as changes, and never said that Thursday no longer ran. It now reports *No longer runs on Thursday* (or, the other way, *Now also runs on Thursday*) and leaves the other days alone. Real merges and splits, such as MO and FO becoming MFO, are compared as before. Found by checking the compare with real May 27 CWNs. Live View's CWN comparison works the same way.
* **Shift+Tab** moved focus nowhere anywhere in the app (since about 3.42.97): a key binding that times Tab presses for the help tips was hiding Windows' own Shift+Tab. Tab and Shift+Tab now both move through the window.
* **Command line**: a CWN comparison no longer ends by printing a line of internal data.

**3.42.131** - Section 4 check: no clashes from a station of the same name elsewhere
* **Changes the Section 4 output**: places in the Section 4 tables are matched to the XML by name, so a section of one place on a line GTR doesn't run could match a station of the same name elsewhere. *Reedham Station Area* on the Norwich to Lowestoft line matched Reedham in Surrey and gave 18 false clashes in the December 2026 check. A section of one place is now checked only when its line of route has a section between two places that are both in the XML. Otherwise it is listed under *Places Not Checked*, saying that the place found may be a different station of the same name. On the 2027 EAS v4 rules this changes only that section: 18 clashes fewer, one more place not checked. Live View's Section 4 check works the same way.
* **Build check**: the exe's self-test now opens the app's window and builds every tool, so a build that leaves a tool's code out of the exe fails before it is released.

**3.42.130** - Audit fixes: inputs, run messages and the pills' layout
* **Station book**: on the command line, one station with its platforms in brackets (*London Bridge [10-15]*, as the help shows) now works as it does in a list of stations. Before, it was refused after the whole XML had been read. In the window, the platforms are checked before the XML is read, a ";" typed in the platforms box no longer splits the station list, and F3 prints saved as *.docm* can be chosen and dropped.
* **Timing Tools on the command line**: `--lists` with more than one file after `--vs` is refused straight away. Before, the second file was quietly left out.
* **Stats Pack**: a stats pack saved as *.xlsm* can be chosen for *Compare two stats pack files*, as in Live View.
* **Run messages**: counts in the timetable comparison, Section 4 and associations summaries have thousands separators and the right plural (*5,852 changed*, *notes on 1 tracker row*).
* **Pills**: the first pill in a row lines up with the labels and boxes above it again (3.42.129 moved it 3 pixels right to make room for the focus outline).

**3.42.129** - Audit fixes: the new controls, start-up and help tips
* **Days, formats and fleets (pills)**: the outline that shows where the keyboard is now sits just outside the pill, so it can be seen in high contrast (it was drawn on the pill's own edge). A greyed pill that is ticked is now filled, so it no longer looks almost the same as a greyed one that isn't. Up and Down go to the line above or below, Shift+Tab comes in at the last pill, and moving with the keys shows each pill's help.
* **Help tips**: after the mouse left the change table or a row of pills and came back over a plain cell or a gap, the last tip showed again under the wrong row. Moving through the change table with the keys now shows each change type's help. A tip opened with a click, Enter or Space on a caption stays open.
* **Start-up**: if a tool fails while it is being built just after start-up, the error is logged and the tool is built again when you choose it. Before, choosing it gave "Unexpected error" every time, and F5, Esc and *Saved settings* stopped working on every tool. One way in was a hand-edited Section 4 rule set list, which is now read safely. Esc and F5 in the first second no longer build every tool at once, and drag and drop now loads the quick way in the exe too.
* **Windows accent colour**: with *Follow Windows*, changing only the Windows accent colour now redraws tick boxes, radio buttons, the change table and icons too, not just buttons.
* **Help > Measure drawing speed...** can't be started twice or let F5 start a run part-way through, and closing the window while it runs no longer shows an error.
* **Live View**: the run button says *Add round* and *Add changes to chart* for those two tasks, as on Stock Tools.
* **Outputs unchanged**: every command-line output, run on real timetable files, matches 3.42.111 cell for cell.

**3.42.128** - Quicker start, and a window that answers straight away
* **Answers at once after opening**: the tools not shown when the app opens are now built a part at a time, each part under about 65 ms, with clicks and keys handled between the parts. Before, each tool was built in one go (0.2 to 0.3 s each), and a click in the first half-second after the window appeared waited for it. A tool chosen while it is still being built is finished straight away.
* **Less loaded at start-up**: the web code (only *Check for updates* needs it) and Python's error-report code now load only when needed, and drag and drop is loaded without asking Windows what kind of PC it is (two queries, about 40 ms). The window shows about 0.06 s sooner, and Stats Pack's code loads in half the time.
* **Looks and works the same**: every tool built after start-up is checked against one built at start-up, including one chosen part-way through.

**3.42.127** - Steadier tests, and two layouts checked at every text size
* **Theme tests**: four window tests changed the theme without telling the app, so when the window got focus on a busy build PC the app went back to the Windows theme part-way through (this made the 3.42.126 build fail once). They now change it as the Theme menu does. The app itself was not affected.
* **Drag and drop test**: the test of the app's second try at loading drag and drop no longer fails when the real load is slow on a busy PC.
* **Layout checks**: a new test checks, at each text size, that the track map's *Follow a train* and *Show* rows start where the Attune XML box does, and that the station book's *Save to folder* and *Output name* boxes start where the book's own boxes do. Both were already right.

**3.42.126** - Fewer controls in Live View, and wide cards drawn in one piece
* **Live View's key of colours** (*~ changed*, *+ added*, *- removed or missing*, *? issue*) is now one control instead of ten (a label for each swatch and each word, in two frames). It looks exactly as before at every text size and scaling.
* **Plain frames**: Live View's toolbar, its list and details panes and the pop-out window's status strip, the frame behind each tool's page and the highlight colour picker are now plain Tk frames, each filled in one call, instead of themed frames. Changing to Live View takes about 6 ms instead of 8 ms before Windows draws it. The other tools draw as fast as before.
* **Wide section cards**: in a full-screen window on a 2560-pixel-wide screen, the *Run* card is about 1,270 pixels wide, wider than its picture's 1,024-pixel middle, so it was drawn in two pieces. The middle is now 2,048 pixels wide.
* **Looks the same**: screenshots of every tab and window in light, dark and high contrast at 100% and 150% scaling match 3.42.125 pixel for pixel.

**3.42.125** - Consistent wording and tidier layout
* **One name for each task**: each task has the same name on its own tab and in Live View, in the shorter form: *Check the GTR timetable against Network Rail*, *Check a timetable against train prints*, *Compare two sets of train prints or VPT exports*, *Compare two Attune train lists*, *Compare two sets of Section 4 documents*, *Compare two sets of Timetable Planning Rules*, *Compare two plans (XML + TRENT print each)* and *Add a round of changes to a berthing chart*. The file types each task takes are in its help tip. The user guide and this README use the same names.
* **Live View**: the run button says *Check* for a check (it said *Compare* for every task), and the ready line and hints match the other tabs (*Ready - press F5 to run*). The Task, file and Days rows now start in one column.
* **Boxes named the same everywhere**: Stock Tools' berthing boxes read *Original / Updated Attune XML(s)* and *Original / Updated berthing chart*, as in Live View. Every output name hint shows its parts in square brackets (*[CWN name] (other operators added)*).
* **Plainer messages**: one wording for "wait until the run has finished" (there were five), *settings folder* everywhere (not *data folder*), and no "please". A file over a size limit names the limit as Settings > File limits shows it (*'PDF pages'*), not its internal name.
* **Lined up**: on Stock Tools the output type, highlight colour and days now start where the boxes above them do. So do the station working book's *Sheets*, *Save to folder* and *Output name*. On Stats Pack and Timing Tools, *Save as* lines up the same way. In the track map, *Follow a train* and *Show* line up with the boxes above.
* **No more jumps**: Stock Tools' one-file tasks and Stats Pack's *Compare two Stats Packs* no longer start 8 pixels lower than the other tasks. *Open folder* keeps its gap when *Open report* is hidden.
* **Matching controls**: the station working book's *Operators shown* is a normal button, not the only unthemed drop-down button. The berthing notes box uses the app's font, not a typewriter one. On Settings > File limits, *Save* comes last, as on the other pages. The guide's section *Station working book* is in sentence case.

**3.42.124** - Tools list, tick boxes and progress bar drawn without empty steps
* **Tools list**: each of the four tools down the left is now drawn from one picture made at its own height, in 3 pieces instead of 9, 3 of which drew nothing. The list is redrawn on every change of tool, so that is 24 fewer calls to Windows each time.
* **Tick boxes, radio buttons, the progress bar and the track map's slider**: each piece was drawn twice, once for real and once with nothing in it, because its picture exactly filled its place. Each picture now has a spare row that Tk leaves out, so it is drawn once. That is one call fewer for each tick box and radio button and 6 fewer for the progress bar.
* **Together**: about 30 to 40 fewer calls on each change of tool, roughly 1.5 to 2 ms on Windows.
* **Looks the same**: screenshots of every page in light, dark and high contrast, at normal and the largest text size, in a full-width window and with the mouse over the tools list and the change table, match 3.42.123 pixel for pixel. A check with the spare rows coloured magenta found none of them shown anywhere.

**3.42.123** - Boxes and section cards drawn in fewer pieces
* **Text and drop-down boxes**: each is now drawn from one picture made at its own height, in 3 pieces (left edge, middle, right edge) instead of 9, 3 of which drew nothing. That is 6 fewer calls to Windows for each box every time its page is shown, about 35 fewer a page.
* **Section cards** (the outlined boxes round *1. Input*, *2. Output* and so on): each is now drawn as three bands, its top edge, its middle and its bottom edge, in 3 pieces each. That is 9 calls for a card instead of 20, 8 of which drew nothing: about 45 fewer on Stock Tools and Stats Pack and 34 on Timing Tools. (3.42.117 left the cards as they were because one picture would have had to be taller than the screen; three bands avoid that.)
* **Together**: roughly 80 fewer calls on each change to Stock Tools or Stats Pack, or about 4 ms on Windows, and the same in Settings, the user guide and every other window with boxes and sections.
* **Looks the same**: screenshots of every page in light, dark and high contrast, at normal and the largest text size and in a full-width window, match 3.42.122 pixel for pixel. Nothing on the pages moves.
* **Steadier tests (for developers)**: the track map's test of other operators' files used trains that run on weekdays only while the window starts on today, so it failed at weekends. It now picks a Monday.

**3.42.122** - Buttons drawn in fewer pieces
* **Quicker to draw**: every button is now drawn from one picture made at its own height, in 3 pieces (left edge, middle, right edge). Before, it took 9 pieces, 3 of them empty: Tk on Windows draws each piece with a call to the system that costs about the same, empty or not, and every button is redrawn each time its page is shown. That is 6 calls fewer for each button: about 66 fewer on Stock Tools and Stats Pack and 84 on Live View, and the same in Settings and every other window.
* **Looks the same**: buttons without an icon are now 1 pixel taller, the same height as those with one, so every button of a kind is one height. The heights are worked out again for each text size, scaling and theme.

**3.42.121** - Days, formats and fleets drawn as pills
* **Fewer controls on the pages**: the day tick boxes and their All / Weekdays / Weekend / None buttons (Stock Tools, Stats Pack, Live View), the Excel / PDF / Word choices (Stock Tools' change report, Stats Pack, Timing Tools), the station book's SX / SO / Su sheets and Stats Pack's operator and fleet tick boxes are now rows of pills, each row one control. That is about 60 fewer controls across the tools (Stats Pack alone about 30, depending on the fleets in the print), and each one Windows no longer has to repaint when its page is shown.
* **How they work**: a ticked day, fleet or the chosen format is filled in the highlight colour. Click one to tick or untick it (or to choose it); the quick picks under the days work as the buttons did, and a greyed pill cannot be changed. With the keyboard, Tab to a row, move with the arrow keys and press Space. The settings are the same ones and are saved and loaded as before. The fleets fill the card's width and wrap on to more lines when it is narrow.

**3.42.120** - The change table drawn as one control
* **Stock Tools' Changes to include** is now one table control instead of 30 tick boxes, their 15 labels and 3 lines, about 48 fewer controls on the page. Windows treats every control as a window of its own and costs each one about a third of a millisecond each time a page is shown, so changing to Stock Tools takes less time. The table looks the same, with the same settings, saved and loaded as before.
* **Quicker to use**: click a change type's name to tick or clear its whole row, or a heading for its whole column. The row under the mouse is highlighted, and the whole cell can be clicked, not just the box. With the keyboard, Tab to the table, move with the arrow keys and press Space. The help tips on each change type and heading are kept.

**3.42.119** - Smaller repaint on a change of tool
* **Quicker change of tool on Windows**: the step-by-step measurement showed that asking Windows to repaint took up to 15 ms of each change of tool, because every control in the window was sent an erase and a paint message. Now only the pages and the tools list are repainted (nothing else changes), with no erase messages, which Tk does not use. Anything else waiting to be drawn is drawn just before.

**3.42.118** - Drawing speed measured step by step
* **Help > Measure drawing speed...** now also times each step of a change of tool: closing help tips, holding the painting, choosing the page, building the tool, updating the tools list, laying the page out and asking Windows to repaint. This shows where the 20 ms or so before a page starts drawing goes on Windows.

**3.42.117** - Quicker changes of tool
* **Lighter page layout**: the 82 frames that only hold other controls are now plain frames. On Windows each one is filled in one step instead of being drawn as a picture and copied in, and each is made in about a hundredth of the time when its tool is first built. They look the same and follow the theme as before.
* **Fewer calls when a tool is shown**: a button shown again on a change of tool no longer calls the app's code to check its icon unless its text has changed. That is about 14 calls fewer on each change of tool.
* **A rare crash after Live View's own window**: when Live View came back from its own window, Tk on Windows kept a note of the control that had focus in it. If that control later had focus in the main window and was then removed, closing a window could crash the app (it happened twice in our tests). Focus now moves so that the note only names the Live View area itself, and it can no longer go stale.
* **Section boxes left as they are**: drawing the outlined sections in fewer pieces would need a picture taller than the largest screen, for about half a millisecond a page.

**3.42.116** - Buttons and tick boxes draw in fewer steps
* **Pages draw faster on Windows**: measurements sent from a planning workstation (Help > Measure drawing speed...) showed each button taking about 1.5 ms to draw and each tick box 0.6 ms, against 0.2 ms for plain text. Most of that was drawing calls that show nothing: the room kept for the keyboard's focus outline was drawn as a blank picture in 8 calls, and Tk draws each strip of a button's or box's picture with one empty call more than it needs. The room is now left undrawn, and buttons, boxes, drop-down boxes and the tools list are drawn in 8 pieces instead of 9. A button now takes 10 drawing calls instead of 24, a tick box or radio button 2 instead of 10, and a box 9 instead of 15. The window looks exactly the same.

**3.42.115** - Measure drawing speed from the Help menu
* **Help > Measure drawing speed...**: times how long your PC takes to change tool and to draw each page, by kind of control, with and without icons. The app changes tools by itself for about half a minute, then shows the results with a Copy button to paste into a support request. It needs nothing installed (no Python or PowerShell), and nothing is saved or sent.
* **For developers**: `packaging/draw_timing.py` now runs the same measurement (`cwn_compare/gui_timing.py`).

**3.42.114** - Quicker drawing and quicker clicks after using the keyboard
* **Pages draw faster**: tick boxes and radio buttons are drawn as solid pictures (Windows' slow blending of see-through edges is no longer needed for the hundred or more on the pages), and boxes, buttons, cards and progress bars are filled with a few large pieces instead of hundreds of small ones. Redrawing Stock Tools takes about 45% less time in our measurements; the look is unchanged.
* **No more pause between keyboard and mouse**: the first click after pressing Tab, and the first Tab after a click, restyled every control in the window to show or hide the focus outline (about a tenth of a second here, longer on Windows). Now only the control reached with Tab is restyled, so both happen at once.
* **Controls no longer shift**: buttons, tick boxes and radio buttons grew by 2 pixels while the keyboard was in use, which moved the controls round them. They now keep the same size, and the outline is drawn in room kept for it.
* **Live View in its own window**: a help tip showing when Live View is popped out or brought back now closes, instead of staying where the control was.
* **For developers**: `packaging/draw_timing.py` times how long each tool and each kind of control takes to draw on the PC it runs on.

**3.42.113** - Lighter help tips
* **Help tips set up once**: the help shown when the mouse rests on a control (over 550 of them) now shares one set of handlers instead of each control having seven of its own. The app makes about half as many internal commands when it opens and loads each tool, and setting up the tips takes about a fifth of the time. The tips look and behave as before.

**3.42.112** - Smoother changes between tools
* **Changing tool draws in one go**: a tool opened before it had finished loading in the background was shown empty and then filled in control by control. It is now loaded first and drawn once, complete. The title bar and menus no longer flash when you change tool.
* **Saved settings and Live View**: loading saved settings for another tool, and bringing Live View back from its own window, now change tool the same smooth way as the list on the left and Ctrl+1 to 4.

**3.42.111** - Tidy-up: unused code removed
* **Tidy-up (for developers)**: removed code nothing used any more: an old list of column headings in the associations tracker, two small helpers that only the tests called, unused arguments in three internal functions and a duplicate day check. Nothing the app does or writes has changed.
* **Checked**: nothing was left open from the last check apart from one test share on the developer's PC that needs an administrator to remove. The linter, type checker and the tests of each area touched all pass.
* **Steadier tests (for developers)**: the touchpad scrolling test failed once on the build server because another window covered its test window; that window is now kept on top while the test runs.

**3.42.110** - Includes 3.42.109; drag and drop tried again if it does not load; steadier releases
* **Includes 3.42.109**, which was not published on its own (see the last point): saves that survive a power cut, very long cell text cut short with a note instead of a file Excel calls damaged, and stats packs saved by Excel read again. Its own entry below has the details.
* **Drag and drop**: if it does not load when the app opens, it is now tried once more, and if it still cannot be loaded the error log (*Help > Error log*) says why. Before, a session could quietly start without drops (seen once on a busy test PC), with nothing to say what had happened. The *Browse* buttons work either way.
* **Steadier releases (for developers)**: when a release is published, the workflow first looks for the branch build of the same commit so it can reuse its tested exe. That lookup stopped the release of 3.42.109 when GitHub's API answered with server errors (502) for several minutes. Each lookup is now tried three times, and if GitHub still does not answer, the checks and the build simply run again in full.

**3.42.109** - Saves that survive a power cut; Stats Pack fixes found by stress testing
* **Safer saves**: every output, the settings and Live View's saved progress are now written to the disk before they take their final name. Before, a power cut or crash in the moment after a save could leave an empty or damaged file in place of the output.
* **Very long cell text**: text longer than an Excel cell can hold (32,767 characters) is now cut short with a note saying so. Before, Excel called the whole file damaged and offered to repair it.
* **Compare two stats packs**: a pack that has been edited and saved in Excel (with a formula, or text stored in a cell) is read again; before, the comparison stopped with an unexpected error. A pack with a damaged tab now says which tab could not be read.
* **Checked**: every change since the last audit (3.42.96) was reviewed again, and every command was run with 3.42.96 and this version on the test files. The outputs are the same apart from the intended changes. The readers were given 30,000 deliberately damaged files (the two Stats Pack faults above were found this way, and none remain), and the window was put through hundreds of page, task, theme and text-size changes with no errors and nothing left behind. Every dependency is on its latest release; the release step's GitHub action is updated to 3.0.5.
* **Steadier tests (for developers)**: the test that checks closed windows leave nothing behind failed now and then in a full test run. The cause was found: under that load the test can last over a minute, and the app's once-a-minute check of Windows' light or dark setting then ran during it and was taken for a leak. The test now allows for it, as it already did for the app's other rolling timer.

**3.42.108** - Help shows on every tab again; a quicker start
* **Help over controls**: on Stats Pack, Timing Tools and Live View, resting the mouse on a control shows its help again. Since those tabs began to be built just after the window opens (from the second start on), their help had not been set up: Timing Tools and Live View showed none, and Stats Pack only on its fleet tick boxes.
* **Quicker start**: the window opens about 0.12 s sooner. The drop-down lists of the 25 boxes on the first tab were made at start-up only so that tooltips could keep clear of them; now each list is made when it is first opened, as Tk does by itself, and a single binding keeps the tooltips clear of all of them.
* **Checked**: security (every XML and zip read goes through the size and content guards, the dependency audit passed), helper threads (each hands its result back to the window thread), start-up time and the help on every tab. Two new tests cover the fixes.

**3.42.107** - Laptop touchpads scroll and zoom; quicker change reports and station books
* **Touchpads**: on a laptop's precision touchpad, a two-finger scroll now scrolls the tab pages and the berthing locations list, and zooms the track map smoothly. Before, Windows sent these as a different kind of scroll, which the app did not pick up. A two-finger scroll over a drop-down list (such as *Task*) also no longer changes its choice: before, it could change the task and clear the files chosen, as the mouse wheel used to before it was fixed.
* **Quicker CWN comparisons**: the change report is written about three times faster, so a large comparison (4,000 trains) finishes about 15% sooner. Station working books are written faster in the same way. The files are byte for byte the same.
* **For developers**: `CLAUDE.md` records that each ttk widget takes about 1.9 ms to create (inside Tk itself, in Tk 8.6 and 9 alike), and that every mouse-wheel binding needs a touchpad one too. New tests cover the touchpad on pages, drop-downs and the track map.

**3.42.106** - Quicker berthing charts; buttons greyed out until they can be used
* **Berthing charts are saved about 10% sooner**: each look (font, border) is made once and reused across the chart's cells instead of once per cell. The chart is byte for byte the same.
* **Live View**: *Confirm (Space)* is greyed out until a train is picked, and again when the list is cleared.
* **Track map view**: *Follow* is greyed out until a train is picked or a headcode typed.
* **Checked**: start-up, page changes, task changes, theme and text-size changes, Settings and the user guide were timed, and every tool was profiled on the test files. Opening another page and changing task take under 40 ms, and the Attune XML reader already runs close to the speed of Python's own XML parser, so nothing else was worth changing.

**3.42.105** - Day variants put in order keep their drop-down lists; checked for regressions
* **Put each train's day variants in order**: data validations (drop-down lists) and conditional formats on a train's rows now move with that train when its variants change order, not only those below the trains (3.42.104). Before, they stayed on the old row numbers, so they could end up on another train. A range over every train stays one range.
* **Command line**: `reorder --merge` now ends with how many variants were merged, as the window's message does.
* **Saved settings**: a saved Station Book, berthing or other task no longer keeps days ticked for a comparison.
* **Steadier tests (for developers)**: what a window test lets go of is now cleared away on the main thread before the next test starts. Before, it could be cleared on a helper thread during a later test, which failed one CI run with "main thread is not in main loop".
* **Checked**: the 3.42.104 fixes were reviewed again, and every command was run with the old and new code on the test files. The outputs are the same, apart from the drop-down lists and conditional formats above.

**3.42.104** - Saved settings, merged day variants and the Station Book box
* **Saved settings > Load and run**: a Station Book or berthing preset saved while days were still unticked from an earlier comparison now runs; before, it loaded and then quietly did nothing.
* **Put each train's day variants in order, with merging**: when merging removes rows, data validations (drop-down lists) and conditional formats below the trains now move up with their rows, as merged cells and links already did.
* **Station Working Book**: emptying the XML box, or choosing an XML that can't be read, clears the last XML's station list and note.
* **For developers**: `CONTRIBUTING.md` describes the workflow as it is now (five check jobs alongside the build, and the separate release jobs). Three new tests cover the fixes.

**3.42.103** - Small fixes after a second look at 3.42.102
* **Display scaling**: the extra on-screen check added in 3.42.102 no longer moves a window that is being dragged again or has been maximised in the moment after a scaling change.
* **Message bar**: its text is wrapped again when the text size changes, not only when the window is resized.
* **Tidier code**: a colour named like a reminder note is renamed; old branches already in the app were removed. Outputs are unchanged.

**3.42.102** - Lighter on memory and the processor; checked for regressions
* **No memory left behind**: Settings (File limits), the user guide, the track map, the berthing locations window and Live View in its own window each left a little behind every time they were closed (about 70 KB a round of all of them, held until the app closed). Each now tidies up after itself, and a new test opens and closes them again and again to keep it that way.
* **Less work while nothing is happening**: the track map window checks for results 10 times a second only while it is working, and once a second otherwise. The main window already did; with nothing going on it uses no measurable processor time.
* **Live View in its own window**: a comparison that fails is shown in a box over that window, not in the main window's message bar, which may be out of sight behind it.
* **Help > About and Shortcuts**: chosen again, the open window comes to the front instead of a second one opening. The message bar's Show all and close also answer the Space key.
* **Checked**: everything changed since 3.42.96 was reviewed again for regressions, security and stability; outputs are unchanged.
* **Wording**: *Settings > Clear remembered inputs* named the *Saved settings* menu by its old name, *Load/Save*; a test now keeps old names out of the window. The app's wording rules (spelling, case, one name for each thing, counts, messages, tooltips) are written down for future changes. Text in output files is unchanged.
* **Display scaling**: after moving to a display with other scaling, the window checks once more, a moment later, that it is wholly on the screen (on a slow PC it once kept its old place, partly off the edge).

**3.42.101** - Known issues parked for later
* **Known issues closed**: the issues left after the second code audit (unsigned releases, screen readers, other high-contrast themes, high-DPI on older Windows 10, the TEST-49 test start-up fault and the one-file exe) are closed and kept under *Parked for later* in CHANGELOG.md, to come back to. Nothing in the app changes.

**3.42.100** - Live View's own window points to where its files are chosen
* **Live View in its own window**: before a comparison its empty table now says to choose the files in the main window (where the file boxes stay), instead of "above". In the tab it still says "above".
* **Known issues**: the app is still one exe that unpacks itself each time it opens; a folder build would open about half a second sooner and is left for now (see *Known issues*).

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

**3.42.89** - A modern Windows 11 look: Settings page list and a quieter track map toolbar
* **Settings**: the pages are listed as Windows 11's settings list them, with taller rows; the chosen page is shaded with an accent bar at its left.
* **Track map window**: *Coverage report*, *Regenerate maps...* and *Trim maps* are now in one *Maps* menu button beside *Add PDFs...*; an entry is greyed while its work runs, as its button was. What the VPT box and *Follow a train* are for is now shown as a tooltip on the box instead of a line beside it; the line still says what the VPT did and which train is being followed. The user guide names the new places.

**3.42.88** - A modern Windows 11 look (part 4 of 5): dialogs and the track map window
* **Dialogs**: each window's main button (Save in Settings, OK, Download and install) is a filled accent button, and the tables in Settings and the Section 4 rule sets list shade every other row and the row under the pointer, in the theme in use.
* **Right icons**: Open settings folder shows a folder, Open release page shows a link arrow, and Download and install no longer shows a Play triangle.
* **Track map window**: the time controls are drawn icons (step back, Play or Pause, step forward, each with a tooltip naming its key), the window's edges match the main window, and the hint for an empty map is shown once, on the map, instead of also in the line above.
* **Quieter notice**: the corner notice when a run finishes no longer starts with a heavy tick or cross; its green or red title says how the run went. Nothing else changes: every field, shortcut and output is as it was.

**3.42.87** - A modern Windows 11 look (part 3 of 5): tables, file boxes and logs
* **Easier to read tables**: Live View's train list, its detail table and the train route table shade every other row, and the row under the pointer. Changed, added and removed rows keep their colours, and the chosen row is always shown as chosen.
* **Drop hint**: an empty file box says *Drop a file here* (where drag and drop works); a file dropped on the hint goes into that box.
* **Softer log boxes and more room between sections**: the run log and Live View's notes have a soft edge and a little space round the text, and the sections in each tab are a little further apart. Nothing else changes: every field, shortcut and output is as it was.

**3.42.86** - A modern Windows 11 look (part 2 of 5): sections drawn as cards
* **Sections as cards**: each numbered section in the tabs and dialogs is drawn as a rounded card with a soft edge, its title above it, instead of a grooved box with the title cut into its line. High contrast keeps square, thick edges.
* **A cleaner frame**: the box drawn round each tab's page is gone (kept in high contrast), dividers are quieter, and the spacing round the header, the pages and the status bar is even. Nothing else changes: every field, shortcut and output is as it was.

**3.42.85** - The window opens in the same place each time
* **Fixed: the window could creep across a small screen**: the first time, or when its last place was no longer on screen, the window was placed by Windows, and on a small screen (such as a 1366 x 768 laptop) Windows could put it partly under the taskbar. That place was then not used at the next start, so each start opened the window further down and to the right. The app now places it in the middle of the screen itself, and it opens in the same place every time after that.

**3.42.84** - Opens almost twice as fast
* **Quicker to open**: the window now opens with only the tab you last used ready; the other tabs are built just after it appears, or straight away when you choose one. From the second start on, the window is ready in about 1 second instead of about 1.9 on a typical PC. Every tab works and looks exactly as before.
* **Steadier tests (for developers)**: a test stuck for 5 minutes now fails with its stack shown instead of holding up the whole run, and a new test checks that redrawing the window with the new look stays quick.

**3.42.83** - A modern Windows 11 look (part 1 of 5): buttons, boxes, tabs, scrollbars and sliders
* **New look for the controls**: buttons, text boxes, drop-down lists and tabs have rounded corners and Windows 11 colours, drawn sharp at every display scaling and text size. A text box shows an accent line along its bottom while you type in it, the chosen tab has an accent bar, the Run button is a filled accent button, scrollbars are thin with no arrows, and sliders and progress bars have rounded tracks with a round grip. Dark mode and high contrast keep their own colours; high contrast keeps square corners and thick edges.
* **Follows Windows**: with *Settings > Theme > Follow Windows*, the app uses the accent colour chosen in Windows (made darker or lighter until it stands out), and on Windows 11 the title bar takes the window's colour.
* **No slower**: the window opens about 0.1 s later than before. Nothing else changes: every field, shortcut and output is as it was.

**3.42.82** - Associations: filters on the lists; clearer wording
* **Associations and RSIDs check**: every list at the front (Changes, RSID issues, Short dwells, Cross-check, Tracker issues) has filters, so its new rows, a tab or a station can be picked out. The summary and the Changes tab now say "back from the Removed tab" (was "back from grey"), and rows taken from a hand-made tracker's greyed rows say "Greyed out on the base tracker (...)".

**3.42.81** - Associations: opens at the top in LibreOffice; fewer false alarms
* **Associations and RSIDs check - fix**: the output no longer opens in LibreOffice with its frozen header far below the data. Each tab kept the base tracker's own view (the row it was scrolled to and the cell selected, which could be past the rows written now). Every tab now opens at its top with the header row frozen, and only the first tab is selected.
* **Fewer false alarms**: when the two trains of an association swap roles (as at Redhill in Dec 26), each train's start time is compared with its own old time instead of the other train's, so they are no longer reported as retimed. The two trains of one association sharing an RSID with blank portions are no longer also reported as a duplicate RSID (the blank portions are still listed).
* **Safer output**: every cell written from the VPT or XML has the characters an Excel file cannot hold taken out.

**3.42.80** - Associations: one Removed tab
* **Associations and RSIDs check**: the removed associations of all three days are now kept on one *Removed* tab instead of *SX removed*, *SO removed* and *Sun removed*. Each row remembers its day tab (in a hidden column), so it returns to the right tab if it comes back. A base made by 3.42.78 or 3.42.79 is read as before and its three tabs are combined.

**3.42.79** - Associations: removed associations go straight to the removed tabs
* **Associations and RSIDs check**: an association no longer in the timetable is no longer greyed on its day tab for a timetable first. It is listed on Changes (Delete in TPS, 'Moved to the SX removed tab') and moved straight to the end of its day's removed tab, where it stays until it comes back into a timetable (then listed as Back and returned to its day tab).

**3.42.78** - Associations: new notes marked; removed associations kept on their own tabs
* **Associations and RSIDs check - what is new**: run on a base the tool wrote, every note in the check column that the base did not have (a new short dwell, RSID issue, change or retiming) is in bold dark red with its cell filled, and the RSID issues, Short dwells, Cross-check and Tracker issues lists have a *New since the base* column marking their new rows. The summary counts them.
* **Removed associations kept**: a removed association is greyed on its day tab for the timetable it is removed in, then moved to the end of new *SX removed*, *SO removed* and *Sun removed* tabs, which keep every association removed since the first base (rows greyed on the hand-made May 26 tracker start the list). One that returns to the timetable is listed as Back and goes back to its day tab.
* **Fix**: an output used as the base no longer gets a second set of list tabs ('Changes1', ...).
* **Checked on real timetables**: the May 26 baseline and Dec 26 against it were made again.

**3.42.77** - Associations: retimed trains highlighted on the tracker
* **Associations and RSIDs check**: where a train's start time differs from the base tracker's, the Time column shows the new time, highlighted (bold, blue), and the check column beside it says what it was ('Time was 09.04'). Any earlier output can be the base, not only the last one.

**3.42.76** - Associations: return workings left out
* **Associations and RSIDs check**: a return working is no longer taken for an association. That is a portion leaving back along the line the joined train came in on, or coming in along the line it leaves on (the stock turning back, as at Eastbourne). Only the six Eastbourne cases were affected; the tracker's own associations are unchanged.

**3.42.75** - Associations: unit order no longer reported
* **Associations and RSIDs check**: a change in the order of the units on a joined train (front and rear swapped) is no longer listed. Unit diagrams, unit types and unit order are not compared, as none of them changes the association. Which train carries on is still checked.

**3.42.74** - Associations: a removed association is greyed for one timetable only
* **Associations and RSIDs check**: an association found removed is greyed on the output for that timetable only. The next run (with that output as its base) leaves it out, so the tracker holds only what runs now and what has just gone. An earlier run's output still shows it.

**3.42.73** - Associations and RSIDs check
* **New: Timing Tools > Associations - Check associations and RSIDs against the tracker.** Give it the associations tracker (the SX, SO and Sun tabs and the SN RSID Plan) and the new timetable's Attune XML and VPT. It finds every en-route passenger attach and detach in the XML's unit diagrams (the ATTTT / DETTT marks are a cross-check) and lists what to do in TPS: new associations, removed ones, changed ones (through train and portion swapped, attach now detach, a new partner, other days, a date indicator changed by a retiming across midnight), renumbered ones, ones greyed on the tracker but back, and timing-only changes. It checks the RSIDs of those trains against the SN RSID Plan (missing, wrong portion 1 / 2, the two trains differing, first and second digits, the tracker's digits, duplicates, RSIDs left on trains with no attach or detach) and lists the splits whose portion needs more than TPS's one-minute starting dwell. The output is the tracker in its own layout with everything flagged and the lists at the front; it is the base for the next timetable. Also in Live View, and on the command line (`associations --base --xml --vpt`). See *Help > User guide > Timing Tools > Associations and RSIDs*.
* **Checked on real timetables**: the May 26 tracker against the May 26 XML and VPT, then the Dec 26 timetable against that output.

**3.42.72** - Builds on Python 3.14.10 with Tcl/Tk 9
* **The app is built with Python 3.14.10** (was 3.14.6), which comes with Tcl/Tk 9.0.4 (was 8.6.15); drag and drop uses tkdnd 2.10.3. Tk 9 reads its own library from inside its DLL instead of loose files, which should end the occasional test window that could not start (TEST-49, about one window a build). The exe was built and its window opened on Tk 9 before release.
* **Tidier repository**: 13 old working branches, all already in `main`, were deleted on GitHub.

**3.42.71** - Track map: Real time in step while a map loads; no flicker each second
* **Track map view - Real time**: the time now keeps moving while the map is still finding a train or reading a page, so a map opened from the route pane in Real time is in step with it instead of a few seconds behind.
* **Track map view - smooth bars in Real time**: when no train is on its way, the trains' bars are drawn smoothly straight away each second, instead of plainly and then smoothly a quarter of a second later (a flicker every second).
* **Tidier code**: four track map helpers nothing in the app used were removed, and a test now checks every style rule the reader counts is one of its named rules. The real-book check found no change.

**3.42.70** - Track map: trains glide while playing
* **Track map view - smooth movement**: trains on their way are drawn where they are to the part second, so they glide instead of jumping. In Real time the map now draws about 30 pictures a second while trains are moving on the page (it moved them once a second), and once a second when none are; at the faster speeds it draws a steady 60 a second (it was about 35, each moving trains on by one or two whole seconds).

**3.42.69** - Quicker test runs
* **For developers**: `packaging/run_tests.py` runs the tests in at most 10 processes (one per logical core on smaller PCs) instead of one per logical core: measured on an 8-core / 16-thread PC, 10 was the fastest (about 1.5 minutes for the whole suite) and 16 was slower, because the window tests queue for the screen drawing Windows shares between them.

**3.42.68** - Quicker releases
* **Builds**: the exe is now built and smoke-tested while the checks and tests run, instead of after them; it is still released, and merged into `main`, only once every check and test has passed. A release now takes about 7 minutes from push to download.
* **Track map view - fix**: a view joining two pages could, rarely, show another pair's joined page after the maps were read again (it recognised its pages by where they were in memory, which a new page can reuse).

**3.42.67** - Your own track map corrections; the licence notices beside the exe
* **Track map view - your own corrections**: a `map_fixes.csv` in the app's data folder adds your own corrections to the track diagram books (a line drawn short, a join the drawing leaves out, a stray line to remove) to the built-in list, and they are used as soon as the file is saved, without waiting for a release. The columns are described in the user guide.
* **Release zip**: the third-party licence notices (as shown in *Help > About*) are now also a file, `THIRD_PARTY_NOTICES.txt`, beside the exe.

**3.42.66** - One folder for the app and everything it keeps
* **Imported files**: every file dropped on the app or chosen with a Browse button is also copied, in the background, into *Imported files* in the app's data folder. The app reads the original while it is there and the copy once it has been moved or deleted, so remembered files and track maps (which are read again from their PDF after an update) keep working. A changed original replaces its own copy; files over 4 GB (`IMPORT_KEEP_MAX_BYTES`) are not copied. Delete the folder, or anything in it, whenever you like.
* **Release zip**: `TrainPlanningTools-portable.zip` now holds one folder, *Train Planning Tools*, with the exe in it, so the app and everything it keeps (its `TrainPlanningTools-data` folder) are in one place. The exe is still on the release page on its own, and *Help > Check for updates* works as before.

**3.42.65** - User guide: siding lengths from the berthing chart
* **User guide**: the track map section now says a siding's length comes from the TPR, else the built-in berthing chart's capacity (tied to the XML by the berth list), else its name on the map.

**3.42.64** - Track map: siding lengths from the berthing chart
* **Track map view - siding lengths from the berthing chart**: with no TPR added, a siding's or platform's length now comes from the built-in SNGX berthing chart's capacity (tied to the XML's roads by the berth list in Settings), so trains are drawn to scale in 15 of the 18 sidings the May 27 XML uses (Streatham Hill's Up Sidings: an 8-car set fills an 8-car road short of its points, two-thirds of a 12-car road). The TPR's length still wins; a siding neither gives a length for takes it from its name on the map ('8 CARS', which 3.42.63 read but then lost). A train too long for its road says where the length came from.

**3.42.63** - Track map: smooth stops and starts; trains drawn to a siding's length
* **Track map view - no jumps**: with *Trains between stations* ticked, a train now runs in to just where its units then stand (at a terminus, the buffer stops) and leaves from where they stood, instead of running to the platform's name and then jumping on to the buffers (Victoria: up to 107 points). Playing draws up to 50 pictures a second when the PC keeps up, so trains move in smaller steps at speed, at no cost to how quickly each picture is drawn.
* **Track map view - sidings to scale**: a siding whose length is known - from the TPR or from its name on the map ('NO.2 SIDING 8 CARS', 'NO. 3 Shed Road (12 CARS) 340yds') - is drawn to that length however long the book draws it: a 12-car train fills a 12-car siding from its stop end to just short of its points (never fouling them), a 4-car unit a third of it, and a siding drawn too short squeezes its trains to fit. Platforms are drawn as before.

**3.42.62** - Track map: Peckham Rye and Balcombe Tunnel Jn put right
* **Track map view - Peckham Rye**: trains between Queens Road Peckham and Peckham Rye's platforms 1 and 2 now run straight along the South London lines and over the Catford Loops, both ways, instead of running towards Nunhead and back (the bridge's parapet was read as a siding joining every line below it). The fixes are kept to that page only.
* **Track map view - trains on the right direction's line**: a VPT line code naming no direction ('SL', 'FL') takes it from the running-line codes beside it, so up trains through Balcombe Tunnel Jn (off the Up Main on to the slow or fast) run on the Up Slow and Up Fast, not the Down lines; the Up Slow there is now joined to its curve from the Up Fast. Trains on VPT legs found running past and coming back fell from 486 to 204.

**3.42.61** - Track map: more routes put right, smoother Play, tidier names
* **Track map view - more wrong routes put right**: Queens Road Peckham's platforms are on the South London lines (the axle counter band drawn between them was read as a line, so trains ran on to Peckham Rye and back); trains from South Croydon's platform 5 take the crossover towards Purley Oaks, and trains from Kensington Olympia's platform loop leave straight towards Shepherd's Bush, instead of running past and coming back. The other books in use (Anglia, East Midlands, LNE, LNW) showed no trains on the wrong line.
* **Track map view - smoother Play**: playing moves the day on by the time that has really passed, so a busy page no longer plays slower than the speed chosen, and draws up to 25 pictures a second when the PC keeps up (Victoria: frames typically 12 ms, 9 in 10 within 17 ms). Dragging the time slider draws once for the moves waiting rather than once for each.
* **Track map view - tidier**: where a book writes two names over each other only the larger is written (a line's or platform's name always is); the Page box names each book shortly ('Kent'), so the page's name and how much of the place it shows are no longer cut off; following a train on to a place no page shows keeps the map where it was instead of blanking it.
* **For developers**: unused code removed (`pdfmap.page_count`, `mapnames.picked_by_hand`, the Stats Pack engine's `TASKS`).

**3.42.60** - Track map: trains on their right lines at Victoria and beyond; smoother Play
* **Track map view - Victoria**: Southern trains no longer cross to the Chatham (South Eastern) lines or run across the station: the book's *To Battersea Pier Jn* pointer is the Eastern side's junction, so the Central side's lines (by *To Battersea Park*) are now known to reach the Central side's Battersea Pier Jn too, *London Victoria (C)* is found on the Central side, and a train leaves by the edge its next timing points lead toward. The platform 8 services (2I13, 2B36...) are shown at platform 8 and cross to the Brighton lines.
* **Track map view - the VPT's line codes and the timing points en route**: a line code naming a route (DBF, the Down Brighton Fast) keeps a train off another route's line of the same name beside it (the Down Chatham Fast); a junction named some way from its lines (Pouparts Jn, Battersea Pier Jn) is put on the line the train is booked on; a lone timing point on a page (Balcombe Tunnel Jn) takes its booked line too. The Attune XML gives no line codes; with a VPT of the same timetable its trains take the VPT's.
* **Track map view - other wrong routes put right**: Balham Jn's slow lines towards Streatham Common are joined (trains booked on the slow no longer run over the fast lines), Battersea Park's slow lines run off the page towards Victoria, and a train never takes a crossover drawn steep or upright back the way it came (about 670 VPT legs that only joined up by running past and coming back are now counted as turning back by `trackmap_check.py`; they are drawn as before). Ockley, Kingswood, Streatham North Jn, Arundel Jn and others now put each train on the line it is running on.
* **Track map view - smoother with *Trains between stations***: playing or scrolling through the day at speed is much smoother on a busy page such as Victoria (frames: typically 34 -> 21 ms, 9 in 10 within 229 -> 28 ms, the slowest 2.9 s -> 0.1 s): the trains' ways off the page are worked out once, and names are measured once. Books are read on up to half the PC's cores at once.
* **For developers**: the fixes list (`map_fixes.csv`) takes an `exit` row naming the place a pointer's lines also lead to.

**3.42.59** - Track map: quicker re-reads, smoother trains, the WCML book's lines
* **Track map view - quicker after an update**: only the books whose way of reading changed are read again (each book notes its drawing style), up to three at once. A page drawn twice in its own book (the East Midlands and LNE books' track-circuit copies) is read once: the East Midlands book now keeps half the data and memory.
* **Track map view - the WCML book**: its plain lines, drawn as thin black bands, are read, so most of Euston and Willesden's West London lines are now drawn, and Mitre Bridge Jn - Willesden No7 follows the track (the VPT's legs with no way along the drawn track: 57 -> 19, each left a train turning back at one station). Kept maps are read again.
* **Track map view - smoother and clearer**: the trains' bars are drawn smoothly once the map is still; lines the book draws dashed or dotted are drawn dashed; zoomed well out, the smaller names are left out until you zoom in.
* **For developers**: one synthetic book in each drawing style is read end to end by the tests, so a change for one book cannot quietly change another's.

**3.42.58** - Track map: each page once, the last strays gone, Welwyn's sidings found
* **Track map view - each page once**: the books repeat many pages (the East Midlands and LNE books draw most pages a second time with their track circuits numbered, the Kent and Sussex books share 16 pages, Sussex and Wessex 5): the Page box now lists one copy of each - the one showing most of the place, else the one whose lines read best joined and least cluttered. Trim maps... drops the same copies.
* **Track map view - the last strays**: bridge marks, level and footpath crossings and other railways passing overhead (Wessex), the brackets at a page's side the lines leave at, Norwood's carriage washer, and the arrows from RRV boxes with three lines of text are no longer drawn as track.
* **Track map view - Welwyn Garden City**: the carriage sidings' road S1 is road 2901, the first of the nine Welwyn EMU Sidings (Week 37: 372 of 381 roads found). Kept maps are read again.

**3.42.57** - Track map: cleaner maps and more trains on the drawn track
* **Track map view - only track drawn**: things drawn in a track's colour that are not track are no longer drawn or used for routes: control-area boundaries, fences and shed outlines turning square (Sussex 91, Wessex 7, Kent 6 & 27...), the strip books' mileage rules, the circles round connector letters, bridge marks and viaduct sides across the lines, signal lamps, boxes of notes and phone numbers drawn as platforms, the arrows from RRV boxes to their lines, and the roads, rivers and coasts of the LNE book's map of its pages.
* **Track map view - platforms on the strip books**: the LNE and East Midlands books' red platform blocks are drawn as platforms.
* **Track map view - more trains on the drawn track**: the LNE book's lines drawn as red dash-dot lines under their track circuits are read whole (Harringay, Hadley Wood); a strip book's junction is put on the line a train runs on (West Hampstead South Jn, Langley Jn); strips with different numbers of lines are joined where the named lines show how (West Hampstead, Langley); Willesden's connector B is joined (Mitre Bridge Jn - Willesden No7); two tiny workstation names at a control boundary are no longer taken for the stations (Peterborough and Huntingdon on LNE 40). With the Week 37 XML's trains on the LNE, East Midlands and Anglia books, legs with no way along the drawn track fell from 648 to 253 and legs turning back from 733 to 101; the VPT's from 95 to 57. Peterborough's Nene sidings are found on its own page. Kept maps are read again.
* **Track map view - the books' own faults**: a list of corrections to the drawings themselves (`rstools/trackmap/map_fixes.csv`: each says which book page and what was wrong) - the first joins Peckham Rye's South London lines across the break line they stop at.

**3.42.56** - Track map: faster, smoother and tidier
* **Track map view - faster**: a place is shown in about a fifth of a second once the maps are read, where it took about two seconds (each search read every book from disk again when seven were kept), and the kept maps are read in the background as the window opens. Reading an XML's places is quicker too. A track diagram PDF added is read on several cores at once, below normal priority so the PC stays easy to use (the Kent book: 20 s -> 7 s), and reads exactly as before.
* **Track map view - smooth lines**: the track is drawn with smooth (anti-aliased) edges instead of stepped ones. A quick spin of the mouse wheel is drawn once, not once a notch.
* **Track map view - tidier**: Fit to place and Whole page are beside the time slider (they were cut off on smaller windows), the Page box widens to show a page's whole title, and the pointer shows what a click does: a hand over a train, a cross while picking a road's track, busy while a place is found.
* **Safer**: the track map's small notes in the data folder (trimmed pages, hand-picked tracks and others) are refused when far larger than any real one, instead of read whatever their size.
* **Updated**: ReportLab 5.1.3 (and coverage 7.18.0 for the tests).

**3.42.55** - Track map: each book read by its own drawing style's rules
* **Track map view - book profiles**: each track diagram book is read as one drawing style (lines drawn as bands like the WCML book, lines as thin bands like Wessex, thin lines like Sussex and Kent, or strip diagrams like the East Midlands, LNE and Anglia books), found from its own pages, so a new edition or another region's book is placed the same way. A way of reading a drawing made for one style is no longer used on another's pages, where it misread them: Anglia's level crossings are no longer read as short tracks (15 pages), and Slade Green Depot's shed outlines (Kent 82) and the overview maps' dotted lines are no longer read as track. No place or train route changed. Kept maps are read again.
* **For developers**: the reader notes on each page which of its named style rules it used, and `trackmap_check.py` shows them beside each page that changed.

**3.42.54** - Track map: the strip books' lines joined up; a check against the real books
* **Track map view - the East Midlands, LNE, Anglia and WCML books**: a line drawn as one path with jumps in it is read as separate pieces (so unrelated symbols are no longer joined into false sidings, as on Wessex 1 and Wimbledon West Yard), the strips of a page are joined at their mileage ticks and the mileage axes are no longer taken for track, a line drawn starting just beside another carries it on (Keymer Jn), and Blackfriars' and Luton's platforms are found. With the XML's own trains on those books, legs with no way along the drawn track fell from about 5,000 to about 700. Three Bridges Up Thameslink depot's entry and exit are placed at the depot (Week 37: 370 of 381 roads found). Kept maps are read again.
* **For developers - a check against the real books**: `python packaging/trackmap_check.py check` re-reads every track diagram book and compares every page, every place each XML uses and every VPT leg with the last accepted result, listing what moved, so a fix for one book that changes another is seen before release. Its results are kept outside the repository.

**3.42.53** - Track map: almost every train leg follows the drawn track
* **Track map view - more of the track joined**: a page's connector letters pair the lines that end in arrowheads beside them, and frames drawn in a line's colour are no longer taken for track (Rye to Appledore, Kent 72; Kensington Olympia's page, Sussex 84); a train calling at a station on its own running line uses that station's platform there (Kensington Olympia, Shepherd's Bush); and a depot or sidings a page does not draw (Selhurst depot, Eastbourne carriage sidings, Battersea Pier) is reached from any of its station's platforms. Legs with no way along the drawn track: 164 -> 24; legs joined only by turning back: 60 -> 4. Kept maps are read again.

**3.42.52** - Track map: the last known gaps in the drawn track joined
* **Track map view - more of the track joined**: the Wessex book's curves drawn in blue or grey pieces (pages 51, 53 and 78) are read as running lines; a name written inside another name's brackets no longer places that station (Sussex 44); a train's options are no longer another station's platforms (Sussex 34); and a train's stops that have no platform in the XML are chosen together, so it keeps to one line through them (Penshurst, Sussex 62). Legs with no way along the drawn track: 430 -> 164; legs joined only by turning back: 76 -> 60. Kept maps are read again.

**3.42.51** - Track map: trim the maps to the pages the trains use; a VPT box; more track joined
* **Track map view - Trim maps...** (beside *Regenerate maps...*): keeps only the pages the XML's (and the VPT's) trains use, with the next page each way, and one copy of pages two books draw the same; it says how many pages it keeps before it trims. Every page comes back with *Include all pages again* (the book's PDF is read again). With the Week 37 XML and its VPT: 500 of 914 pages kept, the kept maps 3.9 -> 2.9 MB, and every place found as before.
* **Track map view - VPT (optional)**: a box for the running-lines VPT under the Attune XML; a VPT in the same folder as the XML is used by itself unless you choose another.
* **Track map view - more of the track joined**: Waddon to West Croydon, Preston Park to Hassocks through Clayton Tunnel, Coulsdon Town to Kingswood, and Sutton (now on its own page, not Streatham's). Train legs following the drawn track: 10,179 -> 10,433; legs with no way along the track: 740 -> 430; legs joined only by turning back: 145 -> 76. Kept maps are read again.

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

**3.42.40** - The command line from a Command Prompt; empty station book sheets explained
* **Command line from a Command Prompt**: what a command prints now shows in the Command Prompt it was started from (before, it went nowhere unless sent to a file). The portable zip has **TrainPlanningTools-cli.cmd** beside the exe: use it in place of the exe at a Command Prompt and it waits for the run to finish and gives its exit code (`%ERRORLEVEL%`). `start /wait` and `.bat` scripts work as before, and now show the output too. No second exe was needed, so the download is no bigger.
* **Station Working Book**: a sheet with no trains now says why, for example *The SO sheet is empty: no train departs Brighton on Saturday in this XML, and it has no unit diagrams for Saturday either. Check that it was exported for that day.* (Found on a real XML exported without its Saturday unit diagrams.)
* **For developers**: a test of the window's display-scaling watcher no longer fails when a mouse button is pressed anywhere on the PC while the tests run, or when Windows delivers a resize a moment late. The cause of the Tcl start-up flake (TEST-49) is still not known; two more causes were ruled out (see *Known issues*).

**3.42.39** - A safer track map place-name check; the audit complete
* **Track map**: the check that works out which place a siding, depot or yard belongs to (*Selhurst T&R.S.M.D* is at *Selhurst*) no longer slows down on a long, unusual name. Before, a name of many numbered or depot-like words could make it take minutes; now it is read at once, with the same results as before for every name. This closes the one open finding from GitHub's code scanning.
* **Stopping a batch**: a pair that had just been saved as you pressed **Stop** is now listed as kept with the others, and a pair still being compared leaves nothing behind (before, either could leave a CWN in the folder without it being mentioned). If every pair finishes in that moment, the batch simply says it is done.
* **The code audit is complete**: every approved batch and the follow-up improvements are released. What is still open is listed under *Known issues*.

**3.42.38** - Clearer station book and berthing messages; more tests
* **Station Working Book**: a TLGN book made from an XML of Southern trains (or an SNGX book from a Thameslink XML) no longer just says *No train departs Brighton*: it says how many trains there are worked by the other operator's unit diagrams and to choose that operator or *All GTR*. The command line's book is TLGN unless `--book-operator` says otherwise.
* **Messages about one item** now read *1 berth has no XML location in the berth list, so it is left empty ... Add it*, not *they ... them* (berthing charts, Stats Pack, day variants in order and station books).
* **For developers**: the last test gaps from the audit are closed: text that looks like a formula (`=`, `+`, `-`, `@`) is fed into every kind of input and checked in every output; an old `.xls` CWN is compared end to end, as the original and as the updated CWN; and the track diagram reader's page limit and the folder it keeps maps in have tests of their own. None of them found a fault in the app.

**3.42.37** - Easier with the keyboard and at high display scaling
* **Keyboard and screen readers**: the *Tips* captions can now be reached with **Tab** (highlighted when they are) and open their full text with **Enter** or **Space**, as a click does. Live View's detail rows now show what kind of difference each is with a mark as well as a colour (**~** changed, **+** added, **-** removed or missing, **?** issue), and the key below says so. On the track map a train longer than its platform or siding says *(too long)* beside it as well as having the red edge, and **Esc** closes the map (or cancels picking a track).
* **High display scaling**: the gaps and margins around controls now grow with Windows display scaling and the text size, as the text and columns already did, so the tabs are not cramped at 125% to 200%.

**3.42.36** - One way of reading Attune XMLs; the audit finished
* **One reader for Attune XMLs**: the station book, berthing charts and the Stats Pack now take an Attune XML's trains, legs and unit diagrams from one shared reader, so they cannot drift apart. What each tool makes from them is unchanged (checked on four real XMLs and 800 made-up ones).
* **Berthing charts with other operators**: another operator's Attune XML is now read once instead of twice.
* **Inside the app**: what the track map shows while following or comparing a train is decided outside the window code; every window is type-checked; and the parts of the app that read files, compare and write outputs never load the window code (a test keeps it so). Nothing you see changes.
* **The code audit is finished**: its notes file has been removed. What it left open is listed under *Known issues* below.

**3.42.35** - User guide in the app; faster and tidier inside
* **User guide in the app**: *Help > User guide* (or **F1**) opens the guide at the tab you are on, with every section listed and a *Find* box. The README now keeps the setup, the command line and the version history.
* **Faster**: reading a track diagram book, checking a timetable with many base trains, adding other operators' trains and following units through the week without next-day workings all do less work. Resizing the track map redraws it once, and the list beside it no longer jumps back to the top while it plays. The map's clock shows *01:10 +1* once it runs past midnight.
* **Batches**: comparing two folders of CWNs now moves the progress bar while each pair is compared, and **Stop** works straight away (the pairs already compared are kept).
* **Fixes**: a cancelled train put back in a comparison keeps its times shown as times; data validations and conditional formats move with their rows when rows are added; a workbook with an unusual file extension can be opened; the Wessex track diagram book's pages are named (*Wessex 73*) instead of *Page 74*; a train whose public time is just before midnight (23:59) but works just after it is no longer put a day later in station books and timetable checks.
* **Stats Pack**: the window and the command line make each report the same way. Ticking only days the TRENT print does not have, or choosing operators and fleets with no diagrams, now says so instead of giving an empty pack. TRENT layouts other than VehicleLayout29 are still refused by name (they were never used).
* The app keeps less in memory when large XMLs have been read, and the code behind the Stock Tools tab and Live View is split into smaller parts (no change to what you see).

**3.42.34** - Tidier code, a few small fixes
* **The same rules everywhere**: day codes, times, settings lists and output names are now each read or made in one place, so the tools cannot drift apart. Nothing you see changes, apart from the fixes below.
* **Track map colours from the fleet data**: *Settings > Fleet data* has a new *GTR Brand* column (Southern, Gatwick Express, Thameslink or Great Northern), filled in for every unit type already in the list. A new unit type's colour on the track map and route pane can now be set there, without a new version of the app.
* **Small fixes**: the suggested name for a berthing chart made from an LTP and an STP XML now ends in *STP*, as the saved chart does. In the Section 4 check, a blocked *reversible* line now counts as blocking both directions in the line check too, and possession numbers such as 12A and 12B are listed in order. The corridor list keeps a name starting with '-' or '=' as written, and a corridor list that cannot be read falls back to the built-in one instead of stopping the run. A timetable day code written *TuO* or *SaO* is now read.

**3.42.33** - Moorgate lines back on the track map
* **Track map**: a line of track drawn in a strong yellow with no other track under it is read as a running line again. Since 3.42.19 every strong-yellow line was taken for a *No TCODS* bar laid over a track, which dropped the Moorgate branch (drawn in yellow in the LNE book): its pages now have their lines and a crossover at the platforms, so trains can be shown and followed there. Yellow bars over a line, a second drawing of a yellow line, and yellow outlines along two lines are still left out. Checked on seven real track diagram books: only the LNE pages with yellow lines and a few short pieces in the Anglia and Wessex books change.

**3.42.32** - Checked on Windows (no change to the app)
* **Built and tested on a Windows PC**: the whole build (`build_windows.bat`) and every test now also pass on a Windows 11 PC, not only in the cloud. Two tests that expected Linux timing were corrected: one about rescaling the window when it moves to a display with other scaling, the other about the PDF reader's helper process, which takes about half a second to start on Windows.
* **Updated test and build tools**: pytest-randomly 5.1.0 (it runs the tests in a random order) and the step that signs where each release was built (attest-build-provenance 4.2.2).

**3.42.31** - Batch comparisons and day-variant notes
* **Comparing two folders of CWNs**: the window and the command line check the two folders the same way and say the same thing when one is missing or both are the same folder. The comparisons running side by side now use the file size limits set in *Settings > File limits*, as a single comparison does.
* **Putting day variants in order**: a stray control character copied from a CWN into a cell that varies by day, or into its pop-up list of each day's value, no longer stops the tidier copy from being saved.

**3.42.30** - Five small corrections
* **Berthing charts**: a unit that stands all day in a diagram and is then not followed (its next diagram is missing from the XML, or none is named) now keeps its berth for those days instead of only the first night. An LTP + STP chart takes its timetable name and location notes from the LTP export and its dates from both, whichever order the files are given in (before, the last file decided).
* **Stats Pack**: comparing a stats pack saved again in LibreOffice (or another program that marks numbers as numbers) compares its figures as numbers, not text.
* **Section 4 check**: a train passing the possession's section within a single minute is reported when that minute is the one the possession starts in.
* **Track map view**: label sizes are measured the right way on every page, so the map's title is picked correctly where two labels sit side by side.

**3.42.29** - Data kept off network drives; tidier documentation
* **Run from a network drive**: the app's data folder (settings, rule sets, fleet data and the error log, which holds file paths) is now kept in your **Downloads** folder on this PC instead of beside the exe on the share. Settings already saved on this PC are copied into it the first time.
* **Fleet data**: the fleet table in your data folder is no longer saved again every time the app starts when nothing in it has changed.
* **Documentation**: the README's links (licence, third-party notices, earlier versions) work in the copy inside the portable zip; the version history keeps the last ten versions and points to the CHANGELOG for the rest; CONTRIBUTING describes the automatic merge into `main` as it works.
* **Repository**: JSON, compressed, OpenDocument, RTF, PowerPoint, archive and mail files are git-ignored wherever they are (apart from the app's own built-in tables), so real planning data saved in one of them cannot be committed; the release build's synthetic test inputs are checked by the tests first.

**3.42.28** - Audit notes (no change to the app)
* Five more findings recorded for a later release (berthing stays through a standing day, the cover of an LTP + STP chart, track map label sizes, Stats Pack packs saved by LibreOffice, a Section 4 window's first minute). The app is the same as 3.42.27.

**3.42.27** - Fits a small laptop; washes over the week
* **Washes: carry over the week** (Stats Pack unit reports, whole week; `statspack --wash-carry`): a new option takes the week as repeating, so the days without a wash at the end of the week run on into the start of the next. A unit washed only on Thursday then shows 6 days without a wash (Friday to Wednesday) rather than 3. Off unless ticked.
* **A 1366 x 768 laptop**: the Stats Pack's *Seats* task and Live View now fit without a scroll bar (in the compact layout *Edit corridors...* sits beside the corridor's direction, the built-in groups note is the box's tooltip, and Live View's lists show four rows). The track map opens at a size that fits the screen, and a Live View pop-out saved on a bigger screen is made to fit the one it opens on.
* **Dropping a folder** on the Timing Tools tab uses the files in it (not those in its subfolders); *Highlight PDFs* is remembered between sessions.
* **Never stuck**: the two batch folders are paired, and a chart chosen as the berthing layout is read, without the window freezing; a finished-run notice no longer covers an earlier one; if something goes wrong behind the scenes the app says so (with where error.log is) instead of carrying on silently.
* **Keyboard**: a control's help appears when you reach it with Tab, as it does for the mouse; the berthing *Choose locations* window keeps the focus until it is closed.

**3.42.26** - Small fixes and clearer warnings
* **Station Working Book**: an `&` in the title now prints in the page header (Excel read it as a header code), a damaged start date no longer gives a wrong month name or stops the book, and a platform range wider than 200 (such as `1-999999999`) is refused at once with a plain message.
* **Which version of a train is used** (STP over draft over LTP) is now decided by one rule everywhere: a version with an unknown plan type no longer wins over an LTP one in the station book, and a train filed twice in another operator's file is counted once.
* **Fleet data**: a fleet list with no *Class Name* column or no classes (or too large to read) now gives a warning and uses the built-in fleet data, instead of an empty fleet; columns you added to it are kept when the app adds new classes or columns.
* **Other operators' CIF files**: where several schedules of one train run on the same days (a change part way through the timetable), the station book, Other trains and the Section 4 check now say how many were left out (the one valid for longest is used).
* **Timing Tools**: train list CSVs saved as *Unicode Text* (UTF-16, tabs) or with semicolons are read; a damaged number in a VPT gives a plain message; a workbook that only has a *Notes* sheet is no longer taken for a Network Rail timetable; reports no longer carry the template's title and description in their file properties; text from a PDF with characters outside the basic set is read correctly; the built-in Section 4 rules now name the kind of night (week end, Sun/Mon, mid week) for five rows the PDF had run together.
* **Updates**: a downloaded update that was never installed is removed after an hour; the backup way of swapping the files waits correctly; the "ready" message asks you to close other open copies first; the access token is only ever sent to GitHub's own release download address.
* Errors from reordering, other trains and CIF reading are shown as written (not as unexpected errors); a failure while learning stabling locations or reading the corridor list is written to error.log; two help texts now match their controls; the rule set *Replace?* question uses the name the set is saved under; a comparison output whose saved trains cannot be read has its days read from the workbook itself.

**3.42.25** - Safer builds and updates
* **Signed copies accept only signed updates**: once your copy of the app is digitally signed, Help > Check for updates refuses a download that is not, so a release made without the signing certificate cannot replace it. Unsigned copies update as before (the download is still checked against GitHub's checksum).
* **Builds**: every package is installed from pinned versions with their SHA-256 hashes (`--require-hashes`), pip-audit's own dependencies included, and every GitHub Action is pinned to an exact commit. The tests also run with the oldest package versions `requirements.txt` allows; running from source now needs openpyxl 3.1.3 or later (3.1.2 left workbooks open, so Windows kept them locked). A build stops at the first failing command, so an exe can never be made without its version and publisher details, and the signing certificate is always removed from the build machine, even when signing fails. A pushed `v*` tag must match the version being built.
* **Automatic merge into main**: branches that pass at the same time are now all merged in turn (one could be dropped before), and the token that pushes to `main` is kept away from the tests of the merged code.
* The software bill of materials now also lists Tcl/Tk, tkdnd, PDFium and the PyInstaller bootloader; a publisher name with quotes in it no longer breaks the exe's version details; the release notes of the oldest version no longer include the line after it. **Help > Third-party software and licences** in the exe now gives each package's full licence text after the list.

**3.42.24** - A clearer command line
* **Exit codes you can rely on**: a command given wrongly (options that do not go together, a missing input file or folder, a colour that is not a colour, an unknown day or corridor) now always exits with code 2 and an `error:` line, before any file is read; a run that fails exits with 1 and an `ERROR:` line. Some of these mistakes used to exit with 1. An error the app did not expect is now saved to `error.log`, and the `ERROR:` line says where.
* **Running the exe from a script**: the *Command line* section now explains how to wait for the windowed exe and capture what it prints (`start /wait "" TrainPlanningTools.exe ... > run.txt 2>&1`).
* `statspack --old-xml` without `--old-trent` (and the other way round) is refused at once, not after the new plan has been read. `timetable --s4-check` now checks its files as `section4` does (a `--s4` that is not a PDF is refused), and a `.docm` F3 print is accepted by both.
* Options must be spelt in full (an abbreviation such as `--acw` for `--acwn` is refused, as it could come to mean another option). New other names, the old ones still work: `stationbook --title-operator` (for `--operator`) and `--others` (for `--merge`), `berthing --chart-operator` (for `--operator`), and `--others` for `section4` / `timetable --other-vpt`.
* `--help` and option mistakes answer straight away, without loading the comparison engines. The `--trent` help no longer says VehicleLayout23, 11 and 05 prints are read (only VehicleLayout29 is used).

**3.42.23** - A PDF read stopped when the window closes
* Closing the window just as a track diagram or Section 4 PDF starts to be read now ends that read at once. On Windows the reader could carry on in the background until the read timed out.

**3.42.22** - Safer with damaged and hostile files
* **Every part of an Excel or Word file is checked**: a CWN, timetable, train list, berthing chart or stats pack with a document type declaration (`<!DOCTYPE` / `<!ENTITY`) in any of its parts is now refused before it is opened, like the Stats Pack, TRENT and train print readers already did. An Office file over 1 GB, one of over 50,000 parts or a password-protected one is refused with a message saying why.
* **Settings lists**: a stray comma or a short row in a fleet, depot, stabling, units or berth list no longer stops the Settings page opening or every berthing chart run failing. Text that Excel would run as a formula (starting `=`, `+`, `-` or `@`, for example a location name taken from an XML) is saved with a leading apostrophe, so *Open in Excel* shows it as text; the app reads it back as it was, and numbers such as -5 are left alone. Station names learnt from a print are no longer added again on every run after the list was saved from Excel.
* **Track diagram and TPR PDFs** are checked against the size and page limits before they are opened.
* **Clearer messages**: a CWN open in Excel is no longer taken for "not a comparison CWN"; a file with an unknown extension that is locked or too large says so; damaged comparison data in a comparison CWN or a damaged Section 4 rule set gives a plain message instead of *Unexpected error*; an output too big for an Excel or Word file says so.
* **Exports**: a stray character copied from another program (a lone surrogate) no longer stops a Word or PDF export, and a very long cell no longer stops a PDF export (it is cut short there, with a note; the Word and Excel outputs keep it whole).
* **Settings > File limits** refuses values such as `inf` or a value smaller than one byte instead of quietly keeping the default. A sheet is never named *History* (Excel keeps that name and would repair the file). A network drive written as `\\?\Z:\...`, or a folder that links to a share, is recognised as a network drive, and the Downloads fallback is never on the network.
* **Temporary files**: a file already at a temporary name is never removed or written over, and the error log is written by one thread at a time.

**3.42.21** - Stopping and closing cleanly
* **Stop and errors no longer wait for the other file**: when a CWN comparison is stopped, or the updated CWN cannot be read, the message now comes at once instead of after the original CWN has finished loading in the background. The background read of a CWN's days and the PDF readers (Section 4, TPRs, track maps) are also ended when the window closes, so closing the app never waits for a long read to finish.
* **Closing the window mid-save**: the app now waits up to three seconds for a run it has stopped, so its temporary file is removed. Temporary files of this app (`~tpt....tmp`) more than a day old, left by a save that was cut short, are removed from Downloads and the chosen output folders when the app starts; no other file is touched.
* **Stopping at the very end of a comparison**: a stop pressed after the comparison CWN was saved but before the change report, which left the CWN without its report while the window said nothing was saved, is now too late: the run finishes with both and says so.
* **Stock Tools**: a file dropped on the window while a run is going on is ignored (the status line says why) instead of changing the task, and the notice at the end always names the task that ran.
* Closing the window cancels all its timers (the start-up update check and tidy-up among them), and a PDF read ended by closing the window no longer logs an internal error. The tests now fail on any file, socket or web reply left open.

**3.42.20** - More trustworthy tests (no change to the app)
* **Every test runs on its own**: each test gets its own data folder, home, Downloads and temporary files folder, so no test sees what another left, and the suite no longer leaves about 90 folders in the PC's temporary folder. The network is blocked, so the window tests no longer ask GitHub for updates. Display scaling and the compact layout no longer carry over from one window test to the next, which made one Live View test fail when run after another. The tests now run in a random order in the build (`pytest-randomly`), so a test that only passes in one order is found.
* **Tests that could not fail now can**: window tests that ended early with "passed" when there was no display are now reported as skipped; the 1366 x 768 small-screen layout test runs everywhere, not only on that screen; several checks of the file-safety guards, command-line refusals, wording and message boxes are stricter, and the release checks also compare the README's Python version and `requirements.txt` with the build pins.
* **Two gaps found** by the stricter tests: an Excel file whose workbook part has a document type declaration (DOCTYPE) is still opened by the CWN, timetable, train list and berthing chart readers; the Stats Pack, TRENT and train print readers already refuse it. To be fixed with the other file-safety work; the test is marked as known to fail until then. Also found: on Windows, Stats Pack's *Seats* mode and the Live View tab are slightly too tall for a 1366 x 768 screen and need a scrollbar; to be fixed with the other layout polish.

**3.42.19** - Track map and route pane fixes
* **Big track diagram books are read far faster**: joining the short pieces a curved line is drawn in took minutes on a page drawn in a thousand pieces and now takes well under a second, with the same result. A siding drawn just beside a running line is no longer pulled on to it, a loop of sidings is no longer taken for a signal box, and strong yellow *No TCODS* bars are not read as track.
* **Track maps read by an older version**: the window now asks before reading them again from their PDFs (it can take a few minutes) instead of starting at once. A PDF that fails is not tried again until it changes, and the others are still read. Opening the window no longer reads every kept map just to check its version, and only the six maps opened most recently stay in memory. A kept map that unpacks to more than 2 GB is refused (`TRACKMAP_MAX_BYTES`).
* **Following a train just after midnight** shows the night before (Monday at 24:30), not the next night's train.
* **Track map window**: Pause then Play no longer doubles the play speed; *Pick its track* is cancelled when the page changes, so a pick is never saved to the wrong page; Space and the arrow keys on a focused button, tick box or slider are no longer also used by the map; the coverage workbook is saved to the folder chosen in *Save to folder*; an answer for an XML or day changed since is dropped; nothing is left running when the window closes; a damaged map or a track running far off the page no longer stalls the window.
* **Track map names**: a built-in row you delete, or give the label `-`, now stays off; a comma typed in the Notes without quotes is kept; a damaged *trackmap_matches.json* no longer breaks every map view.
* **Live route pane**: a train whose operator cannot be told (no unit diagram, other operators' stock) no longer stops the pane with an error. Trains picked quickly one after another read the XML once. *Real time* carries on after *Train route* is unticked and ticked again, and is remembered at once. The pane follows the display scaling and A− / A+, and works from the keyboard: Return goes to a row's time, Shift+F10 or the menu key opens its menu, and Left / Right on the strip move to the previous or next timing point.
* **Clear remembered inputs** also forgets the track map view's XML and place.

**3.42.18** - Live View keeps your ticks safe and matches the Stats Pack reports
* **Checking progress can no longer be lost or mixed up**: progress loaded from a file is saved only for its own comparison, never into the autosave of the comparison still on screen; *Load progress* waits until a run has finished; a tick made just before the task is changed is saved for the comparison it was made on; saves are written in order, so an older one never wins. A damaged progress file is refused with a plain message.
* **Stats Pack tasks in Live View use the Stats Pack tab's choices**: its diagram days, operators, fleets, unit reports and *Flag mileage increases over*, so Live View marks the same differences as the report; flagged mileage rises are shown as issues. With one day ticked there are no week totals, as in the report.
* **Next, Previous and F3** go through every train when differences are not being checked (checking by eye) or the list shows trains without differences (*Unchanged*, *Confirmed*...). F3 also works in the popped-out window when the main window shows another tab.
* **The popped-out Live View has its own status line, progress bar and Stop**, and Esc there stops a run.
* Unticked header and timing differences are greyed in timetable checks too; the detail columns follow A- / A+; the status no longer stays on *Comparing...* after the task is changed during a run.
* **Export...** always saves an Excel, PDF or Word file (another ending typed becomes Excel) and never over an existing file; a paired train is listed as *Paired (check by eye)*.
* **Fleet data**: `4 377DQ` is an electric unit (EMU), not diesel, so it is no longer in the Fuel Check (a copy still holding the shipped `D` is corrected). **Empty stock** is classes 0, 3 and 5 in every tool, so a class 3 train added from another operator's file is not listed twice.

**3.42.17** - Stock Tools and berthing corrections
* **A new round on platform workings** whose day tabs are named with the next week's dates (`MO 14-12-26` to `MO 21-12-26`) keeps every earlier round's highlights and report lines; they were all dropped. An earlier change whose tab is no longer in the updated file is now named in the log.
* **A day-filtered comparison** followed by a round on other days no longer reports the other days' unchanged trains as *New train*: the comparison CWN keeps all the updated CWN's trains for the next round (its output, Live View and day picker still show the chosen days).
* **Add berthing arrangements** no longer stops with *Unexpected error* when a train leaves a berth with a blank or `Sdg` platform: it is left out and named as a *CHECK* line.
* **Attune exports whose diagram ids already name their depot** (`BI7`): berthing next-day links and station book coupled formations are found as with plain numbers (the diagrams were read as `BIBI7`, so every stay was unlinked and coupled units showed `(?)`).
* **Berthing charts with *Show location notes* off** keep the `TIPLOC` line of each sheet made from the XML, so a later round of changes still fills those sheets.
* **CWN times**: an `.xls` time keeps its own format (`hh.mm`) in the output CWN, not `h:mm:ss`; a time read from an `.xls` or `.xlsx` rounds to the nearest minute either way; a time written with no separator (`2359`) is the same time as `23.59`, not a time change.

**3.42.16** - Stats Pack figures corrected
* **Washes by Unit**: days a unit stands in a siding before a wash day now count, so a unit unwashed on Monday, stabled Tuesday to Thursday and washed on Friday shows 4 days without a wash (it showed 1, and units overdue a wash could show *OK*).
* **Comparing two stats packs** now compares every Thursday tab: *ThO Vehicle Mileage by Service Code* and *ThO Vehicle Counts at Stops by Peak* were skipped without a word. A unit or capacity report only in the original pack is now listed, with its rows *only in the original*.
* **Calling Pattern** tabs count a headcode each time it runs in a day, so their totals agree with *Service Miles*.
* **Wheel Turning Time by Formation** now counts the part of a move outside the XML, as the Unit and Vehicle tabs do.
* **Averages round halves up** (1/8 is 0.13, not 0.12), the same in the workbook, PDF and Word.
* **Capacity**: with standing room only, a train's largest (or, station to station, smallest) formation is chosen by standing room, not by seats.
* The CET note says *more than* 3 days, the rule it applies. Only a diesel Power Type (D, DMU, DEMU) puts a fleet in the Fuel Check.
* **Timing Tools**: a blank public time at a CIF train's origin or destination is a working-only call; a single-day train is exempt from a remark's yearless *Not* date in any year; another operator's timetable is checked against that operator's trains; a Section 4 window of more than four days within one week is kept and named in the warnings.

**3.42.15** - Timing Tools report more of the real differences
* **Section 4 and TPR comparisons** now report half-minute changes (`2` to `2½`), signed margins (`+1`), changed clock-time ranges (`23.30-06.00` to `23.45-06.00`, `2030-0600` to `2045-0600`) and numbers that run together or apart (`Platform 1, 2` to `Platform 12`). Real dates and year spans (`2026/27`) are still ignored. Expect more items marked *changed*.
* **Section 4 remark dates without a year** are tried in every year the train runs, so a January-only possession is no longer marked *Exempt* for a train that starts in December. A time in a remark (`Not before 23.30`) is no longer read as a date.
* **Section 4 possessions longer than 48 hours** (`0100 Sat to 0500 Mon`) are checked; one that would run most of a week is listed in the warnings instead of being dropped without a word.
* **Other operators' CIF files**: a public time of `0000` means "no public time", so working-only calls are no longer counted as passenger stops and later times no longer jump by a day.
* **Timetable checks**: Great Northern (GN) trains are compared with the other GTR operators', and a check where every reference train is another operator's says so. Every *X* day code now means "Monday to Saturday except" (`MX` runs Tuesday to Saturday), and *Daily* is read. A control character in a warning no longer stops the report being saved.

**3.42.14** - Bognor Regis and the other Sussex pages read correctly
* The yellow *No TCODS* bars of the Sussex diagrams are no longer read as lines of track (they were drawn as extra running lines and trains were placed on them).
* A signal box drawn as four sidings is no longer read as sidings.
* Curves drawn in short pieces (the Up line curving onto Platform 2, the Down line onto Platform 4, the crossovers) are now joined to the lines they leave, and the ends of crossovers are drawn on to the line they meet, so a train can follow a route through the station throat. Kept maps are read again from their PDF.

**3.42.13** - Track map places in alphabetical order
* The *Place* drop-down on the track map lists every place in alphabetical order (it was cut to the first 80 in the order found).

**3.42.12** - Trains moving between stations; compare without XMLs
* **Trains between stations** (a *Show* choice, on by default): a train followed or compared on the track map is drawn moving along the line between stations, on the drawn tracks and placed by its times, and the map stays on the page (moving to keep it in sight) until the train leaves it, instead of jumping from station to station.
* **Compare its two versions on the track map** no longer asks for XMLs for train prints, VPTs and timetables: the two trains the Live View compared are drawn from those files, both moving along the line.

**3.42.11** - Real time plays at real speed
* **Real time** in the track map view and the Live View's route pane now plays the plan at real speed (a second of the day each second) from the time shown, instead of following the computer's clock. The slider (and **<<** / **>>**, the strip, the route's rows) still choose the time of day, and it carries on from there.

**3.42.10** - Track map view: GTR sidings by the maps' own labels
* The built-in **Track map names** list now gives the Sussex and Kent maps' labels for GTR's sidings: Streatham Hill Shed is the **UP SIDINGS** (*NO. 1* to *NO. 8*), the Down Siding the **DOWN SIDINGS**, Up Siding W the **UP SIDING WEST**; Littlehampton's *Shed Road*s, *No. 3/4 UP SIDING* and *UP SIDING NO. 1/2*; Selhurst's *FIELD SIDINGS*, *YARD ROAD*s and *GULLET*; Eastbourne's *NO. 1* to *NO. 6 ROAD*; Bognor's *NO. 1* to *NO. 3 SIDING*; and the sidings at Three Bridges, Horsham, Tonbridge, Hastings, Haywards Heath, West Worthing, Ore, Epsom, Caterham, East Grinstead and Brighton.
* A **#** in a map label stands for the road's number. Road numbers written as *NO. 1 Shed Road (12 CARS)* or *NO. 4 12 CARS* are read; a label in a standage table is passed over for the one beside the sidings.
* Sidings drawn as one line take all their roads. Your own list keeps your rows and gets the new built-in ones; the wrong *CARRIAGE SIDINGS* row from 3.42.9 is dropped.

**3.42.9** - Track map view: sidings the map names differently
* **Streatham Hill Shed** (the XML's name) is drawn on the map's **CARRIAGE SIDINGS**, each road on the road the map numbers. A *shed*, *depot* or *C.S.* the map does not name is taken as its carriage sidings, and names the XML cut short (*Selhurst Depot Field Sidin*) are matched in full.
* **Settings > Track map names**: give the map's label for any XML siding named differently.
* **Pick a road's track by hand** on the map (for a road not drawn, or drawn on the wrong track); kept for that page.
* **377Q** rows in the fleet data are now EMU (they were D), in your own copy too unless you changed them.

**3.42.8** - Compare a train's two versions on the track map, operator colours, complete routes
* **Compare on the track map** (right-click a train in the Live View): the updated version drawn as usual and the original as a labelled pale ghost on the same map, followed from place to place and played at the speed you choose, with what changed listed beside the map.
* **GTR operator colours** on the track map (Southern, Gatwick Express, Thameslink, Great Northern), with a key, and in the Live View's route pane.
* **Whole routes even where the XML leaves things out**: legs that do not meet keep both places, missing times are estimated (shown ~), and unnamed locations are named from the TIPLOC list.

**3.42.7** - Live View: right-click a train, its whole route, and follow it on the track map
* **Right-click a train** in the Live View for its planned route, to show it on the track map or follow it there, to confirm it, or to copy its name or differences.
* **Train route** (tick it above the results): the selected train's whole planned journey from the Attune XML - every timing point with its times, platform, line and path, the junctions it takes, its units - and where the train is by the plan at any time, on a slider or in **real time**.
* **Follow a train on the track map**: pick a train (or right-click one on the map) and the map moves with it from place to place through its journey, as the time plays or in real time. The track map view has a **Real time** setting too.

**3.42.6** - Track map view: trains on the right siding road, all day
* **Numbered sidings drawn on the right road**: a road of a siding that the map names only as a whole (*Streatham Hill Sidings* road 3 under *CARRIAGE SIDINGS*) is now drawn on that road - found by the road numbers the map writes beside its roads, else counted across the sidings from the running line (road 1 nearest it) - instead of on whichever road was nearest the label. Each road keeps its track whichever other roads are in use, on every day and in the overnight view, and a road the map does not draw is listed beside the map, never drawn on another road. Where the map writes no road numbers, a small *Rd 3* tag shows the counted number at the road and the status line says so, so it can be checked against the map.
* **Units stay on the road they came in on**: a unit is drawn on the platform or road it arrived on until it leaves (as the berthing charts show it), the morning picture puts units where they were berthed the night before, and a unit whose next train leaves from another road says so (*leaves from 5*). Before, a unit was drawn on its departure road from the moment it arrived, and a unit with no departure platform could take a platform from the station it last stood at.
* **Easier to follow**: a train clicked stays picked (and its details stay listed) as the time moves, instead of the highlight passing to another train; the list beside the map names each road in full (*CARRIAGE SIDINGS road 3*, *Plat 7 (7F)*) instead of another road at the same place; the details say *road 3* for a siding and *platform 3* for a station; the list is in the app's font; tracks are drawn a little bolder when zoomed in; stepping and Play draw each picture once instead of twice.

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
* **Track map view** (Live View tab): the units at a station or siding drawn on a route track diagram, in their formations with their headcodes, at any time of the day - drag the time, step train by train or play the day. Add the track diagram PDF once; only its track layout is kept on this PC. See [Track map](README.md#track-map).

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

**3.38.10** - Updating no longer stops on an error
* **Installing an update works again**: after *Help > Check for updates > Install*, the old version could refuse to close with *Unexpected error: Error -3 while decompressing data: incorrect header check*. The new version was put in place before the old one had finished closing, and the old one then tried to read part of its own program from the new file. Now the app closes first (saving your settings and Live View progress and stopping any helpers), and only then is the new version put in place and started. If it cannot be put in place, a message says so and the current version is left as it was.

**3.38.9** - Depot list: every SNGX and TLGN depot, and only depots
* **All of GTR's depots** are in *Settings > Depots*, each with its operator: SNGX's Lovers Walk, Selhurst, **St Leonards** (new) and Stewarts Lane; TLGN's Hornsey (now with its down reversing sidings), Three Bridges (with its depot and sidings' entry points), Bedford Cauldwell (now with its wash road and sidings) and **Cricklewood** (new). They count as depots in the unit reports and stay off automatic berthing location lists.
* **Littlehampton and Streatham Hill are no longer depots**: they are stabling sidings, so they appear in berthing location lists and count as sidings in depot returns / swaps and captive units, although their names say *Shed*.
* A depot list saved by an earlier version is brought up to date the next time it is used; rows you changed yourself are kept.

**3.38.8** - Clear remembered inputs, corrected wording, drop-down lists that close
* **Clear remembered inputs** (*Settings > Clear remembered inputs...*, also a button on *Settings > General*): empties every box the app filled in from earlier runs, on every tab: the files chosen and recent-file lists, output folders and names, station and platform names, the berthing chart's issue, timetable and left-out or added locations, and Stats Pack's service groups, corridors, stations, times, fleets and mileage dates. Defaults come back where a box has one (e.g. *London Victoria*, 07:00-10:00). Colours, theme, text size, output options, operator choices, tick-box options, saved settings (Load/Save) and everything in Settings are kept, and no input or output file is deleted.
* **Drop-down lists no longer stay on screen**: a station or recent-file suggestion list now closes when the task or tab changes (including Ctrl+1 to 4 and Load/Save), when its box is hidden by another choice, and when the window moves; a tip is never shown for a control that was just hidden.
* **Berthing chart wording**: the built-in layout's cover says *Please note: only outberth locations are shown* ("outberth" as one word, here and in the help), and its hand-typed notes are corrected: *NO ATTACH* (was *ATTATCH*), *FURTHER*, *is a 3 car unit*, *brackets indicate coupled units*, *en route*, *the same crew*, *where the unit berths*, *dual-voltage*, *fleet move or ghost train (Q)*, *Walkway*, *Carriage Sidings*, *when trains are berthed*, *377S*; the sheets *St Leonards* and *RDH Up Tonb Sdg* lose their stray full stop and double space. The RP and STP notes are reworded.
* **Every output counts correctly**: notes and summaries say *1 unit does* / *3 units do*, *1 train* / *2 trains* and so on, instead of *1 unit(s) do*. Also *Inward arrival time*, *Reordered lines*, a stray double space in Stats Pack comparisons and the Live View's timing issue status.
* **Text in the app and README**: task names, section numbers and button names in the README now match the app, and a few messages read better.

**3.38.7** - Release build checks
* **Each release is built from the exact commit merged into main**, and a release tag must match the version and be new.
* **Smoke tests of the built exe** (on GitHub and in `build_windows.bat`) now check every run's exit code, stop a run after 5 minutes instead of waiting for ever, and also cover a plan comparison, merged day variants, a blank berthing chart from an XML, the Section 4 check with its built-in rules, PDF and Word outputs, and four station books made at once. Every build job has a time limit, and jobs get write access only where they publish.
* The release notes say *Help > Check for updates* (not *Options*) and list berthing charts, platform workings and other operators' trains; the zip includes the licence.

**3.38.6** - Audit fixes: safer outputs, a working Stop, steadier Live View
* **Safer outputs**: text copied from another operator's file can no longer become a live Excel formula in the *other operators added* or workings berthing outputs (every workbook now stores formula-looking text as text). An output is never written over, even when two pairs in a batch comparison would get the same name (they are now named apart). Rule sets are saved so that a failed save keeps the old set. XML files in UTF-16 or UTF-32 without a byte order mark get the same safety check as any other.
* **Stop works everywhere**: Stop (or Esc) now ends a batch comparison or a run of several station books straight away; the pairs or books already finished are kept and listed. Closing the app during a run stops it and its helper processes, and asks about unsaved tables in Settings first; installing an update closes the app the same way, so Live View progress is kept.
* **Live View**: ticking *Check header / timing differences*, *Passenger times only* or *Check for differences* no longer takes the confirmations off; a train loses its tick only when its details change. Confirmations are saved against the files that were compared, even if a file is swapped while a comparison runs. Train-list rows keep their confirmations when a row is added above them. The pop-out window reopens only where a monitor shows it.
* **Window**: the mouse wheel over a drop-down (such as *Task*) scrolls the page instead of changing the choice and clearing the chosen files. Other tabs keep updating while a *finished* message is open. The window reopens on the monitor it was last on. *Help > Check for updates* opens one window at a time. *Settings > Fleet data / Depots / Corridors* re-reads a file only after it was changed in Excel. If the settings file is damaged, the app opens with the default settings, and any problem while it opens goes in the error log with a message, instead of the app silently not starting.
* **Command line**: options that do not go together, or that only another kind of run uses, are refused before any file is read: an unknown `--unit-reports` name, `--capacity-group` with `--capacity-corridor`, `--capacity-from` without `--capacity-to`, `--no-seating` with `--no-standing`, `--old-pack` with `--old-xml`, `--nr` / `--vs` / `--check` with the wrong timetable mode, an unknown `--sheets` day, and `--name` or `--days` with `--original-folder`. An unknown capacity group or corridor is reported before the plan is read. The `section4` check saves to Downloads when no `--out` is given. Every command and option is now listed under *Command line*.

**3.38.5** - Class 313 and 455 removed
* **313s and 455s are gone**: the built-in fleet data no longer lists Class 313 or 455 (313/2, 455/8 or their *3 313Q* / *4 455Q* rows), so they no longer appear in Stats Packs, fleet choices or berthing charts. Your own fleet data (Settings > Fleet data) has them removed once on the first run of this version, even if you changed them; if you add one back later it is kept.
* The built-in berthing chart's Stew Lane Goods Loop note no longer mentions 455 units.

**3.38.4** - TLGN berthing charts: a station and its sidings on one sheet
* **TLGN sheets by station**: locations that are part of one station or siding now share a sheet, a siding location each with its own *Location - ...* banner, as on SNGX's charts (Brighton's platforms and Wall Siding, for example). A location joins the station whose name starts its own (*Bedford* takes *Bedford Carriage Sidings*), or one with the same name before a word such as *Sidings*, *Up*, *Down* or *Yard* (*Hitchin Up Sidings* and *Hitchin Down Sidings*); other names, such as *London Bridge* and *London St Pancras*, keep their own sheets. Each siding location keeps its own TIPLOC line, so a later round of changes finds every berth, and *Choose locations...* can still leave out one location (by TIPLOC) and keep the rest of its sheet.
* **Settings > Berthing locations** has a *Location* column for the siding location each berth is in, so a saved TLGN (or SNGX) set keeps its banners.

**3.38.3** - TLGN berthing locations, one Settings window, fewer notes on screen
* **TLGN berthing locations**: *Settings > Berthing locations > TLGN > Make from XML...* makes TLGN's location set from an XML (every place TLGN units berth overnight, a berth for each platform or road, with its TIPLOC and codes); add capacities and *Save*, and every TLGN chart - and a blank TLGN chart, even without an XML - is laid out from it, like SNGX's. SNGX's built-in locations can be changed there too, and *Back to default* undoes either. Notes for TLGN locations are edited in *Settings > Berthing notes*, and blank charts now show the notes too.
* **One Settings window** (*Settings > Settings...*, Ctrl+,) replaces the *Options* and *Data* menus: General, Updates, Fleet data, Depots, Corridors, Berthing locations, Berthing notes, Rules and File limits. Fleet data, depots and corridors are edited as tables in the app instead of in Excel (*Open in Excel* is still there); file limits can be changed without editing `limits.json`. *Save/Load* is now *Load/Save* (Alt+L).
* **Fewer notes on screen**: the description at the top of each tab, the "About..." notes, the drag-and-drop tips and the Live View's empty-pane hint are gone; what they said is in the hover tips and *Help > Shortcuts and drag and drop*. The default output name and folder now show greyed inside their boxes instead of in a note below them.
* **UI check**: the long *Other operators* labels that squeezed the file boxes are shorter (the preferred file type is in the tip and the file dialog), and the Live View legend fits the window.

**3.38.2** - other operators from F3 prints, SNGX station books, recent files by name, berthing notes per timetable, Change Reports list dated day tabs Monday first

* **Station Working Book: TLGN, SNGX or All GTR.** The *Operator* box chooses whose trains the book has (by the depot of the unit diagrams working each train) and its header, file name and sheet names; the SNGX book is new. *Other operators shown* ticks which of the other operators in the added files are shown. Command line: `--book-operator`, `--other-operators`.
* **F3 prints for other operators**: an Attune Single Train Report (F3) print, PDF or Word, can now be added for other operators in the Station Working Book and the Section 4 check (and Live View), next to XMLs and VPTs. Boxes that take several kinds of file say which is preferred, and the file dialogs list it first.
* **Recent files by name**: recent-file lists show the file name (*Settings > General > Show full paths in recent files* for the whole path); files that have been moved, renamed or deleted are shown in red with that note.
* **Tips stay off drop-down lists**: no help tip opens while a recent-files list or drop-down is open.
* **Berthing chart notes per timetable**: *Settings > Berthing notes* changes, adds or removes each location's notes for the current and next five timetables; *Show location notes on the chart* (on by default, `--no-notes` to turn off) on the main screen.
* **Change Reports** list dated platform-workings day tabs (*MO 14-12-26*, *SuO 13-12-26*) Monday to Sunday, not alphabetically.
* Reading several large CWNs at once uses at most one helper process per CPU core (less one), not one per file.
* **Build:** repeated local builds no longer leave *smoke (2).xlsx*: the earlier comparison and cumulative change reports are deleted before the smoke tests.
* The recent-files drop-down (with its arrow, 3.37.1) lists files by name by default; *Show full paths* lists the whole paths as before.

**3.38.1** - automatic merge into `main` made safe for every account
* **Build:** a branch pushed from any account (another Claude user's included) is merged into `main` after a green build, as before; now, when `main` has moved on since the branch was made, the merge result itself is linted, type-checked and tested before it reaches `main`, a branch from an old `main` that would take the version backwards is refused, and a push to `main` made while the merge runs is merged again rather than failing. Dependabot branches are built and tested but left for review.

**3.38.0** - blank berthing charts and mileage over a period
* **Create a blank berthing chart** (new berthing chart task): SNGX with every built-in sheet, berth, capacity and cover note, or TLGN from an XML's berthing locations or only the locations you add; *Choose locations...* leaves any out and adds any by name or TIPLOC. Command line: `berthing --blank`.
* **Create mileage for a period** (new Stats Pack task): the mileage tabs added up over the whole timetable, one month or any dates, each date counting its own diagrams (STP and draft ones only on their dates), with a *Mileage by Date* tab. Command line: `statspack --mileage-period timetable|month|custom`.
* A note hidden for one task (the CWN days note) no longer reappears on another.

**3.37.4** - output check
* **Excel outputs** no longer show Excel's green *number stored as text* triangles: headcodes, platforms, car counts, diagram numbers and old/new values are text on purpose (as in the CWNs), so every tab the app saves turns that check off for its data. Nothing else in the files changes.

**3.37.3** - stats pack evening peak to 19:00
* **Stats pack:** the evening peak now runs from 16:00 until 19:00 (was 16:00 - 17:59), in *Vehicle Counts at Stops by Peak* and the calling pattern tabs; the time after it starts at 19:00.
* **Build:** a green build of any branch, not only `claude/**`, is merged into `main`, and `main` is built after every merge.

**3.37.2** - other operators' trains (Attune XML, VPT or Network Rail CIF)
* **Other operators' trains** from their Attune XML, a VPT or a **Network Rail CIF** (new reader, as TPS exports): on **berthing charts** (in grey; matched by place, and shown by headcode, where the file has no next-day workings or unit types), in the **berthing arrangements of platform workings** (the operator code in place of the unit type), and in a new task, **Add other operators' trains to a CWN or platform workings** (rows in time order in grey italics, the operator code as the stock, the existing rows unchanged). Each has an *Include other operators' trains* switch. Station books take CIF files too. Command line: `berthing --others`, `workings-berthing --others`, `other-trains`.

**3.37.1** - TLGN berthing charts, choosing a chart's locations, the timetable on the cover; platform workings with dated day tabs; recent files with their whole paths
* **TLGN berthing charts**: *Chart for: TLGN* makes a chart with a sheet for every place Thameslink / Great Northern units berth overnight in the XML (depots left out), showing TLGN units only, with a TLGN cover. Command line: `--operator TLGN`.
* **Choose locations...** for berthing charts: leave sheets off the chart, or add any location in the XML (found for you, or typed by name or TIPLOC), each with a sheet laid out from the XML. Command line: `--leave-out` and `--add`.
* **Berthing chart cover**: the title is now the timetable the XML is for (*December 2026 Berthing Chart*), and *Issue on cover* is a drop-down of *Proof 1* ... *Proof 6* and *Final* that you can also type in. A new chart no longer copies the built-in layout's *Proof 2* when no issue is chosen. The default file name has the timetable and the issue (*Berthing Chart Dec 26 Proof 1*).
* **Day tabs named with their date** (*MO 14-12-26*, *SuO 13-12-26*, as in the daily platform workings) are read as day tabs: *Add berthing arrangements to platform workings* no longer stops with "No platform workings day tabs were found", and two weeks' workings are compared Monday against Monday, Tuesday against Tuesday, rather than every tab being reported as removed and new.
* **Recent files**: file boxes have a drop-down arrow again, which opens (and closes) the list of recently used files. The list is as wide as the paths need, up to the width of the screen, so each whole path shows; a path too long even for that keeps its drive, last folders and file name.

**3.37.0** - the window checked through: clearer wording, the same layout on every tab, quicker to use
* **Same layout on every tab**: Run, a progress bar and Stop on one row with the status underneath (the Live View's Stop button was hidden under its progress bar), **Tab** moves through the boxes in the order they are shown, and day boxes have *All / Weekdays / Weekend / None* on every tab.
* **Clearer wording**: every task in the task lists starts with what it does (*Compare...*, *Check...*, *Create...*) and its run button says the same; counts read properly (*1 train*, *2 trains*); messages say what to do next; message boxes open over the app window; tab names in the change report of platform workings are shown without their trailing space.
* **Menus**: a new **Data** menu holds the fleet data, depot list, corridors, rules and settings folder; updates and the access token are under **Help**; *Save/Load* lists each tab's settings once; **Ctrl+Tab** switches tabs; the keyboard shortcuts list is complete.
* **Help tips** show for the task chosen in each task list, and tips that had stopped showing after controls were renamed are back.
* **Live View**: choosing the same task again keeps the results; option changes made during a refresh are no longer lost; a list of thousands of trains fills without freezing the window; the saved-file check and the automatic save of confirmations no longer hold up the window; *Confirm* reads *Unconfirm* for a train already confirmed; the colour key matches the theme in use; the second pair of *Previous / Next* buttons is gone.
* **Quicker to use**: typing in a file box no longer waits on the recent-files list (whose suggestions are now only files of the box's type) or re-reads files on every key; background reads show their results at once; the window opens a little faster.
* **Logs**: warnings and errors are coloured on every tab, the log shows a hint while empty and its scroll bar only when needed.
* **Smaller fixes**: the Stats Pack name hint gave the wrong save folder; the corridor list is read again when you come back from Excel; Stock Tools notifications name the task that failed; Timing Tools refuses an output folder that does not exist (as the other tabs do) and remembers *Also save the PDFs with the changes highlighted*; a mileage figure that is not a number is queried; icons follow buttons whose text changes; Clear buttons for the TRENT print boxes.

**3.36.1** - every process run and its outputs checked: fixes
* **PDF and Word outputs** no longer start every table on a new page: short tables share a page, and a new page starts only when the next heading and its first rows would not fit (a change report goes from 7 pages to 2, a stats pack from about 100 to about 20). A wide table with nothing in it (*None identified*) is no longer split into parts.
* **Platform workings change reports** list the day tabs Monday first in every sheet, without the trailing space of the tab names.
* **Left-out change types**: when categories are switched off (or `--exclude` is used), the count of changes found now matches the report and says how many were left out.
* **Command line**: a VPT given to check a timetable is refused with the reason (it has no public times); the `--exclude` help example is a real category; `workings-berthing` reports the saved file once.

**3.36.0** - review: safety, stability, clean-up, faster Live View, tidier outputs, Stop button
* **Stop button** (and **Esc**) on every tab: a long run stops at its next step, and nothing half-written is saved.
* **Stats Pack outputs**: times and durations are now **real Excel times** (they look the same, but sort and add up; a negative difference stays as text). Every tab has frozen headings and a filter (totals stay at the bottom), and prints **landscape**, one page wide, with the headings on every page. Packs from earlier versions are still read when comparing.
* **CWN change report** in the same look as the other reports (heading colour, landscape, headings repeated on each printed page, no gridlines, a filter on *New and Cancelled Trains*).
* **Clearer names**: the Live View export's first sheet is *What Was Compared*; the Section 4 check has *Trains Not Checked* and *Places Not Checked*.
* **Live View**: remembers its last task and folder, **Ctrl+F** goes to Find, the export starts in your output folder (and, like every other output, is never saved on a network drive), the days of two CWNs come from the files already read rather than reading them again, berthing-arrangement lines only in the original are shown as removed, and an empty results pane says what to do.
* **Timing Tools** progress moves on as each file is read.
* **Clearer messages** for a workbook open in Excel, an old .xls given to Timing Tools, or a damaged file; CSV train lists saved by Excel in either encoding (CSV or CSV UTF-8) read correctly.
* **Safety**: text in .xls / .xlsb CWNs that starts with "=" stays text in the outputs; the hidden comparison data has a size limit; temporary and probe files always get new random names (an existing file is never touched); settings copies are written whole or not at all; settings lists and Live View progress files have size limits; update downloads go to a new temporary file, are size-capped, never overwrite an earlier download in Downloads, and a signed download whose signature Windows rejects is refused; the update dialog keeps working if a step fails.
* **Stability**: one thread-safe store of files already read; Windows display calls declare 64-bit handles (part of the display-move fix); Section 4 and TPR PDFs are read in a helper process, so a damaged PDF cannot close the app; closing during a Live View comparison asks first; half-finished update downloads are removed on the next start; a saved window place is enlarged to fit if the text size grew.
* **Platform workings berthing**: a section longer than the old one never overwrites what follows it, siding roads are found whatever sub-class the workings show, and an unreadable file gives a message rather than a traceback.
* **Command line**: option combinations that would be ignored are refused up front (see [Command line](README.md#command-line-optional)); the `berthing` command and the `--capacity-*`, `--no-seating` and `--no-standing` options are documented.
* **Under the hood**: shared modules for the Attune XML readers, days, clock times, saving and output names; unused code and parameters removed; packages updated (reportlab 5.1.2, pypdf 7.2.0, charset-normalizer 3.5.3, packaging 26.4); more smoke tests of the exe; the coverage floor raised to 75%.

**3.35.0** - unit report rules, Live View output-only pop-out, moving between displays
* **Unit reports**: where there is no next-day number, a unit is followed only if it could form just one diagram (marked *inferred*, "next-day number missing"). If it could form more than one, or the same one as another unit, it is not followed further and is listed on the new **Next-Day Checks** tab. A unit that berths for a whole day is followed to the diagram that leaves where it stands, and a berth in a different place from where the unit arrived or leaves for is flagged.
* **CET**: a unit should not go more than 3 days in passenger service without a CET (days it stands, stables or only works empty trains do not count). **Fuel (171s)**: a gap over 48 hours is a problem only if the unit really runs on two or more days of it, else it says *mostly stationary*.
* **Possible extra WASH / CET / FUEL**: a *Could be added at* note on each unit and a new **Possible Washes, CETs, Fuel** tab list the stops at a location where the TRENT print does that activity, long enough (at least the shortest stop where it is done there), where the unit does not. Option on the unit reports: every unit (default), units over a limit only, or off; command line `--possible every|over|off`.
* **Live View pop-out** now holds only the results; the task, files and options stay in the main window. New display options: layout (side by side / stacked), changed rows only, text size and hiding the train list.
* **Moving between displays**: the window is rescaled for the display its centre is on, once, and left alone for a moment afterwards (no more repeated rescaling or a black area behind the window); painting is held on the contents only; and a failure while rescaling is logged and leaves the window as it was.

**3.34.0** - platform workings: compare, colours, rounds and automatic berthing arrangements
* **Platform workings** (Victoria, London Bridge, Brighton) can be compared, put in colours and added to by rounds in the CWN tasks, as single files or folders. Line, number of cars and operator changes are reported, and so are the lines of each day's berthing arrangements. Supplement numbers are ignored when folders are paired, and *Days to check* picks day tabs.
* **Add berthing arrangements to platform workings** (new task, and `workings-berthing` on the command line): makes each day's *Berthing Arrangements* from the trains in the workings, checks the next day's tab, and follows units in the sidings from arrival to the train that takes them out. The siding road can come from an Attune XML. A hand-made section is replaced and the differences are logged.
* Merged cells below the trains (the berthing section at Victoria) now move with their rows when a comparison inserts rows.

**3.33.1** - fixes from the 3.33.0 review
* **Stats Pack**: the *Task* box is no longer blank when the app starts, and the frames are numbered 1, 2, 3... with no gap when *Options* is hidden.
* **Command line**: a mistyped command (e.g. `statpack`) now says it is an unknown command and lists the real ones (exit code 2) instead of asking for `--updated`; `--help` lists the commands; `selftest --help` shows its usage.
* **Settings** are still saved when the Live View window's place cannot be.
* **File limits** now also cover older Excel `.xls` workbooks (`XLS_MAX_BYTES`) and train list `.csv` files (`CSV_MAX_BYTES`), raisable in `limits.json` like the others.
* **Release build**: builds of `main` now run one after another, so two close pushes cannot publish the same version at the same time.
* More tests: reading `.xls` and `.xlsb` CWNs, the update and rules dialogs, the new command-line messages.

**3.33.0** - `section4` command, Live View berthing cells and pop-out window, file limits, private error log, release SBOM
* **`section4` command**: `TrainPlanningTools.exe section4 --xml PLAN.xml [--pdf S4.pdf ...] [--vpt OURS.vpt] [--other-vpt OTHER.vpt ...] [--out] [--name] [--format]` runs the Section 4 check (the same as `timetable --s4-check`, which still works). Bad flags and files are reported before anything is read.
* **Live View, two berthing charts**: each changed berth now shows its cells side by side (changed, added and removed cells coloured, unchanged cells between them).
* **Live View in its own window**: *Pop out* (Ctrl+Shift+P) moves it to a window of its own (another monitor, full screen with F11, always on top), keeping everything in it; *Bring back* returns it. The window's place is remembered.
* **File limits and XML guards**: files far larger than any real one, and XML with a DOCTYPE / ENTITY declaration, are refused in plain words; truncated XML and bad characters are reported by every reader. The limits are kept in one place and can be raised in `limits.json`.
* **Help > Error log...**: preview the log with file paths, user / computer names and quoted file text hidden (each can be shown), then copy or export it. File contents are never kept in the log.
* A Live View comparison of two berthing charts that you ticked as confirmed in 3.32 or earlier shows its berths as *Changed since confirmed* once (the rows now list each cell), so tick them again.
* **Releases** now carry a CycloneDX SBOM (`TrainPlanningTools.cdx.json`), `SHA256SUMS.txt` and, where supported, a build provenance attestation. CI runs lint, type-check, tests with coverage and a dependency audit as separate jobs before the build, and CodeQL code scanning.

**3.32.0** - VPTs in the Section 4 check and station book, clearer task lists
* **Section 4 check**: add a **VPT of the same timetable** and clashes where only some lines are blocked are settled by the line each train runs on (blocked line: stands; open line: *Exempt*; unknown: *check the line used*), with a *Line used (VPT)* column. **Other operators' VPTs** add their trains to the check (*Operator* column). Also in Live View and `--vpt` / `--other-vpt`.
* **Station Working Book**: the *Other operators* box takes **VPT** exports as well as XMLs (`--merge`, `--merge-xml` still works).
* **Where a VPT is better than the XML:** only the Section 4 check's running lines. The unit reports, stats packs, berthing charts and station books need the XML's unit diagrams, and the Section 4 check's remarks, RAR and MAINT also come from the XML, so the XML stays the input for those.
* **Task lists are grouped**, each group in the order the work goes: *Stock Tools* (CWNs, Berthing charts, Station books), *Stats Pack* (Stats packs, Reports), *Timing Tools* (Timetable checks, Train prints and lists, Section 4 and Planning Rules) and the same groups in Live View (where *Compare* is now *Task*). Choosing a group heading picks its first task.
* **Input**: the files of every task are in one section called **Input** (replacing *CWN Comparison*, *Timetable Comparison*, *Utilities*, *Files* and *Berthing Charts*). Stats Pack has its report options in *2. Options*. The big page titles are gone (the tab already names the page).
* **Order**: *Changes to Include* is grouped (whole trains; timing and route; stock and workings; notes), A-Z within each group; Live View's *Show* list is grouped by result, then by checking progress; the unit report ticks go Washes, CETs, Fuel, then Depot returns / swaps and Captive units.

**3.31.0** - Attune VPT exports
* **Train print comparison and Live View** accept Attune **VPT** exports: VPT against VPT, VPT against Attune train prints, and prints against a VPT. Drop `.vpt` files on the Timing Tools tab to start a comparison; command line `timetable --prints OLD.vpt --vs NEW.vpt`. See [Two sets of train prints](README.md#compare-two-sets-of-train-prints-or-vpt-exports).

**3.30.0** - Section 4 / TPR clean-up, wash and CET reports, Live View checks
* **Fix**: "Invalid character found in sheet title". Tab names are now cleaned (no `\ / ? * [ ] :`), kept to 31 characters and never repeated, in every workbook the app writes.
* **Section 4 and TPR comparisons**: dates are no longer compared, and remarks and notes only count as changed when their content changes (not capitals, punctuation, spacing, abbreviations or spelling slips). A new **Book** column, left of *Where*, gives the region. New **Also save the PDFs with the changes highlighted** option (`--highlight-pdfs`).
* **Unit reports**: washes and CETs are separate reports; inferred links say where and why (*Inferred Links* tab); *Show each day separately* now also splits *by fleet* per day; *Entire timetable* gives the fleet totals only; units that go more than 3 days without a wash are flagged; tidier tabs (frozen headings, filters, wrapped long columns, A-Z order). `--unit-period week|days|timetable`; `washes` no longer includes CETs on the command line (add `cets`).
* **Live View**: *Check header differences* and *Check timing differences*; *Train details* is now **Train Header Details** (folded by default, no longer clipped); the Status names the kind of change (*Timing, TID change*).
* **Layout**: the Task, Compare and Show lists, and the change categories, are in A-Z order; section headings use Title Case.

**3.29.0** - location headers and a layout that fits the screen
* **Berthing chart**: on a sheet with several siding locations (for example Brighton: Platforms / Brighton Wall Siding) each location now starts with a banner row, *Location - <name>*. Charts made earlier (without banners) still open, add rounds and compare as before. Live View names the location in its *Section / tab* column (for example *Brighton - Plat 1*); saved ticks still match.
* **Layout**: every tab, in every mode, now fits a 1366 x 768 laptop screen when the window fills the screen, with no scrolling. Stock Tools, Stats Pack and Timing Tools each choose what to do from one *Task* drop-down (only that task's options are shown), the logs are shorter, and Live View's lists are lower.

**3.28.2** - small fixes
* **Berthing chart**: a unit that arrived before Saturday and leaves after Friday night is now shown leaving once, in the last SAT START column, instead of also in the first one. Column A is now wide enough for the *Other - ...* berth names and the *Unit counts - ...* headings.
* **CWN files**: an `.xlsb` workbook is checked for an oversized or booby-trapped archive before it is opened, as `.xlsx` files already were.
* **Choosing CWNs**: the days a CWN covers are read for every large CWN in one helper process, not one each, so choosing two big CWNs is quicker to settle.
* **Section 4 rules**: rebuilding the built-in Section 4 rule set now also writes its small summary file, so the header can still say which rules are in use.
* **Section 4 check**: running the check again on an unchanged timetable XML reuses the XML already read.
* **Command line**: `reorder` stops with a message when `--merge-diagrams` or `--merge-berths` is given without `--merge`, or `--merge-berth-diagrams` without `--merge-berths`.
* **Updates**: a new version saved to Downloads goes to wherever Windows keeps that folder, even when it has been moved or renamed.

**3.28.1** - Section 4 and TPR comparisons follow the real 2027 V4 documents
* **Section 4**: each route's **NOTES** and **Timetable Construction Notes** (and other text outside the possession tables) are now compared; possession rows are paired by section number, night **and what is blocked**, so a section with several possessions a night no longer mis-pairs after an insertion; the issue's version and date are shown for information.
* **TPR**: the covering commentary, contents pages and running header / footer (found by repetition, including landscape pages) are left out instead of being read as tables and titles; sections follow the numbered headings; table rows are paired by lining the versions up; deleted (green, struck-through) wording is ignored.
* Both readers also handle the pages Network Rail turns through 90 degrees (Section 4) and the thin change bars in the margin (TPR).

**3.28.0** - Section 4 and TPR comparisons, Section 4 remarks, stock-day station books, Live View checking
* **New: compare two sets of Section 4 documents** and **two sets of Timetable Planning Rules** (Timing Tools, Live View and command line): times, dates, locations and notes / every table row and paragraph; headers are not compared.
* **Section 4 check reads the remarks**: excepted train types, named trains, depot access (routing and destination checked), dates, weeks and lines; lifted clashes on a new *Exempt* sheet, remarks to check by hand flagged. Runs-as-required trains (unless passenger) and trains on MAINT diagrams are left out (*Skipped*). New command line: `timetable --s4-check`.
* **Unit reports**: no next-day working is inferred from Lovers Walk, Stewarts Lane or Selhurst; the unit's cycle ends there.
* **Station books follow the stock day** (each day starts with its diagrams' first train) and can **merge other operators' Attune XMLs**.
* **Live View**: *Passenger times only*; **confirm each train** with ticks that are saved automatically and can be saved / loaded; new comparisons (Section 4 and TPR documents, Section 4 check, berthing charts, unit reports); CWNs now ignore spacing as the report does and show Start/Call/Pass changes.
* **Train prints**: *Passenger times only* for the report too (`--passenger-only`).
* **Put days in order**: clicking a diagram number no longer jumps to another tab.
* **Stats pack**: class 701/5 removed from the built-in fleet data (and from your fleet table if you had not changed it).

**3.27.7** - neater berthing chart notes, no MAINT
* **Long notes stay inside their berth's box.** A long note about a berth (e.g. "If No 2 Carriage Siding has more than 4 car berthed access to No 3 Siding is blocked", "OUT OF USE UNTIL FURTHER NOTICE") is now written across the day columns of that berth's own box, in red bold on pale yellow, instead of on full-width rows between two siding locations. The boxes on a sheet stay the same height, grown only as far as the longest set of notes needs.
* **MAINT is left off the berthing chart.** Maintenance moves are no longer berthed, and a location that only had MAINT units (such as "Other - HORSHAM platform/road 2") is no longer listed.

**3.27.6** - berthing chart night lines
* **The thicker line in a berthing chart is now between one day's FINISH and the next day's START** (between the nights), and the thin line between a day's own START and FINISH, instead of the other way round.

**3.27.5** - symmetrical app icon
* **The app icon is now symmetrical**, like the real front of a Class 387 (the offset in 3.27.4 came from the angle of the reference photo): central gangway door, a windscreen either side, and a headlight and marker lamp in each yellow panel.

**3.27.4** - app icon drawn from the real train front
* **The icon now follows the real front of a Class 387**: arched roof with the yellow hood and orange line, the gangway door left of centre, a narrow left and a wide right windscreen, a single lamp on the left and twin lamps on the right in the yellow panels, and the blue valance with the coupler cover. It is used for the window icon, header logo, exe and README.

**3.27.3** - new app icon
* **A cleaner app icon**: a flat, front-on electric-unit cab (blue body, yellow hood and door, dark windscreens, headlights, red / white side stripes) on a light tile, drawn with a few bold shapes so it stays clear at taskbar size. The window icon, header logo and README logo all use it.

**3.27.2** - automatic releases, small tidy-ups
* **Releases are published automatically** when a new version is pushed to `main`; pushes that keep the same version only build.
* Small internal tidy-ups (an unused parameter removed, a few older code idioms modernised). Nothing changes in how the app works.

**3.27.1** - berthing chart cells
* **Trains in a berthing chart are left-aligned** in each night's box instead of centred, as on the original charts. A long entry still shrinks to fit rather than spilling over.

**3.27.0** - merging by location, click-to-see values, lean outputs, local saving, a quicker window
* **Merging is decided by what happens at the location**: AM / PM berths no longer keep a train's variants apart (as promised: a train that differs only where its units berth still merges). Diagram numbers and next-day workings still follow their tick boxes.
* **Values that differ by day are shown as the value for most days and a ▾** instead of small day codes squeezed into the cell: click the cell to see each day's value. The DAYS column widens when a merged day code needs it.
* **The log says why variants stayed apart**, with the first thing that differs on that tab.
* **Comparison CWNs made by the app can be put in order** (highlights and struck-through values move with their rows).
* **No more unused formatting**: formatting a CWN carries past its last train (to the last column or far down the sheet) is trimmed from every output, so Excel's *Check Performance* finds none and the files are smaller and open faster.
* **Outputs are saved on this PC only**, to Downloads by default; network and shared drives are refused.
* **Dropping a file on a box replaces what is there**, on every tab, and a file dropped elsewhere replaces the one in the box it belongs in when every box is full.
* **A quicker, steadier window**: it opens fully drawn and sized (no resizing or restyling in view), buttons have their icons from the start, the tabs no longer check for work several times a second while idle, the Windows light / dark setting is checked when you switch back to the app instead of every five seconds, text size changes repaint once, and the window opens where it was last time.
* **The progress bar shows real progress and no longer flickers**: putting variants in order, station books and berthing charts report each step instead of a spinning bar, reading and saving a CWN report each tab, and the bar never jumps back during a run. Live View's bar stays in place.
* **Fewer drop-down arrows**: file and station boxes list recent files or suggestions when clicked or typed in; the report format and capacity-report directions are radio buttons.
* Old code removed: settings migration from CWN Compare 1.x and Rolling Stock Tools 2.x, the old exe name in the updater, and unused helpers.

**3.26.0** - berthing charts: built-in layout, original-style formatting and unit counts
* **Built-in layout**: a new berthing chart no longer needs a chart to copy the layout from. Leave *Layout from chart* blank and the app's own layout is used, taken from the SNGX Dec 26 Proof 2 chart (26 sheets, 131 berths, with their capacities and notes; no trains). Choosing a chart still lays the new one out like it. The layout is listed under *Options > Rules and reference data*.
* **Looks like the original**: siding names and capacities on light blue; notes about the sidings in red bold (long ones on a full-width row under their location).
* **Siding locations separated**: a dark blue line between the different siding locations on a sheet (e.g. Victoria's platforms, Victoria Sidings and Battersea Pier Sidings).
* **Unit counts for each siding location** (new option): the units of each type every night, as on the original charts, plus a Cars row against the location's capacity, red where it is over.
* **Same-size boxes**: every berth's box on a sheet is the same height and every day column the same width, even with no stock; units that would not fit shrink to fit rather than spilling into the next box.
* **More berths found**: Tilgate No 1–5 (Three Bridges), Victoria Sidings 1–2 and Battersea Pier No 1–2 were read as notes; they are now berths, so their units are placed (626 units on the week tested, up from 600). Units the XML gives no road for at a location with several roads (e.g. Tilgate) fill its berths in turn, and units on a platform not on the sheet are listed in their own place at the bottom.

**3.25.0** - merging variants: diagrams and berths
* **Merging works tab by tab**, as before: a train whose variants differ only where they berth at the end of the day still merges on every tab where its variants are the same.
* **Also when only the diagram numbers differ** (new option): the merged DIAG cell shows each diagram number with its days in small type (e.g. *959* <sub>MO</sub> / *959B* <sub>MSX</sub>).
* **Also when they berth for the same next working** (new option): variants that berth for the same train next day merge, and the berth line's day code is changed to cover them all (MO to ThO berthing for *HE317 05.17* become one *FSX* variant berthing *HE317 05.17TWThFO*). A berth for a different next working is kept separate.
* **... also when that next working's diagram number differs** (new option): both diagram numbers are shown in the berth line, each with its days in small type.
* Tested on the Dec 26 D12 SX CWN: 24 variants merged with all options on; every tab keeps the same trains, the same days each train runs and the same other cells. Also `--merge-diagrams`, `--merge-berths` and `--merge-berth-diagrams` on the command line.

**3.24.0** - highlighted-only CWNs, variants in day order, merging variants
* **New output type: Full CWN with new or changed items highlighted only.** The updated CWN as it is, with anything new or changed highlighted and none of the original versions: no previous values struck through, no change notes and no cancelled trains put back (they are still listed in the change report). The *Show previous value / note* column is greyed out while it is chosen. Also `--highlight-only` on the command line.
* The existing type is now called **Full CWN with changes highlighted and noted**, to say what it adds.
* **Day variants in order, first day first**: the first day a variant runs now always decides its place. Variants of a train that depart more than four hours apart, or either side of midnight (e.g. a ThFO at 23.50 and an MWO at 00.10), were treated as separate trains and left where they were, so a ThFO variant could stay above an MWO one. They are now put in order like any others; a headcode used for two different trains on the same day is still kept apart.
* **Merge variants that are the same apart from their days** (new option under *Put each train's day variants in order*): variants of a train that are identical on a tab apart from their days become one, e.g. MO and FO become *MFO*, and variants covering every day of the CWN become one with no days code. Rows below move up and links follow. Also `--merge` on the command line.

**3.23.0** - Section 4 rules built in
* **2027 EAS v4 Section 4 built in**: the Section 4 check now has Network Rail's Engineering Access Statement 2027 Version 4 Section 4 (Standard Possession Opportunities) for **Kent & Sussex, Anglia, East Coast, East Midlands and Wessex** built in, like the Timetable Planning Rules: 5,848 possession rows in 702 sections, 13/12/2026 to 11/12/2027. Leave the PDF box blank and they are used, with nothing to add first. It is also quicker, as the PDFs do not have to be read each time (about 4 s instead of 6 s for a week).
* **Newer rules still added the same way**: Section 4 sets you add in *Options > Rules and reference data* are used instead of the built-in one; *Use this set* switches back. The built-in set cannot be removed. Sets added before are kept, and the one in use stays in use.
* **Tidier line of route names** in the Section 4 report: notes printed next to a route title (*Published on behalf of Transport for London*, *(see also SW183)*, *Please refer to...*) are no longer part of it, titles that wrap or run into the next line are read whole, and a route whose table starts part way down a page is named correctly (e.g. *EA1110 THORPE-LE-SOKEN TO WALTON-ON-NAZE* rather than the route above it). The clashes found are unchanged.
* The exe's build self-check also confirms the built-in rules are inside it.

**3.22.0** - built with a newer Python: faster and supported for longer
* **Python 3.14**: the app is now built with Python 3.14.6 instead of 3.12. Python 3.12 is past its bug-fix years and now only gets security fixes; 3.14 gets fixes until 2030.
* **Faster**: in testing, a CWN comparison ran about 18% faster and a full week's stats pack about 28% faster. The outputs are exactly the same.
* **Self-check**: the build's self-check of the exe now also opens a window and loads drag and drop, as well as reading an Attune print.
* Nothing else changes: same look, same settings, still no installation or admin rights.

**3.21.3** - no more resizing the window after moving between displays
* **Nothing cut off**: after moving to a display with other scaling, the window grows if its content needs more room (never beyond the display), and is moved back fully onto the display if it now sticks out past an edge. It used to keep only its physical size and stay where it was, so a window near the edge could end up partly off the screen, or too small for the content.
* **Smaller minimum size on small screens**: the window's minimum size never exceeds the display it is on (a large minimum on a small, high-scaling laptop screen could force part of the window off it).
* **Checked again once drawn**: a moment after the rescale the app looks at where the window really is and moves it back onto the display if any part is off an edge (Windows can delay or adjust a move made during the rescale).
* **One step, when you let go**: while the window is still being dragged, the rescale waits; it happens once the mouse button is released, in one go, instead of resizing and relaying out the window under the mouse mid-drag.

**3.21.2** - quicker when moving between displays (again)
* **Images drawn ahead**: a few seconds after the app opens, it asks Windows which scaling each connected display uses (e.g. 200% on a 4K laptop, 100% on a 1440p monitor) and draws the icons, tick boxes and radio buttons for those displays in spare time. Moving the window to another display then only has to lay it out again.
* **Images kept**: icons and tick boxes drawn for a display are kept, so moving back and forth never draws them twice.
* **Sizes only**: a scaling change now re-applies only the sizes that depend on it (tick boxes, arrows, scrollbars, icons) instead of the whole theme.
* Measured (median of five runs): the first move to a display with other scaling 262 ms -> 169 ms; later moves 177 ms -> 143 ms. What remains is the window being laid out at the new size.

**3.21.1** - a cleaner, more professional look; sturdier with damaged files; lighter PDF and Word packs
* **One flat look in every theme**: light mode on Windows now uses the same flat style as dark and high contrast (it used the old Windows 'Vista' controls), so every theme matches.
* **Less text on screen**: tips and longer notes (drag-and-drop tips, what each comparison checks, the default output name and folder, notes about the files) now show as one short line - an info icon with *Tips*, *What is checked*, *Default name and folder*... - and the full text appears when the mouse rests on it or it is clicked. Each tab's one-line description stays.
* **No empty gaps**: notes that have nothing to say in the chosen mode no longer leave blank space in their section.
* **Icons**: Run, Browse, Add and Open buttons and the four tabs have small icons, drawn by the app at the display's scaling in the theme's colours (greyed when a button is not available).
* **Status bar** along the bottom of the window: the last result from any tab (time, what finished and its summary, or what failed), with *Open output* and *Open folder* links.
* **Damaged files**: a CWN tab that cannot be read (a damaged file) is now left out of both sides of the comparison, with a warning, instead of its trains showing as changed. Train lists and timetables with a damaged sheet, a stats pack with a damaged text table, and an Attune XML with no trains (for a berthing chart) now stop with a plain message saying what is wrong. Live View refuses a CWN with no location tabs and names the file. Messages show file names rather than full paths.
* **Stats packs as PDF and Word**: a full week as PDF (about 4,700 pages) is made in about 75 s instead of about 130 s, using about half the memory (0.6 GB instead of 1.2 GB); as Word it uses 0.4 GB instead of 1.2 GB. The documents are page-for-page identical.
* **Stress tested**: 78 damaged or hostile files (empty, truncated, random bytes, renamed Word files, XML bombs and external entities, damaged sheets) through every tool, with no hangs, crashes or unexplained errors; inputs 3 to 5 times the real size (a 39,000-train CWN in 26 s, a 47,800-train list in 25 s) with change counts matching a cell-by-cell check exactly; every output reopened cleanly from a 261-character accented folder path, with cells starting =, +, - or @ kept as text; and 2,000 tab and mode switches, 200 theme switches, 100 display scaling switches and 60 Live View loads without any growth in windows, images, timers or memory.
* (3.21.0 was not published: its build check expected the full-size layout on a short-screen test machine. Fixed.)

**3.20.4** - review fixes: Live View highlights, print reader, drop-down, berthing smoke test
* **Live View, CWNs**: unit, note and next-day working lines are highlighted the way the comparison judges them. Lines that only moved (units listed in another order, next-day workings re-ordered or with only a different day code) are no longer shown as changed; only the line that really differs is.
* **Live View, two plans**: warnings from building each plan (e.g. a fleet missing from the fleet table) are now shown, as in the stats pack comparison. A comparison CWN without its stored data now gives a plain message instead of an error.
* **Attune train prints**: a location line with a time printed on to the station name is still left out, but the run now says so (with examples) so those calls can be checked by eye. The same train heading twice on one page now reads as two trains; a heading repeated at the top of the next page is still the same train continuing.
* **Station drop-down**: opens above the box when there is no room below it on the screen.
* **Attune XML**: washes, CETs, fuel and notes inside another diagram's coupled entry are never counted for this diagram (none were in the real XML checked), and a location without a code is ignored.
* **Build**: the release build now also makes and compares a berthing chart with the built exe, proving the berthing tools and berth list are bundled.

**3.20.3** - full check: list pairing, fleet warning, sharper tick boxes
* **Retimed trains in Attune train lists**: without a UID column, departure time is part of how trains are paired, so a train retimed by a minute used to show as one train removed and one added. It is now paired and its new time reported as a change, but only when it is the only train left on each side with its headcode, days and origin; where two or more are left they are still listed as added and removed, never guessed. An LTP row and its STP twin with the same key now keep to their own stage if the export is re-sorted. *What Was Compared* says how many were paired this way.
* **Train list report**: the *Changes by Train* sheet no longer has an empty UID column when neither list has UIDs.
* **Stats pack fleet warning**: a fleet in the TRENT print that is not in the fleet table (e.g. MAINT) makes the vehicle figures and totals show as ??? (as TRACS-RS does). The run now says which fleet and how to add it, once for the whole pack.
* **Tick boxes and radio buttons**: in dark, high contrast (and light off Windows) they are now drawn for the display's scaling, with a proper tick and a dot in proportion. At 150-200% they used to have thin, faint marks. Disabled boxes show their ticks greyed rather than blank.
* **Checked, no change needed**: every input compared with itself gives no differences; known edits to real CWNs, train lists, timetables and berthing charts each give exactly the expected change (and formatting-only edits none); comparisons are symmetric; .xls copies read identically; outputs, all tabs, modes and themes were reviewed at 100% and 200%.
* Removed one unused piece of berthing code.

**3.20.2** - quicker when moving between displays
* **Rescaling starts sooner**: the app now notices a display with different scaling while the window is being moved and rescales a moment after (it used to wait until the window had been still for 0.3 s).
* **One clean repaint on Windows**: painting is held while the text, spacing and window size change, then the window is redrawn once, instead of visibly redrawing piece by piece.
* **Less work each time**: the display check only watches the main window (it ran for every widget, several hundred times per rescale and per resize step), and a scaling change keeps the theme's colours instead of recolouring every control. Measured: about 20% less time per rescale, and window resizing is lighter too.

**3.20.1** - rules indicator, pairing and build fixes
* **Rules in use** (new): the header shows which Timetable Planning Rules and Section 4 rule set the app is using, e.g. *Rules: TPR 2027 (v4) · Section 4: 2027 EAS v4*. It turns orange with *(check)* when a set is past its last date or no Section 4 set has been added; click it to open Rules and reference data.
* **Next-day workings (Stock Tools)**: after matching by berth road and unit position, a left-over line is paired with another only when it cannot be a guess (one each, neither with a unit position). Two unrelated lines are no longer shown as one *changed from ... to ...*.
* **Comparing two folders of CWNs**: only real dates are ignored when pairing files. Unit numbers (*377001*), impossible dates (*20261399*) and runs of numbers that are part of a name stay, so different CWNs are not mistaken for the same one; *v2 12 car* keeps its *12*.
* **Command line**: a wrong `--between`, `--at` or `--direction` is reported the same way as every other mistake (the check no longer ends the program from inside).
* **Building it yourself** (`build_windows.bat`) now matches the release build: it checks for Python 3.12, starts from a clean environment each time, stops if the version file step fails and finishes with a smoke test of the exe. The one deliberate difference (a ready-made PyInstaller bootloader instead of compiling it) is explained in the file.

**3.20.0** - berthing charts
* **Berthing charts** (new, Stock Tools tab): make SNGX's berthing chart from an Attune XML in the layout of an earlier chart, tidied (one font, consistent borders, no old formulas or counting sections); STP charts from an LTP and an STP XML with STP trains in bold on lavender; add a round of changes to a chart from the original and updated XML, highlighted in a colour with earlier highlights kept; and compare two charts. Each unit's arrival, departure, *Berth* days, *RP* (rear portion attached to that morning) and coupled formations come from the XML's diagrams and next-day workings; 387/2 in red and 387/3 in green. A change report comes with each round and comparison, and a Notes sheet lists anything to check.
* The berth list links each berth on the charts to its TIPLOC and platform / road and can be edited in Excel (*Edit berth locations...*).

**3.19.3** - fewer pop-ups, folder pairing and --between fixed
* **Hover help trimmed**: no pop-ups on the menu bar (*Options*, *Save/Load*, *Help*), and none that only repeat a control's own words (e.g. *Clear*, *Swap files*, *Open report*, *Start (F5)* on run buttons, the day, class and operator tick boxes, *All days* / *Weekdays*, *The Attune diagram export (.xml) of the original plan*). Pop-ups that add something - formats, examples, what a blank box means, what is copied or never overwritten, the fuel-check rule, what each change type covers - are kept (64 of 145).
* **Comparing two folders of CWNs**: versions and dates written with underscores or hyphens are now ignored when pairing files (they were kept, because a regular expression treats an underscore as part of a word). *BTN_CWN_v1.2* pairs with *BTN_CWN_v2.0*, *..._14_12_2026* with *..._02_01_2027*, and GTR's draft files *260918_-_GTRTLGN_Dec26_D12_Draft_CWN_-_SX / SO / Su* with their *D13* versions (none of the three paired before). A number that is part of the name, such as *Line 2*, still keeps files apart.
* **Command line `--between`**: checked before the timetable is read, with a plain message for each mistake - one time only (*--between 07:00*), a time after 24:00, `--between` without a capacity report, `--at` or `--direction` without `--between`, `--at` missing for a service group or corridor, or `--at` given for station to station. Before, most of these were ignored (a full stats pack was made instead of the capacity report) or failed only after reading the plan.
* **Time windows end at 24:00**: a time such as 24:30 is refused, in the app and on the command line (it was read as 00:29 and counted the wrong trains).

**3.19.2** - next-day workings never paired with an unrelated one
* **Stock Tools**: when several next-day working lines change, each is now paired with the same berth road, then the same unit position *(n)*. Lines for different unit positions are reported as one removed and one added, never as an unrelated *changed from ... to ...* (before, the first left-over line was used, which could cross units (1) and (2)).
* **Unit reports**: where an XML has both LTP and STP versions of a diagram, an STP *Stabld* now also replaces the LTP plan's next-day working (before, the superseded LTP link was kept and the unit was followed into an unrelated diagram - 34 links in the week 37 XML).
* **Unit reports**: a unit is never followed into a diagram another unit already works. When a unit's note skips a stabled day and that day's stabling diagram (same fleet, same place) forms the same diagram, the unit is followed through it, e.g. *MO SU852 >? TO SU860 > WO SU861*. Any other clash in the plan is listed in the notes. In week 37, 76 diagram-days had been counted in two units at once; now none are, so wash, CET, fuel and unit totals for the affected units are lower and correct (e.g. 171/8 units 19 to 16, washes 65 to 58).

**3.19.1** - error log in the Help menu, pinned build
* **Help > Open error log** (new): opens the log of unexpected errors to send with a support request, or says that none have been recorded.
* **Pinned build**: every package used to build and test the exe now has an exact version (`packaging/build-requirements.txt`, the set 3.19.0 was built with), as does Python itself (3.12.10), so building the same version again gives the same app. `requirements.txt` still lists the minimum versions for running from source.
* Fixed an intermittent build failure in the display-scaling test, and a font set-up fault that only affected a second app window opened in the same process (seen in tests, not in normal use).

**3.19.0** - pre-release audit: steadier, quicker, safer and portable
* **Portable**: settings, recent files, rule sets, fleet data and the error log now live in a **TrainPlanningTools-data** folder beside the exe, so copying the exe and that folder takes everything with it. Nothing is written to the registry. If the exe's folder cannot be written to, `%LOCALAPPDATA%\TrainPlanningTools` is used as before. The first time the folder is made, the settings already saved in `%LOCALAPPDATA%` are copied into it (the originals are left alone).
* **Files open in Excel, read-only folders and full disks** now get a plain message on every tab, including the Station Working Book and *Put day variants in order*, which showed a raw error before. Unexpected errors are all recorded the same way, in `error.log` in the settings folder.
* **No more pauses when dropping files**: Timing Tools now reads only a workbook's sheet names to tell timetables from train lists (about 1 ms instead of up to half a second per file), and checks dropped PDFs for Section 4 only while every file could still be one.
* A stats pack that is compared is closed as soon as it has been read, so it is never left locked. Timers are stopped when the app closes.
* **Security**: text in a CWN that starts with `=` stays text in the highlighted CWN and in reordered CWNs, even on rows the app moves; it can no longer become a live formula. The minimum PDF reader version (pypdf 6.21.4) now includes all its published security fixes. Every output was checked against 3.18.0 and is identical.
* Housekeeping: the build checks code style (ruff) and types (mypy) before the tests; `build_windows.bat` builds the current app again; leftover code removed; PDF reader notices no longer printed.

**3.18.0** - sharp on every display
* **No more blurry window on high-resolution screens**: the app now tells Windows it handles each display's own scaling, so Windows no longer stretches it. Text and controls are drawn sharply on a 4K laptop at 200% as well as on a 1440p monitor at 100%.
* **Moving between displays**: drag the window to a display with different scaling and, once it settles there, the text, spacing, tick boxes, drop-down arrows, scrollbars, table columns, hover help and logo are redrawn for that display, and the window keeps the same physical size (kept within that display). Nothing is recalculated while the window stays on displays with the same scaling, so moving it costs nothing.
* Hover help, typing suggestions and the finished-in-the-background notice now appear on the display the app is on (they could jump to the main display before).
* The compact layout is chosen from the display's scaled height (a 4K laptop at 200% counts as 1080 lines high).

**3.17.1** - clearer wording
* **Shorter, plainer text throughout**: tab descriptions, notes, tips and hover help no longer explain things planners already know or how the app works inside (e.g. *trains, not Excel rows*, how trains are matched, *hold Ctrl in the file window*, *using several CPU cores*, what a CET or an ACWN is). Each tab's description is now one line, e.g. *Compares an original and an updated CWN, and produces a highlighted CWN and a change report.*
* **Layout fixes**: the capacity report's group, corridor and station boxes and the note under *Service group* now fit their section; the Live View colour key and its *< Previous* / *Next >* / *Export...* buttons are no longer cut off on smaller windows.

**3.17.0** - rule sets and the new-timetable reminder
* **Platform length check removed** from the Station Working Book: Attune already checks platform lengths, and selective door opening is used throughout the network. Its built-in platform table and code are gone; unit lengths stay in the fleet table.
* **Options > Rules and reference data** (new): shows the Network Rail rules built into the app (the Timetable Planning Rules 2027 headcode descriptions used for service groups) and the **Section 4 rule sets** you have added, with a link to Network Rail's rules page for the latest versions: https://www.networkrail.co.uk/industry-and-commercial/information-for-operators/operational-rules/
  * **Add Section 4 rule set...** reads the Section 4 PDFs once and keeps only what the check needs, compressed, in your settings folder (all five 2027 v4 route PDFs, 23 MB, become a 133 KB rule set). The app itself does not grow.
  * **Use this set** chooses the set in use; **Remove** deletes a set (the PDFs are not touched).
* **Section 4 check**: the PDF box is now optional. Leave it blank to use the rule set in use (the tab says which). If the rules do not cover the timetable's dates, the report and log say they may be out of date and give the download link.
* **New-timetable reminder**: the first time a timetable from **Dec 27** onwards is opened (an Attune XML on the Stats Pack, Station Working Book or Section 4 check), the app reminds you to check the latest Section 4 and Timetable Planning Rules are loaded, says which are in use and whether the built-in rules are out of date for that timetable, gives the download link and offers to open *Rules and reference data*. Each timetable is reminded once.

**3.16.0** - Stock Tools, Timing Tools and the Section 4 check
* **Tabs renamed**: *CWN Tools* is now **Stock Tools** and *Timetable Comparison* is now **Timing Tools** (tab, heading, window title, messages and help).
* **Stock Tools is in two sections, each with its own files and drop area**:
  * **1. CWN comparison** (compare two CWNs, add a new round, compare two folders) with the original and updated CWN boxes;
  * **Utilities** (put day variants in order, Station Working Book) with one box that takes the CWN or the Attune XML.
  
  Dropping CWNs or folders on the comparison section puts them there; dropping a CWN on Utilities picks *day variants in order*, and an XML picks *Station Working Book*. The section not in use has its title greyed. Typing in a section's box picks that section.
* **New: Section 4 check** (Timing Tools > Utilities, with its own Attune XML and Section 4 PDF boxes and drop area). It reads Network Rail's Engineering Access Statement **Section 4 (Standard Possession Opportunities)** PDFs. Each route's tables are read from their drawn cells, so a possession that covers several periods applies to each. Tested on the 2027 v4 Kent & Sussex, East Coast, Anglia, East Midlands and Wessex PDFs: 6,000+ possession rows. It then lists every train in the XML that runs over a section (calls at or passes both its ends) inside a possession window, on a night and in a period the possession applies to. Only the periods the XML's dates cover are checked.
  * The report (Excel, PDF or Word) has *Summary*, *Clashes*, *By Section*, *Not Checked* (places in the PDFs that aren't in the XML, mostly other operators' lines) and *What Was Compared*.
  * Each clash shows the section, period, night, window, how often it's available (e.g. *8 weeks a year*), what is blocked, the train, and its times at both ends on the day they fall.
  * The Attune XML has no running lines, so a clash is marked **Every line blocked** (shaded, listed first) or **Some lines: check the line used** (e.g. only the slow lines are blocked). Where only the Down or only the Up line is blocked, trains in the other direction are left out.
* **Fleet table**: 379/0 unit length 80.77 m (as the 387), 717/0 121.7 m, and 171/8 corrected to 70.86 m (3-car). Existing fleet tables get these where the cells were blank or still held the old shipped 171/8 length; lengths you entered yourself are kept.

**3.15.0** - Network Rail planning rules
* **Platform length check in the Station Working Book**: the app now carries the usable length of every platform in Network Rail's Timetable Planning Rules 2027 (Sussex, Kent, Wessex, Anglia, East Midlands and LNE: 2,994 platforms at 1,186 stations). Each departure's formation (unit lengths from the fleet table) is checked against its platform, and departures longer than the platform (by more than 3 m) are listed in the run's messages with the rules' own notes, e.g. *9V12ET 06 49 platform 1: 162 m on a 149 m platform*. Check these for selective door opening. Fleets with no unit length in the fleet table (currently 379/0 and 717/0) are named so their lengths can be added.
* **Fixed: units counted twice in Station Working Books** made from an XML holding both the LTP and the STP version of a unit diagram for the same day (e.g. a week's STP + LTP export). The stock column showed each unit twice (e.g. `(700/0)` `(700/0)` for one 8-car) and some departures were listed twice. Only the STP version is now used where both run, as in Attune; the same rule now applies to the next-day workings in unit reports.
* **Service groups described as in the planning rules**: the capacity report's headcode groups now use Network Rail's own descriptions from the Timetable Planning Rules headcode tables (e.g. *1A London Victoria and Brighton (fast)*, *9T Bedford and Gatwick Airport / Three Bridges / Brighton via London Bridge and Quarry Lines*), with both meanings where SNGX and TLGN share a code (e.g. *1C SN: London Victoria / London Bridge and Portsmouth via Horsham; GN: King's Cross and Cambridge (semi-fast)*). With an XML, the train count is added. The description is also on the report's notes.
* **Station names matched more reliably** between Network Rail's and Attune's spellings: *London Victoria (Central)* / *(Eastern)* against *London Victoria (C)*, *St Leonards Warrior Square* against *St. Leonards Warrior Sq*, *Junction* / *Jn*, *King's* with a curly apostrophe, and names in brackets (*Kensington (Olympia)*). This also helps corridors and station boxes.

**3.14.0** - TRENT VehicleLayout29 prints only
* **The Stats Pack and Live View take the TRENT VehicleLayout29 print only**, to keep the input simple: VL29 has everything the app uses (TIPLOCs, full headcodes, LTP / STP, platforms and miles) for SNGX and TLGN. The file boxes are now labelled *TRENT VL29 print(s)*. A VehicleLayout23 (or TLGN unit diagram) print, VL11 or VL05 print is refused with a message saying to use VL29. Several VL29 prints still go in one box, e.g. the LTP print with a week's STP print.

**3.13.1** - easier station and group boxes
* **Suggestions as you type**: typing in a station box (capacity report stations, the time-window station and the Station Working Book station) lists the matching stations just below it. Names starting with what you've typed come first, then names with a word starting with it (e.g. *bri* finds Brighton, then London Bridge). Use Down / Up and Enter (or click) to take one, and Escape to close the list.
* **Type over any box**: the capacity report's *Service group* and *Corridor* boxes used to be pick-only. You can now type in them too, with the same suggestions. Type any headcode group (e.g. `1F`, `9J`), or enough of a corridor's name to pick it out. Station names not in the list are kept as typed.
* **Service groups before an XML is chosen**: the list used to be empty, apart from the last group used, until an Attune XML was read. It now shows a built-in list of every SNGX and TLGN headcode group (62, e.g. 1A-2Z and 9A-9Z) with their main routes. Choosing the XML replaces it with that timetable's own groups and train counts.

**3.13.0** - week 37 (timetable change) data
* **Week STP prints**: VehicleLayout23, 11 and 05 don't print LTP / STP, so a diagram running for a week or less is now taken as **STP**. When the LTP print and a week's STP print are loaded together, the STP version is used, as it already was with VL29. A stats pack or unit report made from a week's STP print only is named by its railway week (e.g. *Stats pack for STP wc 12 Dec 2026*) instead of *DEC26*.
* **More TRENT locations**: Edenbridge, Polegate, Polegate shunt signal 1373, North Pole turnback siding and North Pole signal VC818 (full and short names), found in the week 37 prints.
* **Attune train list exports**: the *Work Dep*, *Work Arr* and *Stage* (LTP / STP) columns are now recognised, so trains are paired by headcode, days, departure time and origin, with no duplicate pairings. Bus replacement IDs (e.g. `BHQ200`) are kept instead of being dropped. The record-keeping columns (*Last Update*, *Last Updated By*, *Lock Id*, *Update Id*, *Edited?*) are no longer reported as changes; *What Was Compared* lists them.
* **CWN Tools**: comparing a single-day CWN (no day codes on its trains) with a CWN whose trains carry a day code (e.g. the LTP SX CWN against a week's WO CWN) no longer reports a days change on every train.
* **Station Working Book**: fixed a crash when a unit left a dividing train where the train doesn't stop (seen with the week 37 XML).
* A TRENT diagram whose printed mileage total doesn't match its moves (TRENT's own total sometimes counts miles that no printed move carries, e.g. BI 9003 in week 37) is now explained as such in the warning.

**3.12.0** - every TRENT print layout
* **All four TRENT unit diagram print layouts are read**: VehicleLayout29 (still the best: TIPLOCs, LTP/STP, miles), VehicleLayout23 (the same layout as the TLGN print), and now **VehicleLayout11** and **VehicleLayout05**, which used to be rejected. Checked against the full Dec 26 prints of every GTR train: all four layouts give the same 2,369 diagrams with the same trains, times, units and miles.
* **Built-in table of every GTR location in TRENT** (210 TIPLOCs, with TRENT's full and short names), so station names in VL23, VL11, VL05 and the TLGN print become TIPLOCs, as in VL29. Depots, captive units, XML matching and the stats pack then work exactly as with VL29.
* **Several layouts together**: put **VehicleLayout29 and VehicleLayout23** in the same box and VL23's *Forms (Next Day)* links are added to VL29's diagrams, so unit reports follow units exactly even without an XML (72 units fully linked from the Dec 26 prints, against 17 from VL29 alone). A diagram in two prints is read once, from the more complete layout.
* **With the XML, 4-character headcodes become full train IDs** (e.g. `2L98` -> `2L98GR`), so a VL23 / VL11 / TLGN stats pack lists and counts trains as a VL29 one does, including trains that keep the same four characters but change ID when they reverse (e.g. 5Y47GS -> 5Y47GT).
* Fixes found by comparing the layouts:
  * the TLGN print (and VL23) lost **which units were coupled on each train** (positions such as `10(1)/1(2)` weren't recognised), so TLGN formations, coupled-unit counts and capacity were wrong;
  * activity times printed with half minutes (`06+09½`) were dropped;
  * a train leaving after midnight now matches the XML version that runs on the following day when two versions share a headcode.
* Unit reports made from a TRENT print alone show station names (from the built-in lists), and their note explains how to get exact next-day links.

**3.11.2** - polish
* **Clearer messages**: every "choose a file" / "file not found" / "output folder does not exist" message now uses the same wording on every tab, and messages about TRENT prints name both the SNGX and TLGN prints.
* **CWN Tools**: the heading follows what you're doing (*Carriage Working Notice Comparison*, *Day Variants in Order* or *Station Working Book*), and in station mode the third section is called *Stations and output*.
* **This guide**: the introduction lists the tabs in the app's order, includes station working books, unit and capacity reports, and links straight to the Releases page.

**3.11.1**
* **New home**: the app is now published in this public repository, [Albinoboy64/Train-Planning-Tools](https://github.com/Albinoboy64/Train-Planning-Tools), under the GPL-3.0 licence. *Check for updates* looks here from this version on (no token needed). Copies of 3.11.0 or earlier must be replaced by hand once: see [Updates](README.md#updates).
* **379/0 seats and standing room** are in the fleet data (20 First Class, 189 Standard Class, 136 standing), so capacity reports count the 379s. Your own copy of the fleet data is updated automatically unless you entered your own figures.

**3.11.0**
* **Live View**
  * **Click a row to highlight it right across**: the original and updated values side by side, on every kind of comparison, with the row's full values in the box underneath.
  * Train prints: the **train details fold away** under a *▼ Train details* heading (remembered). Folded, the heading still flags how many details differ.
* **Several Station Working Books in one run**: *Add to list* (or `;` between stations), one book per station, made on several CPU cores.
* **Compact layout on smaller screens** (e.g. a 1366 x 768 laptop): smaller header, tighter spacing, and the long descriptions and tips kept in the hover help, so every tab fits without scrolling. Larger screens are unchanged.
* **TLGN stats packs** give the XML's TIPLOCs in the location-code columns (they showed TRENT station names), also where TRENT and Attune name a place differently.
* **Location names**: the built-in list now covers every GTR location in the Dec 26 plan (591, was 95), for Attune train lists that use codes.
* **Safety and stability**
  * The fast PDF reader (PDFium) runs only in helper processes: a damaged or hostile PDF can no longer close the app, and a reader that hangs is stopped and the file read the slower way.
  * Update checks and downloads can no longer hang on an unexpected reply from GitHub or a cut connection, and leave no half-downloaded file.
  * The app only ever opens folders and documents, never a program.
  * Every background task catches its own errors, so a tab is never left stuck on "running".
* **Help > Third-party software and licences**. Outputs made by the app name *Train Planning Tools* as their author, and personal details were removed from the timetable template's file properties.
* Quicker *Put day variants in order* (only the rows that move are rewritten); unused code removed.

**3.10.0**
* **TLGN data**: the Stats Pack now reads the **TLGN unit diagram print** as well as SNGX VehicleLayout29: station names, 4-character headcodes, running mileage (turned into miles per move), stabling TIPLOCs named, and the *Forms (Next Day)* / *Off (Previous Day)* links used to follow units from day to day. Several TRENT prints go in one box (TLGN has one per day type) on the Stats Pack and Live View tabs and on the command line (`--trent "SX.docx;SO.docx;SU.docx"`). **Unit reports can be made without an XML.** The depot list knows Hornsey, Three Bridges and Bedford Cauldwell by TIPLOC and by name, and the capacity report has the TLGN routes (Thameslink Core, Midland Main Line, East Coast Main Line, Kings Cross - Finsbury Park, Cambridge Line, Fen Line, Hertford Loop, Northern City Line, Thameslink via London Bridge, Wimbledon Loop, Catford Loop to Sevenoaks, and London Bridge - Rainham), each in either direction. A corridor station can list other spellings (`London Blackfriars|Blackfriars`). TLGN CWNs (with no heading over the day code column) are compared, reordered and reported like SNGX ones.
* **Sunday trains in the Attune XML**: the second character of Attune's day mask is Sunday. It was read as no day, so Sunday trains and unit diagrams were missed (e.g. Sunday station working book sheets came out empty). Trains leaving after midnight in a diagram are now also found under the next day in the XML, so their calling points and seconds come from the XML (28 of a TLGN Saturday's trains before, 2 now).
* **Train print comparison much faster**: see *Speed* under [Two sets of train prints](README.md#compare-two-sets-of-train-prints-or-vpt-exports). Pairing thousands of trains is also quicker. Empty-stock trains whose heading has no space before the train ID (`EE5C90BV`) are read.
* **Train prints side by side like the timetable comparison**, with activity codes, platforms, allowances and the train's days run and details at the top, in the Live View and on the report's new **Side by Side** sheet. The timetable comparison in the Live View also shows both trains' days at the top.
* **Half minutes kept**: timetables and Attune prints / lists are compared to the half minute unless one side is a whole-minute public timetable (see *Half minutes* under [Timetable Comparison](README.md#check-a-timetable-against-train-prints-or-an-attune-train-list)).
* Fix: comparing a CWN containing cells moved without a style (e.g. by another program) could stop with *'NoneType' object has no attribute 'fontId'*.

**3.9.0**
* **Station Working Book** (new on the CWN Tools tab): a TRACS-RS style station working book from an Attune XML - every train leaving a station (or a group of its platforms), with its inward working(s), stock, platform and calling points, dividing and attaching trains, berthing and day notes, on SX / SO / Su sheets. See [Station Working Book](README.md#station-working-book-tracs-rs-layout). Command line: `stationbook`.
* **Capacity report** (was *Seats report*): new **Seating capacity** and **Standing room** tick boxes choose which figures are shown (both: total capacity too). Tabs are now *Capacity Summary*, *Capacity by Hour* and *Capacity by Train*. Command line: `--capacity-group` / `--capacity-corridor` / `--capacity-from` / `--capacity-to` (the `--seats-...` names still work), `--no-seating`, `--no-standing`.
* **Live View**: *Ignore trains in the source that are not in the files compared with it* (e.g. when a print covers part of a timetable), and *Check for differences* - untick to put each train side by side with its match for checking by eye, with nothing flagged; trains in only one file are still listed so nothing is missed. Both apply straight away, without reading the files again.
* **Drag and drop goes where you drop it**: a file dropped on a box now goes in that box on every tab (Live View used to fill the boxes in order). Several train prints dropped on a prints box are all added.
* **Several train prints in one comparison**: on the Timetable Comparison and Live View tabs, a train print box has **Add...** (adds prints, from any folder, to the ones already there) and **Clear**.
* **Focus outlines like Windows**: the dotted outline on tabs, tick boxes and buttons now only appears when you move around with the keyboard (Tab), and disappears when you use the mouse, as in other Windows programs.

**3.8.3** - safety and security review
* **No formulas from input files**: text copied from an input (a CWN destination or note, an Attune list cell, a train print) is always written to outputs as text. Before, a cell starting with `=` became a live Excel formula in the output, which a deliberately crafted file could use to run a command when the output was opened.
* **Updates are only installed when verified**: the downloaded program must match the SHA-256 checksum GitHub publishes (or the one in the release notes), must be a Windows program, and must come over a secure (https) link; otherwise nothing is installed. Before, a release without a checksum was installed unchecked. The fallback update script now handles folder names containing `%`, gives up after 2 minutes if the app does not close, and uses a uniquely named temporary file.
* **Oversized "zip bomb" files are refused**: an Excel or Word file that would unpack to an unrealistic size is not opened, instead of filling the PC's memory. (The XML reader was also checked against entity-expansion and external-file attacks; it already refuses both, and tests now keep it that way.)
* **Stray control characters no longer break outputs**: an invisible control character in an input (e.g. from a PDF print) made Word outputs unopenable and could stop Excel outputs being written; such characters are now dropped.
* **Output names stay in the chosen folder**: a typed output name containing `\`, `/`, `..` or a reserved Windows name (CON, NUL...) is turned into a plain file name, so nothing can be saved elsewhere.
* The error log is kept under about 1 MB.
* What the app does on the PC, checked line by line: it only ever deletes or replaces its own files (temporary files while saving, and its own previous version after an update); it never runs other programs except opening your outputs and folders, and starting its own new version after an update; it only contacts GitHub (for updates); and existing outputs are never overwritten.

**3.8.2**
* **The logo survives updates**: after the app updates itself (or a new exe is copied over the old one), it tells Windows the icon has changed, so desktop and Start menu shortcuts, pinned taskbar buttons and Explorer show the new logo straight away instead of a cached old or blank one. The window always shows the logo, even if its icon file cannot be read. Tests now check that every logo file ships and that the build embeds the icon.

**3.8.1**
* **New logo**: a front-on Class 387 Electrostar in the blue, red and white Great British Railways livery (yellow gangway door and warning panel, red / white cab-side stripe) on a sky-blue badge - in the window header, the taskbar, the exe and the README. The header logo is now drawn at its own size (sharper than before) and grows with *Options > Text size*.

**3.8.0**
* **Fuel check (171s)** (new unit report): each diesel unit followed through the week, checking it is fuelled at least every 48 hours, with its longest gap between fuels and units needing attention listed first. Command line: `--unit-reports fuel`.
* **Seats report by headcode group**: *Service group* now lists every headcode group in the XML (1F, 1W, 2F...), with their main routes and number of trains.
* **Corridors for every main route, in either direction**: 23 corridors covering the routes we run, each with *A to B*, *B to A* or *both directions*. Corridors that share a trunk line (e.g. the Oxted lines to Uckfield and East Grinstead) now only count trains that use their own section. Command line: `--corridor-direction forward|reverse|both`.
* **Seats from station to station**: any two stations on the network, counting trains that stop at both in that order, with the smallest formation between them. Command line: `--seats-from STATION --seats-to STATION`.
* An unedited corridor list from 3.6 / 3.7 is brought up to date automatically.

**3.7.0**
* **Compare two timetables in unit reports and seats reports**: tick *Compare two timetables* and choose the original and updated XML + TRENT print. The output shows every summary figure side by side (original, updated, change, change %) and, for trains, units and diagrams, only what changed and what is in one timetable only. See [Comparing two timetables](README.md#comparing-two-timetables-unit-and-capacity-reports).
* **Save/Load menu** (was *Saved*): save as many named settings as you like on each tab, and load, load and run, replace, rename or delete each one from its tab's sub-menu. Settings saved by earlier versions are kept.
* Fixes and polish: options are read before a Stats Pack run starts rather than from the background task (this could crash on Windows); *Check for updates* waits for runs on every tab, not just two; stats-pack-only output options are hidden for unit and seats reports instead of greyed out; "Please choose the ... file" messages keep names such as *Attune XML* and *CWN* in capitals; a time window ending at 24:00 is shown as 24:00; *Put day variants in order* no longer saves an identical copy when everything is already in order; damaged saved settings can no longer cause an error. A new test checks that every module of the app imports.

**3.6.0**
* **Seats report** (new on the Stats Pack tab): seats, standing and total capacity of every passenger train in a service group or on a corridor (both chosen from drop-downs), per day or for the week with a daily average, optionally only trains arriving at / departing a station between two times (e.g. 07:00-10:00 into London Victoria). Excel, PDF or Word, with per-day, per-hour and per-train tabs. The service groups and corridors are an editable list (*Options > Edit service groups and corridors*), starting from a draft Southern / Gatwick Express list to check. See [Seats report](README.md#capacity-report). Command line: `statspack ... --seats-group NAME` or `--seats-corridor NAME`, with `--between 07:00-10:00 --at STATION --direction arriving|departing|both`.

**3.5.0**
* **CWN Compare is now CWN Tools**, as it also puts day variants in order.
* **Accessibility**: *Options > Text size* (Small / Normal / Large / Extra large, or Ctrl + / Ctrl - / Ctrl 0) resizes every label, button, log and table in the window, and a **High contrast** theme (white on black, yellow buttons and focus, cyan selection) that *Follow Windows* also picks when Windows high-contrast mode is on. Outputs are unchanged.
* **Fonts**: the app now uses the same fonts as Windows 11 itself (Segoe UI Variable, falling back to Segoe UI on Windows 10) for all text, and Cascadia Mono (or Consolas) for logs. Some headings and notices previously used fixed fonts that ignored the theme.
* Fix: *Put day variants in order* no longer mixes two different trains that share a headcode on a tab (for example an ECS headcode used in the morning and the evening): each train's variants are ordered among themselves.
* Live View table columns and wrapped text now size themselves from the text size instead of fixed pixel widths.

**3.4.0**
* **Put each train's day variants in order** (new on the CWN Compare tab): saves a tidier copy of a multi-day CWN with each train's variants listed MO first, then in day order to FO (then SO, Su), or by departure time first. Nothing in the CWN is changed or removed, and links between tabs follow the rows. See [Putting day variants in order](README.md#putting-day-variants-in-order). Also on the command line: `reorder CWN.xlsx [--by-time]`.
* **Consistent names**: every app tab and heading uses capital letters (*Timetable Comparison*, *Live View*), and step 1 on the CWN Compare tab is now *What to do*.
* **Clearer output tab names**, all in capitals: change report *By Train* is now *Changes by Train*; train print and train list comparisons have *Changes by Train*, *Trains Added*, *Trains Removed*, *How Trains Were Paired* (was *Match audit*) and *What Was Compared* (was *Audit*); unit reports have *Washes and CETs by Unit* / *by Diagram* / *by Fleet*, *Depot Moves by Diagram*, *Depot Moves by Day* (was *Depot moves summary*), *Depot Moves by Depot* (was *Depot pairs*), *Captive Diagrams* and *Captive Units*; the Live View export has *Comparison Details* (was *About*), *Trains Listed* and *Differences in Detail*.

**3.3.0**
* **CWN output**: notes explaining a change are now in a **Change notes** column to the right of the CWN, beside the change, instead of in extra rows underneath. Only cells holding text are coloured, so new and re-inserted trains are no longer coloured across empty cells.
* **Change report**: *Details* on *All Changes* only gives information the other columns don't (no repeated train names or "changed from ... to ..."). The *Cancelled Trains* and *New Trains* sheets are merged into one *New and Cancelled Trains* sheet in time order. With a single round, the repeated *Round* column and round colours are left out, and categories with no changes are not listed.
* **Unit reports**: on *Depot moves*, diagrams that start and end away from any depot are listed after the returns, swaps and depot departures / arrivals. Empty tabs say *None* instead of showing an empty table.

**3.2.3**
* **Faster timetable comparisons** (about twice as fast on the K_D26 tables: 1.6 s to 0.7 s), with identical results. Each train is now scored only against trains that share a time or its headcode (others can never match), and output sheets are formatted column by column instead of cell by cell.
* Faster train print, Attune list and Live view exports, for the same reason.
* Code clean-up: a duplicated file-opening helper and unused imports removed.

**3.2.2**
* Fix: saving into a deep folder (e.g. a long OneDrive / SharePoint path) could fail with "No such file or directory" when the full path went over Windows' 260-character limit. Files are now written under a short temporary name and saved using Windows' long-path form, and files in such folders can be read too.
* Output names are shortened (at a word break) where needed, so the full path stays within the 218 characters Excel can open. If the folder alone is too deep for that, the full name is kept, and you are told the file was saved but Excel may not open it there, so you can pick a shorter *Save to folder*.
* Timetable comparison outputs no longer replace an existing file of the same name: ` (2)`, ` (3)`... is added, as on the other tabs.

**3.2.1**
* Fix: the Live view stopped with "Can't get local object 'cwn.<locals>.model_of'" when comparing large CWNs (big files are read on several CPU cores, and one reader could not be passed to the helper processes). Any reader that can't run in a helper process is now read in the app instead, and a new test checks the multi-core path for every Live view comparison.

**3.2.0**
* **Compare two folders of CWNs (batch)**: every updated CWN is paired with its original by file name and all pairs are compared in one go, several at once (one per CPU core, as memory allows). Drop two folders on the CWN tab, or use `--original-folder` on the command line. See [Comparing two folders of CWNs](README.md#comparing-two-folders-of-cwns-batch).
* **Saved comparisons** (*Saved* menu): save a tab's files and options under a name and run them again in one click.
* **Live view export**: save the trains listed, with their differences, to Excel, PDF or Word.
* **Notification** when a run finishes while the app is in the background: the taskbar button flashes and a notice appears in the corner of the screen (*Options* to switch off).
* **Help on every control**: rest the mouse on any option, button or box for a short explanation. Clearer wording throughout (e.g. *Add a new round to an earlier comparison CWN*, *ACWN (amended trains only)*), and day tickboxes read Mon-Sun on every tab.
* Fix: running a CWN comparison could reset the saved GitHub access token and the update-check setting.
* Code clean-up (unused code removed) and new tests for batch pairing, saved settings, help text and the Live view export.

**3.1.0**
* **Live view** (new tab): browse any comparison in the app train by train, side by side with differences coloured and described, and see changes as soon as a file is saved. See [Live view](README.md#side-by-side).
* **CWN Compare: check only some days.** Tick the days to check and output. Only trains running on those days are compared and written, and days the CWNs don't cover are greyed out. Command line: `--days FO`. See [Checking only some days of the week](README.md#checking-only-some-days-of-the-week).
* Tables follow the light / dark theme. Ctrl+4 opens the Live view.
* Faster re-runs: a file that has not changed since it was last read is not read again.

**3.0.2**
* **Smaller and faster to start**: the exe went from 26.0 MB to 15.9 MB (39% less to unpack on every start). Image codecs, a font engine, unused fonts and chart modules that came with the PDF library are no longer included. PDF and Word output are unchanged.
* **Fewer antivirus / SmartScreen triggers**: *Check for updates* now swaps the exe directly (Windows allows a running program to be renamed) instead of running a helper script, which some antivirus tools treat as suspicious; the script is only a fallback, e.g. on network shares. Release notes now show the exe's SHA-256 hash for IT allow-listing.
* Fix: after an update the new version could start sharing the old version's unpacked files, which are removed when the old one closes; it now always starts on its own. Settings are saved before the new version starts.
* **Safer saving**: PDFs and settings files are now written in full before they replace the old file (Excel and Word files already were), so a crash, power cut or full disk can never leave a damaged output or settings file.
* **Keyboard shortcuts**: Ctrl+1 / 2 / 3 switch tabs, F1 opens the user guide, and *Help > Keyboard shortcuts* lists them all.
* Command-line CWN comparisons print a clear error instead of a Python traceback for an unreadable file.

**3.0.1**
* **Train prints against a timetable** and **Attune train list against a timetable** (new on the Timetable comparison tab): the print or list is the reference and the timetable is checked by the same rules, into the same template. See [Train prints or an Attune train list against a timetable](README.md#check-a-timetable-against-train-prints-or-an-attune-train-list).
* The **Options / Help bar** now follows the theme (dark or light), including its drop-down menus.
* Attune **Single Train Report** prints are now read column by column for print-against-print comparisons too, so changes are named precisely. This also fixes two problems with that layout in 3.0.0: trains with the same ID on different days (e.g. FO and FSX) were merged, and heading fields were read as calling points.
* Fewer false positives in every timetable comparison: a station where the other table shows only one of the two times is no longer reported, and a missing arrival is no longer reported as "Departure time shown instead of arrival" when the departure shown is the train's own correct departure.
* More day codes understood (e.g. `TThO`, `WFO`, `MWFX`), and large PDF prints are read on several CPU cores.
* Command line: `timetable --base-prints PRINT.pdf --check TIMETABLE.xlsx` and `timetable --base-list LIST.xlsx --check TIMETABLE.xlsx`.

**3.0.0**
* **Renamed to Train Planning Tools.** Settings, fleet data and the depot list from Rolling Stock Tools are copied across automatically; *Check for updates* in 2.1.5 / 2.1.6 finds this release.
* **New Timetable comparison tab**: GTR timetable against the Network Rail timetable, written into the approved *Consolidated TT Comparison* template (with tidier formatting: borders, coloured results, totals, percentages, print settings); plus **train print** (PDF / Word) and **Attune train list** (Excel) comparisons. See [Timetable comparison](README.md#timing-tools).
* Large inputs are read on several CPU cores at once.
* Command line: `TrainPlanningTools.exe timetable ...`.
* Fix: the built-in depot list was missing from the 2.1.6 exe, so unit reports only recognised depots by name. Every data file the app needs is now bundled automatically, and a missing or locked depot list no longer stops a run.
* Code clean-up and new tests for the timetable comparisons.

**2.1.6**
* **Unit reports** (new on the Stats Pack tab): **washes and CETs per unit**, **depot returns / swaps** and **captive units**, for the whole week (units followed with the Attune next-day workings) or for each day. See [Unit reports](README.md#unit-reports-washes-and-cets-depot-returns--swaps-captive-units-fuel-check).
* **PDF and Word**: every Stats Pack output, and the CWN change report, can be saved as PDF or Word as well as Excel (still the default).
* **Options > Edit depot list** to tell the app which locations are depots.
* Command line: `--format pdf|docx`, `--unit-reports washes,depots,captive` and `--per-day` for stats packs; `--report-format` for CWN Compare.
* Tidier code: one output layer writes Excel, PDF and Word for every Stats Pack output; unused code removed; new tests for the unit reports and documents.

**2.1.5**
* **Options menu**: *Theme* (Follow Windows / Light / Dark), *Check for updates...*, *Check for updates when the app starts*, *GitHub access token...*, *Edit fleet data...* and *Open settings folder*. A *Help* menu links to this guide, opens the error log and shows the version.
* **Update directly from GitHub**: *Options > Check for updates* shows what's new, downloads the new exe, checks it against GitHub's SHA-256 checksum, then closes, swaps the file and reopens on the new version - no browser and no admin rights. If the exe's folder can't be written to, the new version is saved to *Downloads* instead. When the app starts it quietly looks for a newer release and shows *Update available* at the top right.
* **Faster on multi-core PCs**: workbooks are compressed on all CPU cores but one (so the PC stays responsive), CWN outputs are compressed once instead of twice, and comparing two stats pack files reads both at the same time on two cores. A full-week stats pack is written about 25% faster and a full-week pack comparison about 25% faster on a 4-core PC; faster PCs gain more.
* **Excel-safe output**: every output was checked against the rules Excel applies when opening a file (cell and row order, text over 32,767 characters, overlapping merges, sheet names, numbers, column widths, shared strings). The writer now also guards against over-long text and impossible numbers.
* Release notes on GitHub now list what changed in that version (taken from this history).
* Tidier code: unused helpers removed, shared helpers renamed for clarity, new tests for the ZIP writer, updater and naming.

**2.1.4**
* **New logo**: a Class 377 cab in Southern green on a navy badge - in the window header, the taskbar and the exe.
* **Mileage flags** in stats pack comparisons (on by default): any train, unit or formation mileage that goes up by more than **10 miles** (the threshold can be changed) is highlighted in red on its tab and listed under *Mileage increases* on the *Differences* tab. A new row with more than that mileage counts as an increase. Vehicle miles aren't flagged, because they are unit miles times the cars.
* **Clearer default names**:
  * CWN comparisons: today's date and the two CWNs, shortened - e.g. `19-11-2026 DEC26 Proof 1 vs Proof 2` (words such as *CWN* and copy numbers are left out, and a shared start is shown once). Adding a new round to an earlier comparison uses its newest side, e.g. `P2 vs P3`.
  * Stats packs: `Stats pack for DEC26` (the timetable, from the TRENT print's start dates; a single-day pack adds the day, e.g. `Stats pack for DEC26 WO`).
  * Stats pack comparisons: `DEC26 vs MAY27`; when both are the same timetable, the shortened file names.
  * Each tab shows the name it will use under the *Output name* box.
* The window opens at a size that shows everything, and each tab scrolls if the window (or screen) is too small, so nothing can be cut off.
* Clearer *Differences* tab: rows are named the way they appear on the tab (e.g. `1A02BI / 05:40:00`, diagram `1` rather than `1.0`), and the TRACS-RS "None" column group is no longer shown in column names.
* More robust: damaged or hand-edited settings files are ignored instead of stopping the app; output names are kept short enough for Windows' path limit.
* **Dark mode**: a *Theme* setting (now in the *Options* menu) - *Follow Windows* (default, and it keeps following Windows if you switch), *Light* or *Dark*. Dark mode also darkens the Windows title bar.
* **Comparisons**: the *Differences* tab now starts with a **summary of key figures** (miles, time, trains, diagrams, units and vehicles - original, updated and the change) and the number of differences per tab. New options **Changed tabs only** and **Changed rows only** cut large comparisons down to what changed.
* **CWN Compare**: new option (on by default) to ignore differences only in spacing or punctuation in destinations, routing and notes, e.g. `(via  Redhill.)` vs `(via Redhill)`. Capital letters were already ignored; times, platforms, headcodes and units are always compared exactly.
* **Recent files**: every file box has a drop-down of the last files used.
* **Open when finished**: tick to open the output automatically when a run finishes (both tabs).
* Small fixes: a zero change shows as `0`, and an unknown figure as `???`, in comparisons.

**2.1.3**
* Stats packs are written faster (a full week about 20% quicker): each cell is formatted and measured for its column width in a single pass.
* The fleet data is read once per session and again only when the file changes (e.g. after *Edit fleet data*), instead of on every refresh and run.
* CWN Compare tab: the run log stays visible at the smallest window size and now scrolls; the explanation of the change-type columns moved into tooltips on the column headings.
* Messages that referred to the old app name now refer to Rolling Stock Tools.

**2.1.2**
* The app window opens faster: the Excel library and the comparison engine are loaded the first time they are needed, not at start-up (importing the window now takes about 0.06 s instead of 0.7 s).
* The app reopens on the tab you used last. **F5** or **Ctrl+Enter** runs the current tab, the cursor shows when the app is busy, and closing the window during a run asks first.
* The stats pack layout data is about four times smaller (each cell style is stored once), with identical output.
* Tidier code: unused functions, fields and settings removed; the two stats pack comparisons share one routine.

**2.1.1**
* Fixed: formations showing `?` (e.g. `377/4+?`). TRENT lists coupled units by diagram number only, and the app assumed they were from the same depot, so a BI unit coupled to a Selhurst one (e.g. SU312, a 377/3) was not found. Coupled diagrams are now matched across all depots (preferring the unit that works the same train at the same time), and diagrams running on from another day are found too. Car counts and formation lengths for those trains, and the vehicle counts at stops, are now correct as well.

**2.1.0**
* **TLGN** is now depots **HE and TB** (SNGX stays BI, SU and SL). A diagram from any other depot counts under the operator of its stock, or *Other*.
* The TLGN stock (**379/0, 387/1, 700/0, 700/1, 717/0**) is in the fleet data with its operator, and the fleet tick boxes are grouped by operator. Ticking an operator ticks its fleets, and fleets not in the TRENT print are greyed out.
* The fleet data has a new **Operator** column and adds missing power types and unit lengths (387/1, 377/7, 700/0, 700/1, 717/0). Your own copy is upgraded automatically, it still loads if Excel re-saved it in Windows encoding, and the built-in table is used if your copy can't be read.
* **Drag and drop** now works on the Stats Pack tab (it never registered before): drop files on a box or anywhere on the tab, and each goes to the right box. Dropping works anywhere on the CWN Compare tab too.
* Days missing from the chosen TRENT print or XML are shown as soon as the files are chosen. Settings are remembered between sessions. The Run button names what it will do, the log scrolls and is colour-coded, the time taken is shown, and options that don't apply to the chosen mode are greyed out.
* Each file is read once: choosing it reads it in the background, and *Run* reuses that.
* Draft (provisional) trains in the XML are used before LTP and after STP.
* Long labels wrap properly at the smallest window size.

**2.01**
* Trains are now matched between the TRENT print and the XML far more reliably, so the "not found in the XML" warning only appears for real differences:
  * times a minute or two apart (TRENT rounds seconds and can show public times) are matched;
  * depot moves where TRENT and Attune use different TIPLOCs (e.g. Littlehampton) are matched on time;
  * a train that carries on after a reverse, stable, wash or CET line is kept as one move, and a line without a time no longer hides the arrival time;
  * TRENT note lines such as `*(Hand Bash Then via WM)*` are no longer read as locations;
  * only trains on the selected diagrams are reported, and a day missing from the XML is reported once rather than train by train.
* A reversal no longer splits a train into two Formation Data parts.
* Output: data cells no longer wrap onto two lines. Columns are widened to fit their contents and headings, and each input file has its own row on the Glossary.
* New output choice: **totals only**, as well as **totals + every day's tabs** and **a workbook for each day**.
* Comparing two stats pack files is about twice as fast; writing packs is faster.
* Fixed: asking for a combination with no diagrams now gives a clear message.

**2.00**
* Renamed to **Rolling Stock Tools**. CWN Compare is unchanged and is now the first tab.
* New **Stats Pack** tab: builds the rolling stock stats pack from an Attune XML and the TRENT VehicleLayout29 print, for any combination of days, operators (SNGX / TLGN) and fleets, as one merged workbook or a file per day. Compares two plans or two stats packs, highlighting every difference.
* Command-line stats packs (`TrainPlanningTools.exe statspack ...`).
* Checks that each TRENT diagram's service miles add up to its printed mileage total, and warns if part of the print could not be read.
* Settings from CWN Compare 1.x are read once and then saved in the new `RollingStockTools` folder.

**1.06**
* Fixed: with links between tabs off (the default), struck-through re-inserted rows and old/new values in former link cells could still show link styling (blue underline). Links are now removed before any highlighting is written.
* Next-day working lines with a space before the day code (e.g. `06+16 MO`) are now recognised correctly. Only real day codes are treated as days, so a word after a time is never mistaken for one.
* Faster and tidier code: each train's sort time and each tab's train lookup are worked out once instead of repeatedly, and removed trains are placed without re-scanning the tab. More regression tests were added.

**1.05**
* Fixed: when several day variants of a train (e.g. MO, TO, WO, ThO) were merged into one entry with the same change, the old value was shown struck through once per variant (e.g. platform `7` four times above `6`). The change is now reported once, and the old value appears once.

**1.04**
* **Day variants are matched to their own variant.** A MO entry is compared with the MO entry, FO with FO, and so on. This works even when the variants are listed in a different order, and for berthing entries whose variant only shows in the next-day working day code. Labels show the variant, e.g. *"2C02BT (FO)"*.
* **Day-of-week-only differences in next-day berthing are no longer flagged.** For example, `Berth BI150 08+56SO` becoming `08+56SuO` after day variants were re-ordered. A different road or time is still flagged.
* **The output CWN opens much faster in Excel.** The ~76,000 clickable headcode links between tabs are left out by default; the headcode text stays, shown as normal text. Tick *Keep links between tabs* (or use `--keep-links`) to keep them. Rows also carry the "spans" loading hint that Excel writes in its own files. The full output is now 1.65 MB, against 2.7 MB for the source CWN.
* **The exe is about 40% smaller** (9.7 MB, down from 16.1 MB), with no loss of functionality.

**1.03**
* Next-day workings and berth lines (e.g. `Berth BI149 06+10MO (2)`) are compared as a set for each train. Lines in a different order, units swapping between lines, and day letters written in another order (e.g. `FThO` vs `ThFO`) are no longer highlighted. Only a real change is flagged, such as a different road, next departure time or days, or a working added or removed.
* Days variants: when a split or merge happens (e.g. SX becoming FSX + FO, or the reverse), a variant whose details differ is highlighted and labelled with its days, e.g. *"2C02BT (former FO variant): Time changed…"*. An identical split or merge is not highlighted.
* About a third faster: the two CWNs are read at the same time, and parsing is roughly 5× faster. "Add new comparisons" no longer needs to load the earlier comparison file at all.
* More robust: a tab that can't be read is skipped with a warning instead of stopping the run. Unexpected errors are saved to `%LOCALAPPDATA%\CWNCompare\error.log`. Clearer messages are shown when an output file is open in Excel or a folder is read-only.

**1.02**
* Output CWNs open much faster in Excel. Text is stored in a shared-string table like Excel's own files, the forced recalculation on open has been removed, and the hidden comparison data is about 9× smaller. The full output is now smaller than the source CWN.
* The exe has an icon and publisher/version details, is built to avoid false antivirus alerts, and supports automatic code signing.

**1.01**
* Drag and drop files onto the app.
* Diagram (DIAG) changes are no longer checked or highlighted.
* A days-only change highlights just the DAYS cell, with no old value.
* Day splits and merges (e.g. SX becoming FSX + FO) are not treated as new or modified trains.
* Old values are shown struck through on their own line above the new value, in the sheet's own formatting. Times are always shown as `HH.MM`, or `HH+MM` for ECS moves.
* Fixed Excel asking to repair the output file.
* Links between tabs are kept pointing at the right rows.

**1.0.0**
* First release.

## Parked for later

Re-checked against the Qt window in 4.56.0 (stage 13 of the plan to 5.0): what the Tk window's notes said and what
is still open.

* **Updates are not yet signed**: Help > Check for updates checks each download against GitHub's checksum, and a signed copy of the app accepts only signed updates, but the releases themselves are not signed yet (that needs a code-signing certificate).
* **Screen readers**: every control in the Qt window has a name a screen reader reads (the walk-through test fails on one without), and the track map's Trains list is a table. The map itself is a drawing: a screen reader reads the Trains list and the status line beside it, not the map or its hover card.
* **High contrast**: the window follows Windows' own high contrast colours, whichever contrast theme is chosen, and the map is drawn in them too (the background map is off there). Only Windows 11 was checked.
* **High-DPI**: Qt follows each display's scaling; older Windows 10 versions ignore the call that colours the title bar, so it can stay light in the dark theme there.
* **Not checked on screen**: moving the window between displays with different scaling (it needs Windows' display settings changed) and memory after an hour's use.
* **Berthing chart comparison**: a removed cell's *Was* text leaves out the old *L* count marker, while an added cell keeps it. The marker is not counted as a change (by design); the wording of the report is left as it is.
* **Checked on real data only in part**: a new round on a CWN, the batch comparison, other operators' trains, platform workings, the GTR timetable check, train lists and the TPR and Section 4 document comparisons were checked with the synthetic tests only, for want of real files. (The Stats Pack, its unit and capacity reports and mileage read the VehicleLayout29 prints cleanly on 15 December 2026.)
* **Improvement suggested in the third audit, not started**: Section 4 places matched by TIPLOC line by line, not by name.

Closed since: the one-file exe (a folder app since 3.42.143); TEST-49, the Tk start-up fault in the tests (no Tk in the app since 4.0.0); and the rest of the third audit's suggestions (a saved check of every output: Help > Check this PC and `output_check.py`; validity dates left out between timetable periods; one list of file types; the station book's station checked before a run; the station book taking a VPT; other operators' F3 prints in the shared list; *Places Not Checked* by line of route; and those done in 4.54.0).
