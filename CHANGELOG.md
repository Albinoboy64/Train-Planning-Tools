# Train Planning Tools - earlier versions

The latest versions are in the README's [Version history](README.md#version-history).

The versions before 4.0.0, and the previews of the Qt 6 window, are in [CHANGELOG-3.md](CHANGELOG-3.md).

## Train Planning Tools 4.x

**5.0.91** - Timetable editor: unit diagrams in an XML, a choice of what to save, and RSIDs the same on all of a train's days and dates
* **Unit diagrams (XML)** is a new side of the Timetable editor. It lists every version of each diagram with its timetable period, and shows the trains of the one selected. Numbers, unit types, days, dates, next-day numbers and notes can be changed, and the units coupled and next-day notes on other diagrams follow a new number or date.
* **Split...** makes diagrams into a version for each period of the timetable, other dates or groups of days, and **Merge...** makes versions that are the same into one again. **Renumber...** numbers them in order, or so that more can merge.
* **Next-day numbers...** works out the diagram each unit works next, date by date, from the order units stand on each road. Certain ones are ticked; the rest are listed with the reason.
* An edited XML has not been tried in Attune yet: import it into a copy of the timetable first.
* **Timetable periods:** the longest period had no name of its own, so a leaf fall could be called *Post-summer* in the merge check.
* **RSIDs:** a train split by days or dates gets one new number for all its versions; a Sunday one takes the matching number where the group has a Sunday range. Versions retimed by a few minutes, or a weekend one up to 15 minutes from the weekday train, used to be given numbers of their own.
* **Fewer trains left without one:** a new number needs only to be free on the days the train runs, once no wholly unused one is left. It had to be unused on every day, so with no earlier timetable the ranges ran out. The page now says which trains still have none, and why.
* **Timetable editor, Save a copy...** asks which trains go in the new VPT: all, those changed, those listed or selected, those running in a range of dates or on some days, and any filters you add on a detail or a location. It does the same for an XML's diagrams. Each is saved whole, and the workbook lists those saved.

**5.0.90** - Timetable editor: look through an Attune VPT and change its trains, one at a time or many at once
* **Timetable editor** is a new tool in the side bar (Ctrl+6). It opens a VPT, lists its trains and shows each one's times. Type in a cell to change a detail, a time, a platform, a line, an activity or an allowance; later times can follow.
* **Many trains at once:** set a detail or find and replace in it, retime, change the platform at a location, paste rows from Excel and fill down. Each lists its changes before any is made, and Undo takes back a whole change.
* **Fill in and check:** compares each train with others like it, fills in blank details and lists those that differ. RSIDs can be filled in there too, by the RSID check's rules.
* **Save a copy** makes a new VPT and a workbook of the changes. The file you opened is never changed, and the copy is read back and compared before it is kept.
* The side bar is wide enough for its names in every text size.

**5.0.89** - RSIDs filled in on a copy of the VPT, and three faults in the RSID check
* **Fill in the RSIDs:** *Check every passenger train's RSID* can save a copy of the VPT with every passenger train's RSID filled in: the earlier timetable's where the train is there, else a new one by its time band. Only the RSID and business sector change, and your own VPT is never altered. The report lists where each came from and what is left to check.
* **Suggested RSIDs** follow the time band at the London end, share a number between trains making the same journey on other days, and stay as near their band as they can.
* **Fixed, in the app and the STP macro:** trains whose Monday to Sunday columns are all *n* go by their day code; a train marked cancelled in a VPT no longer counts as running; and an association's two portions either side of midnight are taken as a pair.

**5.0.88** - Merge check: clearer words, depot to depot, and timetable periods by name
* **How alike** now says exactly what differs: *Next-day number only*, *Attached unit's number only*, both, or nothing (*Identical*), with the numbers and their days in a column of their own.
* **Next-day numbers:** a different one stops a merge until it is the same, so those diagrams are on *Nearly the same* as well as *Diagram merges*, are counted apart and come last in the *Steps*. The *Next-day merges* tab has gone, as its rows are on those two. A next-day number that is the same each day, with only the day beside it different, is no longer taken for a difference.
* **Depot to depot:** a column marks the diagrams that start and end at a depot with no next-day number, the quickest to merge. They come first among the diagrams in the *Steps*.
* **Timetable period:** every tab names the part of the timetable each version runs in (*Pre-summer*, *Summer*, *Leaf fall*, *Whole timetable*...), using your own names from *Name the date splits...* where you gave them.
* *Nearly the same* no longer pairs versions of different dates, which could never be one. Side by side shows all of this too.
* **Track map:** closing the window as the app opens no longer leaves it asking about older maps.

**5.0.87** - Damaged, cut-off and wrong files are named, and the slowest checks are quicker
* **Cut-off files:** a VPT or CIF that stops part way through (a download or copy that did not finish) still reads, less its last trains, so the result now says it looks cut off. It used to pass for a shorter file.
* **Wrong files:** a SCHEDULE file that is not one is called that, not *has no GTR trains*. Side by side says when nothing is in both sides, as the tool pages do, and its notes now include what a file had that the app does not read.
* **Messages:** those that said *this file* name it, and those that only said a file could not be read say what to do next. No message gives a file's name twice.
* **Quicker:** the crowding, robustness and Timetable Planning Rules checks read the TPRs' station figures side by side; the delay check on Live records takes about half the time; comparing two CWNs, and telling which part of the XML a CWN is for, repeat less work. The outputs are the same.
* Every task was tried with each of its files missing, empty, damaged, cut short and wrong (643 runs): none stopped the app or held the window.

**5.0.86** - Text size reaches every word, and results read the same on every page
* **Text size:** page titles, the task lists' headings and the menu bar now change with it at once. Titles and headings kept their old size until the app was opened again, and the menu bar's words never grew. Changing it is a little quicker.
* **Results:** a finished run has a short title, the same on its own page and in Side by side (*Train list comparison finished*, not *Compare two Attune train lists finished*). The files saved are shown one way on every page, each on a line with its folder. The line at the window's foot no longer repeats the result bar, and says a run has ended only when another page is shown. Crowding, robustness and change summary results leave out counts of nothing.
* **Sample files:** trying a task with them no longer says the XML has parts the app does not read. Samples already unpacked are left as they are.
* **Small things:** the greyed day buttons look the same in Stock Tools and Side by side, and Settings' *Units and places* is *Units and locations*. Stock Tools' *Compare two CWNs* fits the window it opens in without scrolling; *All*, *Weekdays*, *Weekend* and *None* show once there are days to pick. In high contrast with the largest text, the track map's buttons are no longer cut off in a small window. With larger text the track map keeps its rows closer together in a small window, so its controls keep their height, and a status line cut short always has its whole words in its tooltip.

**5.0.85** - GTR loadings read about three times as fast, and the last wording points
* **A GTR loadings file is read a week to a processor core:** on this PC a real period's file takes about half a minute the first time, not well over a minute, for the crowding check, the capacity report and the change summary. The counts are the same, and Stop ends the read at once. After the first read it is kept, as before. A PC short of free memory or cores reads it one week after another.
* **Messages:** every tool and the STP macro now say the same of a file that is not an Attune diagram XML, and a file that cannot be saved reads *could not be saved*. The Stats Pack names the XML that has no trains.
* **Wording:** *Network Rail already has* in the changes sheet's notes and the guide; the depot option's tooltip names Three Bridges TL Up Depot in full.

**5.0.84** - Wording and labels from a review of every task
* **Stock Tools:** the labels beside choices (*Operators:*, *Days:*, *Layout:*, *Locations:* and the like) end in a colon as every other label does, and *Create a CWN*'s Sunday choice reads *Su* as elsewhere.
* **Messages:** one wording for a file that is not an Attune diagram XML and for a comparison CWN chosen by mistake; the missing PDF reader, the reused highlight colour, reading track maps again and the crew prints' result are said more plainly, with no internal names.
* **Timing Tools:** *Compare two sets of Section 4 PDFs* (it was *...Section 4 documents*), to match its own boxes and every other mention. Saved settings carry over.
* ***Location*, not *place*,** for anywhere with a TIPLOC, in the window's notes and messages and through the user guide; Excel's *Trust Centre* is spelt as UK Excel shows it.
* **Updates:** *Stop download* (it was *Cancel download*), as every other run is stopped.
* **User guide:** the run button *Add new round*, the error log's lower list and *Send to my other PC* are named as the window names them.
* Every task's page was pictured and timed: a task opens in under a quarter of a second, and nothing needed changing in the layouts.

**5.0.83** - Housekeeping
* **Updated:** coverage 7.18.1, for the tests. Every other package, GitHub action and the Python version were checked and are already the latest.
* Nothing else to remove: the dead-code check is clean, and no script, test helper or whitelisted name is unused.

**5.0.82** - Two small fixes from a review of every window
* **Help > Error log:** the list of errors fills its width at any window size, with *What happened* taking the room; it left a gap on the right and a stray scroll bar under the list.
* **User guide:** its search box has the search icon every other search box has.
* A track map test that waited for helper threads no longer fails on a slow GitHub runner (it failed 5.0.81's first build on time alone).

**5.0.81** - Time lost at speed restrictions, and more for the network map
* **Trains passing speed restrictions now gives the time lost.** Where a restriction's two mileages and the line speed there are both held, the report shows the line speed and the most a passenger train would lose: one that would run at the line speed all the way, slows for the restriction and gets back to speed. Each train's row has the figure, and *By Train* adds up a train's restrictions. It is blank where it cannot be worked out, and the Notes tab says how it is made. On the map, the restriction's card says the same.
* **Network map, names:** a city's name moves a little up or down where station names stand in its place, where it was left out (Brighton and Hove). A station's name keeps the side of its station it had as you zoom, where it could change sides at each step.
* **Network map, small labels:** a signal's number or a milepost's label also keeps clear of a platform's outline.
* **Quicker zooming in:** the room for the names was worked out from all of the railway's lines at each new zoom (up to 160 thousandths of a second zoomed in); now from the lines round the view only (about 12).

**5.0.80** - The network map: signal numbers and mileposts clear of the tracks
* **A signal's number or a milepost's label moves to the other side of its dot, or below it,** where a track would run through it in its usual place up and to the right. A platform's number stays on its platform.
* **A junction's or siding's name** is placed clear of the tracks as a station's is (5.0.79 did this for stations only).

**5.0.79** - The network map: names kept clear of the tracks
* **A station's name is written where no line runs through it.** It goes to the right of the station as before where that is clear; otherwise to the left, above, below or off a corner, whichever is free of the lines drawn (or, where none is, the one the least line crosses). The big termini read cleanly now (London Bridge, Liverpool Street, Farringdon, Fenchurch Street, Charing Cross), and more stations fit their names in on a wide view.
* **A town's name moves just above or below its place** where a line would run through it.
* This replaces 5.0.77's rule, which went only by which way the line ran at the station.
* **Speed:** the room for each name is worked out once for a zoom and kept while the map is moved; the first placing at a new zoom takes 20 to 50 thousandths of a second longer on the busiest views.

**5.0.78** - A small tidy after the map work
* **Network map:** a signal's number and a milepost's label are written a little higher above their dot, clear of a line running across the map, where some still lay on the line.
* **Tidying:** a speed restriction's comment is read once when it is placed, not twice.

**5.0.77** - The network map: names and labels that read cleanly
* **Station names on a line running across the map** are written above the line (below it where there is no room above), where they were written along it with the line through the words. More stations fit their names in as a result.
* **Signal numbers and mileposts** are written beside their dot, clear of each other and of the stations' names: they sat on their own dots and on one another.
* **A town's name is no longer written beside its own station's** (the same name twice, side by side).
* **Signals, points, track ends and mileposts are drawn smaller at middle zooms,** where they hid the lines, and reach their full size zoomed in.
* **Speed:** the names are placed 10 to 35% quicker at each step of a move. The rest of the map's drawing was measured view by view and left: nothing else took time worth saving.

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

**5.0.72** - The track map's hover cards show all of their text
* **Track map, hover cards:** a row too long for the card now goes on to more lines, where it was cut short with *...* (a speed restriction's last row, *Drawn between the locations named: its exact place is not held.*, lost its end). This holds for every card on the map: trains, signals, stretches and restrictions.
* **Speed restrictions:** the card also shows Network Rail's own comment on a restriction where it sent one, which often says what the restriction is for or exactly where it is.
* The speeds themselves were checked and are as Network Rail sent them: nothing changes there.

**5.0.71** - Speed restrictions drawn where they are on the track map
* **Track map, temporary speed restrictions:** each is now put at its own mileages. Network Rail names two locations for a restriction, often the stations either side, and gives the mileage of each end; the app kept only the names, so it drew the whole stretch between them. The mileages are now read and kept, and a restriction is drawn from one to the other on the route by its named locations. They come with the next weekly batch (Friday at 06:00): the restrictions already held have none, and are drawn by their names as below.
* **More of them are placed:** a location is found when Network Rail writes it another way (*Appledore* for *Appledore (Kent)*, *Jn* for *Junction*, *Waterloo* for *London Waterloo*), level crossings are found by name, and a tunnel, viaduct or junction not on the map is put at the location it is named after. Of the 374 restrictions held on 27 December, 314 are placed where 206 were.
* **None is drawn as a dot:** a restriction at one location with no mileage held (102 of those 206) had no length, so nothing showed but its speed. It is now a short red mark, 100 m each way.
* **The right track:** a restriction runs along a track of its own direction (Up or Down), and of its line where the track model tells main from slow, where it once took the shortest way on any track.
* **Its card says how it was placed:** the mileages where held, and *Drawn between the locations named: its exact place is not held.* or *Drawn near the locations named: its exact place is not held.* when it is not at them. A restriction named by one location that several places are called, with no mileage to tell which, is not placed (it is counted in the status line).
* *Trains passing speed restrictions* is unchanged: it does not use the mileages yet.

**5.0.70** - Reports saved a little sooner, and one run-log line
* **Delay, crowding, robustness and timetable reports:** their Excel report is saved the quicker way the comparison uses: up to 2 seconds sooner on a big delay report. The file is the same, byte for byte.
* **Compare CWNs, onto an earlier comparison:** the run log says *The earlier comparison contains ...* (once *Previous comparison*), as the window does.

**5.0.69** - Packages brought up to date, and a small tidy
* **Under the hood:** the PDF writer (reportlab 5.2.0) and PDF reader (pypdfium2 5.16.1) are the current versions, as are the tools that check the code and the step that publishes a release. Every tool was run on real files afterwards and its outputs are unchanged. Six lines of code were simplified.

**5.0.68** - A quicker Stats Pack as PDF
* **Stats Pack, and every other report saved as PDF:** a long table is now laid out a page of rows at a time. A full Stats Pack of about 4,850 pages takes 37 seconds where it took 50. The PDF is the same on every page: only the time it was made differs.

**5.0.67** - Quicker date splits, reorders and running checks, and small wording fixes
* **Combine CWN periods, *Own tabs* (once Split a CWN by date) and Reorder a CWN:** the copies are saved the quicker way the comparison already uses. On a full week's CWN the date split takes about 18 seconds where it took 32, and the reorder 12 where it took 18. The files are the same, byte for byte.
* **Crowding check, robustness check and delay check with Live records:** about a fifth quicker on two days' records (the delay check 22 seconds where it took 29). The reports are unchanged.
* **Wording in the window and the guide:** 22 small fixes. Among them: *Copy from earlier timetable* (once *previous*), *Show on the track map* and *Follow on the track map* in Side by side, *Forget the account and keys...* and *Remove all tables...* now end in dots as they ask first, a saved progress file's time reads 26/12/2026 at 14:03, and the Section 4 line on the track map gives its date as dd/mm/yyyy. No report, chart or CWN changes its words.

**5.0.66** - The check of the macros in Excel no longer fails by chance
* Nothing changes in the app or the macro workbook. The check made before a release, which has Excel compile a macro with a fault in it, failed about one time in five: it took Excel's own *Compile error* message for Excel being stuck, before the faulty line had been named. It now waits for the line.

**5.0.65** - The likely cause of each date split on the Timetables page
* **Timetables:** the *Likely cause* column of the date split parts is now filled in (*Summer timetable* or *Leaf fall*, where one is clear). It was always blank. Timetable sets made before are worked out again once, the next time you open them.
* Test fixtures were replaced with made-up values.

**5.0.64** - The TPRs' re-occupation margins at Victoria, in the app and the macros
* **Check platform workings:** where the TPRs give re-occupation margins under a part of a station, they are now used for that part's platforms. Victoria's were missed, and 3 minutes was used there instead.
* **Add the TPRs again if the run asks:** TPRs added to the track map by an earlier version may have been kept without their margins. The run now says so, and names the stations. Add those PDFs again on the track map with *Maps > Add PDFs...*.
* **STP macro workbook, *Check platform workings*:** it has the same margins. Make the workbook again to get them, after adding the TPRs again. Making it, and the check in it, now say if the margins are missing.

**5.0.63** - The TPRs' platform lengths for London Bridge and all of Victoria, in the app and the macros
* **Check platform workings:** where the TPRs list a station's platforms under parts of it (a side, a level or a group of platforms), all of them are now used. London Bridge had no length from the TPRs before, and Victoria only those of one side. The TPRs' length comes first, and the Sectional Appendix fills any platform they leave out. The Platform Checks sheet says which platforms had their length from which.
* **STP macro workbook, *Check platform workings*:** it now has the same TPR lengths. Make the workbook again to get them. A length only the Sectional Appendix gives still stays on your PC.
* **TPR check (*Station checks*) and crowding check:** the same lengths are used at both stations. A place with a similar name still gives a station nothing.

**5.0.62** - Test fixtures replaced with made-up values
* Test fixtures were replaced with made-up values.

**5.0.61** - The AM column in a CWN made from the XML, London Bridge's turnarounds, platform lengths from the Sectional Appendix, and the macros' chart notes
* **A CWN made from the XML:** give an earlier CWN and it now fills the AM column and the letters TRENT adds to some diagram numbers (19A), which the XML does not hold. The run says how many trains and diagrams were matched and how many the earlier CWN does not have.
* **Crowding, robustness and TPR checks:** at London Bridge, two Southern Metro trains turn round in the TPR's suburban 6 minutes, and every other train in the main line's 10. The XML gives no service group, so metro trains are told by their headcodes, which the reports list.
* **The same checks:** a siding, signal or junction no longer takes the figures of the station it is named after (Brighton Wall Siding and Brighton Signal T1280, for example).
* **Check platform workings:** a platform the TPRs give no length for takes the one in the Sectional Appendix you have added on the track map. The report names those platforms, and any with no length at all. If the PDF has moved since you added it, add it again. These lengths stay on your PC: the STP macro workbook does not have them.
* **STP macro workbook, *Find missing activities* with a berthing chart:** where the timetable's parts differ, the notes on the chart are now for the same dates and berths as the app's. The findings listed are as before. Make the workbook again to get it.
* **Side by side:** if the change summary was the last thing open there before it moved to Timing Tools, its two XML files are now carried to its new place, and Side by side opens on a comparison it still has.

**5.0.60** - No false changes in FROM when a CWN is combined with an XML
* **Combining the CWNs of timetable periods, with the Attune XML:** the same as 5.0.59 did for destinations, now for FROM. A train with no unit diagram in a later part was noted as coming from somewhere else (*From Horsham (was Horsham [Victoria])*), though only where its units' own portion started was unknown. It is no longer noted or coloured. A real change is still marked, and nothing else in the workbook changes.

**5.0.59** - No false destination changes when a CWN is combined with an XML
* **Combining the CWNs of timetable periods, with the Attune XML:** a train with no unit diagram in a later part was noted as changing destination (*Destination Horsham (was Horsham [Victoria])*) and had its destination coloured. The place in brackets is where its units' own portion ends, which cannot be known without a diagram, so it is no longer counted as a change. The train still says that its unit is blank, and a real change of destination is still marked. Nothing else in the workbook changes.

**5.0.58** - Command names and options that were taken out say what replaced them
* **Command line only; the window and every output are as in 5.0.57.** `tovr` and `day-merge`, and the options taken out with them (`timetable --s4-check` with its `--vpt` and `--other`, `--operator` on `berthing` and `stationbook`, `--others` and `--merge-xml` on `stationbook`, `--seats-...` on `statspack`), were refused with no word of the new name, or with another option suggested that does something else. The message now names the command or option to use.

**5.0.57** - Trains at the same time stay in one order in the CWN checks, and a place visited twice in a CWN from the XML
* **Check a CWN against the Attune XML:** trains at the same time could be listed in another order each time the check was run, in the report and in Side by side. They are now in the order of their IDs. The differences listed were the same and still are.
* **Comparing two CWNs:** trains at the same time whose days are written another way could change places in the same way. They now keep the CWN's order.
* **CWNs made from the XML with a VPT** (*Create a CWN from the XML*, combining CWNs with an XML, and the check): a train at a place twice that reverses, attaches or detaches on one visit was shown as starting there (S) on both. Each visit now has its own, so the check no longer lists those as differences.

**5.0.56** - Trains passing speed restrictions, where trains wait at signals, and rework in the timetable work report
* **Timetable work report, two new options (off until used):** *Count the rework between proofs* sets each proof of a timetable against the one before it, and *Cut-off dates* counts the changes made after a date. XMLs with the same dates are taken as proofs, in the order they were exported. Without them the report is as before.
* **Track map, Reports menu:** *Trains passing speed restrictions* lists the trains planned to pass each temporary speed restriction Live trains holds. It does not say how much time they lose: what is held of a restriction has no length, so a figure would be a guess.
* **Track map, Reports menu:** *Where trains wait at signals* lists the signals trains were held at, by hour, from the recordings kept while Live trains is on. It says how much of the railway it covers, and warns when it has fewer than 10 days to go on.
* **Command line:** the new commands `speed-restrictions` and `signal-waits`, and `--rework` and `--cut-off` for `timetable-work`.

**5.0.55** - An XML checked against Network Rail's own timetable, and a station book's changes marked
* **Timing Tools, Timetable checks:** the new task *Check an Attune XML against Network Rail's timetable* lists, for one date, the trains only one of them has, and those with other times, platforms, stops, routes or headcodes. It uses the timetable Live trains fetches each day, or a SCHEDULE file you choose, and always says which date it compared and how many trains had a schedule to compare with. Dates before the file's own and short-notice (VSTP) trains cannot be checked. It is in Side by side too.
* **Station working book, a new option (off until ticked):** *Mark the changes since an earlier timetable* puts what changed in bold and adds a *Changes* tab, which also lists the trains taken out. Without it the book is as before.
* **Side by side, two CWNs:** a change to the stock, cars, operator or berth of a train's first or only unit is now coloured on the train's row. The train was listed as changed, but nothing in its row showed what.
* **Command line:** the new command `schedule-check`, and `--earlier` and `--colour` for `stationbook`.

**5.0.54** - A CWN checked against the XML, a closer CWN from the XML, and unit diagram changes counted
* **Stock Tools, Checks:** the new task *Check a CWN against the Attune XML* lists where the two differ, by train and by location: trains, times, platforms, units, diagrams, inward and next workings, and CET, wash and fuel. What the XML does not hold (the AM column, the letters TRENT adds to diagram numbers, typed notes) is left out, and the report says so. It is in Side by side too.
* **Create a CWN from the XML**, and combining CWNs with an XML, now give a berth's position where units leave coupled (*(2)*), the start of a joined portion in FROM (*[Victoria]*), a unit's own inward working where it came another way, CET, wash and fuel under the train, and the notes typed on its diagram.
* **Comparing two CWNs, a new option (off until ticked):** *Count unit diagram changes* highlights and lists a unit's changed diagram number, as combining periods already can. Side by side follows it.
* **Command line:** the new command `cwn-check`, and `--count-diagrams` when comparing two CWNs.

**5.0.53** - Crew prints checked against the timetable, platforms used, and prep times
* **Timing Tools, Crew:** the new task *Check crew prints against the timetable* lists the trains no driver's turn works, the trains in the TRENT crew prints that are not in the Attune XML, and those timed differently there. Empty trains, and lines mostly worked by other crews, have tabs of their own. *Check everything* can run it too, once you tick it.
* **Delay check, a new option (off until ticked):** *Platforms used against those booked* shows how often each booked platform was used, and the trains regularly at another platform, from Live records.
* **Stats Pack, unit reports:** *Prep and dispose times* lists the crew turns with less time than the crew diagram compendium allows. Tick it once the compendium and the crew prints have been read under Settings > Crew rules.
* **Crowding and robustness checks:** turnarounds at London Bridge now use the Timetable Planning Rules' figure (10 minutes, the longest of its two). They used the 4 minutes assumed for stations with none, because the name found another entry.
* **HSP's answers about the last few days** are asked for again until they have settled, for the details of each run as well as the list of runs. Details kept too early by earlier versions are asked for once more.
* **Command line:** the new command `crew-check`, `delays --platforms`, and `prep` in `statspack --unit-reports`.

**5.0.52** - More Timetable Planning Rules checks, and more in the late running report
* **Check an Attune XML against the Timetable Planning Rules** can also list turnarounds below the TPR's minimum, platforms re-occupied sooner than their margin, and trains longer than their booked platform. Tick *Station checks* to add the three tabs; without it the report is as before. They use the figures the TPRs give each station. Where a TPR gives a station several turnarounds by service, the XML does not say which applies, so the shortest is used and the rest are only counted. Any note in the TPR that may allow less is shown beside the train.
* **Late running report:** three new tabs, by train, by service group and by day of the week, after the two it had. *Report late running* is now a task too, under Timing Tools > *How the plan ran*, where you can choose the dates and days. The track map's Reports menu still saves it for every day kept. Places are named there even when the network has not been opened.
* **Timetables page:** *RSID check* is off until you tick it, as most trains have no RSID before the December 2027 timetable.
* **The Timetable line:** picking another task fills its boxes from the set straight away. Boxes you filled yourself are left alone.
* **Platform workings check:** a re-occupation margin a TPR gives for *All Platforms* is now used (Epsom, Fareham and others). It was missed before.
* **Settings lists:** a list saved by something else at the same moment as in Settings is now noticed, so *Save* asks before writing over it.
* **Command line:** new commands `late-running`, `map-coverage` and `stretch-seats` save the track map's three reports, and `timetable --tpr-check` takes `--station-checks`.

**5.0.51** - A timetable set fills and checks more, and two crew tasks in the window
* **Timetable sets** can also hold the route Timetable Planning Rules (TPR) PDFs, platform workings, the berthing chart and the changes report. Sets you already have open unchanged. If your other PC is still on 5.0.50, it opens a set from this version but leaves out these four kinds, and drops them if a set is saved there.
* **The Timetable line** fills every box whose kind of file is in the set, TPRs included, on Stock Tools, Timing Tools and Side by side. Boxes you have filled are left alone, as before; *Fill from the set again* replaces them.
* **Check everything** has five more checks: the RSID check, next-day workings, the berthing rules, missing activities and the TPR check. Each runs when the set has its files, and the checklist says why when it cannot. Clear the ones you do not want; the choice is kept with the set. The six checks there before give the same reports.
* **Timing Tools, Crew:** *List crew reliefs and their walks* and *List crew cancellations* are now in the window, with the same workbooks as the `crew-reliefs` and `crew-cancellations` commands.
* **Command line:** `timetable-set save` takes `--tpr`, `--platform-workings`, `--berthing-chart` and `--changes-report`.

**5.0.50** - Splitting a CWN by date is part of combining the CWNs of timetable periods
* **Stock Tools:** *Split a CWN by date* is now the *Own tabs* layout of *Combine the CWNs of timetable periods*. Choose the CWN, the Attune XML and the STP XML if there is one. Short weeks, a file for each part, the calendar, marking only the changed words, the highlight colour and your names for the date splits are all there, and the workbook is the same as before.
* **Carried over:** saved settings and the files last used for *Split a CWN by date* open there with the same choices. The *Merged* and *Separate* layouts give the same workbooks as before.
* **Command line:** `cwn-periods CWN.xlsx --xml PLAN.xml --layout own` splits a CWN by date. `cwn-split` still works for now and says which command to use.

**5.0.49** - One delay check, with or without an XML, and a shorter Side by side
* **Timing Tools:** *Check running against the plan* is now part of *Check delays for chosen services*. Set *Trains from* to *Two stations* for every train between two stations, any operator's, with no XML: all it gave, with On Time, Time to 3, Time to 15, PPM and CaSL as well. Saved settings and the task last used open there with the same choices, and HSP's answers are now kept, so the same check again is quick.
* **Delay check, two new options (off until ticked):** *Dwells* is the time stood at each stop, booked and actual, and *Every run* lists each run's stops with their times. A check without them saves the same report as before.
* **Side by side** keeps the tasks that compare two files. The running, delay, change, crowding and robustness checks, the change summary and the trains at chosen locations are on their own tools' pages only. A saved setting or progress file made for one of them opens it there.
* **Command line:** `delays --from BTN --to VIC --times 0700-1000` needs no XML, and `--dwells` and `--every-run` add the new tabs. `running` still works for now and says which command to use.

**5.0.48** - One task checks a timetable against train prints or a train list
* **Timing Tools and Side by side:** *Check a timetable against train prints* and *Check a timetable against an Attune train list* are now one task. Put either in the reference box and the files say which it is. Saved settings and the task last used open the new one with the same files and choices, and Side by side's checking progress is kept.
* **Command line:** `timetable --reference` takes either kind. `--base-prints` and `--base-list` still work and say which option to use.
* **Older names gone:** `tovr` (use `changes-sheet`), `day-merge` (use `merge-check`), `timetable --s4-check` (use `section4`), and the second names of options: `--seats-group`, `--seats-corridor`, `--seats-from` and `--seats-to` (`--capacity-...`), `--operator` (`--chart-operator` for a berthing chart, `--title-operator` for a station working book), `--merge-xml` and `--others` (`--merge`) for a station working book, and `--other` and `--others` (`--other-vpt`) for the Section 4 check.
* **For developers:** code that read settings from before 4.37 and Network Rail's 2023 track model is gone. No output has changed.

**5.0.47** - The CWN comparison no longer stops at a merged cell
* **CWN comparison:** where a change falls inside a merged cell, the merged cell is coloured and the change is in the change report. The comparison stopped with an error before.
* **Closing the app:** a map window closed as the app ends is put away before the rest is tidied. Without this the project's own tests ended with a Windows crash after finishing; the app itself has no such crash on record.

**5.0.46** - The RSID check says when there was nothing to check
* **Check RSIDs:** a file with only other operators' trains says *Nothing was checked: there is no GTR passenger train in the file*, as the STP macro does. It said nothing before.
* **For developers:** the macro tests run on LibreOffice's main thread, which stops it ending in the middle of a macro now and then. If it does end, the run is made once more and the result says so.

**5.0.45** - CWNs made and compared in less time
* **CWNs by period** takes about 35% less time, and the **CWN comparison** about 30% less.
* **Create a CWN** takes about 65% less time, or 40% less when it learns from an earlier CWN.
* The app now writes the rows of these workbooks itself. The workbooks have not changed.

**5.0.44** - The STP macros brought up to the app's rules, and checked in Excel itself
* **After updating:** make the STP macro workbook again (*Stock Tools > STP macro*), with Excel closed.
* **Compare two CWNs:** trains after midnight shown *+1*, trains with no day code that are split by days, an original with no LOC column and a key to the day codes on the cover are compared as the app compares them. Two real CWNs that differed from the app's report in 1,372 places now match it. It says first when the two have no tab or no train in common, and refuses a CWN with platform workings.
* **Add berthing:** units into a siding after midnight are taken in the right order, *05.05* and *05+05* are one time, and a road put in by guess is amber with a note, as in the app.
* **Check RSIDs:** a list saved in Excel lost its departure times, so some checks were wrong or missing. Rows with dates or days it cannot read are counted and named, and more ways of writing a date are read.
* **Find missing activities** parts location names Attune ran together, and **Check platform workings** says when no train had a platform and times to check.
* **Status bar:** while a file is opened or saved it says that Excel may show *Not responding* and is still working.

**5.0.43** - Live trains: the least TLS version said by the app itself
* **Live trains:** a secured connection to the feed says itself that it takes nothing below TLS 1.2, as Python already did.

**5.0.42** - The STP macros with files on a shared drive
* **Compare two CWNs:** the earlier CWN is copied to this PC before it is opened, as the newer one and an XML already were.
* **Last run**, on the *Trial* sheet, times the copying from and to a shared drive on its own, so a slow drive shows. Make the macro workbook again to have this.

**5.0.41** - CWNs made from the XML in less time
* **CWNs by period:** laying the XML's date splits onto a CWN takes about 60% less time.
* **Create a CWN:** it takes about 40% less time, or 25% less when it learns from an earlier CWN. The workbooks themselves have not changed.

**5.0.40** - The STP macro workbook: far less memory, for 32-bit Excel
* **After updating:** make the STP macro workbook again (*Stock Tools > STP macro*), with Excel closed. A workbook made before keeps its old macros.
* **Find missing activities** and **Check platform workings:** both stopped with a compile error in Excel, in every version so far. They run now.
* **Compare two CWNs:** one workbook is open at a time, and rows taken out are put back in blocks. Two 17 MB CWNs take under a third of the memory and about 60% of the time; what it writes is unchanged.
* **The other buttons:** the XML is read once and let go of early, and lists are sorted and written in blocks, so each is quicker and Excel seldom says *Not responding*.
* **Help > Check this PC...:** it could say Excel would not open a good file. It now starts Excel in a way Excel accepts, and so does making the macro workbook.
* **A run that stops:** the message says which step it stopped at and why, with what to do when Excel is out of memory. The status bar shows each step with a count, and *Last run* on the *Trial* sheet keeps each step's time.

**5.0.39** - The rest of the audit's open items
* **CIF files:** an STP train replaces the LTP one with the same dates and days whichever comes first in the file. It was dropped when it came second.
* **Track map:** other operators' trains from Network Rail's timetable stay on the map after midnight (on today's map). They left it at 00:00.
* **Network view:** Stewarts Lane Berthing Sidings, and other sidings Network Rail's list of timing points leaves out, are drawn where its track model has them, not at a guessed place.
* **Berthing chart:** a missing activity or broken rule on a departure no unit is linked into is listed in the *Notes* too, as the STP macro does, and marked where the chart has its berth.
* **Crew prints:** a line that prepares or mobilises a train someone else brings in is listed as preparation. Read the prints again to see them.
* **Shared signalling:** the weekly job that learns it starts at its times, however late GitHub begins it.

**5.0.38** - One more en dash
* **Capacity reports and summaries:** service group 9C reads *Rainham (Kent) – West Hampstead Thameslink*.

**5.0.37** - Red tabs kept, and tabs put right get their colour back
* **Compare two berthing charts:** a tab that is red on the newer chart stays red, and the comparison's *Notes* list it.
* **Berthing chart:** a red tab that is put right has its usual colour again, or its part's on a chart split by date. It had none.
* **Capacity reports:** the hourly table's title says *Total capacity by hour*, and one service group's description has en dashes (*Bognor Regis – Barnham, Brighton – Hove*).

**5.0.36** - The last of the audit: smaller faults and the choices made on them
* **After updating:** make the STP macro workbook again (its messages and Bognor's *Plat 1* have changed, and *Find missing activities* no longer lists maintenance moves, or an attach or detach that another unit's diagram has), and read your crew prints again under *Settings > Crew rules*, each with its own trains' XML.
* **Berthing chart:** in a round of changes, a date split that is new or has moved gets its own tab. Older highlights keep their own words in the colour key, red tabs stay red, and *Notes* lists berths over their capacity with the rules off. A long dated chart prints seven nights to a page.
* **Crew:** turns that attach to or assist with a changed train are listed, and those that detach, berth, dispose of or immobilise it when you tick them. Places are linked only from the prints' own trains, and a choice of work is marked. The robustness check counts platform changes and the crew's own journeys (*PASS*, taxi, staff car).
* **CWNs:** columns of your own (*Remarks*), filter buttons and the cover's merged cells are kept when CWNs are combined, a location a later CWN has no tab for is not compared, and a CWN made from the XML lists every train at its own time.
* **Timing Tools:** Section 4 notes leave out text struck through, a changes sheet reads *Daily* and *SUN*, and matched trains that run on different days are said, with the days.
* **Stats Pack and reports:** a note above a table starts at the left and wraps. The date splits report's *Parts* sheet prints one page wide. The built-in corridors' names have en dashes; the old names still work.
* **Settings:** paste rows copied in Excel into the lists (**Ctrl+V**), add a desktop shortcut, and make the backup folder from the page. A built-in fleet or depot row you remove stays removed.
* **Track map:** *Play* goes on into the next day, trains running after midnight stay on the track diagrams, *Show* says why a choice is grey, and more depots and sidings are at their real places. **Live trains:** blue is on time and pale blue early, in place of green beside red.
* **Window:** Stock Tools' tasks are regrouped, with *Checks* and *STP macro* on their own; a file on a slow network drive no longer holds the window up, and the name an output will have is shown when the one typed cannot be used.

**5.0.35** - The map's colours and key, tidier Settings and reports
* **Track map, key:** it stays in the map's top left corner while there is something to explain, and is under every picture and print of the map. Click its heading to close it; *Show > Key to the colours and marks* takes it away.
* **Track map, colours:** line speeds and gradients have new colours, and trains an hour, seats and crowding too, with no red beside green in a scale. The fastest and steepest lines are also drawn wider.
* **Track map, easier to read:** bridges and platforms are quieter, names are drawn over the lines, and round London a station with no room for its name is a small dot until you zoom in. Moorgate's platforms 9 and 10 are between their tracks.
* **Settings:** the pages are in groups, with a search over them, and each says how it saves. The lists show every column, berthing rows can be inserted and moved, and *File limits* shows the common ones first. The window opens wider, and then at the size you left it.
* **Task pages:** labels are no longer cut short, and the cards line up.
* **Reports:** every Excel report has a *Made* line with the date, time and version (CWNs, station working books and berthing charts have none). A stats pack has a *Contents* tab, and a stats pack comparison has its totals on a *Summary* tab. The Section 4 clashes and dated berthing charts print one page wide. No figures change.

**5.0.34** - A new user guide, and one name for each thing
* **User guide:** rewritten in the order the work goes, in 14 shorter chapters: a first run with the sample files, the files you need and where each comes from, what the result colours mean, what to do when something goes wrong, and a glossary. **F1** opens a section of its own for every task and Settings page.
* **Searching it:** words are found in any order and form (*back up* finds *Backups*), the best match first and highlighted; Enter goes to the next. A search with no match suggests near words.
* **One name for each thing:** *TRENT unit print* and *TRENT crew print*, *turnaround*, *Location* on the track map, *Details* for the log, *Live trains* and *Live records*, *Station working books*. *Earlier* and *New* are one timetable and the next; *Original* and *Updated* are two versions of one plan.
* **Messages:** a missing file or folder, a damaged or open file, dates the wrong way round and a mistyped date or time are each said in one way, with what to do. Dates in the window are day first.
* **Reports:** a few lines follow the same names: *turnaround* in the crowding report, change summary, next-day list and TPR check; day-first dates in the associations report and the stats pack's Summary; *+1 train* in place of *+1 trains* in the timetable summary. No figures change.
* **Command line:** each command's help ends with a whole example, and a mistyped command names the nearest one.
* **Track map:** a fault that could end the app as the map closed is fixed.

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

**5.0.29** - Tidier code inside, nothing changed in use
* **Inside the app:** the longest functions (the track map reader, the berthing chart, the CWN comparison, the map's drawing and the Side by side, Timing Tools and Stock Tools pages among them) are split into smaller named steps, and the command line's one file is now a module for each area. Nothing a planner sees, runs or saves changes.
* **Checked:** every tool's outputs on the real test files, the track map books, the map's pictures and the window's pages are the same as 5.0.28's.

**5.0.28** - Shortcuts, tidier pages and stricter checks
* **Shortcuts:** on Stock Tools, Stats Pack and Timing Tools, Alt+F goes to the task's first file box and Alt+O to the output folder; Alt+F works on Side by side too. They are listed in *Help > Shortcuts and drag and drop*.
* **Stock Tools:** a comparison's Output card is beside its input, above the change types, so the whole task shows without scrolling at the window's usual size.
* **File exchange:** a new passphrase needs at least 12 characters. One already in use keeps working.
* **Security:** an Excel or Word file made of many small parts that unpack to an unrealistic size is refused. The STP macro workbook's comparison keeps its working copy in a new folder of its own (make the workbook again to have this).
* **Command line:** every command's options are now in [COMMANDS.md](https://github.com/Albinoboy64/Train-Planning-Tools/blob/main/COMMANDS.md), with a list of the commands here. The version history before 4.0.0 is in a file of its own.
* **Inside the app:** updated packages (the PDF reader among them), stricter calls to Windows, and more automatic checks of the code.

**5.0.27** - Quicker runs and smaller CWN files
* **GTR loadings:** what was read of a loadings workbook is kept in the app's data folder on that PC (never shared or backed up), so the crowding check and the capacity report skip a minute's reading the next time.
* **Stats Pack as PDF**, the TPR check, the change summary, crew changes and CWNs by period are quicker, with the same results.
* **Built CWNs and CWNs by period** are smaller files. **A split CWN** no longer carries the headcodes' links between tabs, which made it slow to open.
* **Change summary:** the lines under *What it leads to* are in diagram order; their order, and which six were shown, could change from run to run.
* **Change history:** the oldest summaries are dropped before the file is too large to read; it read as empty before.
* **Track map:** an Attune XML on a network drive that does not answer no longer holds up the window.

**5.0.26** - More fixes from the audit of 5.0.24
* **Stats Pack and unit reports:** two packs' fleet totals are matched by fleet, so one new fleet no longer marks the rest; next-day links use only the diagram that runs.
* **Platform workings:** siding moves after midnight are in order, and a unit named two ways is counted once. **RSID check:** rows it cannot read are listed, and suggested RSIDs are never offered twice.
* **Timing Tools:** crowding finds counts at long stops and checks platform lengths on every train a longer unit works; a train with two TRUST IDs is one run in the delay check; Stop never saves half a report.
* **Live trains:** left on overnight, it fetches the new day's timetable and keeps to less memory; after a break in the feed, a signal shows once it is heard again.
* **Window:** a new copy opens on Timetables with a *Start here* card; rarely changed choices are under *More options*; every *Back to built-in* asks, then applies; small screens and large text fit.
* **Security:** backups never hold a protected key and restore only the app's own files; the error log hides addresses and whole file names.

**5.0.25** - Fixes from the full audit of 5.0.24
* **CWN comparison** (and Side by side): a train with no DAYS that is split into day versions, or the other way round, is compared with them; its changes were missing. An original CWN with no LOC column no longer stops the comparison.
* **Station book:** a train after midnight on a diagram that runs every weekday is in the book once a day, at the end of that diagram's day.
* **Berthing chart:** an STP file no longer counts as covering dates its timetable's LTP file does not (a dated chart was made with most units missing); a chart from STP files alone says so. A new round shows the same main part as a new chart does.
* **Unit reports:** Diagrams Run knows the night before's diagrams when that day is not chosen, so a train after midnight is not called a swap; units are not followed by berth over a day that is not chosen, and the Notes say so.
* **Lists:** a stabling or depot list whose headings were changed is left as it is, not written over; your own columns in the stabling list are kept.
* **RSID check:** an earlier train in two date ranges is not listed as withdrawn when one train replaces both. The STP macro workbook's function 6 no longer stops with a compile error (make the workbook again).
* **Check everything:** the change summary and crew changes use the earlier timetable's loadings and crew prints, not the new one's, and both timetables' STP XMLs. **Put the crew prints on the earlier timetable's set.**
* **Live trains:** a TRUST report that arrives late no longer moves a train back or makes it look last heard of long ago.
* **Berthing notes:** changed notes are asked about before another location, timetable or operator is shown, or Settings is closed.

**5.0.24** - Credits: the map data's sources as shipped
* **Credits:** the README and the notices inside the app named the track model as the extract of 10 February 2025, though 5.0.2 moved the map to the extract of 23 November 2026; both now give the right date, and a test checks it against the shipped tracks. BPLAN is now credited to the Rail Data Marketplace, where it comes from, not the Open Rail Data wiki.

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
