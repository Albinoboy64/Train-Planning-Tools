"""The user guide shown in the app (Help > User guide, F1): each tool's walkthrough, by chapter and section, in the
order the work goes (the README lists the chapters). Plain text, one paragraph a string; a paragraph starting with a
bullet is a list item. Searching it is rstools.guidesearch."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from rstools.naming import DASH

HELP = "Updates and troubleshooting"

GUIDE: List[Tuple[str, List[Tuple[str, List[str]]]]] = [
    ('Getting started', [
        ('What each tool is for', [
            ('The tools are listed down the left of the window, in the order the work goes. Click one to show it, '
             'or press Ctrl+T for Timetables and Ctrl+1 to Ctrl+6 for the rest.'),
            ("• Timetables: keeps each timetable's files together as a set, fills the other tools' boxes from it, "
             'and runs every check the files allow in one go.'),
            ('• Stock Tools: Carriage Working Notices (CWNs), platform workings, berthing charts and station '
             'working books. Compares them, makes them, arranges them and checks them.'),
            ('• Stats Pack: the rolling stock stats pack, mileage, washes, CETs and fuel, depot returns, and seats '
             'against passengers.'),
            ('• Timing Tools: checks and comparisons of timetables, train prints, Section 4 and the Timetable '
             'Planning Rules, associations and RSIDs, the changes sheet, and how trains really ran.'),
            ('• Side by side: the same comparisons and checks in the window, train by train, so each difference can '
             'be looked at and confirmed.'),
            '• Track map: units on their track diagrams, trains on a map of the network, and the real trains now.',
            ("• Timetable editor: an Attune VPT's trains and an Attune XML's unit diagrams, changed one at a time or "
             'many at once and saved as a copy.'),
        ]),
        ('Your first run', [
            'The quickest way to see what a task does is with the sample files, which are made up and safe to try.',
            '1. Open a tool and choose a task from the Task list at the top. Only what that task needs is shown.',
            ("2. On the Timetable line under the tool's title, press Try it with sample files. Its files go in "
             "the task's boxes."),
            "3. Press the task's run button, or F5. The bar beside Stop shows how far it has got.",
            ('4. When it ends, a result bar says what was made and whether anything needs looking at. Open opens '
             'the output.'),
            ("They are kept in the data folder's Sample files folder and are never taken for your own: the files "
             'you had in the boxes come back next time. On a task with no sample files it is greyed and says why.'),
            ('• With your own files: drop them on the page, or choose them with Browse..., and run it the same way. '
             'The app never changes the files you give it: every output is a new file.'),
        ]),
        ('The files you need and where each comes from', [
            ("Attune XML – The rolling stock diagram export (diagramExchange) from Attune: every train's times, "
             'stops and platforms, and the unit diagrams that work them. Most tasks start from it. Export every day '
             'the task covers. An STP export is given beside the LTP one, and each STP version runs on its own '
             'dates in place of the LTP one.'),
            ("VPT – Attune's Voyager plan train export (.vpt) of the same plan. It has what the XML does not: "
             'running lines, allowances, activities and RSIDs. Optional in most tasks.'),
            ("TRENT unit print – TRENT's unit diagram print in the VehicleLayout29 layout, saved as Word (.docx). "
             'The Stats Pack and the unit reports read it. Other layouts are refused, with a message saying which '
             'to use.'),
            ("TRENT crew print – TRENT's crew diagram print, saved as Word: the turns, and the trains each one "
             'works. Read once, in Settings > Crew rules.'),
            'CWN or platform workings – The Excel workbooks made in TRENT, or by this app.',
            ('Crew compendium – The crew diagram compendium, as Word: walking times, allowances, sign-on points and '
             'similar rules. Read once, in Settings > Crew rules.'),
            ("Section 4 and TPR PDFs – From Network Rail's operational rules page, one for each route. This app has "
             "the 2027 Section 4 rules for GTR's routes built in."),
            ("Track diagram PDFs – The route's track diagram books, added once with Maps > Add PDFs... on the track "
             'map.'),
            ('GTR loadings, PTAC archive and HSP – From the Rail Data Marketplace (raildata.org.uk), for how full '
             'trains were, which units ran and how trains really ran.'),
            'Changes report – Printed from Attune as a PDF, for the changes sheet.',
            ('Files used together should come from the same plan. Where two do not match, the app says so and lists '
             'what it could not find.'),
        ]),
        ('Choosing and dropping files', [
            ('• Dropping files: drop them on the box they are for, or anywhere on the page, and each goes to a box '
             'that takes it. Two files for a pair of boxes go in date order, the older one first.'),
            ('• Dropping files on a box: on a box that takes several files, dropped files are added to those '
             "already there (Timing Tools' train print boxes take VPTs too; GTR loadings and PTAC days are not "
             'added twice). The one exception is a TRENT unit print box, whose files are one set of prints: dropped '
             'files replace them. A box that takes one file is replaced by the file dropped.'),
            ('• Files with one home: dropped anywhere, TRENT crew prints and crew diagram compendiums open Settings '
             '> Crew rules and are read there (the prints ask whether to link them to an Attune XML), and a Section '
             '4 PDF dropped on a tool without a box for one moves to Timing Tools. Each is known by what is in it, '
             'not its name.'),
            ('• Dragging files: while files are dragged over a file box (or its label or Browse button), the box '
             'shows the accent line it has when typed in, so you can see where they will go.'),
            ('• File boxes: click in an empty box (or press Down) to pick from the files used there before, or type '
             'part of a name to narrow them. Browse... opens in the folder of the file shown, else of the last one '
             'used. A path pasted with quotes round it (Copy as path in File Explorer) is taken as it is.'),
            ('• Missing files: a file that has been moved, renamed or deleted is shown in red. If it is not found '
             'when a task is run, the message names it: choose it again.'),
            ("• Other operators' files: the app keeps one list of other operators' files (Attune XMLs, VPTs, CIF "
             'files and Attune Single Train Report prints). The berthing chart tasks (Create a berthing chart, Add '
             "a round of changes, Add berthing arrangements to platform workings), Add other operators' trains, the "
             "station working book, the Section 4 check, the track map's Other operators' files and Side by side's "
             'Other operators boxes all show and change it, so a file added on one shows on the others.'),
            ('Each reads only the kinds of file it can use (the track map draws only the kinds it reads; the '
             'Section 4 box also takes Attune XMLs and CIF files). Saved settings that name other files put them in '
             'the list when loaded; saved settings that name none leave it as it is. Settings > General > Clear '
             'remembered inputs... empties it.'),
            ("• Changes in a file's layout: when an Attune XML or VPT, a Network Rail CIF, a TRENT crew print, a "
             "compendium or GTR's loadings has something this version does not read (a new part or record, a "
             "renamed column, a section laid out another way), the end of the run's Details has a Note: naming it. "
             'The rest of the file is read as usual; check the output by hand where the new parts matter.'),
        ]),
        ('Running, stopping and reading the result', [
            ("• Running: press the page's run button, F5 or Ctrl+Enter. If something is missing, or cannot be "
             'right, the page says so before anything is read: a file that is not there, two dates the wrong way '
             'round, the same file in two boxes, an output folder that does not exist (which can be made there and '
             'then).'),
            '• Green: the run finished and there is nothing to look at.',
            ('• Amber: the run finished, but something needs checking, or nothing was measured or matched. What to '
             'look at is said first.'),
            '• Red: the run, or part of it, failed. The message says what happened and what to do next.',
            ("• The result bar's buttons open what a run saved, and its Close button puts it away. In Side by side "
             'it is shown only when there is something to look at. The bar, Details and Open are cleared when you '
             'choose another task or timetable set, or when a run cannot start, so they are never of another run.'),
            ('• When a run finishes while you are in another window, Windows shows a notification (it goes in the '
             'notification centre and follows Do not disturb); click it to come back to the app. Settings > General '
             '> Show a notification when a run finishes in the background turns it off.'),
            ("• Taskbar: while a run goes, the app's taskbar button fills green as it does, so a long run can be "
             'followed with the window minimised or behind others. If a run fails while you are in another window, '
             "the button turns red until you come back to the app. Hover over the button for the window's preview: "
             'while a run goes it has a Stop button. Right-click the button (or the pinned app) for Recent outputs, '
             'to open one straight away.'),
            ("• Not Checked: a sheet of this name in a check's output lists what the check left out and why, such "
             'as a possession window that could not be read. A check that could check nothing is amber and says so, '
             'never green.'),
            ('• Messages in Details start with Warning: (something to check; the run carried on), Error: (the run, '
             'or that part of it, could not be done) or Note: (for information). Warnings are shown in amber and '
             'errors in red.'),
            '• Details: Ctrl+D, or the Details button, shows all a run said. It opens by itself after a warning.',
            ('• Stopping a run: press Stop beside the progress bar (or Esc) to stop a long run at its next step. '
             'Files it had already finished are kept (the result says which); the one it was making is not saved. A '
             'comparison or check that makes a report as well finishes the report once its first file is saved. A run '
             'with files on a network drive first looks for them there, and Stop ends that at once.'),
            ('After a task Side by side also has (every comparison and some checks), Browse side by side under the '
             'result shows the same task there with the same files in the same boxes, ready for F5.'),
        ]),
        ('Where outputs are saved and how they are named', [
            ('• Where outputs go: Settings > General > Save outputs to (in the Outputs card) is the one folder '
             'every tool saves to; left blank, it is your Downloads folder. A folder on a network or shared drive '
             "is refused, and one that is not there yet is made when you say so. Each tool's own Save to folder is "
             'only for saving somewhere else: left blank it uses the folder in Settings, and its hint names that '
             "folder. The track map's reports, exports, map speed check and seats, Side by side's Export... and "
             "Save progress..., and the error log's Export... start there too."),
            ('• Output names: a name typed in an Output name box is used for one run. It is cleared after a run '
             'that saved, so the next run is not saved under the same name by mistake; a run that fails keeps it. '
             'Left blank, each tool gives its output a name from its files. When a typed name cannot be used as it '
             'is, a line under the box says the name the file will have, and why.'),
            ('• Open: after a run, Open opens the output (or outputs). Its arrow has Open output, Open report '
             '(where the tool makes one), Open folder and the tick Open outputs when finished, the same setting as '
             'Settings > General > Open outputs when finished.'),
            ('• Recent outputs menu (Alt+R): the outputs saved lately by any tool, newest first; click one to open '
             "it. One moved or deleted since is greyed. Open the newest output's folder, and Clear list (Settings > "
             'Clear remembered inputs... clears it too).'),
            ('• What was compared: a workbook that has no summary of its own opens on a Summary sheet saying what '
             'was read, its dates, the choices that change the result and what was found: the changes sheet, the '
             'associations tracker, the Stats Pack (before its Glossary) and the unit reports, the delay, crowding '
             'and robustness checks, crew changes, crew cancellations, the crew print check and the '
             "check against Network Rail's timetable. The CWN, "
             'train print and berthing comparisons, the Section 4 check and the capacity report keep their own '
             'summary, and the station working book has none.'),
            ('• When it was made: every Excel report has a Made line with the date, the time and the version of '
             'Train Planning Tools, on its Summary (or its Notes, or at the top of its first sheet). A stats pack has '
             'it on its Glossary, as Created (version). CWNs, station working books and berthing charts have none.'),
            ('• Printing: a sheet wider than an A4 page prints landscape, one page wide, with its heading rows on '
             'every page; a narrower one repeats its heading rows. Where the pages break is left to Excel, and '
             "nothing changes on screen. A sheet with its own page set-up keeps it: a planner's CWN, and the "
             'platform workings.'),
            ('• PDF and Word: Every Stats Pack output (stats packs, comparisons and unit reports) can be saved as '
             'Excel (the default), PDF or Word: choose under Save as in the Output card. PDF and Word use A4 '
             'landscape pages with the heading row repeated on each page and the same highlighting; very wide tabs '
             'are split into parts. A whole stats pack is long as a document (hundreds of pages per day): choose '
             'totals only, fewer days or Changed rows only for something shorter. The Stock Tools change report can '
             'also be PDF or Word (Create a change report as); the highlighted CWN itself is always Excel.'),
        ]),
        ('What the app remembers, and Saved settings', [
            ('• Between sessions: the task, files, dates and choices of Stock Tools, Stats Pack, Timing Tools and '
             'Side by side, and what the track map was showing, are kept for the next time the app is opened. The '
             'app opens on the tool that was shown when it was last closed. A file that has gone since is named.'),
            ('• Saved settings menu (Alt+A): Save Stock Tools settings as... (and the same for each tool) stores '
             "the current tool's files and options under a name, e.g. DEC26 Brighton CWN or AM peak seats. Each "
             'tool keeps its own list, with as many saved settings as you like. The settings saved for the tool you '
             'are on are listed straight under it, and every other tool has a sub-menu of its own. Each saved '
             'setting has Load, Load and run, Replace with the current settings..., Rename... and Delete... (the '
             'files themselves are never touched).'),
            ('The settings of a tool whose page has not been opened yet can be renamed or deleted, not loaded. If a '
             'file has been moved or deleted, the settings are loaded but not run, and the missing files are '
             'listed. The track map has no saved settings of its own (the menu says This tool has no saved settings '
             "there and lists every other tool's); it remembers its files and choices by itself. Settings saved by "
             'earlier versions are kept.'),
            ('• Imported files: every file dropped on the app or chosen with a Browse button is also copied, in the '
             'background, into Imported files in the settings folder (Settings > Open settings folder). The app '
             'reads the original while it is there and the copy once it has been moved or deleted, so remembered '
             'files and track maps keep working. From a dropped folder, only the kinds of file the app reads are '
             'copied. A changed original replaces its own copy.'),
            ('A copy not used for 180 days is removed, and the copies together are kept under 2 GB (the least '
             'recently used go first). Untick Settings > General > Keep a copy of each file brought in to stop '
             'copying (copies already kept are still used). Delete the folder, or any file in it, whenever you like.'),
            ('• Starting afresh: Settings > General > Clear remembered inputs... empties every box the app filled '
             'in from earlier runs, and keeps your colours, options, saved settings and everything in Settings.'),
        ]),
        ('Finding help', [
            ('• User guide: F1 opens this guide at the task or Settings page you are on. Type in the search box to '
             'find something: the best matches come first, and Enter goes to the next.'),
            '• Help on every control: rest the mouse on any option, button or box for a short explanation.',
            ('• Keys: Ctrl+T and Ctrl+1 to Ctrl+6 show the tools, and Ctrl+Tab moves to the next one. Ctrl+O opens '
             'the last output, and Ctrl+D shows or hides Details. Help > Shortcuts and drag and drop... lists every '
             'key.'),
            '• Tasks: rest the pointer on a task in the Task list to see what it covers.',
            '• Railway words: the Glossary at the end of this guide explains the terms and short forms used in it.',
            '• Something wrong: see Updates and troubleshooting.',
        ]),
    ]),
    ('Timetables', [
        ('Timetable sets', [
            ("What it is for – a timetable set is one period's files, chosen once: the Attune XMLs, VPT, TRENT unit "
             'prints, crew prints, compendiums, CWNs, loadings, Section 4 PDFs, route TPRs, the associations '
             'tracker, platform workings, the berthing chart and the changes report. '
             'Nothing is copied: the set only remembers where the files are. Ctrl+T opens the page.'),
            ('Sets – New timetable set... names a set (e.g. May 27 Proof 1); Rename... and Remove... change or '
             'forget it (Remove... asks first, and leaves its files as they are). Choose the files in each box with '
             'Add..., or drop them on it. XMLs, VPTs, prints, compendiums, Section 4 PDFs and route TPRs can be '
             'dropped anywhere on the page and go to their own box; a workbook is dropped on the box it belongs in, '
             'and a changes report on its own. A box '
             'takes several files, separated by semicolons. Earlier timetable is the set this one is compared with.'),
            ('Last check – when Check everything last ran for the set and what it found; Open checklist opens its '
             'checklist.'),
            ('• New timetable rules: the first time a plan for a new timetable is opened, a banner at the top of '
             'the window reminds you to check the Network Rail rules and Section 4 rule set in use, with Open '
             'Settings > Section 4 rules... to go there.'),
        ]),
        ('Date split parts', [
            ('Date split parts – worked out once when the XML is added, as the date splits report finds them, and '
             'again only when the XML changes. Likely cause says when a part looks like a summer timetable or leaf '
             'fall. Name the date splits... names and colours them as Stock Tools does: every tool then uses the '
             'same names and colours.'),
            ('• What a date split is: diagrams that run only between some dates, such as a summer or leaf-fall '
             'timetable. See Check the date splits (CWNs) for how the parts are found.'),
        ]),
        ('Check everything for this timetable', [
            ("What it does – runs every ticked check the set's files allow, one after another, into a new folder "
             'named after the set and the date (e.g. May 27 Proof 1 – checks 16-12-2026). Each check saves its own '
             'report as it would on its own page.'),
            ('• From the XML: the date splits report, the merge check, next-day workings, the berthing rules and '
             'missing activities (the last three are read from one next-day workings list, so they share its '
             'workbook), and with their files the Section 4 check (the Section 4 PDFs), the TPR check (the route '
             'TPRs) and associations (one XML, its VPT and the tracker).'),
            ("• From the VPT: the RSID check, against the earlier timetable's VPT where each set has one. It is off "
             'until you tick it: most trains have no RSID before the December 2027 timetable, and each one without '
             'is listed.'),
            ("• From the crew prints: the crew print check, which needs the set's own prints. It is off until you tick "
             "it, as a timetable's crew prints are finished only after its trains."),
            ('• Against the earlier timetable: the change summary and crew changes, with the loadings and crew '
             "prints of the earlier timetable's set (the timetable that ran)."),
            ('Checks – tick the checks Check everything runs for the set; the choice is kept with it. The files the '
             'ticked checks need have no (optional) after their label, and the lines under the ticks say which '
             'checks can run now and which files the others are waiting for. Clearing a check makes its files '
             'optional, though every tool still fills its boxes from them. With every check ticked the run button '
             'reads Check everything for this timetable; with some cleared it reads Run the 3 ticked checks (or '
             'however many are ticked).'),
            ('Checklist – Checklist.xlsx has a line for each check: done, failed or not run, what it found, and its '
             'report. A check that fails, or has not got the files it needs, is listed with why, and the others '
             'still run.'),
            ('When one fails the result is red and names it. Stop still saves the checklist, with the checks not '
             'reached as not run. A set with none of the files its checks need is not run, and no folder is made. '
             'The crowding, robustness and change checks are not included: each needs dates or real running chosen '
             'for it, so they stay on their own pages.'),
        ]),
        ('The Timetable line on each page', [
            ("Timetable – the line under a tool page's title picks a set. Choosing one, or another task from the "
             'Task list, fills the empty boxes from it; a box you have filled is left alone. Fill from the set again '
             "puts the set's files in every box, replacing what is there. The line also lists the set's date split "
             'parts.'),
            ('Boxes it fills – every box whose kind of file is in the set, on the side it belongs: the earlier '
             "timetable's files go in the earlier or original boxes. Robustness takes the earlier timetable's XML "
             'and TPRs, as the timetable that ran, and the work of each change takes both timetables. Still '
             "chosen by hand: the berthing chart whose layout to copy, later periods' CWNs, a previous plan, lists of "
             "trains and other operators' files."),
            ('Try it with sample files, at the end of the line, puts made-up sample files (the ones Help > Check '
             "this PC... uses) in the task's boxes, so you can see what a task does before choosing your own. In the "
             'Stats Pack only the days those files have are ticked; your own days come back with your own files.'),
        ]),
        ('The menu for any train', [
            ("Right-click a train in Side by side's list, or a train on the track map's network, for one menu: Show "
             'on the track map, Show where it is now (Live trains), Open its unit diagram..., Show its crew '
             'turns..., Compare with the earlier timetable, Crowding and punctuality (the delay check, with the '
             'train filled in), and Copy headcode. An item that does not apply is greyed, and its tooltip says why '
             '(no XML, Live trains off, no crew prints, no earlier timetable). Both pages keep their own items '
             "above it. The train's files come from the page it was clicked on, else from the timetable set chosen "
             'on the Timetable line.'),
        ]),
    ]),
    ('CWNs', [
        ('Compare two CWNs or platform workings', [
            'Choose Compare two CWNs or platform workings under Task on Stock Tools.',
            ('To compare, choose the Original CWN and the Updated CWN: if you drop both at once, the older file '
             'becomes the original, and Swap the two files puts them the other way round.'),
            ('Output – Full CWN with changes highlighted and noted (previous values struck through, change notes '
             'and cancelled trains put back, as set under Changes to include), Full CWN with new or changed items '
             'highlighted only (the updated CWN as it is, with anything new or changed highlighted and no original '
             'versions: no previous values, notes or cancelled trains, which are still in the change report), or '
             'ACWN (amended trains only, with unchanged trains and unchanged tabs removed).'),
            ('Choose the Highlight colour, Save to folder and the Output name; Highlight tabs that contain changes '
             'colours those tabs too, and Highlight only what changed marks only the changed words of a cell, in '
             'bold in a darker shade of the colour, in place of filling it (old values are still struck through '
             "above). If you leave the name blank, today's date and the two CWN names are used, e.g. 19-11-2026 "
             'Proof 1 vs Proof 2.'),
            ('Keep links between tabs (makes the CWN much slower to open) keeps the clickable headcode links. It is '
             'off by default, because the links make the file much slower to open in Excel.'),
            ('Changes to include – One line says what is included (All changes, or e.g. 10 of 10 shown, 2 without '
             'previous values); Edit opens the grid of change types in place and Done folds it again. If a run '
             'fails because every change is switched off, the grid opens by itself. For each change type, choose '
             'whether it is shown in the CWN, whether the previous value / note is shown, and whether it is '
             'included in the report.'),
            ("Click a change type's name to tick or clear its whole row, or a heading to tick or clear its whole "
             'column. With the keyboard, Tab to the table, move with the arrow keys and press Space to tick. Ignore '
             'differences only in spacing or punctuation (on by default), Count unit diagram changes (off by '
             'default) and Highlight only (no previous values) are in the same card, with Back to built-in, which asks '
             'first.'),
            ('Run – Press Compare (or Compare folders / Add new round), then Open: the button opens the output, and '
             'its '
             'arrow has Open output, Open report, Open folder and the tick Open outputs when finished (the same '
             'setting as in Settings > General).'),
            'Supported input formats are .xlsx, .xlsm, .xls, .xlsb, .xltx and .xltm. The output is always .xlsx.',
            ('Task – Choose the task from the Task list at the top. Its groups (Compare, Checks, Platform '
             'workings, Make and arrange CWNs, Berthing charts, Station books and train lists, STP macro) list the '
             'tasks in the order the work goes. '
             'More options, where a card has it, opens the choices that are rarely changed; it opens by itself when '
             'one of them is not as built in.'),
        ]),
        ('How trains are matched', [
            'The comparison is train to train, not row to row:',
            ('• Each location tab is split into train entries. An entry is the headcode row plus its coupled-unit '
             'rows and note rows, such as (via Redhill).'),
            ('• Entries are matched by headcode (and days run) within the same location tab. A train that has moved '
             'to a different line, or a tab that has moved position in the workbook, is not treated as a change.'),
            ('• Day splits are not treated as new or changed trains. For example, an SX train might become FSX and '
             'FO entries. Each new part is compared with the original train, ignoring the days code, and only real '
             'differences, such as a different time or platform on the FO part, are highlighted. Merges work the '
             'same way, for example FSX + FO becoming SX.'),
            ('• Unit diagram numbers (DIAG) line up coupled units. A change to one is counted, highlighted and listed '
             'in the report only with Count unit diagram changes ticked (off by default, in Changes to include), as '
             'combining CWNs by period counts them: the same diagram with a letter added (19 and 19A) is no change, '
             'nor are coupled units in another order.'),
            ('• Values are normalised before they are compared. Fonts, bold, italics, fills, spacing, case, the '
             'bracket markers on coupled units, and 5.10 vs 05.10 are all ignored, so formatting-only edits are not '
             'reported.'),
            ('• Compare two CWNs or platform workings, Compare two folders of CWNs or workings (batch) and Add a '
             'new round to an earlier CWN comparison read platform workings by their headings (Train, Time, Ln, '
             'Plat, Destination, cars, Stock, Op, Time, From, Pos, Ln, Due, Train). Trains are matched by headcode '
             "within each day's tab."),
            ('As well as the changes listed above, a change of line (Ln), number of cars or operator (Op) is '
             "reported, and so is each line of a day's Berthing Arrangements (Platform 14, NO 2 CARRIAGE SIDING "
             "...), shown highlighted with the old text struck through. The cover's Updates highlighted in ... line "
             'names the colour of each round. Days to check picks day tabs. Supplement numbers (Supp 1, Supplement '
             'No 2) are ignored when folders are paired.'),
        ]),
        ('Change types', [
            'Each change type below says when it is found, then how the CWN shows it.',
            ('Cancelled train – The headcode no longer appears anywhere in the updated CWN. In the CWN: the train '
             'is re-inserted struck through and highlighted. You can switch this off to remove it entirely.'),
            ('New train – The headcode was not in the original CWN. In the CWN: the whole train entry is '
             'highlighted.'),
            ('Time change – TIME, inward departure or INWARDS time changed. In the CWN: the new time is '
             'highlighted, with the old time struck through above it.'),
            ('Location change – Destination, FROM, start/call/pass (LOC) changed, or the train was added to / '
             'removed from a location tab. In the CWN: new value highlighted, old value struck through. A train '
             'removed from a tab is re-inserted struck through.'),
            'Platform change – PL changed. In the CWN: new platform highlighted, old platform struck through above.',
            ('Stock / unit change – Unit type changed, or a unit was added or removed. In the CWN: new value '
             'highlighted, old value struck through. Removed units are shown struck through.'),
            ('Inbound / outbound working change – An inbound service now forms a different outbound service, or '
             'vice versa. In the CWN: both affected trains are highlighted, and a note is added, e.g. "Amended: '
             'previously formed from 1W08BT" or "Amended: inbound 5C02BT previously formed 2C02BT".'),
            ('Berthing / next-day working change – AM/PM berth changed, or a next-day working or berth line really '
             'changed (berth road or next time). Re-ordered lines and day-of-week-only differences are ignored. In '
             'the CWN: new value highlighted, old value struck through.'),
            ('Days run change – DAYS changed. In the CWN: if nothing else about the train changed, only the days '
             'cell is highlighted, with no old value. Otherwise the new value is highlighted with the old value '
             'struck through above it.'),
            ('Notes / routing change – A note row was added or removed. In the CWN: added notes are highlighted. '
             'Removed notes are shown struck through.'),
            ('Old values are written in the same cell: the previous value is struck through on the line above the '
             "new one, in the cell's own font, so it reads like the rest of the sheet. The row height is increased "
             'to fit, and a column is only widened if a value would otherwise wrap. Times are always shown as '
             'HH.MM, or HH+MM for ECS moves.'),
            'For each type you can:',
            ('• Show in CWN. Untick to strip that change type out of the CWN entirely. For cancelled trains, '
             'unticking removes them from the CWN instead of showing them struck through.'),
            ('• Show previous value / note. Untick to only highlight the new data. No previous values, '
             'struck-through rows or notes are added. The Highlight only button unticks this for every type.'),
            ('• Notes explaining a change (e.g. Amended: previously formed from 1W08BT) go in a Change notes column '
             'just to the right of the CWN, on the row of the change they explain. Where the CWN has a column of its '
             'own there, such as Remarks, it is kept and Change notes is the next free column.'),
            ('• Only cells that hold text are coloured. A new or re-inserted train is not coloured across its empty '
             'cells.'),
            '• Include in report. Untick to strip that change type out of the report entirely.',
        ]),
        ('Checking only some days of the week', [
            ('Under Output, Days to check lists Mon-Sun. Once both CWNs are chosen, the app reads which days they '
             'cover and greys out the others. Click a day to tick or untick it (a ticked day is filled in), and '
             'check and output only the trains running on the ticked days; All, Weekdays, Weekend and None under '
             'them tick those days at once. For example, tick only Fri to get just the Friday trains from a '
             'Monday-Friday CWN.'),
            ("• A train's days come from its DAYS cell: blank = every day the CWN covers, MO / FO / ThFO = those "
             "days only, MX / FSX = the CWN's days except those. The days a CWN covers come from its wording (e.g. "
             'Mondays to Fridays on the cover or above the headings), its file name (SX, SO, Su...) and the DAYS '
             'codes used. If none of these say, the note under the days says the days were judged from the DAYS '
             'codes.'),
            ('• The comparison CWN then holds only those trains, the change report says which days were checked, '
             'and the default name ends with the days, e.g. ... (Fri).'),
            ('• A train that still runs on other days but no longer on a chosen day is reported as a Days run '
             'change ("No longer runs on the chosen days"), never as cancelled.'),
            ('• Every day is ticked again whenever new files are chosen, so a day filter is never left on by '
             'accident.'),
        ]),
        ('The change report', [
            '• Summary. Run details, the colour key for each round, counts by category, and counts by location tab.',
            ('• All Changes. One line per change, filterable: Tab, Train, Category, Field, Was, Now, Details. '
             'Details only says what the other columns do not (e.g. now formed from 1W10BT (previously formed from '
             "1W08BT), or a cancelled train's time and destination). A Round column is added when the report covers "
             'more than one round.'),
            '• Changes by Train. Each affected train with its change types, tabs and details.',
            '• New and Cancelled Trains. One list in time order, with a Status column.',
            ('The report can be Excel, PDF or Word (Create a change report as). The highlighted CWN itself is '
             'always Excel.'),
        ]),
        ('Compare two folders of CWNs', [
            ('Choose Compare two folders of CWNs or workings (batch) under Task (or drop two folders on the tab), '
             'then choose the folder of original CWNs and the folder of updated CWNs.'),
            ('• Each updated CWN is paired with its original: the same file name first, then the same name ignoring '
             'proof, draft and version numbers (Proof 2, v1.2, V1_2, D12), dates (14-12-2026, 14_12_2026, a 260918_ '
             'stamp) and words such as final or CWN, then the clearly most similar name. Underscores and hyphens '
             'count as spaces, so 260918_-_GTRTLGN_Dec26_D12_Draft_CWN_-_SX pairs with '
             '261002_-_GTRTLGN_Dec26_D13_Draft_CWN_-_SX. The pairs found are shown under the folders. The run '
             'starts straight away; afterwards the result bar and Details list the pairs (Paired by file name: ...) '
             'and any file that could not be paired (Not paired, so not compared: ...), in amber when one was left '
             'out.'),
            ('• Every pair gets the same options (output type, colour, report, change types) and its own comparison '
             'CWN and change report, named as usual.'),
            ('• Several pairs are compared at once, one per CPU core with one core left free for the window, and '
             'only as many as fit in free memory. One file that cannot be read does not stop the others: it is '
             'shown in Details.'),
            '• The days are not used for folders: every day is checked.',
        ]),
        ('Add a new round to an earlier comparison', [
            ('Every comparison CWN stores a hidden data sheet containing the clean data it was built from. To add a '
             'further round:'),
            '• Choose Add a new round to an earlier CWN comparison.',
            '• Select the earlier comparison CWN as the first file, and the latest CWN as the updated file.',
            ('• Choose a different colour for the new amendments. The app picks one automatically if you leave the '
             'colour that was already used.'),
            ('The new output contains the earlier amendments in their original colour and the latest amendments in '
             'the new colour. If a value changed in both rounds, both old values are shown struck through above the '
             'current value. The report has a Round column and a colour key. You can repeat this for as many rounds '
             'as you need.'),
            'The first file can be a full comparison CWN or an ACWN.',
        ]),
        ('Create a CWN from the XML', [
            'Choose Create a CWN from an Attune XML.',
            ('A CWN can be made from the Attune XML without TRENT, for one week of the timetable (the first week of '
             'the XML): a tab for each location, with every train that starts, calls or passes there in time order, '
             'its units (coupled units in brackets, front first, and the end of each portion in square brackets '
             'where the train divides), PM (where each unit berths at the end of its diagram), its inward working, '
             'and LOC: S where it starts or its stock changes, C calling, P passing.'),
            ('A starting train shows the working its front unit came on (Berth when its diagram starts there), and a '
             'unit that came another way has its own on its row; a train calling or passing shows its own start. '
             'FROM gives a joined portion its own start in square brackets. Each train is worked out for every day of '
             'the week and days alike share one row, with its DAYS code.'),
            ('Units whose diagrams end there have a Berth row for each train they end on, front unit first, each with '
             'its next working (the note for that day, where a diagram has one per day code) and, where it leaves '
             'coupled, its position on the road: (1) at the front, from the (F), (M) and (R) of Attune\'s note.'),
            ('Under a start or a berth come the activities Attune\'s plan has there (CET REQUIRED, WASH REQUIRED, FUEL '
             'REQUIRED) and the notes typed on the diagram, in capitals. ATTACH and DETACH REQUIRED are shown at '
             'berths and depots only, as TRENT mostly has them.'),
            ('As in TRENT, rows are bold (calling and passing rows bold italics), except a start whose units come '
             'off a berth with no inward working.'),
            ("• Give the timetable's VPT as well: its activities show where a train reverses, attaches or detaches, "
             'which TRENT marks S. Without it, S is only where a train starts or its units change.'),
            ('• Give an earlier CWN made in TRENT to use its location names, its tabs and their order, and the route '
             'lines it wrote, (via ...) and (Reverses at ...): a train takes the lines of a train on the same '
             'route, and only otherwise its reversals. Without one, each location a train starts or ends gets a tab.'),
            ('• The earlier CWN also gives the AM column and the letters TRENT adds to some diagram numbers (19A), as '
             'the XML holds neither: a train takes the AM of the same train on the same diagram there, and a diagram '
             'the letter it has there. The rest stay blank or plain. The run says how many were found and how many '
             'the earlier CWN does not have. It must be for the same days.'),
            ("• A week outside the timetable's dates, or days it has no trains on, makes no CWN: the run says so."),
            ("• Not made: the AM column and those letters without an earlier CWN, and route notes typed in TRENT that "
             'the XML does not hold, such as the road an empty train takes into a depot.'),
        ]),
        ('Combine the CWNs of timetable periods', [
            ('TRENT makes a CWN for one week of each timetable period. Choose '
             "the first period's CWN (or platform workings) and the CWN of each later period, in date "
             "order, to see them together. Each period's name and dates are read from its cover (rows 3 and 4), and "
             'can be given other names.'),
            ('Trains are matched on each location tab by headcode (a Berth row by its inward working) and compared '
             'day by day, so day versions grouped differently in two periods are not a change. A headcode on a tab '
             'more than once a day is paired with its closest match. Note lines in another order are not a change.'),
            ("• Merged (the default): each location tab of the first period, with a later period's version of a "
             'train it changes under it (its DAYS code for the days it differs) and a train it adds put in at its '
             'time. A train a period no longer runs stays, noted Does not run. The note column says, for each '
             'period, the days and what changed.'),
            ('• Separate: each location tab, then a tab for each later period that differs there, with its whole '
             'working, or only the trains it changes or adds (Only the trains a period changes).'),
            ("• Own tabs: with the Attune XML, the CWN's own tabs, each one a date split changes with a copy for each "
             'part beside it. See Split a CWN by date.'),
            ("• Highlight changes fills the changed cells in each period's colour, or the whole rows with Highlight "
             'the whole row. Notes are in full (Time 07.05 (was 07.00)) or short (Retimed), with Short notes. A '
             'change to unit diagram numbers alone is left out with Count unit diagram changes unticked, and a '
             "diagram that only gains or loses TRENT's letter (19 and 19A) is not a change. Each CWN's day variants "
             'can be put in order (Put day variants in order first) and the alike ones merged first.'),
            ("• From the XML: with only the first week's CWN made in TRENT, choose the Attune XML in place of the "
             'later CWNs. Each date-split part after that week is built from the XML for one week (as Create a CWN '
             'from an Attune XML makes it, with names and route lines learned from this CWN) and compared with the '
             'first week built the same way, so only what the XML changes shows; the changes are laid onto the '
             "CWN's own rows. Give the VPT too for reversals, attaching and detaching. Short weeks are left out, "
             'as the run says.'),
            ('• Every change: a train that changes only where the CWN does not show (other calls, lines, '
             'allowances, activities, timing load...), with Mark changes the CWN does not show ticked, has its '
             "headcode highlighted and a note saying what changed, from each period's VPT (one for each CWN, the "
             "first period's first) or the XML's parts."),
            "• Platform workings are combined in the same way, each day's tab with the same day's.",
            ('• A tab only a later period has is left out, with a warning. So is a column only one of the two CWNs '
             'has. Where a later period has no tab for a location, the trains there are not compared, and the run '
             'says so.'),
            ("• Columns of your own right of the CWN's (Remarks...) are kept but not compared. A later period's go "
             "under the same heading, or in a column after them, on that period's rows."),
            ('• CWNs with no day in common (an SX and an SO) are not compared, and the run says so. With an Attune '
             "XML, the part the first period's CWN is for is told from the dates on its cover, else from its "
             "trains; when neither tells, nothing is combined: put its part's dates on its cover and run it again."),
        ]),
        ('Split a CWN by date', [
            ('A timetable often has date splits: diagrams that run only between some dates, as Attune exports them '
             'with their start and end dates. A CWN shows only one of the parts. Choose Combine the CWNs of timetable '
             'periods and set Layout to Own tabs. Then choose the CWN and the Attune XML it was made from (with the '
             'STP XML if there is one), and press Combine CWNs. Until 5.0.50 this was a task of its own; saved '
             'settings for it open here with the same files and choices.'),
            ("• Own tabs or Separate: Own tabs keeps the CWN's own rows, columns and formatting on every part's tab "
             'and puts each part\'s diagram numbers in place. Separate shows each part built from the XML, with new '
             'times, platforms and added trains and a note of what changed, but without what the XML does not have '
             '(the AM column, and days the XML does not cover).'),
            ("• How it matches: Each train's units are matched to the XML's diagrams by headcode and diagram "
             "number; a number the CWN writes with a letter (102A) is the XML's diagram 102 when the XML has no "
             '102A, and the letter stays on the number shown in each part. Where diagrams on different days share a '
             "number, each row is matched to the one running on the CWN's days (from its wording, file name or day "
             'codes).'),
            ("• Tabs: The main part (the timetable that runs on the most days, as for berthing charts) is the CWN's "
             'own. For every other part, each location tab where something changes gets a copy beside it: a unit '
             'whose diagram does not run then shows the diagram that works the same location in the same train in that '
             'part (highlighted in the Highlight colour), and a train no diagram works then is left off.'),
            ("The CWN's own tab is the base tab: it keeps its name and comes first, and its title lists every part "
             'that runs it as the base timetable does (a return to it after the summer, say). Each copy is named '
             'with its dates (BAL 16.09-06.10), or with the name you give the part under Name the date splits..., '
             'and its title says when it runs; parts that change a tab alike share one copy, whose title lists all '
             'their dates. Tabs that are the same in every part are left as they are.'),
            ('• Rows the XML has nothing for: A row the XML has nothing for (a day it does not cover, or a train it '
             'does not have) is the same on every tab, and the run says how many; use an XML covering every day of '
             'the CWN.'),
            ('• Short weeks: Short weeks and small splits are left out unless Show short weeks and small splits is '
             'ticked, and two timetable periods that overlap are flagged, as for berthing charts.'),
            ("• Cause: The run notes each part's cause and area on the CWN's own weekdays (see How the date splits "
             "are found): a Saturday CWN hears only of Saturdays' changes."),
            ('• Options: Save each date split as its own file saves a copy of the CWN for the base timetable and '
             'one for each other way the parts run it instead. Add a calendar of the date splits adds a Calendar '
             "tab at the end, every date filled in its part's colour. Highlight only what changed marks only the "
             'changed words of each diagram cell, in bold in a darker shade of the colour, in place of filling the '
             'cell.'),
        ]),
        ('Put day variants in order', [
            ('A multi-day CWN often lists the day variants of the same train (for example 1A23 MO, 1A23 TWThO and '
             "1A23 FO) in no particular order. Choose Put each train's day variants in order (one CWN), choose the "
             'CWN (or drop it on the Input box) and press Put variants in order. A copy is saved, e.g. Proof 2 '
             '(variants in day order).xlsx; the CWN itself is not touched.'),
            ('• By first day run (default): the first day each variant runs decides its place, whatever the '
             'departure times: an MO or MWO variant first, then TO, then WO, ThFO, FO, then SO and Su. Variants are '
             'put in order even when they run hours apart or either side of midnight.'),
            ('• By departure time: the earliest-departing variant first (an FO train at 05.30 before an MO train at '
             '06.10), then day order for variants at the same time.'),
            ('• Only the variants of the same train swap places, within the rows they already used, so every other '
             'train stays exactly where it was. Rows move whole: values, formatting, row heights, notes and '
             "coupled-unit rows. Links from other tabs are re-pointed to the rows' new positions. Nothing else is "
             'changed or removed.'),
            ('• A tab with merged cells or formulas among its trains is left as it was (moving rows could break '
             'them), and Details says so.'),
            ('• A comparison CWN made by this app can be put in order too. Its highlights, struck-through previous '
             'values and change notes move with their rows; variants merge only if their changes are shown exactly '
             'the same way, so no highlighted change is hidden. The comparison data inside it is kept, so it can '
             'still have rounds added (a new round is laid out like its updated CWN, so put that in order again '
             'afterwards).'),
            '• Put the variants in order before comparing if you want the comparison CWN to follow the same order.',
        ]),
        ('Merge weekday variants', [
            ("In Put each train's day variants in order, variants that are really one train can also be made into "
             'one.'),
            ('• Merge weekday variants that are the same apart from their days (optional), tab by tab: on each tab, '
             'two or more weekday variants of a train with the same times, platforms, destination, activity, units, '
             'inward working and notes on that tab become one, with the days of both in its DAYS cell (MO and FO '
             'become MFO; MTWThO and FO in a weekday CWN become one with no days code, like any every-day train). '
             'The DAYS column is widened when a merged code needs more room.'),
            ('AM / PM berths never keep variants apart: they say where the unit starts and ends its day, not '
             'anything about this location. Where they differ, the cell shows the berth used on most days followed '
             "by a teal ▼; click the cell to see every day's berth (Excel shows a small box listing e.g. MTWThO: "
             'THBDTGS and FO: EBOUSID, and a drop-down with the same list).'),
            ('Details lists each variant that was kept apart and the first thing that differs on that tab (e.g. '
             '2C02BT (TO) kept apart from 2C02BT (MO) (platform: 7 vs 8)). The rows of the variants merged away are '
             'removed, the rows below move up, and links to them lead to the merged variant. The copy is named e.g. '
             'Proof 2 (variants in day order, merged).xlsx.'),
            ('• Only weekdays merge: a Saturday or Sunday variant (SO, SuO) is never merged into the week, and nor '
             'is a berth line for a Saturday or Sunday working (Berth HE317 05.17SO stays apart from 05.17TO).'),
            ('• The option is in two parts. The timings side (individual trains) is the train itself: its times, '
             'platforms, route and notes must be the same. The diagramming side (unit diagrams) is its units, '
             'diagram numbers, berths and inward working, with the three options below to let some of them differ. '
             'Check the timings side first: a variant whose timings differ never merges, whatever its diagrams. '
             'Details lists the variants kept apart under Timings side first, then under Diagramming side those '
             'whose timings are the same, and the closing message counts each.'),
            '• The diagramming side has three further options that widen what may differ:',
            ('• Also when only the diagram numbers differ: the DIAG cell shows the diagram used on most days with a '
             "▼; click it to see each day's diagram (e.g. WSX: 549, WO: 549A). A diagram used by one variant keeps "
             "that variant's own code."),
            ('• Also when they berth for the same next working: variants whose berth lines lead to the same train '
             'next day (e.g. Berth HE317 05.17TO on MO, ...05.17WO on TO, ...05.17ThO on WO, ...05.17FO on ThO) '
             "become one, and the berth line's day code covers them all: Berth HE317 05.17TWThFO. A variant "
             'berthing for a different next working (another time or train, e.g. Berth HE317 04.49SO on FO) stays '
             'separate.'),
            ("• ... also when that next working's diagram number differs: berthing for the same next working on a "
             'different diagram (HE317 one day, HE318 another) still merges; the berth line shows the diagram for '
             'most days with a ▼ (Berth HE317 ▼ 05.17TWThFO), and clicking it lists each one with its next-day days.'),
            '• The ▼ marker is ignored when a tidied CWN is read again (compared, or put in order again).',
            ('• Diagram numbers (DIAG, AM and PM cells) are not links in the copy: clicking one stays on the cell, '
             'so its each-day values (the ▼ box) can be read. Tab links on headcodes are kept and follow their rows.'),
        ]),
        ('Check a CWN against the XML', [
            'Choose Check a CWN against the Attune XML, then the CWN and the Attune XML of the same proof.',
            ("The CWN is made again from the XML, with the CWN's own location names, tabs and route lines, and the two "
             'are compared day by day. A difference is something the CWN and the XML do not agree on: a train only one '
             'of them has, a time, a platform, where a train starts or ends, its units and unit diagrams, its inward '
             'working, where its units berth and what they work next, and CET, WASH and FUEL REQUIRED.'),
            ("• By Train has a row for each train with a difference, and Differences every one of them, with what the "
             'CWN has and what the XML has. One retiming shows at every location the train is on.'),
            ('• Use the XML of the same proof: a train retimed in Attune after the CWN was printed is a difference '
             'too.'),
            ("• Only the days the XML gives most trains their units on are checked, and the Summary says which were "
             "not. With date splits, the part the CWN's cover or its trains are for is used."),
            ("• Give the timetable's VPT to compare LOC (S, C and P) as well: without it, where trains reverse is not "
             'known.'),
            ('• Not compared, as the XML does not hold them: the AM column, the letters TRENT adds to some diagram '
             'numbers (19A), the route in FROM, (via ...), and notes typed in TRENT. Trains only the XML has are left '
             'out, and counted in Notes, when they have no unit diagram or units of a type the CWN has none of.'),
        ]),
        ('Check the date splits', [
            ('A date split is a part of a timetable: diagrams that run only between some dates, as Attune exports '
             "them. This task reports the parts of the XML's timetable."),
            ('• Parts: a row for each part with its dates, days, kind (main part, crossover week, short week, small '
             'split) and what a run does with it, then side by side what it changes against the main part and '
             'against the part before: the diagrams (and diagram-days, a diagram on one weekday), the weekdays, its '
             'cause, what changes and the area it touches; then its operators and service groups. A staggered '
             'change (one that starts on different weekdays) is shown in the part it belongs to, which shows its '
             'overall dates, as a chart does; tick Show staggered changes as their own part to see it apart.'),
            "• Operators (option): only those operators' diagrams (none chosen: all).",
            ('• Patterns: how the diagram-days run across the parts (A A B B A is a change that goes back, as a '
             'summer does). Diagrams: every diagram that changes, with what it does in each part (the same, changed '
             'or not running). What to check: periods that overlap, temporary changes, parts that change only one '
             'or two diagrams and diagrams of the main part with no version in a part.'),
            ('• What is shown: The run says which parts were left out or taken in, and Name the date splits... '
             'lists only the parts the run shows. Tick Show short weeks and small splits to keep them as parts of '
             'their own; the main part stays the same either way. Details has the same as Note: lines, and what '
             'needs checking as Warning: lines.'),
            ("• Names and colours: Name the date splits... lists the parts found in the XML: each one's kind (main "
             'part, part, or with Show short weeks and small splits ticked, the crossover weeks, short weeks, '
             'staggered changes and small splits a run would leave out or take in), how many diagrams it changes '
             'from the main part, its cause and its service groups (point at a part for what changes, the weekdays '
             'and the area); type a name for any (Autumn A) or leave it blank to use its dates.'),
            ('Names and colours are kept in date_splits.json in the settings folder, and stay with their part when '
             'its dates move (a new export, or a staggered change taken in): the part that shares most of the old '
             'dates takes the name.'),
        ]),
        ('How the date splits are found', [
            ('• Main part: the timetable that runs on the most days, counting the parts nearly the same as it. '
             'Everything else is compared with it.'),
            ('• Short weeks: a part of a week or less is a short week. At the start or end of the export it is a '
             'crossover week, where the export takes in the change from one timetable to the next; in the middle it '
             'is a short change, such as a Christmas week. Both are left out, and the chart or list shows only the '
             'longer parts (the main part being the timetable that runs on the most days, counting the parts nearly '
             'the same as it).'),
            ('• Staggered changes: one of two weeks or less in which every diagram runs as it does just before or '
             'just after (a leaf-fall timetable starting on Monday for weekdays but on Saturday for Saturdays, say) '
             'is taken into the period it belongs to.'),
            ('• Small splits: one of two weeks or less in which 1 diagram in 20 or fewer changes from the part '
             'before it (a few diagrams retimed for two weeks, say) is taken into the part beside it, which shows '
             'its own diagrams over those dates.'),
            ('• How parts are compared: Parts are compared on the weekdays both have, so a week of six days does '
             "not count the seventh's diagrams as changed. Only LTP diagrams make date splits: an STP export "
             'attached replaces the LTP versions on its own dates, as always, without parts of its own.'),
            ('• Overlapping periods: Where one change of diagrams is still running when another change of other '
             "diagrams' trains starts (two leaf-fall timetables starting on different dates on different routes, "
             'say), the run flags it with the dates and service groups of each (the end of a summer, going back to '
             'the earlier diagrams, and a diagram that simply ends are not flagged); so it does for a temporary '
             'change that goes back as it was. On a berthing chart only the diagrams it shows make date splits: the '
             "operator's own, and another operator's that berth at a location on the chart."),
            ('• Cause and area: each part is compared with the main part, diagram by diagram and weekday by '
             'weekday: trains retimed (and whether their running times are longer or shorter), added, taken out, '
             'renumbered, running from or to somewhere else, with more or fewer units or coupled differently, unit '
             'types changed, diagrams starting or ending, and diagrams whose notes alone change (next-day workings '
             'or stabling).'),
            ('The cause is named for two kinds of part only: Summer timetable, for a part within 10 July to 15 '
             'September with fewer or shorter trains, and Leaf fall, for a part within 15 September to 20 December '
             'with longer running times; any other is left blank, with the facts beside it. A part whose diagrams '
             "go back to an earlier part's says so (Back to the main part). The area is the routes and locations of "
             'the trains changed.'),
            ("Name the date splits..., the chart's and CWN split's run notes, the report and the Stats Pack's "
             'Mileage by Date Split all show it.'),
        ]),
        ("The date splits report's extra tabs", [
            ('• Add tabs (none until chosen): Train changes lists each train (headcode and days) that runs '
             'differently in a part from the main part, as the unit diagrams work it: added, removed, renumbered '
             '(the same journey and times under another headcode), retimed (from its first call, and the most at '
             'any call), rerouted, turned short or running further, its platforms, the locations it calls at, its '
             'formation and unit type.'),
            ('• Crew: adds six tabs: the parts crews can share (their trains run alike, so one set of crew diagrams '
             'covers them); what splits a crew diagram (trains retimed at relief points, formation, unit type, '
             'next-day working and activity changes); unit starts and finishes (first departure, last arrival, '
             'stabling location); the crew turns that work each train that changes, and those that only prepare it '
             '(marked prep), attach to it or assist with it; crew rules after the change (connections and breaks a '
             'retiming cuts, a train that no '
             'longer calls where the crew leaves it, a sign-on or sign-off that moves; diagram length and break '
             'windows are not checked); and route knowledge (trains sent somewhere new, with the depots whose turns '
             'work them and work no other train through those locations). The last three need the crew prints read '
             'under Settings > Crew rules > Read crew prints...'),
            ("• Crew also adds Crew turn splits: every crew turn in the timetable's dates printed as more than one "
             "version, split by days, dates or both. Each version's crew work is compared with the first version's: "
             'the sign on and off, the trains worked with where and when they are joined and left, breaks, reliefs, '
             'route codes, hours, miles, notes, and the link and grade. Line day codes, unit types and unit diagram '
             'numbers do not count.'),
            ('Versions with the same letter have the same crew work, and The split says whether the split changes '
             'the crew work at all. Could be one version gives the days and dates a merged version would show: '
             'weekday versions of the same weeks, or versions of the same days whose dates meet. Notes not on this '
             'version lists the notes another version of the turn has. It needs the crew prints read under Settings '
             '> Crew rules > Read crew prints....'),
            ('• More tabs to add: Stations and platforms (for each part and station, the trains whose call there is '
             'added, removed or retimed, or whose platform changes, busiest first); Stock and stabling '
             '(diagram-days by unit type, where diagrams stable overnight and their activities, against the main '
             "part, only what changes); Calendar (every date of the timetable in its part's colour, a row for each "
             'week, with a key); Service groups (for each part and group, the trains added, removed, retimed, with '
             'another formation or changed in other ways). With no date splits in the XML there is nothing to put on '
             "these tabs, so they are left out: the run says so, and the report's Summary has a Tabs left out row."),
        ]),
        ('Merge check', [
            ('On Stock Tools, choose Check unit diagrams and trains for possible merges under Checks, with an Attune '
             'XML of the whole week (no TRENT print is needed), and press Check for merges. '
             'Attune holds a Monday to Friday diagram as up to five day versions (MO, TO, WO, ThO, FO); the check '
             'finds where days could be one. Saturday and Sunday are never merged, LTP is compared '
             'with LTP and STP with STP, and versions only within the same dates. Under Options, Day groups chooses '
             'neighbouring days only (SX, MTWO, TWThO...) or any days (MWFO, TThO...), and Operators whose diagrams '
             'are checked (the same Operators as the date splits report).'),
            ('• Diagram merges: day versions of a diagram that could be one, with How alike in words: Identical (every '
             'train, time, stop, activity, formation and note; the same next-day number each day counts as the same), '
             "Identical once its trains are merged, Attached unit's number only, Next-day number only, or any of these "
             'after renumbering. Numbers that differ gives each number and its days.'),
            ('• A next-day number that differs stops a merge until it is the same. Those are on Diagram merges and '
             'Nearly the same, and last in the Steps. The next-day diagrams start alike means the same train, unit '
             'type, formation and platform.'),
            ("• Where the next day's train differs, the days need a diagram each, even with one next-day number: these "
             'are on Nearly the same, never in the Steps.'),
            ('• Depot to depot: Yes where a diagram starts and ends at a depot (Lovers Walk, Selhurst, Stewarts Lane, '
             'Hornsey, Three Bridges TL Up or Bedford Cauldwell) and has no next-day number: the quickest to merge.'),
            ('• Timetable period: the part of the timetable each runs in: Pre-summer, Summer, Leaf fall and so on, or '
             'Whole timetable. The names you gave in Name the date splits... come first; a part with no name or known '
             'cause shows its dates.'),
            ("• Train merges: versions of a headcode that differ in nothing but their days and Attune's train key "
             '(times, platforms, stops, dates by week and formation), weekdays only. Choose the VPT of the same '
             'plan too, and every other detail of the trains is compared as well: lines, allowances, activities, '
             'timing load, power type and speed.'),
            ('• Nearly the same: versions of a train or diagram on separate weekdays, within the same dates, that '
             'differ in one thing only, with what differs. Apart from those with a next-day number to change, pairs a '
             'merge above puts together are left out.'),
            ('• Crew turn merges: versions of a crew turn the same in everything but their days and dates, from the '
             'crew prints read under Settings > Crew rules > Read crew prints... (none until they are read). A turn '
             'that works a train with a train merge is marked.'),
            ('• Suggested numbering: the numbers that leave the fewest diagrams once merged, then the fewest '
             'renumbered, as Renumber and merge in the Timetable editor gives (with Any days they can differ). A few '
             'weekend versions change too. A number with an STP version keeps it, so the XML of an STP week '
             'gets few.'),
            ('• Steps: the merges in the order to make them in Attune: trains first, then the renumbering, then the '
             'merges as they are after it: the depot to depot diagrams, the other diagrams, those with a next-day '
             'number to change, and the crew turns.'),
            ('Choose the Attune XML after the merges too, and the check also compares the two on every date: every '
             'train and diagram should run the same, only held as fewer versions. Anything that differs is listed '
             'on Check after the merges, by weekday, with its first and last date.'),
            '• To make the merges in the XML itself, press Renumber and merge in the Timetable editor.',
        ]),
    ]),
    ('Platform workings and station lists', [
        ('Check platform workings', [
            ('The platform workings sent to Victoria, London Bridge and Brighton (one workbook per station: a Cover '
             'and a tab for each day, with the Thameslink trains at London Bridge and Brighton) work in the same '
             'tasks as CWNs:'),
            ("• Check platform workings saves a copy with each problem marked on the train's platform cell (a hover "
             'note says why) and a Platform Checks sheet listing them: two trains in a platform at once where they '
             'are not shown sharing it (15F and 15) or dividing; where two share one, the train behind leaving, or '
             'arriving, while the one in front (the F part) stands there; trains too long for the platform (the '
             "TPRs' lengths, else the Sectional Appendix's, the fleet data's unit lengths); and a train "
             "arriving sooner after the last one left than the TPRs' platform re-occupation margin for that platform, "
             "else 3 minutes."),
            ("A train from a berth stands there from 03:00, one berthed until the end of the day. A train due "
             "after midnight that leaves after 03:00 is there to the end of its day's tab, and at the start of the "
             "next day's until it leaves. Lengths and margins "
             "come from the TPRs added on the track map (Maps > Add PDFs...). Where the TPRs list a station's "
             "platforms under parts of it (a side, a level or a group of platforms), all of them count, and each "
             "part's margins are for its own platforms. TPRs added before the app read margins have to be "
             "added once more: the run says so, and names the stations. A platform the TPRs give no length for takes "
             "the one in the Sectional Appendix you have added there (Maps > Add Sectional Appendix PDFs...), measured "
             "ramp to ramp. The "
             'Platform Checks sheet says which platforms had their length from which, and names any with '
             'no length at all.'),
        ]),
        ('Add berthing arrangements', [
            ('• Add berthing arrangements to platform workings makes the Berthing Arrangements section under each '
             'day, which the CWN export does not make. Choose the workings (and, optionally, the Attune XML); a '
             'copy is saved as ... (berthing added).xlsx, and the file itself is not touched. Notes on each cell '
             "(Show unit numbers, Show trains in and out) put a note on each platform's line: each train berthed "
             'there, its units and diagrams and the train they leave on (In on 1A91 at 00.41: 4 387 BI56 – out on '
             '1W92 at 05.05 TO).'),
            ('• Platforms: every unit that berths at a platform (the Berth BI151 05.50TO (3) lines) is added up by '
             'platform and by the train it works next, e.g. 12 377 for 05 50 TO. Platforms 15 and 15F are one '
             "platform; longest wait first. The next day's tab is checked: the train must leave that platform from "
             'Berth (if the berthed unit leaves as the rear portion it reads for RP 06 20 TO), and a unit berthed '
             'for more than a night is added from the tab it leaves on. Anything that does not match is in Details '
             'as CHECK.'),
            ('• Sidings (Victoria and Battersea Pier carriage sidings, Brighton Wall Siding): units stand there '
             'from when they arrive until a train takes them out, carried across the days of the week; each is '
             'matched to the first train that leaves the siding (8 377 for 05+28 TO), looking on to the days after '
             'if none leaves the next day. The working does not say which road (No 1 / No 2, Rec / 2) a unit is on: '
             'give the Attune XML and the road comes from it; without one, groups are put on the roads in order: '
             'the result is amber, Details says check the road, and each cell where a road was guessed is filled '
             'amber with a note naming the unit.'),
            ('• Wording follows each station: Victoria writes Sunday as SUN, London Bridge adds TLK to 700s (8 700 '
             'TLK for 09 10 SuO) and joins two lines on a platform with &, Brighton leaves TLK out. Platforms and '
             'sidings with nothing on them say EMPTY.'),
            ('• If a tab already has a hand-made section, it is replaced and every line that differs is in Details '
             '(DIFFERENT: Monday Platform 14: was ..., now ...), so the hand-made lines can be checked.'),
            ('• Other operators (optional): their units berthed at the platforms are in the arrangements too, with '
             'the operator code in place of the unit type (SE for 05 40 TO). Give their Attune XML, VPT, CIF or F3 '
             "print; their trains are added to a copy of the workings in memory (as Add other operators' trains "
             "would add them) and the arrangements made from that, so the workings' own rows are not changed. A "
             "platform the station's layout does not have (e.g. Southeastern's at Victoria) is added at the end. "
             "Include other operators' trains turns them off without emptying the box, which is the app's one list "
             "of other operators' files."),
        ]),
        ("Add other operators' trains", [
            ("Choose Add other operators' trains to a CWN or platform workings under Task. It saves a copy (... "
             "(other operators added).xlsx) with other operators' trains added from their Attune XML, VPT, Network "
             'Rail CIF or Attune F3 print files (Other operators: use Browse... to add several, or drop them on the '
             "box; it is the app's one list of other operators' files). The existing rows keep their text and "
             'formatting; the new rows go in among them in time order, in grey italics:'),
            ("• Which station: each tab's station comes from its name or the title above its headings (Victoria, "
             'London Victoria, BRGHTN), matched to the location names in the files. A tab whose station is not '
             'found is left as it is and says so.'),
            ('• Each train leaving the station gets a row: headcode, time (public times for passenger trains, HH+MM '
             'working times for empty stock), platform, destination, and the operator code as the stock (and in '
             'Op). Where it came from: the same train if it runs through; else the train that ended there and '
             'formed it (the last one to arrive before it, from the same platform where both say: these files have '
             'no unit diagrams); or Berth if that train arrived the day before.'),
            '• A train ending there overnight gets a berth row naming the train it forms next: Berth 1T05 05.40TO.',
            ("• Days: on platform workings, each day tab gets that day's trains; on a CWN each train has its days "
             'in the DAYS column (SO, MX, MTWThFO).'),
            ('• Running it again adds nothing twice (a train already there with the same headcode and time is '
             'skipped).'),
        ]),
        ('The STP macro workbook', [
            ('• Create the STP macro workbook: makes the macro workbook for STP planners, who do not have the app, '
             'in your output folder. Copy it to the shared drive. Planners open it from there (choosing Enable '
             'content if Excel asks), choose their files on its STP macros sheet and press a button: Compare two '
             'CWNs or platform workings, Add berthing to platform workings, Find missing activities, Check the '
             'berthing chart, Check platform workings or Check RSIDs.'),
            ("Each saves a new copy beside their file, with the same findings as this app's own task, and never "
             "changes their file. The exception is a platform length from the Sectional Appendix, which stays on this "
             "PC, so Check platform workings here can list a train too long that the macro does not. It carries "
             "this PC's lists the macros need (the TPRs' platform lengths and "
             "re-occupation margins, the fleet, the berthing chart's berths and facilities), as they are on the day "
             "it is made. If the run says the re-occupation margins are missing, add those TPRs again and make the "
             "workbook again. Its Trial sheet's Run the trial says whether the macros run on that PC."),
            ("The workbook is made with the PC's own Excel, which needs Trust access to the VBA project object "
             'model ticked (File > Options > Trust Centre > Trust Centre Settings > Macro Settings); the planners '
             'who use it do not need that. Make it again after an update to get the latest macros.'),
            ('• The Check RSIDs button, on the same sheet, checks a VPT or an RSID list as Check every passenger '
             "train's RSID does (Timing Tools)."),
            ("• On a slower laptop, or with 32-bit Excel: close other workbooks first. Excel's status bar shows the "
             "step a run is on and how far it has got. A run that stops says which step it was on and what to do, "
             "and the Trial sheet's Last run keeps the time each step took."),
        ]),
        ('Station working book', [
            ('Choose Create a station working book from an Attune XML (TRACS-RS layout) then the Attune XML (in the '
             'Input box, or drop it there; an Attune XML with the unit diagrams is preferred, a VPT export also '
             'works but gives no stock or inward workings, and the book then has every train in it, whichever '
             'operator is chosen), the station, and optionally:'),
            '• Platforms, e.g. 10-15 for the London Bridge low level book, or 1, 2, 4A.',
            ('• Operator: TLGN (Thameslink and Great Northern), SNGX (Southern and Gatwick Express) or All GTR. It '
             "decides which of GTR's trains the book has and its page header, file name and sheet names (e.g. "
             'GTR(SNGX) Dec26 Station Working Book – Brighton (Southern and Gatwick Express services only)). Each '
             "train's operator comes from the depot of the unit diagrams that work it (SNGX: BI, SU, SL; TLGN: HE, "
             "TB). Trains worked by neither operator's diagrams are only in an All GTR book; the run's messages "
             "list any left out, and say how many trains there are the other operator's (an SNGX XML read for a "
             'TLGN book, say).'),
            ('• Timetable name for the page header and file name, e.g. Dec23 (filled in from the XML), and the '
             "Services line for the header (left blank, the operator's own, shown greyed in the box, e.g. "
             'Thameslink and Great Northern services only).'),
            ('• Sheet name, e.g. London Bridge LL (default: the station and the operator in brackets, e.g. London '
             'Kings Cross (TLGN)), and which sheets: SX, SO, Su.'),
            ('• Other operators (optional): one or more files from other operators: an Attune XML (preferred: it '
             'has the unit diagrams, so it gives the stock), an Attune VPT export (.vpt), a Network Rail CIF '
             'schedule file (.cif, as TPS exports them) or an Attune Single Train Report (F3) print (PDF or Word). '
             'A VPT, CIF or print has no unit diagrams, so its trains show working times and a blank stock; a print '
             "names each train's own operator (e.g. SN from Greater Thameslink Railway (Southern))."),
            ('Drop .vpt files (or prints, while Create a station working book is chosen) to add them. Their trains '
             'calling at the station are merged into the book, each marked with its operator under the stock (e.g. '
             '[XC]); a train or diagram ID the book already has is renamed ID/OPERATOR. The files must cover the '
             "same dates. The box shows the one list of other operators' files the app keeps for every tool that "
             'takes them (see Choosing and dropping files, under Getting started).'),
            ('• Operators shown: tick which of the operators found in those files are shown (all by default; one '
             'ticked off stays off for files added later). Add... adds files to the list and Remove takes off the '
             'ones picked.'),
            ('• Notes on each train (option): hover over a train in Excel to see its unit diagrams and units (Unit '
             'numbers: BI8 (377/4) + BI9 (377/4)) and the train each unit works next (Next trains: BI8 next: 1A55 '
             '07:10 to Brighton).'),
            ('• Several stations at once: pick a station (and any platforms) and press Add to list; each one goes '
             'into Stations to make (Remove takes off the ones picked, Clear empties it). Each station gets its own '
             'book (named after the station), made on several CPU cores at once; a station that cannot be found is '
             'reported and the others are still made. With the list empty, one book is made for the station chosen.'),
        ]),
        ('Station working book: what changed since an earlier timetable', [
            ('Tick Mark the changes since an earlier timetable, under the Attune XML, and choose the Earlier XML. The '
             'book is made as before, with two additions:'),
            ("• In the book, what changed is bold in a darker shade of the highlight colour: a time, a platform, the "
             'stock, a calling point. Every word of a new train is marked.'),
            ('• A Changes tab at the end lists each train that changed, was added or was removed, on which days, and '
             'what changed. A train taken out of the timetable shows only here, as the book has no row for it.'),
            ("The earlier book is worked out with the same station, platforms, operator and sheets. A train that has "
             'moved off the platforms chosen is listed with the platform it leaves from now, and a renumbered train '
             'at the same times is one train, not one removed and one added.'),
            ('Only what the book shows is compared, so a change to working times alone is not marked on a passenger '
             "train. Other operators' trains are not compared."),
            ('On a day when one of the XMLs has no unit diagrams, stock, inward workings and dividing trains are not '
             'compared, and on a day when one has no trains at all nothing is. The run and the Changes tab say so. '
             'Export both XMLs with every day and its diagrams.'),
            ('Several stations at once are each compared. Two VPTs can be compared too, but not a VPT with an XML.'),
        ]),
        ('Station working book: what each column shows', [
            ('The book has the TRACS-RS layout: one row per train leaving the station, in departure order by stock '
             "day (as in the CWN): each day starts with the first train of that day's unit diagrams, and a train "
             "worked after midnight by the previous day's diagram is at the end of that previous day, not the start "
             'of the next. Trains with no unit diagram stay on the day they run. It uses Calibri 13, the blue '
             'heading row repeated on each page, row heights fitted to the text, the page header and page/pages '
             'footer:'),
            'Column – What it shows',
            ('Train ID / Origin Time / Station of Origin / Arrival Time – The train or trains the units arrive on '
             '(in their order in the departing train, front first), Berth when a unit starts the day in the '
             'platform, and RP / FP when the departing train is the rear / front portion of a train that divides '
             'here. For a train calling here, its own origin and arrival.'),
            'Train ID (Stock) – The departing headcode and one line per unit, front first, e.g. (387/1)',
            'Origin Time, Origin, Destination – Of the departing train',
            'Departure Time (Platform) – e.g. 05 02 (9)',
            ('Calling points – Every later passenger stop with its public arrival time, the destination in '
             'capitals; Empty to ... for empty stock; The train divides at Purley / The front 5 coaches call at: '
             '... / The rear 5 coaches call at: ...; and Runs Monday and Friday only (etc.) where a row is not the '
             'same on every day of the sheet.'),
            ('Passenger trains (classes 1, 2 and 9) show public times as HH MM; other trains show working times as '
             'HH+MM.'),
            ('The best input data. One Attune diagram XML export of the timetable, including the unit diagrams for '
             'every day the book covers (Monday to Sunday for SX, SO and Su sheets). It holds everything the book '
             "needs: every train's times, public times, platforms and stops, and the unit diagrams: which units "
             'work each train (front to rear), the train each unit arrives on, where trains attach and divide, and '
             "where units stable. Export it from the same plan as the book, with all operators' trains you want "
             'shown (e.g. EMR at Bedford).'),
            ("The app warns if a day's unit diagrams are missing (the stock and inward workings are blank on those "
             'days). Seats and coach counts (for the front 5 coaches) come from the fleet data. Locations are named '
             'as in the XML; TRACS-RS uses its own location names (e.g. Selhurst TRSMD where Attune has Selhurst '
             'T&R.S.M.D, and sometimes a TIPLOC such as STWTBS), so names can differ slightly from older books.'),
        ]),
        ('List the trains at chosen locations', [
            ('• What it shows: every train that calls, stops or passes at each location you name, on one date or '
             'over a range of dates, each location on its own tab: its times there (working and public), the '
             'planned dwell, platform, line (from a VPT), operator, unit types and whether the LTP or an STP '
             'version runs. A By Location tab counts them. On Stock Tools, under Station books and train lists.'),
            ("• Inputs: the timetable's files (its Attune XML with any STP XMLs, and other operators' VPTs, CIF "
             'files or F3 prints), the locations separated by semicolons (names as the XML names them, TIPLOCs or '
             'three-letter codes, so London Bridge finds both its high and low level), and the first date. Give a '
             'last date for a range, with the days of the week to include.'),
            ('• Which trains run on a date: an STP version replaces the LTP one on its own dates, as Attune runs '
             'them, so several STP XMLs can be given together. If a date falls outside the files, a warning says '
             'so: add the timetable that covers it.'),
            ('• Show: passenger calls, other stops (set-down only, operational stops, the start and end of empty '
             'trains), passing trains, and empty stock (any train that is not a passenger train). Operators '
             '(option): SNGX, TLGN or Other; none chosen: all of them. These choices are under Options.'),
            ("• Compare (one date only): give a date to compare with, another timetable's files, or both. Each "
             'train is paired with the same headcode on the other side, nearest in time, and marked Same, Changed '
             '(with what changed: times, dwell, platform, line, route, stock), Added or Removed; Dwell change is '
             'the new less the old.'),
            ('• Real dwells (option): for dates that have run, the median and longest time each passenger call '
             'really stood, and the days recorded, from Live records, HSP or both. Useful for setting dwells in the '
             'next timetable.'),
        ]),
    ]),
    ('Berthing charts', [
        ('Create a berthing chart', [
            ('• Create a berthing chart from an Attune XML: where every unit berths each night at the outberth '
             "platforms and sidings. Choose the Attune XML (an export with every day's unit diagrams)."),
            ("• Layout: The chart is laid out in the app's built-in layout (taken from the SNGX Dec 26 Proof 2 "
             "chart, with each sheet's siding locations, capacities and notes); or choose an earlier chart under "
             'Layout from chart (optional) to follow that one instead. Its sheets, berths, capacities and notes are '
             'kept, the units come from the XML, and the old formulas, counting rows (Start1 ... Finish1) and '
             'damaged formatting are left out.'),
            ("• Issue on cover: (e.g. Proof 1) goes on the cover with the XML's dates. A new chart starts without "
             'highlights.'),
            ('• The cover: the title is the timetable the XML is for, from its start date (December 2026 Berthing '
             'Chart, May 2027 Berthing Chart), and the line under it is the issue: pick Proof 1 ... Proof 6 or '
             "Final from Issue on cover, type your own, or leave it blank for none (the built-in layout's own Proof "
             "2 is never copied onto a new chart). Add a round of changes keeps the chart's issue unless you choose "
             'another.'),
            ('• Chart for: SNGX or TLGN. SNGX uses the built-in layout (or a chart you choose). TLGN has no '
             'built-in layout: the chart gets a sheet for every location Thameslink / Great Northern units berth '
             'overnight in the XML, except depots (as the depot list and depot names say), with a berth for each '
             'platform or siding road the XML uses there, only TLGN units on it (the TLGN types in the fleet data), '
             'and a TLGN cover listing its own unit types.'),
            ('• Other operators (optional): their Attune XML, VPT, Network Rail CIF or Attune F3 print files (use '
             'Browse... to add several). Their units are put on the chart in grey wherever they berth at a location '
             "the chart has. An Attune XML with unit diagrams and next-day workings is followed like the chart's "
             'own XML (with its unit types).'),
            ('Any other file is matched by location: a train ending at a location forms the next train starting there '
             '(from the same platform or road where both say), and a pair that runs into another day is a stay; '
             'with no unit type known, the headcodes are shown in its place (1X50 2300 ... 1X51 0600). A round of '
             "changes uses the same files on both sides, so only the chart's own trains are compared."),
            ("Include other operators' trains turns them off without emptying the box, which is the app's one list "
             "of other operators' files."),
            ("• STP charts: attach the STP XML as well. Each day's STP diagrams replace the LTP ones, and STP "
             'trains are shown in bold on a lavender fill.'),
            ('• Units of maintenance diagrams: Units of MAINT diagrams (maintenance moves) are left off the chart '
             'unless Show MAINT units is ticked.'),
            ("Rows for each berth sets how tall each box is: As built keeps the layout's rows; To each berth's "
             'capacity gives a row for each 4 cars it holds (12 cars, 3 rows; 13 to 16 cars, 4), and To the units '
             'shown only the rows its units need. A box is never shorter than its units. A note with no room left '
             "goes in a hover note on the berth's name, which ends (note)."),
        ]),
        ('What the chart shows and how to read it', [
            ("Each row is one unit's stay: its arrival in the night's FINISH column and its departure in the next "
             'START column (02+02 an empty move, 0500 a passenger train), Berth on any day it stays put, and RP '
             'when it leaves as the rear portion of another train, attached to by a unit that moved onto it that '
             'day.'),
            ('Coupled units sit on consecutive rows in brackets, front first, with the time on the first row, both '
             'as they come in and as they leave (where units come in on one train and leave on others, the rows '
             "keep each train's units together wherever that can be done); the latest arrival is at the top. 387/2 "
             '(Gatwick Express) are in red, 387/3 (Southern) in green, and Thameslink 700s end TLK.'),
            ("• Depot sheets: The depot sheet (Lovers Walk) lists each unit type's arrivals and departures in time "
             'order.'),
            ('• Layout: the siding names and capacities are shaded light blue as on the original charts, and notes '
             'about the sidings (NO ATTACH /DETACH Allowed, CE, 4 car MAX) are in red bold; long notes get a '
             "full-width row under their siding location. Every berth's box on a sheet is the same height (enough "
             'for the fullest berth on that sheet) and every day column the same width, whether or not stock is '
             "there. A darker line separates the nights and a thin one each night's FINISH and START, and a dark "
             "blue line separates the siding locations on a sheet (e.g. Brighton's platforms and Wall Sidings; "
             "Three Bridges' Back Road, Up Horsham Siding, Up Siding North and Tilgate Sidings)."),
            ("• The chart shows the plan as Attune has it, even where it does not work: each unit's next diagram is "
             "the one Attune's next-working notes name (of two for the same day, the one that starts where the unit "
             'berths). See Next workings on the chart for what the app checks.'),
        ]),
        ('Next workings on the chart', [
            "Each unit's next working is the one Attune gives, and the app checks that it can work.",
            ('• What is checked: that the unit is on the platform or road the train leaves from, at the end it '
             'leaves by, in the right place in the formation and of the right type. Two units of one type that '
             "leave in each other's places are not flagged when their diagrams do the same work all day (the same "
             'trains, end and activities, so they stay coupled): the train is the same whichever unit works which.'),
            ('A unit whose next working does not work at the berth is filled light orange and listed in the Notes '
             "sheet with why, and the run's message says how many. A tab with such a unit, or with a broken "
             'berthing rule, is red (the Notes list these tabs); the colour is worked out each time, so once the '
             'plan is put right the next chart shows the tab in its usual colour (a missing activity does not make '
             'a tab red).'),
            ('A unit that Attune has leaving from another road than it berthed on is shown arriving on its own road '
             "and leaving from the other. A departure no unit is linked into (no diagram's next-working note leads "
             'to it, such as a spare unit with no arrival) is shown on the road it leaves from, with Berth for any '
             'days it stands there first, and listed in the Notes; where a unit came in on that road with no next '
             "working, it goes on that unit's row, so the chart shows no gap."),
            ('One that leaves coupled to units that are on the chart goes next to them. One a unit of its type '
             'stabled at the same location can form (it came in up to three nights before and its diagram ends there '
             'with Stabld, no next working) is shown the same way but not filled, and listed apart in the Notes '
             'under Departures formed by a unit stabled there.'),
            ('A departure on the day after one the XML has no diagrams for (an export of part of the week) is shown '
             'the same way, but not filled or listed: no unit could be linked into it. So is one that another date '
             'version of a diagram forms (a date split: a chart of the standard week shows one version of each), '
             'and its hover note names that diagram and its dates. Two split diagrams whose dates never meet may '
             'both form the same diagram. A unit standing there all day shows Berth in each cell, without brackets: '
             'it is berthed, not part of the train that came in. All of these are filled light orange. An earlier '
             "round's highlight goes over the orange."),
        ]),
        ('Locations on the chart', [
            ('• Locations on this chart...: untick a sheet to leave it off the chart, or press Find berthing '
             'locations in the XML to list every location units berth overnight, with how many stays, and tick one to '
             'add it (a TLGN chart lists them all ticked, depots unticked). The search box finds one in a long list. '
             'A location can also be typed by name or '
             'TIPLOC. An added location gets its own sheet, laid out from the XML like a TLGN sheet, with a TIPLOC '
             'line at the top so later rounds of changes find it again. The choice is kept for each of SNGX and '
             'TLGN; the line under the button says how many are left out and added.'),
        ]),
        ('Unit counts and the front page', [
            ('• Show unit counts for each siding location (option): under each siding location, the number of units '
             "of each type (e.g. 4 377, 4 387, 12 700) every night's FINISH and START, and a Cars row against the "
             "location's capacity, filled red where there are more cars than it holds."),
            ("• Add a front page with each location's counts (option): a Summary sheet after the cover with a row "
             'for every siding location (each group of sidings or platforms on a sheet gets its own row, e.g. '
             'Streatham Shed and Streatham Down Sidings) and, for each day, Out (units leaving in the morning), In '
             '(units arriving at night), Stabled (units there all day without moving; In plus Stabled is every unit '
             'there that night) and Full (sidings and platforms over their capacity that night). Each name links to '
             'its place on the chart.'),
            ("In is red when the location's cars are more than all its sidings and platforms hold, Full is red when "
             'one of them is over (its cells are red on its own sheet too), and Out is amber when the number of '
             'units there in the morning is not the number there the night before (a unit appears or vanishes, e.g. '
             'one with no next working in the XML). A siding whose capacity is a note, not a number, is not checked.'),
            ('Saturday is read from the pair of columns at the end of the week, where every Saturday departure is '
             "shown. Below it, each unit type's units on the chart each night against its diagrams in the XML (the "
             'most it has on any day of the week), red where the chart has more. The counts are Excel formulas over '
             'hidden columns of the location sheets, so they change as you change the chart in Excel.'),
            ("Units are counted from their type, e.g. 4 377 or (4 377); a cell you add outside a berth's rows, or a "
             'type written without its space (12700), is not counted.'),
        ]),
        ('Location notes', [
            ("• Location notes: Show location notes on the chart (on by default) puts each location's notes on the "
             'chart; untick it to leave every note off.'),
            ('Settings > Berthing notes (or Berthing notes... on the page) changes them for a timetable: choose the '
             'timetable (the current one and the next five, e.g. May 26, Dec 26, May 27 ...) and the location '
             '(every berth of the built-in layout), then edit the note beside its name (shown where the berth has '
             'no capacity) and its notes, one per line (A | B for the two columns; a long note goes across the day '
             'columns).'),
            ("Remove notes leaves that berth without notes for the timetable, Back to built-in uses the layout's "
             'own again and Copy from earlier timetable starts from the timetable before. Every chart made for '
             "that timetable (from the XML's start date) uses them; a berth not changed keeps its notes. They are "
             'kept in berth_notes.json in the settings folder.'),
        ]),
        ('Notes on each cell and the colour key', [
            ("• Notes on each cell (options, for a new chart or a round): hover over a unit's cell in Excel to see "
             'its unit numbers and the diagram it works next (Show unit numbers: BI8 + BI12, then Next day BI20; '
             "where the berths give another diagram than Attune's notes, both are named; the cell of the train out "
             'names the units on that train and the diagram it came in on, Previous day BI8), its activities where '
             'it stands (Show activities: CET 22:40, WASH; STABLD is left out) and the trains it comes in and '
             'leaves on, from where the train in starts to where the train out ends (Show trains in and out: 1A23 '
             'Brighton in 22:28 → 2B05 London Victoria out 05:42; a train that divides names where each unit goes).'),
            ('A cell filled light orange also says why. Where a date split gives the same unit another diagram '
             'number on some dates, with nothing else the chart shows changed, the unit is shown once and Show unit '
             'numbers lists each number with its dates (BI125: 18/05/27 to 13/07/27 and 31/08/27 to 07/12/27, then '
             'BI214: 20/07/27 to 24/08/27).'),
            ('• Add a colour key to each sheet (option, for a new chart, a round or a comparison): beside each '
             "sheet's grid, a key to the colours used on that sheet only: unit types' text colours, STP trains, "
             'units not as planned at the berth, missing activities, rules broken, each date split part and each '
             "round's changes. After a round, a highlight the chart already had keeps the words of the chart's own key "
             '(Missing activity: Stabled, Changed in Proof 2); one that key called Changed in this round becomes '
             'Changed in an earlier round, and one it does not name is Marked before this round.'),
            ("• Highlight only what changed (option, for a round, a comparison or a date split's marks): in place "
             'of filling the whole cell, only the words that changed are marked, in bold in a darker shade of the '
             'highlight colour (02+10 in 4 387 02+10). The marks are read back from the chart, so a later round '
             'keeps them. Fills that say what a cell is (STP, a next-day working that does not work, missing '
             'activities, rules broken) stay fills.'),
        ]),
        ('Tabs for each date split', [
            ('• Split tabs by date where the diagrams differ (option): a timetable with date splits (diagrams that '
             'run only between some dates, as Attune exports them) gets, for each sheet that differs between the '
             "parts, its base tab first (the part most of the timetable runs in, under the location's own name), "
             'then a tab for each part that shows it differently, named with its dates (Brighton 16.07-31.08) or '
             'the name you give it.'),
            ('A part that shows the sheet as the base timetable does (a return to it after the summer, say) has no '
             'tab of its own: its dates are listed on the base tab. Parts that show the sheet alike share one tab, '
             'which lists all their dates. Each part is shown for its first whole week, from a Friday night to the '
             "next Saturday morning, so the first and last columns are that part's too; the tab says which week (a "
             'part shorter than that says so).'),
            ("A part's own tabs are in its colour, as on the Calendar (a colour none of the layout's tabs uses); "
             "the base tab keeps the layout's. A part's tab whose trains, times and roads are the same as the base "
             "tab's, and which differs only in the order of its units or their next-day workings, says that the "
             'split may only be due to an error in the plan (the Notes list these tabs too).'),
            ('Every tab lists every unit berthed there: a diagram with no version of its own in a part (one that '
             'ends before it, say) is shown as the nearest part has it. A sheet is split only where something the '
             'chart shows differs: an arrival or departure time, the siding, road or platform, the formation or the '
             "unit type. A change it does not show (a headcode, a diagram number, Attune's notes, the STP marking) "
             'leaves one tab.'),
            ('On a chart of the standard week, units listed on a train in date splits that never run together '
             '(BI125 on most dates, BI214 in the summer) count as one unit, never as extra units in the sidings.'),
            'Without the option, a timetable with date splits is shown as one chart and the run says so.',
            ("• Without Split tabs by date, a timetable with date splits is shown as its main part: the main part's "
             "version of each diagram, and another part's only for a diagram the main part does not have. Add a "
             "round of changes, the berthing added to platform workings and other operators' trains take the "
             'timetable the same way.'),
            ('• Save each date split as its own file (option): a chart or next-day list for each part the run '
             "shows, each named with the part's name or dates ([name] – 16.09-11.12.xlsx) and showing the diagrams "
             'that run then.'),
            ('• Add a calendar of the date splits (option, for a chart with Split tabs by date): a Calendar tab '
             "after the cover, every date of the timetable filled in its part's colour, with a key. The dates of a "
             'short week left out have no colour, and the key says which they are.'),
            ("• Highlight what each date split changes (option, with Split tabs by date): on each part's tabs, the "
             "cells that differ from the main part's are filled in the part's colour, chosen beside its name under "
             "Name the date splits... (each part has one of the app's colours until you choose). Include changes "
             'the chart does not show also gives a tab, and the fill, to units whose diagram changed in the part '
             'though the chart shows it the same (a new headcode, say).'),
        ]),
        ('Short weeks, staggered changes and small splits', [
            ('A chart, a next-day list and a split CWN show only the longer parts of a timetable. Check the date '
             'splits (CWNs) gives the full rules; in short:'),
            ('• Left out: a part of a week or less, such as the crossover week at the start or end of an export, or '
             'a Christmas week.'),
            ('• Taken into the part beside it: a staggered change of two weeks or less, and a small split of two '
             'weeks or less in which 1 diagram in 20 or fewer changes. The part shows its own diagrams over those '
             'dates.'),
            '• To keep them: tick Show short weeks and small splits. The main part stays the same either way.',
            ('• What was done: the run says which parts were left out or taken in, and Details lists them as Note: '
             'lines.'),
        ]),
        ('Units missing an activity', [
            ('• Highlight units missing an activity (option): a unit whose diagram is missing an activity it could '
             "or should have is filled in that kind's colour (Activity colours... chooses them) and listed in the "
             'Notes.'),
            '• Stabled: a diagram ends with no STABLD, wherever it ends.',
            ('• Attach and detach: its formation grows or shrinks, in the day or overnight at the berth, with no '
             "ATTACH (or ATTTT) or DETACH (or DETTT) in any of the formation's diagrams, the units that join or "
             'leave it included (an ATTACH the joining unit records where it comes in counts). MAINT diagrams are '
             'not checked.'),
            ('• CET: it berths overnight on a road where units get a CET, no further from the end it leaves by than '
             'the furthest that does (how far the CET point reaches is learned from the XML), with none of its own.'),
            ('• CET and wash: another version of the same stand (the same diagram on other days or dates, or the '
             'same train in another diagram) has it, and this one stands at the same location and road at least as '
             'long.'),
            ("• Where they are looked for: Where the berthing rules (the chart's own CET notes, the TPRs and the "
             "rule book added under Berthing rules...) name a location's CET roads, CET is looked for on those roads "
             'only, and a wash only at locations with a carriage washer.'),
            ('• Shunts with a wash: Where the rule book gives the time a shunt into the sidings takes with a wash '
             '(its Shunt Moves), each shunt is checked against it: Wash (the time, but no WASH), Wash without the '
             "time (WASH, but not the time) and Wash could fit (not the time, but the unit's own wait and the other "
             'trains through the same sidings leave room for it), each in its own colour. Moves through a washer '
             'shown as its own stop count as one shunt.'),
            ('• Where they are marked: A cell is filled only for a problem at its own berth: one elsewhere in the '
             "diagram's day is listed in the Notes."),
            ('• Major depots: Assume units at the major depots get a wash and CET (off unless ticked) lists no CET '
             'or wash problem at Lovers Walk, Selhurst, Stewarts Lane, Hornsey, Three Bridges TL Up Depot or '
             'Bedford Cauldwell, and the Notes say so.'),
        ]),
        ('Units that break a berthing rule', [
            ('• Highlight units that break a berthing rule (option): each unit that attaches or detaches where that '
             'is not allowed (an ATTACH or DETACH planned there, or a formation that changes overnight at the '
             'berth), is on a road holding more cars at one time that night than it takes (or any, where stabling '
             'is not allowed; a unit that leaves before another comes is not counted with it), is on a road another '
             "road's cars block that night, or is a 12-car Class 700 where one must not be planned, is filled in "
             "that kind's colour and listed in the Notes."),
            ("The rules are the berthing chart's own capacities and notes (NO ATTACH, blocking notes), and those of "
             'each TPR (PDF) or station-by-station rule book (Word) added under Berthing rules..., which also '
             'chooses the colours. The files are read when the chart is made and never kept in the app; a location or '
             'road the XML does not use is left out. Where two sources give a road different capacities, the '
             "smaller is used; berths of one sheet the XML cannot tell apart (Preston Park's two sidings) hold "
             'their capacities together.'),
            ("Without berthing rules (or with Over capacity's colour off) a new chart's Notes still list each berth "
             'with more cars at once than its capacity: Hove Yard, Siding 3: holds 12 cars, has 20 on Monday to '
             'Sunday nights.'),
            ("A capacity of two formations, such as Horsham No 2 Carriage's 8/4, with a note that the berth is "
             'reached through another: any other formation is not over capacity, but blocks that berth (Down Siding '
             'South) on the nights it is used.'),
            ('• Crew compendium rules: once a crew diagram compendium has been read (Settings > Crew rules), the '
             'berthing rules check uses it too. A unit of a class the compendium does not allow on a running line '
             'it berths on is a rule broken (Class not allowed to berth here); units at full berth locations, units '
             'at a depot whose staff prep them and units in sidings signed by association are marked as notes from '
             'the compendium, listed on the Berthing rules sheet. Without a compendium nothing changes.'),
        ]),
        ('Create a blank chart', [
            ('• Create a blank berthing chart: a chart with no units, to fill in by hand. SNGX has every sheet, '
             'berth, capacity and note of the built-in layout (or of a chart chosen under Layout from chart) and '
             'the cover with all its notes; TLGN has a sheet for every location TLGN units berth overnight in an '
             'Attune XML if you choose one (not depots), or with no XML only the locations you add.'),
            ('Locations on this chart... leaves sheets off and adds any location by name or TIPLOC (found in the '
             "XML, else in the app's location list); an added location's berths come from the XML, else from the "
             'berth list (Settings > Berthing locations), else one berth with no road given.'),
            ("The cover's title and dates come from the XML; with no XML, type the timetable under Timetable on "
             'cover (May 2027 gives May 2027 Berthing Chart) and, if you like, the first and last dates under Dates '
             "on cover (17/05/2027 to 11/12/2027); the built-in chart's own issue and dates are left off. Saved as "
             'Blank Berthing Chart <timetable> <issue>.xlsx (TLGN Blank Berthing Chart ... for TLGN).'),
        ]),
        ('Create a chart for chosen dates', [
            ('• Create a berthing chart for chosen dates: the chart over real dates in place of the standard week, '
             'from one night up to a whole timetable, with each date over its FINISH and START columns (FRI 04/06 '
             'FINISH, SAT 05/06 START...).'),
            ('Choose every Attune XML of the timetables that run then: the LTP XML and its STP XMLs (each STP runs '
             "only on its own dates, in place of the LTP working), and across a timetable change both timetables' "
             "files, so the earlier timetable's working on the last night ties to the new one's on the first "
             'morning (where the new timetable forms a later working with its own diagrams, its link is kept and '
             "the old unit shows its last night; a first-morning departure the new timetable's own Saturday would "
             'form is shown, not filled or listed, as the unit that comes in is not known).'),
            ('Type the nights (04/06/2027 to 17/06/2027) and choose the sheets: one for each location across every '
             'night, one for each location and week (Friday night to Saturday morning, as the standard chart), or '
             "both. A week's sheet has the notes typed in its own day columns, and those that go across the whole box. "
             'If the nights run past the dates the XMLs cover, the app says which and asks for the XMLs that '
             'cover them.'),
            ("Missing activities, berthing rules, other operators' trains and the front page work as on the "
             'standard chart: each night is checked with the diagrams of the dates around it, so a fault on one '
             "date is marked and listed for that date alone; other operators' trains are shown on every date of the "
             'weekdays they run; the front page has a column group for each date.'),
            ('• Printing: a location sheet of up to 10 nights prints on one page across. A longer one prints 7 nights '
             'to a page on A3 at 60%, with the siding and capacity columns on every page.'),
        ]),
        ('Next-day diagram numbers', [
            ('• Create next-day diagram numbers from an Attune XML: a workbook listing every unit that ends a '
             'diagram, one row each, by location, night, platform or road and place in the formation: the diagram '
             "it arrives on, the next-day diagram, the train it leaves on, Attune's own number and whether they "
             'agree, and a Check column saying what does not work. Red rows do not work at the berth, amber ones '
             "differ from Attune's notes. Next-day workings from chooses how: The berths works each one out, "
             "Attune's next-working notes checks Attune's own."),
            ("With Split tabs by date, the base timetable's sheet comes first, listing every part whose list is the "
             'same (a return to it after the summer, say), then a sheet for each other part; parts whose lists are '
             'alike share one. A Road ends sheet shows the ends used for each road. An export without every day of '
             'the week cannot work out next-day workings into or across the missing days, and the run says so.'),
            ('An Activities sheet lists every missing STABLD, CET, wash, attach and detach, by the rules above, '
             "each row in its kind's colour. A Berthing rules sheet lists every unit that breaks a berthing rule, "
             'as above (with the TPRs and rule books added under Berthing rules...), and a Rules read sheet every '
             'rule found, where it came from and the platform or road it was matched to, or why not. Side by side '
             'has the same task, unit by unit.'),
            ('• Next-day list, Operators (option): only the units of the operators chosen (SNGX, TLGN, Other), the '
             'next-day workings still worked out with every unit at the berths. None chosen: all of them. Notes on '
             'each cell work on the list too, on its Diagram in column.'),
        ]),
        ('Road ends and unit order', [
            ("• Next-day workings from: Attune's next-working notes (the default) or The berths. With The berths, "
             'the app also works each one out itself from where the units stand: the platform or siding road each '
             'unit berths on, the order units came in (front first, as Attune lists a coupled train) and which end '
             'of each road is closed. A train entering at one end puts its units at that end; a train leaving takes '
             'the units nearest the end it leaves by, front first.'),
            ("A train that turns back at a signal just outside the station (Barnham's platform 1 through signal "
             "BH115) comes in from that signal's side, placed from Network Rail's TPS model; one that turns back "
             "through a yard on its way in or out (Streatham Hill's Up Sidings) gives no end. Where the XML names "
             "no road there is no order to go by: a departure takes the unit Attune's notes name, else one they "
             'send nowhere else.'),
            ("The chart still shows Attune's pairing; where the berths give another diagram, the Notes list both, "
             'unless the two diagrams leave together and do the same work all day.'),
            ('• Road ends...: which end of each platform or siding road is closed, for working out next-day '
             "workings. Each road units berth on in the XML is listed with its guess: from the berthing chart's "
             "notes (LE: closed at the London end, CE: closed at the Country end), else Network Rail's track model "
             '(a buffer stop at one end), else the trains using it (every train comes in and leaves at the same '
             'end), else not known. Choose another under Use to correct it; As guessed takes your choice away '
             'again. Your choices are kept in berth_ends.json in the settings folder and used for every chart and '
             'list.'),
            ('• Unit order: the next-day list also checks the order of the units in every train that leaves a berth '
             'with two or more. Attune lists them front first; the list plays the week out on each road (the order '
             'units came in and the end the train leaves by, across several nights if they stand that long) and '
             "compares the order they stand in with Attune's."),
            ('The Unit order sheet shows each such departure: Same, Reversed or Other (red) or Not confirmed '
             "(grey); its Why says when the units' diagrams do the same work all day, so the chart does not flag "
             'it. An order is only shown as right or wrong when the road is confirmed: its ends set by you under '
             "Road ends..., or given alike by two sources with none saying otherwise (the berthing chart's LE / CE "
             "notes, Network Rail's TPS track model, buffer stops in Network Rail's network model, and the ends the "
             'trains use).'),
            ("A stay the XML gives no platform or road for takes the chart's road where it has only one there; "
             'otherwise it is Not confirmed. Nothing is guessed. Roads to confirm lists every road that would '
             'settle an order, with what each source says and a map link: set it once in Road ends... and it is '
             'kept. Formations to check lists trains whose diagrams give their units in different orders, and units '
             'kept coupled through a turnaround whose order does not swap exactly when the train reverses.'),
        ]),
        ('Add a round of changes', [
            ('• Add a round of changes to a berthing chart: the chart, the original XML it was made from and the '
             'updated XML (for an STP chart, the LTP and STP XMLs separated by ;). The chart is remade from the '
             'updated XML, every cell that differs is filled in the chosen colour, earlier highlights are kept, and '
             "a change report lists each change. The cover's Updates highlighted in ... line follows the colour."),
            ('Choosing the chart sets the Highlight colour to the first one the chart does not use yet (Light green '
             'on a chart with no round), which you can change. Each tab of a chart split by date is remade for its '
             'own dates, and one is added when a change makes some dates differ that shared a tab; a dated chart '
             "keeps its nights. Each berth's box keeps the size the chart was made with, and a tab stays red while a "
             'unit on it still needs checking (berthing rules are only checked when a chart is made, so make a new '
             'one to check them again).'),
            ('• A new date split in the updated XML, or one whose date has moved: when it cuts one of the '
             "chart's own parts in two and the berthing changes, the "
             'later dates get a tab of their own, with only their changes marked, and the '
             'earlier tab, its name and its Runs line are put right (Hove Yard 16.09-11.12 becomes Hove Yard '
             '16.09-15.10). An autumn that now starts on 30/09 in place of 16/09 has a new tab from 30/09, and the '
             'old one keeps 16/09 to 29/09, marked where those dates now run another way. A split that changes '
             'nothing the chart shows adds nothing. When a split has gone, both tabs are kept, marked where they '
             'changed, and a warning says to make a new chart.'),
            ('• Cells a unit has left: when a round or a comparison takes a unit out of a cell, the empty cell is '
             'filled in the colour too, with a note saying what was there (Vacated: was 4 387 02+02, its units and '
             "the train it came in on), and the chart's Notes list each one. Later rounds keep it, in its own "
             'colour, until its unit comes back or another unit takes its place. With Highlight what each date '
             "split changes, a part's tabs do the same in its colour."),
            ('• Charts made before 5.0.33: a chart split by date that had a round before then lost some of its '
             "boxes' sizes and notes. Make it again before adding another round."),
        ]),
        ('Compare two berthing charts', [
            ('• Compare two berthing charts: every unit or time in the newer chart that differs from the older one '
             'is highlighted, with a change report. Spacing slips ((4 387) 00 45), the old L marker and 12700 / 12 '
             "700 are not differences. The compared chart keeps the newer chart's box sizes. A berth the newer chart "
             'does not have cannot be marked on it: the run and the change report name it, and the report lists its '
             "changes. A tab that is red on the newer chart stays red, and the comparison's Notes list it."),
        ]),
        ('Berthing locations and the berth list', [
            ('Berthing locations (Settings > Berthing locations, or Berthing locations... in Stock Tools) are the '
             'sheets and berths each chart starts from, shown as rows of Sheet / Berth / Capacity / TIPLOC / Codes. '
             "SNGX starts from the app's built-in layout; change rows and Save to keep your own (Back to built-in "
             'returns to the built-in one). The charts show the berths in the order of the rows: Insert row adds one '
             'above the row selected, and Move up and Move down move the rows selected. If your saved locations '
             "cannot be read, the page, each run and the chart's Notes say so, and the built-in ones are used until "
             'you restore yours from a backup or save them again.'),
            ('TLGN has no built-in set: press Make from XML..., choose a TLGN Attune XML, and every location TLGN '
             'units berth overnight (not depots) is listed with a berth for each platform or road used, the '
             "locations of one station or siding together on one sheet (a Location each, as on SNGX's charts); add "
             'capacities, rename or remove rows, then Save.'),
            ('From then on every TLGN chart (and blank TLGN chart, even without an XML) uses that set, in the same '
             "layout as SNGX's, and Locations on this chart... leaves some out or adds others for one chart. Until "
             'a TLGN set is saved, each TLGN chart takes its locations from its own XML, as before. Notes for TLGN '
             'locations are edited the same way in Settings > Berthing notes (choose TLGN).'),
            ('Make from XML... and Find berthing locations in the XML (in Locations on this chart...) name each XML '
             'as they read it, with Stop beside them: it ends after that file and changes nothing.'),
            ('Which XML location each berth is comes from the berth list (Open in Excel on the Berthing locations '
             'page): sheet, berth as written on the chart, TIPLOC and the platform or road codes Attune uses (e.g. '
             'Brighton Plat 7 = BRGHTN 7 / 7F, Eastbourne No 3 Siding = EBOUSID S3).'),
        ]),
        ('Which road each unit stands on', [
            ('Each unit is put on the berth whose platform or road codes Attune gives for the end of its diagram, '
             'as the berth list says (Berthing locations and the berth list).'),
            ('Units berthing on a platform or road the sheet has no berth for are listed at the bottom of that '
             "sheet, and everything that needs checking is on the chart's Notes sheet."),
        ]),
    ]),
    ('Crew', [
        ('Read a crew compendium', [
            ('Settings > Crew rules reads your crew diagram compendium (Word: the compendium itself, its taxi times '
             'and the walking times file) into lists kept in the data folder on this PC, never in the app or its '
             'releases: full berth locations, trains prepped by depot staff, sidings signed by association, running '
             'lines trains may berth on, platforms where units may be left for up to two hours, restricted waiting, '
             'relief on buffer stops, prep, dispose and change-ends allowances, attach and detach allowances, sign '
             'on and off allowances, walking times and taxi times.'),
            ("• The route codes file (D006-B) gives the route codes and their routes, and which code's booked work "
             "keeps up a code with few or no turns. With the crew prints' route codes signed, the date splits "
             "report's and the changes for crew's Route Knowledge tabs count a location as known to a depot when a "
             'code its turns sign names it, as well as when its turns work a train through it.'),
            ("• A compendium only in PDF (as the GN/TL drivers' compendium is): its walking times tables (Location, "
             'From, To, Mins) are read from the pages, each walk named with its location. Only the walking times '
             'come from a PDF; save the compendium as Word for the other lists.'),
            ('• Each list is read from the heading that names it in the compendium (Full Berth Locations, Walking '
             'Times...). Read the next issue the same way: the lists it gives replace the ones kept from the same '
             "operator's compendium (named in its title), and a list it does not give is left as it was. Another "
             "operator's rows stay, each with its operator under Operator. Open in Excel opens the list selected, to "
             'check or edit it; your edits are kept until a compendium of that operator that gives that list is read '
             'again.'),
            ('• Walking times can come from a compendium in Word, a compendium in PDF and a walking times file of '
             'their own. Each is kept beside the others, and reading one again replaces only its own walks. Where '
             'two give the same walk, the one read last is used (of files read together, the walking times file). '
             'Rows you add yourself, with nothing under Source, are kept and used first.'),
            ('• Where a compendium allows a time for walks it does not list, that is kept as a row of its own, Any '
             'walk within a location not listed. Relief points and walking uses it between two platforms of a station '
             'the compendium names, where there is no listed walk and no estimate from the map.'),
        ]),
        ('Read crew prints', [
            ("• Read crew prints... reads TRENT's crew diagram prints saved as Word (SNGX drivers and on-board "
             'staff, TLGN drivers) and lists every location a crew takes over or hands over a train it works, busiest '
             "first, each linked to the TIPLOC of the Attune XML you choose by the trains' headcodes and times. "
             "Rows you add to the list yourself are kept when it is worked out again. It also keeps each turn's "
             "trains worked (Crew work), and those it only prepares, attaches to, assists with, detaches, berths, "
             "disposes of or immobilises, which the date splits report's crew tabs use. "
             'Reading one kind of print (SNGX or TLGN) replaces only what was read from that kind before.'),
            ("• Choose the XML of the prints' own trains. A print with fewer than 1 in 10 of its train times in the "
             'XML is read but not linked, so its locations have no TIPLOC, and the result says so. It also names any '
             'location left without a TIPLOC because the XML has hardly any of its trains.'),
            ('• Where a turn gives a choice of work (Either, Or), Choice in the Crew work list says which part each '
             'train is in, such as 1 A or 1 B. Trains in different parts are not counted as a connection.'),
            ('• Dropping them: crew prints and crew diagram compendiums dropped anywhere on the app open Settings > '
             'Crew rules and are read there. The prints ask whether to link them to an Attune XML.'),
        ]),
        ('What the crew lists are used for', [
            ('• Berthing rules check: running lines trains may berth on, full berth locations, sidings signed by '
             'association and depots whose staff prep units (Berthing charts).'),
            '• Attach, detach and change-ends check: the allowances (Stats Pack, unit reports).',
            '• Prep and dispose times: the allowances and the crew turns (Stats Pack, unit reports).',
            ('• Date splits report and changes for crew: the crew turns, crew rules, route knowledge and turn '
             'splits tabs.'),
            "• Side by side and the track map: Show its crew turns on a train's right-click menu.",
            ('• Crowding and robustness checks: the attach allowances, the walks between platforms, and the crew '
             'reliefs a delay is carried through.'),
        ]),
        ('Changes for crew, by depot', [
            ('• Changes for crew: tick Also save the changes for crew, by depot (Excel) for a workbook to pass to '
             'the crew diagrammers.'),
            ('By Depot counts, for each depot, what the other tabs list: Crew Turns (the turns that work each '
             'changed train, or only prepare it, attach to it or assist with it, each marked), Crew Rules '
             '(connections or breaks a retime cuts, a '
             'train left where it no longer calls, sign-on or sign-off moved), Route Knowledge (trains sent through '
             "locations the depot's turns do not go), Unit Types (a unit type its turns do not use), What Splits and "
             "Unit Starts and Finishes. These are the date splits report's crew checks, run between the two "
             'timetables.'),
            ('• A turn is marked with what it does if it does not work the train: (DVR, prep), (DVR, attaches) or '
             '(DVR, assists). A train in a choice of work (Either, Or) is marked one of a choice.'),
            ('• Also list turns that detach, berth, dispose of or immobilise the train (off until ticked) adds those, '
             'marked the same way. It is under Also save the changes for crew, where it also covers the change '
             "summary's Crew turns column, and under Add tabs for the date splits report, once Crew is chosen. A turn "
             'is left out where the crew prints do not show that the train is there at the time.'),
            ('• Crew prints read before 5.0.36 do not have these turns or the choices: read them again under '
             'Settings > Crew rules to list them.'),
            ("The turns are the crew prints read under Settings > Crew rules, so read the earlier timetable's "
             'prints first.'),
        ]),
        ('Check crew prints against the timetable', [
            ("Checks a timetable's TRENT crew prints against its Attune XML, on the dates both cover. The workbook "
             'lists:'),
            ("• No Turn: passenger trains no driver's turn works any part of. Empty trains have a tab of their own, as "
             "a depot's own staff or a shunter may move them."),
            ("• Timed Differently: where a turn joins or leaves a train at another time than the XML gives, with the "
             'minutes apart and the turns.'),
            ('• Not in Timetable: trains in the prints with no train of that headcode in the XML within an hour of the '
             "turn's time there."),
            ("• Other Crews' Lines: lines where these drivers work under half the trains (Redhill to Tonbridge, shared "
             "with another operator's drivers). Their trains without a turn are counted by route, not listed."),
            ("What is left out: trains a crew only travels on, prepares, couples or puts away; other operators' units; "
             'trains worked only by MAINT diagrams; and trains before 08:00 on the first date, which the turns of the '
             'day before may work. The Notes tab counts them.'),
            ("How to run it: Timing Tools > Crew > Check crew prints against the timetable. Choose the LTP Attune XML "
             "and its crew prints. Without the drivers' prints only the trains' times are checked, as many trains run "
             'without a conductor or on-board staff.'),
            ('An STP turn takes the place of its LTP turn on its dates. A print of another timetable or operator is '
             'named in the notes and not used.'),
        ]),
        ('Relief points, walks and travel by PASS or taxi', [
            ('• Relief points and walking: where units stand at the relief points long enough for a crew change (a '
             'unit turning round, going on as another train, or a train waiting), by station and hour, each with '
             "the walk between platforms and to the signing-on point: the compendium's walking times, the sign-on "
             'allowance, or else an estimate from the map (to a signing-on point, of 15 minutes at most), and which '
             'it is. Where there is no signing-on point or walk, How the crew travels gives what the turns show for '
             'the crew leaving or joining the train there (PASS on a train, a taxi or staff car) with its time, or '
             'why it is not known:'),
            ('• Reliefs after midnight are placed on their own day, and a walk is estimated from the map only up to '
             '15 minutes. A longer one is left for the compendium or your own row to give.'),
            ('• How to run it: Timing Tools > Crew > List crew reliefs and their walks. Choose the Attune XML, the '
             'days, the least stand to count (5 minutes unless you change it) and, if you like, the operators.'),
            ('• Before the first run, read the crew prints under Settings > Crew rules: they give the relief points '
             'and the turns. A crew compendium adds the walking times and signing-on points.'),
        ]),
        ('Crew cancellations', [
            ('• What it finds: trains TRUST cancelled for a crew reason (driver, conductor, rostering or diagram) '
             'in the running record kept while Live trains was on, traced to the crew turns and depots of the crew '
             'prints, by turn, depot, day and hour, and whether each was cancelled before the train ran.'),
            ('• How to run it: Timing Tools > Crew > List crew cancellations. Choose the dates (the last four weeks '
             'to start with) and the days. It needs no files.'),
            ('• Days when Live trains was off are missing from the record. With no crew prints read under Settings > '
             'Crew rules, the cancellations are listed without their turns.'),
        ]),
    ]),
    ('Stats Pack', [
        ('Files the Stats Pack needs', [
            'You need two files from the same plan:',
            ('Attune XML – The rolling stock diagram export (diagramExchange) from Attune. LTP, STP and draft '
             'diagrams can all be read; where a train has an STP version for a day it is used instead of the LTP '
             'one.'),
            ('TRENT unit print – The TRENT VehicleLayout29 unit diagram print, saved as Word (.docx): TIPLOCs, full '
             'headcodes (e.g. 1F93BT), LTP/STP, platforms and the miles of each service. It covers SNGX and TLGN '
             'diagrams. Several prints can go in one box (Browse... lets you pick several; dropping several onto '
             "the box adds them all), e.g. the LTP print with a week's STP print; a diagram in two prints is read "
             'once. Other TRENT layouts (VehicleLayout23, which is also the TLGN unit diagram print, and '
             'VehicleLayouts 11 and 05) are refused with a message saying to use VehicleLayout29.'),
            ('The Attune XML must be exported from the same plan as the TRENT unit print. The TRENT print gives the '
             'diagrams, formations and mileage; the XML adds calling points, passes, public times and seconds. If '
             'the two do not match, the app warns you and lists the trains it could not find in the XML. A train '
             'leaving after midnight in a diagram is found under the next day in the XML, as Attune files it. Unit '
             'reports can be made from the TRENT print alone (leave the XML blank).'),
            ('Choose the files with Browse..., or drag and drop them onto the boxes or anywhere on the tool: each '
             'file goes to the right box by its type (.xml, .docx, .xlsx). Dropping two XMLs switches to Compare '
             'the stats packs of two plans (from a unit or capacity report, to its compare task; from a timetable '
             'summary task, to Compare two timetable summaries), with the older file as the original; TRENT prints '
             'dropped on the box are added to it and read as one; dropping two stats packs switches to Compare two '
             'stats pack files.'),
        ]),
        ('Create a stats pack', [
            ('• Task – Stats packs: Create a stats pack, Create mileage for a period, Compare the stats packs of '
             'two plans or Compare two stats pack files you already have; Reports: Create unit reports, Create a '
             'capacity report, Compare the unit reports of two plans and Compare the capacity reports of two plans; '
             'Timetable summaries: Create a timetable summary, Compare two timetable summaries.'),
            'Options – For mileage, unit and capacity reports: the period and which reports.',
            ('Output – Save to folder (blank: the folder in Settings > General > Save outputs to, else Downloads), '
             'the name (used for that run only) and the format.'),
            ("Output choices – Choose one workbook with the totals for the ticked days, then every day's tabs (MO "
             'Fleet, MO Service Miles...), one workbook with the totals only, or a separate workbook for each day. '
             'A single ticked day always gives a single-day pack laid out like the TRACS-RS one. Leave the name '
             'blank for Stats pack for DEC26 (comparisons: DEC26 vs MAY27).'),
            ('Run – Press Create stats pack (or Compare plans / Compare stats packs), then Open (its arrow has Open '
             'output, Open folder and Open outputs when finished). Your choices (mode, days, operators, fleets, '
             'output type and folder) are remembered for next time. After comparing two plans, two stats packs or '
             'two timetable summaries, or the unit or capacity reports of two plans, Browse side by side under the '
             'result shows the same task there with the same files in the same boxes, ready for F5.'),
            ('If a ticked day is not in the TRENT print or the XML, the run goes on without asking: afterwards the '
             'result bar and Details list the days missing from each plan. Days missing from the TRENT print are '
             'left out; for days missing from the XML, calling points and times come from the TRENT print only. '
             'Problems reading either file (wrong TRENT layout, damaged XML, a file open elsewhere) are shown as a '
             'message, and anything unusual is listed as a warning in Details.'),
            ('Values the app cannot work out (for example a fleet with no capacity data, or an unknown coupled '
             'diagram) are shown as ???, as TRACS-RS does, and carry through to the totals.'),
            ('MAINT diagrams (runs to and from maintenance) count in the unit miles and times but have no vehicles, '
             'so they add nothing to the vehicle figures and the vehicle totals still add up.'),
            ('A stats pack for a day of the week takes one version of each diagram: an STP or draft version over '
             'the LTP one and, of two LTP versions for different dates (a date split), the one valid longest, the '
             "main part's. The run notes the diagrams this applies to; use a period to count each date as it runs. "
             'The station working book picks its diagrams the same way.'),
            ('The pack is written directly as a lightweight .xlsx (shared strings, a small set of styles, no '
             'formulas), so even a whole week opens quickly in Excel. A Contents tab, after the first, lists the tabs '
             'with a link to each.'),
        ]),
        ('Days, operators and fleets', [
            ('Days, operators and fleets – Tick the diagram days (MO, TO, WO, ThO, FO, SO, Su), the operators and '
             'the fleets. Days missing from the chosen TRENT print or XML are listed straight away. SNGX is '
             'diagrams from depots BI, SU and SL; TLGN is depots HE and TB (any other depot counts under the '
             'operator of its stock in the fleet data, or Other). Each operator has a row of its fleets (SNGX: '
             '171/7, 171/8, 377/x, 387/2, 387/3; TLGN: 379/0, 387/1, 700/0, 700/1, 717/0).'),
            ('Click a day, operator or fleet to tick or untick it (ticked ones are filled in, and Tab, the arrow '
             'keys and Space work them too); ticking an operator ticks its fleets. Fleets that are not in the TRENT '
             'print are greyed out, and MAINT is unticked by default.'),
        ]),
        ('Mileage for a period', [
            ("Create mileage for a period (Stats Pack task) adds up the stats pack's mileage tabs over the whole "
             "timetable, one month (picked from the months the TRENT print's diagrams run in, or typed, e.g. "
             "January 2027; a month the timetable starts or ends in is cut to the timetable's dates), one rail "
             'period (picked or typed the same way, e.g. 2026-27 P09) or any dates (From ... to, dd/mm/yyyy).'),
            ('Rail periods are the railway calendar: 13 a year from 1 April, period 1 ending on the first Saturday '
             'on or after 26 April, periods 2 to 12 four weeks each (Sunday to Saturday) and period 13 ending on 31 '
             "March. The app works them out itself; the rule matches OpenTrainTimes' Rail Date API."),
            ('Each date counts the diagrams that run on it: those for its day of the week whose dates in the TRENT '
             "print cover it, with an STP or draft version only on the dates it is valid for (attach the week's STP "
             'print with the LTP one, separated by ;). The operators and fleets ticked are used; the day ticks are '
             'not. The workbook (or PDF / Word) has:'),
            ('• Mileage by Date: every date with its day, diagrams, STP / draft diagrams, unit miles (empty, in '
             'service, total) and vehicle miles, and a total row. A date with no diagrams (e.g. Christmas Day, or a '
             'day the print has no diagrams for) counts as no miles and is listed in the warnings.'),
            ('• Mileage by Rail Period (whole timetable only): Mileage by Date added up for each rail period, with '
             "its first and last dates and days; the first and last periods are cut to the timetable's dates."),
            ('• Mileage by Date Split (when the period takes in two or more date splits: parts of the timetable '
             'where its LTP diagrams change): Mileage by Date added up for each part, the main part first, with its '
             'miles a week, so parts of different lengths compare, and how each differs from the main part (the '
             "longest), in unit miles a week and as a percentage, with each part's cause (see How the date splits "
             "are found, under CWNs). Parts whose diagrams run alike share a row: a return to the main part's "
             'timetable is added to its row. Use it to see whether a scheme, a leaf-fall timetable say, saves or '
             'costs miles. The run says the same in a line.'),
            ('• Mileage by Formation, Mileage by Unit, Mileage by Vehicle, Formation / Unit / Vehicle Mileage by '
             "Service Code: the stats pack's tabs added up over the period, titled with it."),
            ('Saved as <timetable> Mileage <period>.xlsx, e.g. DEC26 Mileage January 2027.xlsx, DEC26 Mileage '
             '2026-27 P10.xlsx or DEC26 Mileage 13-12-2026 to 15-05-2027.xlsx.'),
        ]),
        ('Compare two stats packs', [
            ('• Compare the stats packs of two plans builds both stats packs with the same days, operators and '
             "fleets, then writes the updated plan's pack with every difference highlighted."),
            ('• Compare two stats pack files you already have reads two stats packs (made by this app or by '
             'TRACS-RS) and compares them in the same way.'),
            ('In both, changed cells are amber, rows only in the updated pack are green, and rows only in the '
             'original pack are added at the bottom of each tab in red, struck through. A Summary tab at the '
             'front has:'),
            ('• a summary of key figures, original vs updated and the change: trains, train miles (loaded / empty / '
             'total), unit and vehicle miles, diagrammed and wheel-turning time, diagrams, and units and vehicles '
             'in use (the mileage impact of a plan at a glance);'),
            '• the number of differences on each tab.',
            ('The Differences tab then lists every difference with the old value, the new value and the change (e.g. '
             '+12.40 miles or +0:35:00).'),
            ('Comparison options (in the Output card): Flag mileage increases over 10 miles (on by default; change '
             'the number as needed), Summary of key figures (on by default), Changed tabs only (leave out tabs with '
             'no differences) and Changed rows only (on each tab, only rows that changed, plus totals). The last '
             'two make large comparisons much smaller and quicker to review. Highlight only what changed (Excel) '
             'shows each changed figure in bold in a darker shade of its colour, in place of a filled cell; a PDF '
             'or Word comparison keeps the fills.'),
        ]),
        ('Unit reports', [
            ('Choose Create unit reports under Task, tick the reports you want, the days, operators and fleets, '
             'then Create unit reports (Unit report for DEC26). Choose the period: Whole week (each unit is '
             'followed from day to day), Each day separately (each diagram, and the totals by fleet for every day '
             'with a total for each day and for all the days) or Whole timetable (only the totals by fleet, all the '
             'ticked days together).'),
            ('• The reports: Washes, CETs, Depot returns / swaps, Captive units, Fuel check (171s), Diagrams run '
             '(PTAC archive), Attach, detach and change-ends times, and Prep and dispose times. Each has a section '
             'below.'),
            ('• Possible Washes, CETs, Fuel (whole-week reports): a stop at a location where the TRENT print does '
             'that activity (FUEL: diesel units only), at least as long as the shortest stop where it is done there '
             '(20 / 30 / 30 minutes for a WASH / CET / FUEL where that is not known), at which the unit does not do '
             'it. Each unit also has a Could be added at note. Choose Every unit, Only units overdue for it or Off '
             'in Show where a wash, CET or fuel could be added, in the Options card. Check that the activity can '
             'really be done there before adding it.'),
        ]),
        ('Washes and CETs', [
            ('• Washes and CETs are separate reports with their own tabs (Washes by Unit, Washes by Fleet, CETs by '
             'Unit, CETs by Fleet, or by Diagram for each day separately). A unit followed through the week lists '
             'its diagrams (e.g. MO BI105 > TO BI112 > ...) and the most days in a row without a wash. A unit '
             'should not go more than 3 days without a wash: the Washes by Unit tab says which units do, and so do '
             'Details and the Notes tab.'),
            ('A summary by fleet shows the washes per unit and how many units get no wash (or no CET). The Inferred '
             'Links tab lists every link made by matching where a unit stabled to where a diagram starts: where it '
             'stabled, what it forms next, how it matched and why it had to be inferred. Tabs are in A-Z order.'),
            ('• CETs by Unit: Days in service without a CET (most) counts only days the unit works a passenger '
             'train (class 1, 2 or 9), and the limit is 3 days.'),
            ('• Carry wash gaps over into the next week (whole-week reports, off unless ticked): the week is taken '
             "as repeating, so the days without a wash after a unit's last wash of the week run on into the days "
             'before its first, so a unit washed only on Thursday shows 6 days without a wash (Friday to Wednesday) '
             'rather than 3.'),
            ('• Assume units at the major depots get a wash, CET and fuel (off unless ticked): a unit ending its '
             'day at Lovers Walk, Selhurst, Stewarts Lane, Hornsey, Three Bridges TL Up Depot or Bedford Cauldwell '
             "depot is taken to have its wash, CET and fuel there, though the TRENT print does not show it, and the "
             'reports say so.'),
        ]),
        ('Fuel, depot returns and captive units', [
            ('• Depot returns / swaps: every diagram classed as a Return (starts and ends at the same depot, e.g. '
             'Lovers Walk to Lovers Walk), a Swap (e.g. Lovers Walk to Selhurst), Leaves depot, Back to depot or '
             'Away from depot, with a summary per day and a table of depot pairs.'),
            ('• Captive units: units that never start or end a diagram at a depot all week, so they cannot get back '
             'to one. Per day, it lists the diagrams that neither start nor end at a depot.'),
            ('• Fuel check (171s): every diesel unit (171/7, 171/8, and any fleet with a diesel power type in the '
             'fleet data) followed through the ticked days, checking it is fuelled at least once every 48 hours. '
             'Each unit shows its fuels, its longest gap between fuels (h:mm, from / to), and OK, Over 48 hours or '
             "No fuel; problems are listed first. A fuel's time is the arrival just before the FUEL line in the "
             'TRENT print.'),
            ('A unit followed for the whole week is taken to repeat weekly, so the gap from its last fuel to its '
             'first fuel the next week counts too; for a unit followed for part of the week, the time before its '
             'first fuel and after its last is measured from the start of its first diagram / to the end of its '
             'last (Part week), so check those across the week boundary.'),
            ('The check always looks across the ticked days, even with Each day separately, and is only as exact as '
             'the next-day links (see How units are followed).'),
            ('• Fuel check: a gap over 48 hours counts only if the unit moves for two hours or more on two or more '
             'days of it (Days running in the gap); otherwise it says Over 48 hours, but mostly stationary.'),
        ]),
        ('Diagrams run', [
            ('• Diagrams run (PTAC archive): which unit actually worked each diagram on the days of the PTAC '
             'archive (choose its day files in the PTAC archive box in the Input card; the capacity report uses the '
             'same files). Diagrams Run lists every diagram of the plan for each archive day: the units that worked '
             'it in order (a later one with the train and time it took over), the fleet run, its trains and As '
             'planned, Unit swapped, Other fleet or Not in the archive.'),
            ("A diagram the archive names for one of the plan's depots that the plan does not have that day is "
             'listed as Not in the plan. Unit Swaps lists every change of unit, and Diagrams Run Summary counts '
             'each day. Diagrams are matched by their number (e.g. BI117), so choose archive days from the '
             "timetable the plan is for; the Notes tab says when they are outside the plan's dates. A day with only "
             'a few trains in the files chosen (late messages about the day before or after) is left out. It is not '
             'part of Side by side.'),
        ]),
        ('Attach, detach and change-ends times', [
            ('Attach, detach and change-ends times (tick, off until chosen): with a crew diagram compendium read '
             '(Settings > Crew rules), the Allowances tab lists each attach, detach and change of ends in the '
             "Attune XML's unit diagrams with less time than the compendium allows: the time from the train in "
             'arriving to the train out leaving, against the allowance for the traction (passenger or empty for '
             "attach and detach; for the train's cars for change ends). A change of ends is a turnaround where the "
             "train out's next stop is the train in's last. Prep and dispose times are in the crew prints and have a "
             'report of their own, below.'),
        ]),
        ('Prep and dispose times', [
            ('Prep and dispose times (tick, off until chosen): the Prep and Dispose tab lists each crew turn with less '
             'time to prepare or dispose of a train than the crew diagram compendium allows for its traction and cars. '
             'It needs the compendium and the crew prints read under Settings > Crew rules, and the Attune XML, which '
             "gives each train's cars."),
            ("• Prep: the time from the crew's last work before it (an arrival, the end of a break, or signing on) to "
             "the train leaving. Dispose: the time from the train arriving to the crew's next train. The walk between "
             'is in both, so a turn listed is short whatever the walk; one not listed can still be tight.'),
            ('• Not checked, and counted on the Notes tab: a train prepared for another crew (the print gives no time '
             'for the work), and a train the XML does not have or the compendium gives no time for. Trains the depot '
             'staff prepare have no prep in the crew prints.'),
        ]),
        ('How units are followed', [
            ("How units are followed: each diagram's WASH / CET / FUEL lines and start and end locations come from "
             'the TRENT print; the next-day working of each diagram comes from the note at the end of its unit '
             'diagram in the Attune XML (e.g. BI20 04+29ThO (F); of one note per day code, such as MSX and SO, the '
             'one for that day; of the parts of a date split, the one valid longest). For exact results the XML '
             'must contain the unit diagrams for every day you tick.'),
            ("For a day the XML does not cover, or a diagram that ends Stabld (nearly all of TLGN's do), the unit "
             "is followed by where it stabled: first by the siding road or platform the print's AP and DP columns "
             'show (S2, 10, and the place on it: 8F the front of platform 8, 8R the rear), the whole train '
             'together, where it is the one train of its kind to stable there and the one to leave the next day.'),
            ('Those links are shown as > and counted under Linked by as Siding or platform. In a train of two or '
             'more units, the unit at the front on arrival is taken to leave at the rear, as against the buffers. '
             'Anything else is matched to a diagram on the same fleet starting where it stabled (same location, then '
             'the same depot, then the same station area); those links are shown as >? and counted under Linked by '
             'as inferred, and the Notes tab says which days were inferred.'),
            ("A unit's cycle ends at the major depots' own roads, where units are sorted out on the ground: Lovers "
             'Walk, Selhurst, Stewarts Lane, Hornsey, the Three Bridges Thameslink Up depot and Bedford Cauldwell '
             "depot. Only a next-day working the XML states is followed from there. Everywhere else, the depots' "
             'sidings included (Selhurst Field, Stewarts Lane Berthing, Tilgate, Bedford C S, Cricklewood), a unit '
             "is paired by the XML's next-day number or the road the print shows."),
            ('Where the print shows no road, a unit is paired only when its train is the only one of its kind to '
             'stable there and to leave the next day; otherwise its cycle ends there too, as at a depot (shown as '
             'the end of its chain). A unit ending its cycle at a depot with no WASH, CET or FUEL shown at any of '
             'its roads is listed on Next-Day Checks, so the work it gets there can be checked.'),
            ('• Where the XML gives no next-day number and the siding road or platform does not settle it, a unit '
             "is linked to the next day's diagram only if it is the only one it could form (same fleet, starting "
             'where it stabled, best match first: same location, same depot, same station area); it is marked inferred '
             'with the reason next-day number missing.'),
            ('If more than one could be formed, or another unit could form the same one, the unit is not followed '
             'further: it is listed on Next-Day Checks with the candidates, one row for the units that stood '
             'together on the same road. A unit that stands (berths) all day is followed to the diagram that leaves '
             'where it stands, on the days after; if it stands somewhere other than where it arrived (a different '
             'siding), or the diagram it forms starts somewhere else, that is flagged there too.'),
        ]),
        ('Depots and stabling locations', [
            ("Which locations are depots: the depot list in Settings > Depots has every road of GTR's depots (SNGX: "
             'Lovers Walk, Selhurst, St Leonards and Stewarts Lane; TLGN: Hornsey, Three Bridges with its Down '
             'Thameslink and Tilgate sidings, Bedford Cauldwell and Cricklewood), grouped by depot (so every road '
             'at Selhurst counts as Selhurst). Any other location named T&RSMD, TMD, EMUD, Depot, Shed or Traincare '
             'counts as a depot too. Add a TIPLOC with its depot name to make a location a depot. A built-in row '
             'you remove stays removed, and that location no longer counts as a depot; Back to built-in brings the '
             'whole list back.'),
            ('Stabling locations (Settings > Stabling locations) are the sidings, yards and stations where units '
             'stable overnight that are not depots: Littlehampton and Streatham Hill, for example, though their '
             'names say Shed. A location listed here never counts as a depot. When a unit report or berthing chart '
             'finds units stabling somewhere that is in neither list, it is added here automatically, with the file '
             'and date it was found in, and Details says so; change or remove rows as you like.'),
        ]),
        ('Capacity report', [
            ('Choose Create a capacity report under Task, with the Attune XML and the TRENT print. Choose the '
             'trains in one of three ways:'),
            ('• Service group: a headcode group such as 1F, 1W or 2F (the first two characters of the headcode). '
             'The drop-down lists every passenger service group in the chosen XML, with its main routes and number '
             'of trains, e.g. 1F   Eastbourne – London Victoria; London Victoria – Ore (73 trains).'),
            ('• Corridor: one of our main routes (Brighton Main Line, the London approaches via Balham and via '
             'Forest Hill, Crystal Palace, Tulse Hill, Sutton and Mole Valley, Epsom Downs, Caterham, Tattenham '
             'Corner, the Oxted lines to Uckfield and East Grinstead, Redhill – Tonbridge, the Arun Valley, West '
             'and East Coastway, Portsmouth, Littlehampton, Bognor Regis, Seaford, Marshlink and the West London '
             'Line; for TLGN the Thameslink Core, Midland Main Line, East Coast Main Line, Kings Cross – Finsbury '
             'Park, Cambridge Line, Fen Line, Hertford Loop, Northern City Line, Thameslink via London Bridge, '
             'Wimbledon Loop, Catford Loop to Sevenoaks and London Bridge – Rainham), then one direction or Both '
             'directions underneath, e.g. Brighton to Southampton Central.'),
            ('Every passenger train running along the route counts, whatever its headcode; its direction is the '
             "order in which it reaches the route's stations."),
            ('• Station to station: any two stations on the network (every station in the XML where trains stop; '
             'type in a box to narrow the list). Counts the trains that stop at the first station and later at the '
             'second. Seats are the smallest formation between the two, since that limits the journey.'),
            'Then:',
            ('• Whole week (days, total, average) gives one row per ticked day, the week total and the average per '
             'day; Each day separately leaves out the week figures. Untick days under Days, operators and fleets to '
             'report only some days.'),
            ('• Only trains between: two times (24-hour), then arriving, departing or arriving or departing, and a '
             'station, e.g. 07:00 and 10:00, arriving, London Victoria for the morning peak. For station to '
             'station, the times are the departure from the first station. Without it, the whole day is counted.'),
            ('• Show: Seating capacity / Standing room: tick either or both. Seating capacity is First Class, '
             'Standard Class and total seats; standing room is the standing capacity; with both ticked, total '
             'capacity (seats + standing) is shown too, and the per-hour tab adds up whichever is chosen. All from '
             'the fleet data (Settings > Fleet data), added up over every unit in the formation. The built-in seats '
             "and standing room are GTR's own booked capacities."),
            ('• In a time window the formation at that station is used; otherwise the formation with the most seats '
             'while the train is on the route (station to station: the smallest between the stations). Empty stock '
             'moves are never counted.'),
            ('• Output (Excel, PDF or Word): Capacity Summary (per day, week total and daily average), Capacity by '
             'Hour (a column per day), Capacity by Train (every train with its times, formation and seats) and '
             'Notes (exactly which trains were counted, and any stations or fleets that could not be found).'),
        ]),
        ('GTR loadings and the PTAC archive', [
            ("• GTR loadings (optional): GTR's passenger loading files from the Rail Data Marketplace (GTR "
             'Passenger Loading Data, one workbook a rail period). Each counts how many people were on each train '
             'as it left each station, by weighing it.'),
            ('With one or more chosen, Capacity by Train adds the days counted, the average and busiest load at the '
             "train's busiest point, the average as a % of the planned capacity (seats and standing), the station "
             'where it is usually busiest and the formation GTR counted (As planned, or the formation counted most '
             'often, e.g. 377/4 (3 of 4 days)). A Busiest Trains tab lists every train counted, the fullest first.'),
            ('Trains are matched by headcode, day of the week, station and booked time (within 2 minutes), so a '
             'train retimed or given a new headcode in the new plan has no count. In a time window arriving at a '
             'station, the load is the one leaving the stop before. GTR caps a count at the full capacity, so 100% '
             'means at least full.'),
            ("A period's file is about 120 MB and takes half a minute or more to read; what was read is kept "
             "in the app's data folder on this PC (never shared, backed up or sent to other copies), so it is read "
             'again only when it changes or the app is updated. The data is licensed for internal use only, so keep '
             'it out of anything shared outside GTR.'),
            ('• PTAC archive (optional): days of the Passenger Train Allocation and Consist archive from the Rail '
             "Data Marketplace (OpenTrainTimes' product: one file a day, e.g. passenger-consist-20261203.log.gz, "
             "about 60 MB). It records which units formed each train as it ran, from GTR's allocations."),
            ('With one or more days chosen, Capacity by Train adds the days its formation is known, the days it ran '
             'short-formed (fewer cars than planned at the locations the report counts it), the fewest cars it ran '
             'with and the formation run (As planned, or the one run most often, e.g. 377/4+377/4 (3 of 5 days)). A '
             'Short-formed Trains tab lists every train that ran short on any day, the most days first; with GTR '
             'loadings chosen too, Busiest Trains shows both.'),
            ('Trains are matched by headcode, day of the week, the stations they start from and end at and the time '
             'they leave (within 2 minutes), so a headcode given to another journey in the other timetable does not '
             'match. Choose the days to look at (a weekday file for a weekday report); each takes about 2 seconds '
             'to read. The licence is for use that is not for commercial gain.'),
        ]),
        ('Corridors', [
            ('The corridor list. The XML and TRENT print do not record corridors, so each corridor is a list of its '
             'stations in route order (which sets the two directions). Check and correct the built-in list under '
             'Settings > Corridors (or Corridors... in the capacity report options), as a table in the app; the '
             'drop-downs on the page follow your changes once you save them and go back to Stats Pack. A copy of an '
             'older built-in list that you never edited is replaced by the new one (with the TLGN routes) '
             'automatically (the old copy is kept as groups.csv.old). From 5.0.36 the built-in names have an en dash '
             'between the locations, as in Redhill – Tonbridge: a built-in row you had not changed takes the new name, '
             'one you had changed keeps its own, and saved settings and commands with the old hyphen still find their '
             'corridor. Each row has:'),
            'Column – Meaning',
            ('Type – Corridor (a Service group row with a name such as Gatwick Express adds your own service group '
             'to the Service group drop-down); Save refuses any other word'),
            'Name – As shown in the drop-down',
            ('Route stations – Stations (names as in Attune, or TIPLOCs) separated by ;, in route order; other '
             'spellings of one station are joined with |, e.g. London Blackfriars|Blackfriars. A train is on the '
             'corridor if it calls at or passes at least Minimum route stations of them'),
            ('Must also call or pass one of – Optional: the train must also call at or pass one of these, e.g. the '
             'stations only on this branch, so trains on a shared trunk line are not counted'),
            'Not via – Optional: trains calling at or passing any of these are left out',
            'Fleets – Optional: only trains with one of these fleets in the formation; -387/2 leaves that fleet out',
            'Headcodes (start with) – Optional: e.g. 1W; 1G; -2T leaves those headcodes out',
            'Minimum route stations – Usually 2',
        ]),
        ('Compare unit or capacity reports', [
            ('Choose Compare the unit reports of two plans (run button Compare unit reports) or Compare the '
             'capacity reports of two plans (Compare capacity reports) under Task, in the Reports group, and choose '
             'the original and updated Attune XML and TRENT unit prints. The options are those of the report itself '
             '(which reports and the period; the trains and seats for capacity). Two XMLs dropped while a unit or '
             'capacity report is chosen open its compare task. The report is made for both plans and saved as one '
             'comparison:'),
            ('• Comparison Summary: for each report, how many rows are in both plans, how many changed, and how '
             'many are only in one of them.'),
            ('• Summary tabs (Capacity Summary, Capacity by Hour, Washes and CETs by Fleet, Depot Moves by Day, '
             'Depot Moves by Depot) list every figure side by side: Original, Updated, Change and Change %.'),
            ('• Detail tabs (Capacity by Train, Washes and CETs by Unit / by Diagram, Depot Moves by Diagram, '
             'Captive Diagrams / Units) list only what changed, plus rows found in only one plan (Only in the '
             'original / Only in the updated). Trains are matched by day and headcode; diagrams by day and diagram '
             'number.'),
        ]),
        ('Timetable summary', [
            ('Choose Create a timetable summary under Task, with the Attune XML (no TRENT print is needed), tick '
             'the days to summarise, and press Create timetable summary. It is a quick reference to the passenger '
             'timetable, as Excel, PDF or Word.'),
            ('• Summary: one row per service group (a headcode group such as 1F; a group both Southern and Great '
             'Northern use, such as 1C, is shown as 1C SN and 1C GN), named as in the Timetable Planning Rules: its '
             'trains, trains per hour in the standard hour, the extra trains in the morning and evening peaks, the '
             'unit diagrams that work it (and how many work only that group), the most of its units in service at '
             'once and when, the stock and formations, and its first and last trains.'),
            ('• Routes: each origin and destination of each group, with its trains, standard hour, peak extras, '
             'usual journey time, first and last trains, how many stopping patterns it has and the usual calls of '
             'its standard hour trains.'),
            ('• Stock: each fleet, the units of it working passenger trains, and the units available from the fleet '
             'data.'),
            ('The standard hour is the average hour from 10:00 to 16:00, and a peak extra is a train in the morning '
             '(07:00 to 10:00) or evening (16:00 to 19:00) peak beyond that rate; each train counts in the hour it '
             'is half way through its journey. Only passenger trains count (empty stock is left out), and the '
             'operators and fleets ticked under Days, operators and fleets choose whose units count.'),
            ('Choose Compare two timetable summaries to compare two Attune XMLs: the output lists each service '
             'group and route that is new, no longer runs, or whose trains, trains per hour, peak extras, diagrams, '
             'stock, journey time, first or last train or usual calls changed, with the original and updated '
             'figures side by side. The Side by side task of the same name shows every group, route and fleet so '
             'each can be checked and confirmed.'),
        ]),
        ('Fleet data', [
            ("Each fleet's operator, seats, vehicles per unit, fleet size and unit length (for the Fleet tab, the "
             'per-vehicle figures and formation lengths) come from a built-in table. Change it in Settings > Fleet '
             'data (or Fleet data... in Stats Pack; your copy is fleet.csv in the settings folder); changes are '
             'used from the next run. New classes and columns from later versions are added to your copy '
             'automatically, and blank cells are filled from the built-in table, without changing anything you have '
             'entered. A built-in class you remove stays removed; Back to built-in brings the whole table back.'),
            ('The built-in table has no unit length for 379/0 or 717/0 (they are not in the TRACS-RS pack it comes '
             'from), so their formation lengths show as ? until you add them in Settings > Fleet data. The 379/0 '
             'seats are 20 First Class and 189 Standard Class (fixed seats; its 10 tip-up seats are not counted), '
             'with standing room for 136.'),
        ]),
    ]),
    ('Timing Tools', [
        ('Choosing a task and its files', [
            ('Choose the Task at the top. The list is grouped: Timetable checks (associations and RSIDs included), '
             'Train prints and lists, Section 4 and Timetable Planning Rules (TPRs), How the plan ran (delays, '
             'crowding and robustness), Crew (reliefs and cancellations) and Timetable changes (the changes sheet, '
             'the change summary, the '
             'change check and the work of each change). Under Input choose its files (or drag and drop them on '
             'that card, or anywhere on the tool: the comparison type and the boxes are picked from the files), '
             'then press its run button (or F5).'),
            ('The Section 4 check, the associations check and the changes sheet have boxes of their own (see their '
             'sections), and Check delays for chosen services can take two stations and times instead of a file. '
             'Under Output, Save as can be Excel (default), PDF or Word, and Save to folder left blank uses the '
             'folder in Settings > General > Save outputs to (Downloads if that is blank). A typed Output name is '
             'used for that run only. Open opens the output; its arrow has Open output, Open folder and Open '
             'outputs when finished.'),
        ]),
        ('Check the GTR timetable against Network Rail', [
            ('• Inputs: the GTR timetable check workbook (sheets such as OT SNGX TT Checks K - OUT SX) and the '
             'Network Rail timetable workbook (sheets such as OUT_K_D26_SX_... with their _Notes sheets). If they '
             'are chosen the wrong way round the app swaps them and says so.'),
            ('• Network Rail is the reference. Only GTR operators (SN, TL, GX) are compared; other operators (e.g. '
             'LO) are counted as out of scope in Audit Totals. Only equivalent sections are compared (OUT/RTN x '
             'SX/SO/SuO).'),
            ('• Times are read as HHMM whatever the footnote marks (0634a, 06a34, a0634, 05 10); blank location '
             'cells under a station mean the same station; passing / placeholder cells (....., . .) are not times; '
             'GTR-only extra timings are ignored.'),
            ('• Matching is one-to-one using all the information (times at shared locations, arrival and departure, '
             'headcode, calling pattern, start and end, and days), never the headcode alone. Confidence 80%+ is a '
             'confident match; 50-79.9% is a possible match to review (Possible match – review in the output) '
             'unless the match is unambiguous; below 50% is not a match.'),
            ('• Output ([NR timetable] Consolidated Timetable Comparison.xlsx, e.g. K_D26 Consolidated Timetable '
             'Comparison.xlsx) uses the approved template: Summary (per section plus an all-sections total), Issues '
             '(matched trains only: time mismatch, time/location missing, arrival shown instead of departure and '
             'vice versa, with whether the rest of the train agrees), Missing Trains (whole NR trains missing from '
             'GTR, and isolated GTR gaps in an otherwise matched regular pattern), Headcode Mismatches (same '
             'timings, different headcode), Service Group Review (groups such as 9Rxx when 5 or more trains, '
             'otherwise individual headcodes), Match Audit (every NR train, its match, confidence and status) and '
             'Audit Totals (NR timing cells in scope = compared + not compared; never "Complete" while any cell is '
             'not compared). Empty sheets say None identified.'),
        ]),
        ("Check an Attune XML against Network Rail's timetable", [
            ("Compares the trains of an Attune XML with Network Rail's own timetable (SCHEDULE) on one date, to find "
             'bids that did not go in as planned. The workbook has three tabs:'),
            ('• Summary: the date compared, how many of the XML\'s trains had a schedule to compare with, how many '
             'differ and in what way, and what was not compared.'),
            ("• Trains: a line for each train only one of them has, and for each that differs in its times, route, "
             'stops, platforms or headcode, with what differs in words.'),
            ('• Locations: every difference location by location, the XML beside Network Rail.'),
            ("Network Rail's timetable: leave the SCHEDULE file blank to use the one Live trains fetches each day and "
             'keeps on this PC. If Live trains has never been on here, turn it on once under Track map, or choose a '
             'file. The file holds every operator, and has nothing for dates before its own, so a past date cannot be '
             'compared.'),
            ('The date: left blank, the first Wednesday that both cover. Choose a Saturday or Sunday to check those, '
             'as only the trains of the one date are compared.'),
            ("Include short-term (STP) changes: left clear, the XML's LTP trains are compared with Network Rail's "
             'long-term timetable. Ticked, each side is taken as its STP changes leave it on that date: add the STP '
             'XMLs to the Attune XML box. Without them, every change made for engineering work that day is listed.'),
            ("Trains are paired by headcode and times. A train with another headcode at the same times all the way is "
             'one train renumbered, not one missing and one extra. Only the operators whose trains the XML holds are '
             'looked for, and the notes name any of GTR\'s left out.'),
            ("Not compared: short-notice (VSTP) trains, which are not in the file; public times; buses; and a time or "
             'platform that only one side gives. A platform the two write differently (13 and 13F) is listed.'),
            ('Side by side has the same check, call by call. It uses the date and the STP tick chosen here.'),
        ]),
        ('Check a timetable against train prints or an Attune train list', [
            ('• Reference: train prints or an Attune train list go in the same box, and the files say which: any '
             'number of Attune Single Train Report prints (PDF or Word), or one train list (Excel or CSV).'),
            ('• Half minutes: a timetable that shows half minutes (0634½, 0634H or 30 seconds in an Excel time) is '
             'a working timetable, so prints and lists are compared with it to the half minute using their working '
             'times (passing times included). Times are rounded to whole minutes only when one side is a public '
             'timetable (Network Rail / passenger) without half minutes: then the half-minute side is rounded the '
             'public way (departures down, arrivals up), and the Notes say so.'),
            ("• With train prints: each train's public arrival and departure times are checked against the "
             'timetable (GTR or Network Rail layout), using exactly the same matching rules, confidence levels and '
             'output as timetable against timetable. Passing points, working-only stops (signals, sidings) and '
             'empty-stock trains have no public times and are not compared (they are listed in Audit Totals). Only '
             'times the timetable has a row for are checked, so a table that shows one time at a station is not '
             'reported as missing the other.'),
            ('• Each train goes into the section or sections its days run in (SX / SO / SuO), in the direction (OUT '
             '/ RTN) where the timetable has it (or whose table lists its stations in calling order). If the '
             'timetable clearly shows a train in another section (for example an after-midnight train on the next '
             "day's sheet, with the same headcode and times), it is compared there rather than reported missing, "
             'and a note says so.'),
            ('• Days that differ (each of the timetable checks): trains that share a day are matched, such as a GTR SX '
             'train with a Network Rail FO one. Where one runs on days the other does not, a warning, also in the '
             "report's notes, says how many and gives the days of each for the first five."),
            ('• Output: [reference] vs [timetable] Consolidated Timetable Comparison.xlsx, with the headings naming '
             'the sides (e.g. Print headcode / GTR headcode).'),
            ('• With an Attune train list: the heading row is found automatically (columns such as '
             'TrainID / SignalID, Days Pattern, Origin Loc, Origin Time, '
             "Destination Loc, Destination Time). A list only has each train's origin departure and destination "
             'arrival, so only those two times are checked. Use train prints to check every stop. Working half '
             'minutes become public times (departures round down, arrivals round up). Empty-stock and other '
             'non-passenger trains (headcode class 0, 3-8, or an Attune category starting with E) are left out. '
             'Location codes (TIPLOCs) are turned into station names from a built-in list plus every code seen in '
             'train prints read on your PC.'),
        ]),
        ('Check associations and RSIDs against the tracker', [
            ('• What it checks: the en-route passenger attaches and detaches TPS keeps as associations (JJ / VV): '
             'one train joining another that carries on, or one half leaving a train that runs on (as at Haywards '
             'Heath, Horsham, Purley or Redhill). Left out: two trains that end or start together, empty stock, and '
             'return workings (a portion that leaves back along the line the joined train came in on, or came in '
             'along the line it leaves on (the stock turning back, as at Eastbourne; the first two timing points '
             'either side are compared)). Task: Timetable checks > Check associations and RSIDs against the tracker.'),
            ('• Inputs: the associations tracker (the base: its SX, SO and Sun tabs and the SN RSID Plan, or the '
             "last run's output), and the new timetable's Attune XML (with its unit diagrams) and VPT export of the "
             'same plan. A VPT of another timetable is refused.'),
            ("• How joins and splits are found: from the XML's LTP unit diagrams (a unit ending one passenger train "
             'and next working one that runs through that station is an attach; a unit leaving a train that runs on '
             'and starting a new one there is a detach). The ATTTT / DETTT marks on the diagrams are a cross-check: '
             'a join with no mark, or a mark with no join, is listed on Cross-check.'),
            ('• Changes (what to do in TPS): New (create), Removed (delete), Changed (the same trains with the '
             'through train and portion swapped, attach now detach, another station, a new partner, other days or a '
             'date indicator changed by a retiming across midnight: amend), Renumbered (the same association with '
             'new headcodes), Back (greyed out, or on the Removed tab, but in the timetable again) and Timing (the '
             'trains retimed: information only). Unit diagrams, unit types and the order of the units are not '
             'compared.'),
            ('• RSIDs (VPT field 35, the portion in field 44): each train in an attach or detach must have an RSID, '
             'the through train portion 1 and the joining or leaving train portion 2, both trains the same RSID, '
             'numbered by the SN RSID Plan (first digit 1 / 2 SX up / down, 3 / 4 SO, 5 / 6 Sunday; second digit '
             "the station's). Also listed: the tracker's digits differing from the VPT (column A), two trains with "
             "one RSID and portion on a day (not an association's own two trains, whose wrong portions are listed "
             'instead), and RSIDs left on trains with no attach or detach.'),
            ("• Short dwells (splits): TPS needs the portion's starting dwell to reach back to the through train's "
             'departure; Attune and TPS give one minute. A split that needs more is listed with the dwell to set.'),
            ('• Side by side has the same check (Check associations and RSIDs against the tracker, under Timing '
             'Tools in its Task list).'),
        ]),
        ('The associations tracker it saves', [
            ("• Output: the tracker again, in its own layout, with this timetable's rows (new ones green, changed "
             'ones amber) and a Check (this run) column, plus hidden columns (R on, grouped) holding what the next '
             'run needs; the lists Changes, RSID issues, Short dwells, Cross-check and Tracker issues are at the '
             'front.'),
            ('• Removed associations: listed on Changes (Delete in TPS) and moved at once, greyed, to the end of '
             'the Removed tab (all three days on one tab), which keeps every association removed since the first '
             'base. Rows greyed on a hand-made tracker go there too. One stays there until it comes back into a '
             'timetable: it is then listed as Back and returns to its day tab.'),
            ("• New since the base: on a base the tool wrote, each note in the check column that the base's did not "
             'have (a new short dwell, RSID issue, change or retiming) is bold dark red, its cell filled pale '
             'yellow, and the RSID issues, Short dwells, Cross-check and Tracker issues lists have a New since the '
             'base column marking their new rows (a short dwell whose times moved but needs the same dwell is not '
             'new). A hand-made tracker has no notes to compare, so its run marks none.'),
            ("A train whose start time differs from the base's has the new time in the Time column, bold on blue, "
             'and Time was ... in the check column. That workbook is the base for the next timetable; any earlier '
             'output (or the original tracker) can be the base instead, to compare with an older timetable. Trains '
             'starting in the small hours are filed as the tracker does (Tuesday to Saturday mornings under SX, the '
             'night before).'),
        ]),
        ("Check every passenger train's RSID", [
            ("• What it checks: every passenger train's RSID (Retail Service ID) against GTR's RSID rules (the "
             'Revised RSID Process from the December 2027 timetable, when every passenger train is to have one). '
             "Task: Timetable checks > Check every passenger train's RSID. Give the timetable's Attune VPT export "
             '(the Attune XML holds no RSIDs) or an RSID list exported from the plan as CSV or Excel, with '
             'Headcode, Days, From, To and Full RSID columns.'),
            ("• Service groups: the stations each range's trains start and end at, in the data folder's "
             'rsid_rules\\service_groups.csv. The first run drafts it from the process document; check the '
             'stations, add or take out codes (a CRS code first in each entry) and put Yes under Confirmed. A '
             "range's row taken out is not checked."),
            ('• Earlier timetable (option): its VPT or RSID list. Each train is matched there by headcode, origin '
             'and destination (retimed by up to ten minutes), or by another headcode on the same path. A train '
             'whose RSID differs is listed, as RSIDs are kept from one timetable to the next wherever possible. A '
             "new RSID is checked against the time band of its departure or arrival (the appendix's 15- and "
             '30-minute tables, one band either way). Until December 2027 only trains in an attach or divide need '
             'an RSID, so trains with none are expected in earlier timetables.'),
            ('• Save a copy of the VPT with the RSIDs filled in (option, with a VPT): every GTR passenger train gets '
             "the earlier timetable's number and portion where it is there, in place of one it has now; else the "
             'number the same train has on its other days or dates; else its own; else a new one by '
             "its time band (towards London its arrival's, else its departure's), the same for all its days and "
             'dates. On Sundays the number is the matching one where the service group has a Sunday range. Without '
             'the earlier timetable most numbers are new, and a range can run out. Only the RSID and business '
             "sector change, on a copy beside the report: your VPT is never altered. The report's RSIDs Filled In "
             'tab says where each came from, and Left to Check lists what is still wrong, such as a number the '
             'earlier timetable itself has twice. Try the copy in a copy of the timetable in Attune first.'),
            ('• Saved as Excel: RSID Issues (errors in red, checks in amber); Trains, every passenger train with '
             'its RSID, the service group its range is for and a suggested RSID for a train with none (the earlier '
             "timetable's, else a free number at its time band in a service group it fits, or the STP range "
             'for an STP train); RSID Register, one row per RSID with its trains, days, dates and what it was '
             'before; and with an earlier timetable, Changes (new services, withdrawn ones, retimed, new headcodes '
             'and RSIDs changed).'),
            ('Trains and Changes together are the list of services and RSIDs for Revenue Management before each LTP '
             "timetable. The STP macro workbook's Check RSIDs makes the same checks for STP planners (its workbook "
             'has the issues only).'),
        ]),
        ('The RSID rules checked', [
            ("• An RSID is the brand's code (SN, GX, TL or GN, from the train's service code), a four-digit number "
             'and a portion code: 00 for a train with no association, 01 the main portion and 02 the secondary one. '
             "Attune keeps the number in the train's RSID field and the portion in its business sector."),
            ('• Errors: a passenger train with no RSID, one not of that shape or of another brand, a portion code '
             "that does not match the business sector, a number used by two of a brand's trains on one day (other "
             "than an association's portions 01 and 02, or a Q path and its base path: the Thameslink overnight "
             "9N01 carries 9W01's RSID), and a portion 01 or 02 with no partner on a day it runs (one leaving after "
             'midnight, while the train it leaves or joins is still running, is its partner). Cancelled trains are '
             'left out.'),
            ("• To check: a number that is odd for an even headcode (or even for odd; the headcode's odd or even "
             "already follows the direction), one outside its brand's ranges, a Sunday range's number on another "
             "day, a Monday to Saturday range's on a Sunday, an STP, spare or reserve range's number on an LTP "
             "train, a train that starts or ends away from its range's service group, and the same journey "
             '(headcode, origin, destination, leaving within five minutes) with a different RSID on other days or '
             "in another date range; a Sunday range's number matches when its last three digits do."),
            ("A Q path with another RSID than its base path's. With a VPT, which has the calls: an association "
             'whose trains never attach or detach (no -U or -D), and a train that does with no portion. Keeping an '
             'RSID from before may outweigh these.'),
            ('• STP: a change to an LTP train keeps its RSID; a train added in place of a cancelled one (one end '
             "the same, leaving within an hour) takes the cancelled train's; another new train takes the RSID of "
             'the LTP train making the same journey, or a number from the STP range (5000 to 5999 Southern and '
             'Gatwick Express, 8000 to 8999 Thameslink and Great Northern) or a spare range when it is genuinely '
             "new; a cancelled train's RSID is not used by another train on its cancelled dates."),
        ]),
        ('Compare two sets of train prints or VPT exports', [
            ("• VPT exports (.vpt, Attune's Voyager plan train export) can be used on either side, in any mix: VPT "
             'against VPT, VPT against Attune Single Train Report prints and prints against a VPT. A VPT is a plain '
             "text file, so it is read in about a second and exactly (no page layout to read): each train's ID, "
             'first and last dates, days run, and every location with its working times (arrival, departure or '
             'passing), platform, line and allowances. VPT against VPT compares all of that.'),
            ('Against a print, which lays out lines, dwells and allowances in its own way and has public times and '
             'activities that a VPT does not, only the calls, working times, platforms, days run, train ID and '
             'dates are compared (the report says so). Passenger times only against a print leaves out the stops '
             'that only the VPT has.'),
            ('The XML is still used wherever unit diagrams are needed (stats packs, unit reports, berthing charts, '
             'station working books) and for the Section 4 check, which needs the remarks, RAR and MAINT diagrams '
             'that are in the XML only.'),
            ('• Two timetable periods (December against May, say): when the dates most trains run from and to '
             "differ on both sides, every train's From and Until dates are left out of the comparison, as they "
             'would show every train as changed; the report says so. Within one period they are compared.'),
            ('• Choose one or more files for each side (hold Ctrl in the file window). Each train is found by its '
             'heading line (headcode with a UID, or the word Train / Headcode); a heading repeated on the next page '
             'continues the same train. Page numbers, print dates and repeated column headings are ignored.'),
            ('• Attune Single Train Report prints are read column by column (working, passing and public times, '
             'dwell, activity, platform, line, allowances and every heading field such as Days Pattern or Timing '
             'Load), so a change is named exactly, e.g. Public departure time changed or Platform changed. Other '
             'print layouts are read from their text.'),
            ('• Trains are paired by headcode, UID and days (then train ID and days, headcode, days and first '
             'time), and compared location by location, so an added or removed call is reported once instead of '
             'shifting every line. Reported: trains added / removed, arrival / departure / passing times changed, '
             'added or removed, other call details (platform, line, path, activities) and heading details.'),
            ('• Passenger times only (tick box): passing times and calls without a public time (timing points, '
             'working-only stops) are left out, for prints where one side does not show the intermediate timing '
             "points. The report's Notes say so."),
            ("• Side by side, like the timetable comparison: in Side by side and on the report's Side by Side "
             "sheet, each train is laid out a row per location and time (Arr / Dep / Pass) with both prints' times "
             "next to each other, then the print's own details for that call: public times, platform, line, "
             "activity codes, dwell and allowances (a value that differs shows as old → new). The train's days run, "
             'train ID, UID, dates, class, power type, timing load and other heading details are at the top. The '
             "report's sheet lists every train that changed, was added or was removed."),
            ('• Speed: Attune Single Train Report PDFs are read quickly (thousands of trains in well under a '
             'minute), with big files spread over several CPU cores. Every value is placed by its position on the '
             'page, so narrow columns such as the allowances are read exactly; other PDFs are read from their text. '
             'Scanned (image-only) PDFs cannot be read: save the print from the planning system as PDF or Word.'),
        ]),
        ('Compare two Attune train lists', [
            ('• The heading row is found automatically (extra title rows and column order do not matter). Trains '
             'are paired by UID, days, STP and start date when there is a UID column, otherwise by headcode, days '
             'and origin departure time. Without a UID, a retimed train is still paired (and its new time reported '
             'as a change) when it is the only train left on each side with its headcode, days and origin; where '
             'two or more are left, they are listed as added and removed rather than guessed. An LTP row and its '
             'STP twin with the same key keep to their own stage.'),
            ('• Every column present in both lists is compared; times compare as HHMM (05:10, 0510 and an Excel '
             'time are equal) and numbers as numbers. Output: Summary, Changes by Train, Trains Added, Trains '
             'Removed and What Was Compared (which columns were compared and how trains were paired).'),
        ]),
        ('Check an Attune XML against Section 4 possessions', [
            ("• Inputs: the Attune XML of the timetable, and Network Rail's Engineering Access Statement Section 4 "
             '(Standard Possession Opportunities) PDFs for the routes it runs on (e.g. 2027 EAS V4 S4 - KS, - EC, - '
             'EMR). Add several with Add... beside Section 4 PDFs, or drop them with the XML on the Input card.'),
            ('Or leave the Section 4 PDFs box blank to check the rule set in use (the note under the boxes names '
             'it): the app has the 2027 EAS v4 Section 4 rules for Kent & Sussex, Anglia, East Coast, East Midlands '
             'and Wessex built in (13/12/2026 to 11/12/2027), so nothing needs adding.'),
            ('When Network Rail publishes newer Section 4 PDFs, add them once as a rule set in Settings > Section 4 '
             'rules (Add Section 4 rule set...); that set is then used instead (pick the built-in set there and '
             'press Use this set to go back to it). While the PDFs are read, each file is named beside a moving '
             "bar; Stop ends it after that file and adds nothing. The latest rules are on Network Rail's "
             'operational rules page, linked from the same Settings page.'),
            ("• The PDFs' tables are read from their drawn cells: each section (e.g. Shepherds Lane Jn and Herne "
             "Hill 110.3), each night (WEEK END, SUN/MON, MID WEEK), each period's windows (e.g. 0140 T-F to 0350 "
             'T-F is 01:40-03:50 on Tuesday to Friday mornings) and what is blocked.'),
            ('• A train clashes when it calls at or passes both ends of a section at a time inside a window, on a '
             "day and in a period the possession applies to (only periods the XML's dates cover). Locations are "
             "matched to the XML by name (Network Rail's and Attune's spellings, e.g. Victoria Eastern / London "
             'Victoria); sections whose locations are not in the XML are listed under Places Not Checked, by line of '
             'route (a location on two lines of route is listed under each).'),
            ('• Not Checked lists everything the check left out and why: each possession window that could not be '
             'read (5 in the built-in rules), then the rows, sections and trains left out, with the sheet that has '
             'them. The result is amber when trains in this timetable run through the section of a window that '
             'could not be read, or when nothing was checked.'),
            ("• Trains not checked (listed on Trains Not Checked): trains that run as required (the XML's "
             'runs-as-required marking) unless they are passenger trains, and every train worked by a MAINT diagram.'),
        ]),
        ('Section 4: lines used and other operators', [
            ('• Without a VPT, the XML has no running lines, so each clash says Every line blocked or Some lines: '
             'check the line used. Where only the Down (or Up) line is blocked, a train is taken as Down when it '
             'reaches the first-named location first, and trains the other way are left out. Midweek possessions '
             'available only some weeks show it (e.g. 8 weeks a year).'),
            ('• GTR VPT (optional): add a VPT of the same plan and a clash where only some lines are blocked is '
             'settled by the line each train runs on through the section, which the XML does not have. Each XML '
             "train is matched to its VPT train by train ID, day and the time at the section's first end."),
            ('A train on a blocked line stands as an Every line blocked clash; a train on a line that is not '
             'blocked (e.g. the Slow line when only the Fast lines are blocked, or the Up line when only the Down '
             'is) goes to Exempt with the reason; where the line is not known the clash stays Some lines: check the '
             'line used. The line is shown in the Line used (VPT) column.'),
            ('A line code gives its direction from the first letter (D Down, U Up) and its kind from the last '
             'letters: F Fast, S Slow, M / ML Main, R Relief, L Local, Q Quarry (e.g. SL, FL, DBF, UBS, UML, QL); '
             'anything else is unknown.'),
            ('• Other operators (optional): their trains are added to the check (all are checked: a VPT does not '
             'say RAR or MAINT), with an Operator column: a VPT is preferred, and an Attune Single Train Report '
             '(F3) print (PDF or Word) also works: its Line column gives the running lines and each train keeps the '
             "operator the print names. The box also takes Attune XMLs and CIF files, and is the app's one list of "
             "other operators' files."),
        ]),
        ('How Section 4 remarks are read', [
            ('• Remarks are checked for each train. The REMARKS column can except some trains or limit the '
             'possession, so it is applied to each clash:'),
            ('• excepted train types (e.g. Except ECS, Not applicable to passenger trains, Freight only), from the '
             "train's class (1, 2, 9 passenger; 0, 3, 5 empty; 4, 6, 7, 8 freight);"),
            ('• named trains (1A23 excepted, Possession to be given up for the passage of 1A09, 6D10 to be '
             'permitted to pass, after passage of 5E10);'),
            ("• depot access (Access to Selhurst Depot via Norwood Jn): the train's routing and destination are "
             'checked: it must run to or from that depot and pass the route named;'),
            ('• dates and weeks (Not 24/12, Only 01/06 to 30/06, Weeks 12-20), lines left open (Fast lines open, '
             'Trains to be timed over the Slow lines), routes to be kept and other possessions (Not when ... is '
             'taken).'),
            ('A clash the remarks lift goes on the Exempt sheet with the reason; a remark that needs checking by '
             'hand (weeks, another possession, wording the app does not recognise) keeps the clash, shaded, and '
             'says what to check (Remarks for this train).'),
        ]),
        ('Check an Attune XML against the Timetable Planning Rules', [
            ('• Inputs: the Attune XML of the timetable, and the route TPR PDFs for the routes it runs on (e.g. TPR '
             '2027 V4 SX.pdf). The headway tables (section 5.2) are read: each section with its Down and Up '
             'headway, following a non-stopping or a stopping train. Where a table gives a headway by line (Slow, '
             'Fast), in one cell or on rows of their own, the smaller is used; headways given in words (single '
             'line, one train working) are not checked, and where only one direction is given in words the other is '
             'still checked.'),
            ('• Each pair of trains running the same way through a section, the second after the first, is checked '
             'at both ends, a pair either side of midnight included: closer than the headway is listed, with the '
             'rule, its page and the days it happens. The stopping headway applies when the first train stops '
             'between the ends of the section or at its far end. Where the LTP and STP versions of a train both run '
             'on a day, only the STP one is checked. Trains on different platforms, or that BPLAN puts on different '
             'lines, are not a following pair.'),
            ("• Each train's time between two timing points is checked against Network Rail's sectional running "
             'time for its unit type (BPLAN, built in): a leg timed faster is listed to check, as BPLAN can be '
             'older than the timetable.'),
            ("• Station checks (off until ticked) add three tabs, read from the TPRs' station pages. Turnarounds: a "
             "unit turned round in less than the TPR's minimum. Platform re-occupation: a train, empty stock "
             'included, into a platform sooner after the last than its margin. Train lengths: a train longer than '
             'the platform it calls at (more than 2 metres over).'),
            ('• Where a TPR gives a station several figures by service (main line, suburban), the XML does not say '
             'which applies, so the shortest is used and what lies between is only counted. The exception is London '
             "Bridge, where headcodes tell Southern Metro trains: they take the suburban figure and every other train "
             'the main line one. A note in the TPR that '
             "may allow less is shown beside the train. Only a station's own figures are used, not the TPRs' "
             'standard values, and selective door opening is not known: the locations not checked are listed.'),
            ('• Junction margins and dwells are not checked. Headways whose locations are not in the XML, and table '
             'rows that could not be read, are listed on Not checked. Output: Excel, PDF or Word. Side by side can '
             "show it train by train, and the track map's Reports > Check the trains against the Timetable Planning "
             'Rules... marks the locations on the network; neither has the station checks.'),
        ]),
        ('Compare two sets of Section 4 PDFs', [
            ('• Choose the original and the updated Network Rail Section 4 PDFs (several on each side for several '
             'routes). Each possession row is paired by section number, night and what is blocked (a section often '
             'has several possessions for a night, one for each line blocked, so the number and night alone repeat; '
             'a row whose blocked line was edited is still paired by its windows) and compared: the section and its '
             'end locations, the periods and their dates, the possession windows (times and days), what is blocked, '
             'and the remarks.'),
            ("• Notes are compared too: each route's NOTES and Timetable Construction Notes, and other text outside "
             'the possession tables (such as the track patrolling plans), route by route and sentence by sentence, '
             'so an edited note shows as changed rather than as one removed and one added. Text struck through (what '
             'an issue has changed or taken out) is left out, in the notes as in the tables. Notes are read from the '
             'PDFs; a rule set saved in the app holds the possession rows only, so a comparison from saved rule '
             'sets does not include notes (the report says so).'),
            ('• Header details are not compared. The running header and footer (version, date, page numbers, next '
             'issue date) are found by repetition and shown on What Was Compared for information, e.g. Version 4.0; '
             'Date 10th July 2026, so you can see which issues were compared.'),
            ('• Comparing two different issues (or years): the dates always move, so possession dates are not '
             'compared, and dates in remarks and notes are ignored. Remarks and notes only count as changed when '
             'their content changed: capital letters, punctuation, spacing, abbreviations (Jn / Junction) and '
             'spelling slips do not. Times, numbers, line names and any other word still do. The same applies to '
             'the TPR comparison.'),
            ('• Output: Summary, Changes (each changed item, what changed, original and updated), Added, Removed '
             'and What Was Compared. The Book column, left of Where, says which region the item is from (taken from '
             'the file name, e.g. 2027 EAS V4 S4 - EC.pdf is EC). Tick Also save the PDFs with the changes '
             'highlighted to save a copy of the updated PDFs (changes yellow, additions green) and of the original '
             'PDFs (removals red), each highlight with a note saying what changed.'),
        ]),
        ('Compare two sets of Timetable Planning Rules', [
            ('• Choose the original and the updated TPR PDFs (route TPRs, e.g. TPR 2027 V4 EM.pdf). Every table is '
             'read from its drawn grid (line-of-route tables, headways, junction margins and station planning '
             'rules, standages...), with a table carried on to the next page kept as one table, and every paragraph '
             'and note between them.'),
            ("• Left out, and listed on What Was Compared: Network Rail's covering commentary (the summary of "
             'changes at the front, before the rules start), the contents pages, the running header and footer '
             '(found by repetition on every page, whatever the page size; the version and date are shown for '
             'information), and any wording the issue deleted (green and struck through), so each document is '
             'compared as its final text. The thin change bars in the margin are not table lines.'),
            ('• Sections are read from the numbered headings (e.g. 5 Running Times, Margins and Allowances > 5.3 '
             'Junction Margins and Station Planning Rules), and a line-of-route title such as LN3340 ALREWAS '
             '(INCLUSIVE) TO WICHNOR JN names its table. Tables are paired by section and title (section numbers '
             'left out, so a renumbered section still pairs). Rows are paired by lining the two versions of a table '
             'up, not by their first column (which repeats a lot in the real tables: platforms, movements): an '
             'inserted, deleted or edited row never shifts the others, and a row whose first cell is edited a '
             'little is still paired. Each cell is compared under its column heading; paragraphs are compared '
             'section by section, sentence by sentence.'),
            '• Output as for Section 4 (including the Book column and the highlighted PDFs).',
        ]),
        ('Check delays for chosen services', [
            ('• What it shows: how chosen trains really ran over a range of dates, measured as Network Rail '
             'publishes it (On Time, Time to 3, Time to 15, PPM and CaSL), with their lateness, the minutes lost '
             'between locations and the delay reasons. Task: How the plan ran > Check delays for chosen services.'),
            ('• Trains from: An Attune XML takes the XML of the timetable that ran (each train is matched to it) and '
             'the trains (headcodes such as 1F23, service groups such as 1F or 2H, or corridors from Settings > '
             'Corridors, separated by commas). Two stations needs no XML: see Check delays between two stations. '
             'Both take the first and last dates and the days of the week.'),
            ('• Source: HSP (Historical Service Performance, which needs the key in Settings > Accounts and keys; see '
             'Check delays between two stations), Live records (the train movements kept on this PC while Live '
             "trains was on: only those days) or both. Where both have a run, HSP's is used for the figures and the "
             "two are compared on a tab of their own. HSP's answers are kept on this PC, so a later check asks only "
             'for the weeks not asked before.'),
            ('• By Train and By Service Group: the days planned and recorded, the station stops recorded, the five '
             'measures, the average and most minutes late at the destination, and the days with no arrival recorded '
             '(cancelled, or not recorded), which are left out of PPM and CaSL. Lateness is against the public '
             'times; where the XML has none at a stop, the working time stands in for it.'),
            ('• Minutes Lost by Section: lateness gained between two locations recorded in turn. Delay Reasons: '
             "Darwin's codes from HSP, in words."),
            ('• Options, each off until ticked: Late day after day (trains 3 minutes late or more at the same location '
             'on most days recorded there: candidates for a retime), Section running against the plan (each '
             "section's median and 90th percentile running time against the planned one), Dwells (the time stood at "
             'each stop, booked and actual; a train that arrives early is counted from its booked arrival, so waiting '
             "for its booked departure is not time over), Every run (each run's stops with their booked and actual "
             'times, a row each, to filter in Excel), Platforms used against those booked (below) and Compare with a '
             'second range of dates (the same trains before and after a change; with an XML only).'),
            ('• Platforms used against those booked (option, from Live records only): Platforms gives each booked '
             'platform the runs compared, how many used it and the others used; Regularly Replatformed lists the '
             'trains at another platform on most of the days recorded there, and on 3 or more: candidates to replan. '
             'Notes says how many reports had a platform. Where every train booked at a platform is reported at one '
             'other, the two probably number it differently; that is said beside it, and its trains are not listed.'),
            ('• Operators (option): only the trains worked by the operators chosen (SNGX, TLGN, Other), by the '
             'depots of the unit diagrams that work them. None chosen: all of them.'),
            ("• Running record (Settings > Accounts and keys): Live trains keeps each day's train movements for the "
             "days you choose (90 to begin with). Once a day has ended, its GTR trains' real times and "
             'cancellations, with the reason code TRUST gives, are also added to a compact record kept for two '
             "years, in the folder that holds HSP's answers; Settings shows its size. Delays for chosen services "
             'reads it for days Live trains no longer keeps.'),
        ]),
        ('Check delays between two stations', [
            ("• What it does: checks how every train between two stations ran on past days, any operator's, with no "
             'XML. It shows where the running times or dwells in the plan are too tight, or too slack. Task: How the '
             'plan ran > Check delays for chosen services, with Trains from set to Two stations.'),
            ('• Before the first run: sign up (free) at raildata.org.uk, subscribe to Historical Service '
             'Performance (HSP), copy the Consumer key from its API access page and paste it into Settings > Accounts '
             'and keys > HSP key, then Save. The key is kept protected for your Windows login and is sent only to the '
             'Rail Data Marketplace. Forget the account and keys... removes it.'),
            ('• Inputs: the two stations, picked by name or typed as three-letter codes (BTN, VIC), the booked '
             'departures from the first station to include (07:00 to 10:00, say), the first and last dates (up to a '
             "year, before today) and the days of the week. Operators narrows it to some operators, by Darwin's codes "
             '(GTR is GN, GX, SN and TL).'),
            ('• How long it takes: HSP is slow, so it is asked for a week and an hour of departures at a time, then '
             'for each day each train ran. A busy hour for a month takes a few minutes; a whole day of a busy line '
             'for a week takes a quarter of an hour or more. Stop ends it. The answers are kept on this PC, so the '
             'same check again is quick.'),
            ('• By Train: one row per booked train, with the days it ran, how many arrived at the second station on '
             'time, up to 5 minutes late or more than 5 minutes late, the average and the most minutes late, how many '
             'have no arrival recorded (cancelled, or not recorded there), and On Time, Time to 3, Time to 15, PPM '
             'and CaSL.'),
            ('• Time Lost Between Stations: each stretch between calling stations in line order, with its booked '
             'and average actual running time, the average minutes lost (negative when trains gain), how many runs '
             'lost 2 minutes or more and the most lost. Delay Reasons counts the late running and cancellation codes '
             'recorded, each with its reason in words.'),
            ('• The options are those of the check with an XML: Late day after day, Section running against the '
             'plan, Dwells and Every run.'),
            ('• Notes lists what was asked and any runs (a train on one day) HSP gave no details for. If HSP is lost '
             'part way (the network drops, say), the runs read by then are kept and the rest count as no arrival '
             'recorded; Notes and the message after the run say how many. The data may be shared, but not resold as '
             'it is.'),
        ]),
        ('Check crowding and performance', [
            ('• What it does: finds the worst trains for crowding, delays and runs with no arrival recorded, says '
             'what the evidence suggests for each, and proposes fixes checked against the plan. Task: How the plan '
             'ran > Check crowding and performance. It saves a Word report and a workbook of every train.'),
            ("• Inputs: the Attune XML, GTR's passenger loading files for one or more periods, the days of the "
             'week, and where real running comes from: the Live records on this PC, HSP (needs the key in Settings '
             '> Accounts and keys; asked about the 100 most crowded trains only), both, or none. The running dates '
             "are the loadings' dates unless you give others. Optional: the routes' Timetable Planning Rules (PDFs)."),
            ('• Matching: each count is matched to the part of the timetable its date falls in, so summer trains '
             'are not judged on term-time loads; a part the counts do not reach is judged on running only. When the '
             "counts are from outside the timetable's dates altogether, trains are matched by headcode, day and "
             'time, as the capacity report matches them.'),
            ('• The measures: capacity used at the busiest point (seats and standing, from Settings > Fleet data), '
             'days full, minutes with people standing, lateness at the destination, minutes lost on the way, and '
             'runs with no arrival recorded. Each train is ranked on each and together. The Department for '
             "Transport's crowding measure (passengers over capacity at the critical load point, standard class, "
             'morning and evening peaks into and out of London, Brighton and Cambridge) is shown by city and peak.'),
            ("• Suspected reasons (evidence, not proof): fewer units than planned (GTR's counts), the train before "
             'cancelled or late, a long gap in front, busy stations neighbouring trains skip, loads grown since the '
             'period before (with two or more loading files), and long stops at crowded stations.'),
            ('• Fixes: lengthen with a unit standing at the origin that is back for its next work; swap units with '
             'a lightly loaded train on the same route; stop a lightly loaded neighbour at a busy station; retime '
             'into a long gap. Each is checked against the unit diagrams, the platform lengths and the attach '
             'allowances in the compendium lists, names the crew turns it touches (from the crew prints read in '
             'Settings) and lists what was not checked.'),
            ("• Headways and turnarounds: with the TPRs given, a retimed train keeps each location's headway (section "
             "5.2, the longest of the sections the location ends) and units keep each station's minimum turnaround "
             "(section 5.3: the row for the train's class, else the rows naming no class, leaving out other "
             "operators', empty stock and shunting rows; the longest that fits its length). Where the TPRs give "
             "none, the fixes keep 3 minutes and 4 minutes, and the report's notes list those locations and why. At "
             "London Bridge the suburban turnaround is for Southern Metro trains, told by their headcodes, and the "
             'main line one for every other train.'),
            ("• Rules you confirm first: the first run makes two lists in the data folder's crowding_rules folder, "
             'unit_formations (every formation the plan runs) and platform_lengths (from the TPRs added for the '
             'track map). Put Yes under Confirmed for each row that is right, and add or correct rows. A fix '
             'waiting on a row you have not confirmed is listed apart, with the reason.'),
        ]),
        ('Report late running', [
            ('• What it shows: how late trains really ran, from the real times kept on this PC while Live trains was '
             'on (Network Rail\'s train movements, TRUST). For each location, hour, train, service group and day of '
             'the week: the reports and trains counted, the share on time, those up to 5 minutes late and more, and '
             'the average and most minutes late.'),
            ('• How to run it: Timing Tools > How the plan ran > Report late running. It starts with every day kept; '
             'choose other dates or days of the week to see part of it, such as before and after a change. It needs '
             'no files.'),
            ('• By train and By service group list the latest first. Operators use the same headcodes, so each row '
             "gives TRUST's code for the train's operator (GTR is 88). A service group is the first two characters of "
             'the headcode.'),
            ('• Days when Live trains was off are missing, and times are kept for the days set in Settings > Accounts '
             "and keys (90 by default). The track map's Reports > Late running report saves the same workbook for "
             'every day kept.'),
        ]),
        ('Check how robust the plan is', [
            ('• What it does: finds where the plan is fragile, from how it really ran. Task: How the plan ran > '
             'Check how robust the plan is. Choose one of five checks; each saves a Word report and a workbook.'),
            ("• Tight turnarounds: each unit's arrival and its next working from the unit diagrams, how often the "
             'arrival came too late to leave on time, the minutes it passed on, and the margin that would have '
             "worked nine days in ten. With the TPRs given, each station's minimum turnaround is used; without "
             "them, 4 minutes. At London Bridge the suburban one is used between two Southern Metro trains only."),
            ('• Connections: at the stations in the interchanges list, each booked arrival and the next departure '
             'to each location it serves, how often the connection was missed and how long people waited instead. The '
             "first run makes the list in the data folder's robustness_rules folder, drafted with GTR's main "
             'interchanges, each with a 5-minute minimum connection and a 30-minute longest wait: change it to suit.'),
            ("• Platform use (Live records only): each station and hour's trains that stayed in a platform longer "
             'than booked, the trains held outside while it was taken, and the pairs of trains booked into the same '
             'platform close together.'),
            ("• Replay delays (Live records only): last rail period's first-cause delays (the minutes each train "
             'lost that its unit or crew did not pass on to it, an estimate) carried through the unit diagrams and, '
             'with the crew prints read in Settings > Crew rules, the crew reliefs. Each incident counts up to 30 '
             'minutes, and days with widespread disruption are counted but left out. The report first shows how '
             'close the replay of the plan that ran comes to what really happened.'),
            ('• Crew changeovers (needs the crew prints read in Settings > Crew rules > Read crew prints...): each '
             'location a crew leaves one train and joins another (a relief, a change of train, or travel as a '
             'passenger), how often the train left arrived too late for the crew to reach the next one, with the '
             "walk between the locations or platforms from the walking times list (or the compendium's allowance for "
             "one it does not list), or the crew's own journey where the turn shows a PASS, taxi or staff car, the "
             'minutes passed on and the margin that would have '
             'worked nine days in ten. A changeover whose arriving train follows a unit turnaround that is often '
             'too late is marked, as the two risks add up. Give a new timetable and its prints to see its '
             'changeovers tighter or looser.'),
            ("• Comparing a new plan: give the new timetable's XML and each check also shows how the same running "
             'would treat it: turnarounds and connections looser or tighter, and the delays replayed through its '
             'own diagrams.'),
            ('• Running: Live records are the train movements kept on this PC while Live trains was on; HSP (needs '
             'the key in Settings > Accounts and keys) is asked about the 100 tightest turnarounds or connections '
             'only. The dates are the last 28 days unless you give others; for Replay delays, the last complete '
             'rail period. A turnaround or connection needs 3 days of running to be ranked.'),
        ]),
        ('Create a changes sheet from an Attune changes report', [
            ("• What it does: turns Attune's changes report into a changes sheet (once called the TOVR sheet) laid "
             'out and worded the way the planners write one, so the changes are quick to read. Task: Timetable '
             'changes > Create a changes sheet from an Attune changes report.'),
            ('• Inputs: the changes report, printed from Attune to PDF. If you like, also the VPT export of the '
             'same plan for more detail, its Attune XML to show some operators only, a list of the trains you meant '
             'to change, to check none was missed, and the previous plan (the one Network Rail already has), to '
             'find trains changed back to it.'),
            ('• Making the changes report in Attune: select the relevant trains, click Compare to previous '
             'timetable by date, show the report and check its filter, then right-click, choose Print preview, '
             'print it and save it as a PDF. That PDF is the file this task needs. If its pages are numbered (Page '
             '2 of 5) and one is missing from the PDF, Details says so.'),
            ('• Other information (optional): your own words, put in the Other information column of every row, '
             "e.g. the bid's name (Bid 5) or a reason (Signaller request). Left empty, the column is left blank for "
             'you to fill in.'),
            ('• Output: an Excel workbook with SX, Sat and Sun tabs, one row a train: TID, Days run, Time, From, '
             'To, Alteration and Other information (blank for the reasons, which the report does not give, unless '
             'you type your own words for it). A train goes on the tab of every day type it runs on (Daily on all '
             'three); one whose days cannot be read goes on the SX tab, and Details names it. Locations are shortened '
             'as the planners write them (Victoria, Lovers Walk, Hove Yd, E Grinstead). Tick Add an Operator column '
             "(it needs the XML) for each row's operator in a column after Other information."),
            ("• Operators to show: with the plan's Attune XML, each train's operator (Southern, Gatwick Express, "
             "Thameslink, Great Northern) is found from the units that work it: the unit type, the diagram's depot "
             'and class 9 headcodes, as on the track map. Untick an operator to leave its rows off the sheet. A '
             'cancelled train is not in the new plan, so it takes the operator of the train that replaces it; a row '
             'whose operator still is not known is kept and listed in Details. The VPT alone cannot do this: it '
             'gives every GTR train the same operator code.'),
            ("• Reading the report: page numbers, the browser's date and address lines are left out; a change the "
             'browser wrapped onto the next line is joined up again; soft hyphens and hidden characters are taken '
             'out. A line that looks like a train (a TID, from and to) but could not be read as one is listed in '
             'Details, so its changes are never put under the train above without you knowing.'),
            ('• Side by side: the same rows, one item each, with the train call by call in the previous plan and '
             'the plan now (see Side by side > The changes sheet).'),
        ]),
        ('The changes sheet: wording, day splits and merges', [
            ('• Wording: Victoria platform 13F, Hove Yd siding 5, Retimed from Pouparts Jn, UBS from Battersea Pier '
             'Jn, Starts 4 minutes earlier, Now runs FSX, Extra stop at Berwick, Additional, Cancelled, and '
             "Cancelled – replaced by 2S97BV / Replaces 2H97BV (the planners' own wording) where a train added on "
             'the same route within a quarter of an hour takes the place of one cancelled. A change of bid status '
             'reads Reinstated (CA to OF) or Bid / Offer status now CA (was OF). Anything else Attune changes is '
             'copied in plain words.'),
            ('• Day splits: Attune shows a train split into two by its days as one Amended train (its days cut '
             'down, e.g. SX to MO) and one Additional train with the same TID on the rest (MSX). The two become one '
             'row under the days the train ran before: Day split: MO and MSX. MO Victoria platform 14. Days no part '
             'runs any more are listed (No longer runs FO).'),
            ('• Day merges: the other way round, an FO train cancelled and the FSX train extended to run on Fridays '
             'too. Attune shows an Amended train with days added (FSX to SX) and a Cancelled train on the days it '
             'gained. The two become one row under the new days: Day merge: now runs SX vice FSX and FO, then the '
             "amended train's other changes and, where the cancelled train started at another time, FO started "
             '06.05. The cancelled train is matched by its TID first, else by the same route within a quarter of an '
             'hour (its TID is then named: FO (1X24BS)). A train given more days with no train cancelled on them is '
             'listed in Details, in case one should have been.'),
            ('• Merge trains with the same change at a standard interval into one row: trains with the same change, '
             'days and route every 15, 20 or 30 minutes, hourly or two-hourly (three or more) become one row, its '
             'TID and Time the first and last (1W15BS-1W41BS, 09.09-15.39) and its alteration the change, the '
             'interval and every TID (Victoria platform 13F. Every 30 minutes, 14 trains: 1W15BS, 1W17BS...).'),
        ]),
        ('The changes sheet: notes, trackers and the previous plan', [
            ('• Rows and notes: press Read the report under Rows and notes. Every row the sheet will have is '
             'listed: TID, days, time, Alteration, Note, Previous plan and Leave off. Type a note beside any row '
             "and it goes in that row's Other information, after the words for every row (Bid 5 – Driver request). "
             'Reword an alteration in its own cell, and tick Leave off for a row that should not be on the sheet. '
             'Notes, rewording and rows left off are kept for that report as you type, so they are there again when '
             'you read it next time, after changing a file or in a later session (the last 40 reports are kept).'),
            ('• Add to tracker: choose an existing tracker (.xlsx) and the rows are added below the ones on each '
             "day's tab, in the tracker's own columns and formatting. Nothing on it is changed, moved or removed, "
             'and it is saved as a copy ([tracker name] – updated), so the tracker itself is not touched. A row the '
             'tracker already has word for word is not added twice. A train it has already (on any tab) is added '
             'and noted in Details with what its row there says, as this may be a second change to it: check the '
             'earlier row still says what NR need. With the Operator column ticked, the operator goes in the '
             "tracker's own Operator column, if it has one."),
            ('• Previous plan: the plan Network Rail already has, as an Attune XML or VPT, Attune train prints '
             "(PDF or Word) or Network Rail's CIF; choose one or more files. With the VPT or XML of the plan now as "
             'well, '
             'each train on the sheet is compared with that plan: its days, calls, times, platforms and lines, only '
             'where both files give them (a VPT and an XML mark some stops differently, so between those two only '
             'times and locations are compared).'),
            ('A train changed and then changed back is the same as the previous plan; a train added since and now '
             'cancelled was never in it. Neither needs telling NR, so Details lists them and, with a tracker, names '
             "their rows there that can come off. Each row's result shows in the Previous plan column. Day splits "
             'and merged rows are left for you to check.'),
        ]),
        ('The changes sheet: checks it makes', [
            ('• Trains to check: a list of the trains you meant to change (an Excel workbook or CSV with their TIDs '
             'or headcodes anywhere in it, or a VPT of them exported from Attune). Each one is checked for a row on '
             'the sheet (Details says whether the report does not list it or the operator filter left it out) and, '
             'with the XML or VPT, for a place in Attune (a train the sheet shows as cancelled is expected to be '
             'gone). Drop the list on its own box: dropped anywhere else, an Excel file is taken as the tracker and '
             "a VPT as the plan's."),
            ('• With the VPT: a retime with no stop after it is worded by the arrival it moves (Retimed arrival at '
             'Victoria), the two parts of a split are compared stop by stop (a platform or calls that differ), and '
             'a train the report has but the VPT does not is listed in Details: the VPT may be from another plan.'),
            ("• Every train in the VPT has an entry: export the bid's trains from Attune as a VPT and Details says, "
             "term by term, why its count of trains and the count of rows differ (a day split puts two of the VPT's "
             'trains on one row, a cancelled train is on the sheet but not in the VPT, a merged row holds several), '
             'and lists each train in the VPT that has no entry. A VPT of the whole plan is noticed and not listed '
             'train by train.'),
            ('• Other checks in Details: a train in the report twice word for word (a page printed twice) is on the '
             'sheet once; an amended train the report gives no detail for reads Amended – no detail in the report; '
             'changes listed under an added or cancelled train, a kind of entry this version does not know, and a new '
             "start time that cannot be read (Alteration then has the report's own line) are listed for you to look "
             'at.'),
        ]),
        ('Summarise the changes between two timetables', [
            ('• What it does: compares two timetables and writes a Word document that groups the changes by what '
             'they share, rather than train by train, ready to send round. Task: Timetable changes > Summarise the '
             'changes between two timetables.'),
            ("• Inputs: each timetable's Attune XML (with its STP XMLs if it has them), and its VPT if you have it. "
             'Each is read as the date splits report reads it, and the two main parts are compared on the days of '
             'the week both have, as the unit diagrams work the trains.'),
            ("• Groups: the same retime from the same location across a service group; a section's running time "
             "changed for several trains; calls added or dropped at a location; a station's platforms reshuffled; "
             'trains added or removed in a time band on the same days; trains renumbered, rerouted, turned short or '
             'running further; formations lengthened or shortened; unit types changed. The largest group comes '
             'first. A retime caused by a call added or dropped, or by a slower section, is said in that group '
             'rather than listed twice. A one-train retime or platform change is listed under Smaller changes, '
             "unless its unit's next working changes with it."),
            ("• Where the time comes from: each retime and each section's running time change says what made it: a "
             'later or earlier start, a dwell at the location the retime starts, or the running time. With both '
             "timetables' VPTs (the Attune XML holds no allowances), the running time is split again into the "
             'engineering, pathing, performance and adjustment allowances and the sectional running time, the rest '
             'once the allowances are taken off. Trains in a group that differ are counted apart.'),
            ('• Formations: a formation lengthened, shortened or worked by another unit type gives the whole '
             'formation now and before, unit by unit, with its cars and seats (first and standard class, from '
             "Settings > Fleet data), the seats gained or lost on each train and, for a group, in all. Each train's "
             "row says the same beside it, and an added or removed train's row gives its formation."),
            ('• What it shows: tick Passenger trains only to leave out empty stock and light engines, and Major '
             'changes only to leave out platform changes, renumbering, the smaller changes, and retimes or running '
             'time changes under 3 minutes. Service groups (e.g. 1A, 2H) keeps only those.'),
            ('Layout Simple gives a line for each service group summing up its changes (trains added, removed, '
             'retimed and by how much, stops, routes, formations with the seats gained or lost), then each group of '
             'changes in one row; Full gives each group with what it leads to, its evidence and a Reason line. A '
             'simple summary has no Reason lines, so make a full one for the change check or to suggest reasons '
             'next time. Order By service group lists the groups service group by service group, largest first in '
             'each.'),
            ('• What it leads to: each group is followed through to the unit diagrams: how many diagrams work its '
             'trains, how many of those change, and the units whose next working changes or whose turnaround gets '
             'tight. Figures before and after gives the trains, unit diagrams and most units out at once on a '
             'Monday, Saturday and Sunday.'),
        ]),
        ('The change summary: evidence, reasons and history', [
            ("• Evidence, each optional: both issues of the TPRs and of Section 4 (their changes at the group's "
             'locations), real running in the earlier timetable from the Live records on this PC (its last eight '
             "weeks; HSP is not asked), and GTR's loading files from the earlier timetable. A group with none says "
             'so.'),
            ('• Reason: each group has a Reason line to fill in, in Word. Give the finished summary in Earlier '
             'change summaries next time and the reasons are suggested wherever the same change turns up again '
             '(they are kept on this PC, so they are suggested on later runs too). Crew turns are shown beside each '
             'train once crew prints have been read under Settings > Crew rules.'),
            ('• Change history: each summary keeps its train changes on this PC, and Check whether timetable '
             'changes worked adds its verdicts to them. When a later summary undoes one of those changes (a train '
             'added back, removed again or retimed back within a minute at the same location), a line under its group '
             'says so, naming the earlier summary and what the change check found (and Details has the same Note:).'),
        ]),
        ('Check whether timetable changes worked', [
            ('• What it does: takes a change summary whose Reason lines are filled in and, for each reason, says '
             'whether the change did what it was for, from how the trains really ran before and after it. Task: '
             'Timetable changes > Check whether timetable changes worked.'),
            ('• Inputs: the change summary (Word), the two timetables it compared (their Attune XMLs), a stretch of '
             'dates before the change (8 to 12 weeks is best) and one after it, the days of the week, and where the '
             'runs come from: HSP (needs the key in Settings > Accounts and keys), the Live records on this PC, or '
             "both. For a crowding reason, GTR's loading files of each period. The dates start as the 12 weeks "
             'before the last timetable change and the weeks since it.'),
            ('• Reasons it understands: to improve punctuality at a location (e.g. "to improve punctuality at Haywards '
             'Heath") or at destination, to cut journey time (between two locations, or end to end), to recover '
             'lateness (reliability) and to cut crowding. A reason in other words is listed under Reasons not '
             'understood, with the forms that work. Each block says what the reason was understood as.'),
            ('• How it judges: the changed trains are compared with similar unchanged trains (the same way through '
             'the same location at nearby times), before and after the change, so the season, the weather and '
             'disruption on the route cancel out. Trains just ahead of or behind a changed one are kept out of the '
             'comparison and shown apart as knock-on. Bank holidays and 24 December to 2 January are left out, and '
             'so are days of major disruption (judged on the comparison trains); a line gives the result with every '
             'day kept. For a reliability reason every day is kept.'),
            ('• Verdicts: Improved, Worse, No clear change or Not enough data yet, each with its likely range '
             '(90%). Improved or Worse needs the change to be at least half a minute (a minute for journey time) '
             'and clear of the day-to-day swing. At least 4 weeks of each kind of day after the change are needed; '
             'the report says how many more days would settle it. Where far fewer runs were recorded on one side '
             'than the other, there is no verdict.'),
            ("• Beside each verdict: Time to 3 at the location; the trains' journey time and arrival time as run, so "
             'added time in the plan shows (a train judged against a slacker plan looks better without running any '
             'better); the first two weeks after the change, which can differ while it settles in; and a warning '
             'when the changed trains were at their worst just before the change. A verdict says what happened '
             'after the change, not that the change caused it.'),
        ]),
        ('Measure the work of each timetable change', [
            ('• What it shows: how much work each timetable was, from what changed since the timetable before it, '
             'so you can show the business how one plan compares with the ones before. Task: Timetable changes > '
             "Measure the work of each timetable change. Give two or more timetables' Attune XMLs in any order; "
             'they are put in date order, and an STP XML goes with the timetable it falls in.'),
            ('• Work, in three areas counted apart: trains (each train added, removed or changed between the '
             "timetables' main parts, once however many ways it changed), unit diagrams (changed, new or gone, by "
             'the trains they work and where) and crew turns (changed, new or gone in the crew prints). Each split '
             'version in the new timetable that differs from its main part counts as one more change; a crossover '
             'week at the edge of an export does not.'),
            ("• Share changed: the work against the new timetable's size. Against the change before: the work "
             'against the change before it, so May 26 into Dec 26 is set against Dec 26 into May 27. Over 100% is '
             "more work, under 100% less. Where two changes cover different weekdays (an export of one day's "
             'diagrams), they are set against each other on the days both cover, and the Summary says so.'),
            ("• Crew prints (option): TRENT crew diagram prints (Word); each goes with the timetable its turns' "
             'dates fall in, and crew turns are counted where both timetables of a change have prints. As in the '
             "date splits report, a line's day code, the unit type and unit diagram numbers are not crew work."),
            ('• Schemes or periods (option): a name, a colon and the dates, e.g. Brighton blockade: '
             '01/02/2027-14/02/2027, separated by semicolons. Each counts the STP trains and STP diagrams of the '
             'STP XMLs given that run on any of its dates.'),
            ('• Weights (option): for one overall figure, how much a train, a diagram and a crew turn change take '
             'against each other, e.g. trains=1, diagrams=4, crew=3. Left blank, each area stands on its own.'),
            ("• Count the rework between proofs (option): add every proof's Attune XML. XMLs with the same dates are "
             'taken as proofs of one timetable, in the order they were exported, and each is set against the one '
             'before it. A split version counts only when it is new, gone or different since the earlier proof. The '
             'last proof is the timetable everywhere else in the report.'),
            ('• Cut-off dates (option): the changes made after a date, one date for each timetable, separated by '
             'semicolons. The last proof exported on or before the date is set against the last proof. An XML says '
             'when it was exported, not when a train was changed, so keep the proof that was current at the cut-off, '
             'and do not export an old one again later. Neither option counts crew turns, as a print does not say '
             'which proof it was made from.'),
            ('• Saved as Excel: Work by Change (with a chart), Train Changes (each way a train changed), Diagram '
             'Changes and, with prints, Crew Turn Changes; Rework and After Cut-off when asked for.'),
        ]),
    ]),
    ('Side by side', [
        ('Compare side by side', [
            ("Side by side shows the other tools' comparisons and checks in the window, train by train (or row by "
             'row), so each difference can be confirmed. Its Task list has a group for each tool.'),
            ('Stock Tools: two CWNs or platform workings, a new round on an earlier comparison CWN (only what '
             'changed since that comparison), a CWN against its Attune XML, next-day diagram numbers from an '
             'Attune XML, the date splits check, the merge check, two berthing charts, and a round of changes to a '
             "berthing chart (as Stock Tools' task highlights them). Stats Pack: two plans, two stats pack files, "
             'the unit reports or the capacity report of two plans and two timetable summaries.'),
            ("Timing Tools: the GTR timetable or an Attune XML against Network Rail's, "
             'a timetable against train prints or an Attune '
             'train list, two sets of train prints or VPT exports, two Attune train lists, the Section 4 check '
             '(watching the XML as you correct it), the TPR check, two sets of Section 4 PDFs or TPRs, the '
             'associations check and the changes sheet.'),
            ('Checks that have nothing to set side by side are on their own tool only: the trains at chosen '
             'locations (Stock Tools), and delays, crowding, robustness, the change summary and the change check '
             '(Timing Tools). A saved setting or progress file made for one of them in Side by side before 5.0.49 '
             'opens it there.'),
            ('• Choose the task and its files (or drag them onto the tool), then press its run button or F5. The '
             "run button says what the tool's own page says for the same task (Compare, Add new round, Compare plans, "
             "Check timetable...). The Stats Pack tasks use that tool's days, operators, fleets, "
             'unit reports, mileage flag and capacity choices (group, corridor or stations, and time window). For '
             "CWNs Side by side has Stock Tools' day tick boxes, and follows its Ignore differences only "
             "in spacing or punctuation and Count unit diagram changes ticks. The check of an XML against Network "
             "Rail's timetable uses Timing Tools' date and STP tick. Other operators boxes show the app's one list."),
            ('• After a run, Make the report in Stock Tools... (or Stats Pack..., Timing Tools...) beside Refresh '
             'when a file is saved shows that tool with the same task chosen and the same files in the same boxes, '
             'ready to press its run button. Its options are its own, as you left them there. For the unit reports '
             "or the capacity report of two plans, that is Stats Pack's own compare task (Compare the unit reports "
             'of two plans, or Compare the capacity reports of two plans).'),
            ('• Refresh when a file is saved (ticked): the files are watched. Save either one (after correcting a '
             'time in Excel, say) and the comparison runs again, usually within a second or two, reading only the '
             'saved file. The selected train stays selected, trains changed by the save are marked * in bold, and '
             'Show: Updated by the last refresh lists just those. Changing the days or an option compares again '
             'without marking anything. If a file is moved or deleted, the note above the list says so.'),
            ('• The task, its files, the Show choice and the ticks are kept for the next time the app is opened. A '
             'file that has gone since stays in its box and is named in the status line.'),
            ('Side by side uses exactly the same reading and matching as the other tools, so it agrees with '
             'their reports. Every comparison task has a Side by side task except Compare two folders of CWNs '
             '(batch), whose pairs can be compared here one at a time. Side by side never changes the files it '
             'compares: it saves only your confirmed marks (in the settings folder), the progress files you save '
             'and the lists you export.'),
        ]),
        ('Reading the list and the details', [
            ('• The list: every train (or stats row) is listed on the left. Show filters it (Differences only, All, '
             'Added, Changed, Issues, Paired (check by eye), Removed / missing, Unchanged, the confirmed states, or '
             'Updated by the last refresh) and Find (Ctrl+F) searches it.'),
            ('• Details: click a train to see it beside its match on the right, with differences coloured (yellow '
             'changed, green added, red removed or missing, orange issue, grey not compared), marked in the first '
             'column (~ changed, + added, - removed or missing, ? issue) and described underneath. Previous and '
             'Next (Shift+F3 and F3) step through the trains with differences. Click a row on the right to '
             'highlight it across both sides, with its full values in the box underneath. Changed rows only (above '
             'the results; remembered) shows only the rows that differ.'),
            ('• The Status names the broad kind of change (Timing, TID (train ID), UID, Days run, Header, Calling '
             'points, Platform/line, Activity...), e.g. Timing, TID change; the notes underneath give the detail.'),
            ("• Train prints: the train's header details (days run, IDs, dates, class, power type...) sit under a "
             'Train header details heading at the top, folded away at first. Click it (or press Enter on it) to '
             'show or fold them; the app remembers your choice. Folded, the heading still turns yellow and says how '
             'many details differ.'),
            ('• Options: Leave out trains only in the first file (the original or reference), for a print that '
             'covers only part of a timetable. Check for differences (on) can be unticked to pair the trains for '
             'checking by eye, with nothing marked as a difference. Passenger times only (CWNs, timetables and '
             'train prints) hides passing times and times shown in one file only. Check header differences and '
             'Check timing differences (timetables and train prints, both on) can be unticked to ignore one kind: '
             'those differences are shown in grey and do not make a train count as changed.'),
            ('• Notes about the comparison (days a file does not cover, trains left out) are shown in the warning '
             'colour above the list; point at them to read them all.'),
        ]),
        ('Confirming trains and saving progress', [
            ('• Confirm each train as you check it: click its first column, press Space, or press Confirm. Show: '
             'Not yet confirmed and Show: Confirmed list what is left and what is done, and the count under the '
             'list shows your progress.'),
            ('• Confirmed marks are saved automatically for each pair of files and come back when the same files '
             'are compared again. Progress > Save progress... and Load progress... keep them in a file of your own, '
             'with the files and options, to carry on tomorrow or hand over. Save progress... offers the output '
             'folder (Settings > General > Save outputs to) and a name such as Side by side progress 13-12-2026 '
             '0915.json.'),
            ('• If a refresh changes a train after it was confirmed, its confirmed mark comes off and it is listed '
             'under Changed since confirmed (marked !).'),
        ]),
        ('Pop out, export and the right-click menu', [
            ('• Pop out (Ctrl+Shift+P) puts only the results (the list and the details) in a window of their own, '
             'for another monitor or beside your work. The task, files and options stay in the main window: choose '
             'them and run there, and the window shows the result. The selected train, the confirmed marks and a '
             'refresh in progress carry on. The window offers Full screen (F11; Esc leaves it) and Always on top, '
             'and F5 compares again. Bring back, or closing the window, puts the results back. Its size and place '
             'are remembered; if that place is no longer on a screen, it opens on the main screen.'),
            ('• Right-click a train in the list (or press the menu key or Shift+F10) for, with 1A23 standing for '
             "its headcode: Show 1A23's planned route, Show 1A23 on the track map (the map opens at the location the "
             "train is, with its units picked), Follow 1A23 on the track map, Compare 1A23's two versions on the "
             "track map, Mark as confirmed or Take off the confirmed mark, Copy the train's name, Copy the "
             'differences, and Next difference or Previous difference.'),
            ('• Where the results say where they are (CWN location tabs, Section 4 clashes, associations, TPR '
             "breaches), Show where the differences are on the network marks each location on the track map's network "
             'in its colour (red an issue, purple removed, amber changed, green added) with how many are there; '
             'hover a mark to list them.'),
            ('• Export... saves the trains listed (with the filter and search applied) to Excel, PDF or Word: a '
             "What Was Compared sheet, a Trains Listed sheet (each train's result and differences in words) and a "
             'Differences in Detail sheet (each differing call or field, coloured as on screen). It offers the '
             'output folder and a name such as Side by side 13-12-2026 0915.xlsx; a PDF or Word copy is headed Side '
             "by side – and the result's title."),
        ]),
        ('Train route', [
            ("• Train route (ticked above the results; remembered) shows the selected train's whole planned journey "
             "under the list, read from the Attune XML: the task's own XML when it has one (the updated one first), "
             "else one chosen with Plan XML..., else the track map's. The tick is offered only for tasks whose "
             'items are trains (the train comparisons, the TPR check and the Section 4 check); for the others it is '
             "hidden and the right-click menu's planned route is greyed."),
            ('• It has a strip of the journey from end to end, with its stops, the junctions it takes (red '
             'diamonds) and the train where the plan has it at the time shown, and a table of every timing point: '
             'arrival, departure or passing time, platform, the line it leaves on and the path it takes in, and '
             'Junction (pass), Operational stop or Starts / Terminates. Points passed are greyed and the one it is '
             'at (or last passed) highlighted.'),
            ('The line underneath says where it is in words (Between Preston Park (dep 06:05) and Windmill Bridge '
             'Jn (pass 06:40), 43% of the way; next stop London Victoria at 06:55) and lists its junctions with '
             "their lines. The heading names its units and its operator, in the operator's colour."),
            ('• Between two timing points the train is placed by the time between them (the plan gives times, not '
             'distances). Drag the slider, click the strip or double-click a row to see the train at that time. '
             'Real time runs the train through its journey at real speed (a second of the day each second) from the '
             'time shown.'),
            ('• A headcode that runs more than once is matched to the one in the item, by its days and first time; '
             'the others are offered in the box beside the heading. Right-click a row of the table to show that '
             'location on the track map at that time.'),
            ('• Every timing point is kept even where the XML leaves something out: where one leg does not start '
             'where the one before ended, both locations are shown and the train is taken to run straight on; a '
             'missing time is estimated evenly between the times either side and shown with ~; a location the XML '
             "does not name is named from the app's list of TIPLOCs. The line under the strip says what was filled "
             'in.'),
        ]),
        ('Two versions on the track map', [
            ("• Right-click a train and choose Compare ...'s two versions on the track map. The updated version is "
             'drawn as usual and the original as a pale ghost on the same map (dashed edge, grey dashed label '
             "Original), with the updated train's label headed Updated (Updated & Original (same place) where both "
             'stand on the same road).'),
            ('• The map follows the train from place to place and plays from just before it starts, at the speed '
             'chosen (1, 5 or 15 minutes a second; pause, step or drag the time as usual). Beside the map: where '
             'each version is now, What changed in words (days, start and end times, stops added or dropped, calls '
             "that became passes, times, platforms, lines and paths, junctions, units) and Side by side's own words "
             'for the differences.'),
            ("• The two versions come from the task's original and updated Attune XMLs when it has them. For train "
             'prints, VPTs and timetables no XML is needed: the two trains Side by side compared are drawn straight '
             'from them, with no other trains shown. For other tasks (CWNs, lists) choose the two XMLs once with '
             'Choose the two XMLs to compare... (remembered). Stop comparing, or picking a location by hand, ends it.'),
        ]),
        ('Berthing charts and the Section 4 check', [
            ('• Two berthing charts: each berth with a difference is listed under its sheet and siding location, '
             'and its cells are shown side by side (Column, Original chart, Updated chart): a changed unit or time '
             'in yellow, a unit only in the newer chart in green, one only in the older chart in red, and the '
             "berth's unchanged cells between them in column order, so each change is seen in context. Berths with "
             'no difference are not listed. It uses the same comparison as Compare two berthing charts.'),
            ('• Section 4 check: the trains are listed under Clashes, Exempt and Not checked; each shows its '
             'section, period and night, possession window, times at each end, what is blocked, the line used (with '
             "a VPT), the operator (other operators' trains) and the remarks. With Refresh when a file is saved "
             'ticked, the check runs again as you correct the XML.'),
        ]),
        ('Next-day diagram numbers', [
            ('Create next-day diagram numbers from an Attune XML (under Stock Tools in the Task list, run button '
             'Create next-day diagram numbers) lists, one item per unit that ends a diagram, the same working out '
             "as Stock Tools' next-day diagram numbers. Choose the Attune XML (LTP) and, if there is one, the STP "
             "XML. It follows Stock Tools' Next-day workings from choice (Attune's next-working notes or The "
             'berths).'),
            ('• Each item is the diagram the unit arrives on and its night, under its location and platform or '
             'road, with every column of the workbook in its details: the next-day diagram, the train it leaves on, '
             "Attune's own number and whether they agree, and the Check column."),
            ("• A unit whose next working does not work at the berth is an issue (red, as on the workbook's red "
             "rows); one where Attune's notes give another diagram is changed (amber). A working nothing could be "
             'found for is listed under To check.'),
            ("• The whole timetable is listed at once: date splits are not split into parts here (use Stock Tools' "
             'Split tabs by date for that).'),
        ]),
        ('Date splits', [
            ('Check the date splits (under Stock Tools in the Task list, run button Check date splits) shows what '
             "Stock Tools' report of the same name has, item by item. Choose the Attune XML (LTP) and, if there is "
             'one, the STP XML. Parts you have named under Name the date splits... keep their names here. It '
             "follows Stock Tools' Show staggered changes as their own part and Operators choices."),
            ('• Parts: each part of the timetable, with its dates, kind (the main part, a crossover or short week, '
             'a staggered change or a small split), what a run does with it, and what it changes from the main '
             'part: how many diagrams, its cause and the area. The main part is unchanged; the others are changed '
             '(amber).'),
            ('• To check: what the report flags, each an issue (red): periods that overlap, temporary changes, '
             'parts that change very few diagrams and diagrams with no version in a part.'),
            ('• Diagrams: every diagram that changes, by operator, with what it does in each part (the same as the '
             'main part, changed, or not running). Search for a diagram number to see it at once. With Refresh when '
             'a file is saved ticked, the list follows a new export as soon as it is saved.'),
        ]),
        ('The changes sheet', [
            ('Create a changes sheet from an Attune changes report (under Timing Tools in the Task list) shows the '
             'rows the changes sheet will have, one item each, under Amended, Additional, Cancelled, Day splits and '
             'Day merges. Choose the changes report and, if you like, the VPT or Attune XML of the same plan and '
             'the previous plan (the one Network Rail already has; several files can go in its box). It reads them '
             "as Timing Tools' task does, so its rows are the sheet's."),
            ("• Each item's details give its alteration, days, from and to, its operator (with the XML) and how it "
             'compares with the previous plan, then every call of the train in the Previous plan and Now columns, '
             'so a change can be checked against what NR have. A call only one plan has, or with another time or '
             'platform, is marked changed.'),
            ('• A train back as NR have it (changed and changed back, or added since and now cancelled) is an issue '
             '(red): nothing need be sent for it, and its tracker rows can come off.'),
            "• Notes, rewording and rows left off are made on Timing Tools' Rows and notes, which the sheet uses.",
        ]),
    ]),
    ('Track map', [
        ('The track map and its files', [
            ('Track map (in the navigation, or Ctrl+5 or Ctrl+M) shows the units at a station or siding on its '
             'track diagram, through the day or berthed overnight, and every train on a map of the network. Side by '
             'side opens it at a train: right-click the train and choose Show ... on the track map.'),
            ('• Menus: Maps is for keeping the maps (Add PDFs..., Add Sectional Appendix PDFs..., Forget the '
             'Sectional Appendix..., Track map names..., which opens Settings > Track map names, Read maps again... '
             'and Trim maps). Reports, at the foot beside Show, Export... and Print..., has what the map makes or '
             'checks: Track map coverage report, Late running report, Seats on a stretch..., Trains '
             'passing speed restrictions, Where trains wait at signals, Check the trains against the Timetable '
             'Planning Rules... and Check map speed. Show chooses what is drawn, and ends '
             'with Data on the network.'),
            ('• Files: drop them on the window, or use Maps > Add PDFs... for the PDFs and Browse... for the Attune '
             "XML. Add the route's track diagram PDFs once for each book, the route's Timetable Planning Rules "
             '(TPR) PDFs once for platform and siding lengths, and the Attune XML. The app tells a TPR from a track '
             'diagram by itself.'),
            ('• Books read: the colour-coded books such as Sussex and Kent; the Wessex book (lines drawn as thin '
             'filled bands, bays in red); the strip-diagram books such as East Midlands, LNE and Anglia (including '
             'pages stored turned, and sidings drawn dashed or as fine red dotted lines); and the WCML (LNW) book '
             '(tracks as filled bands, platforms as numbered red blocks, sidings dotted).'),
            ("• Only what is needed is kept in the settings folder: each map's track layout (a few hundred KB) and "
             "each TPR's platform and siding lengths. The PDFs themselves are not copied, shipped or sent anywhere, "
             'so each user adds their own copies.'),
            ('• VPT (optional): the Attune XML gives no running lines, so its trains take the shortest way a train '
             'can run between their timing points. A VPT of the same plan (a GTR VPT) in the VPT box beside the XML '
             'gives each train its booked lines, passing points and platforms (a platform the XML gives is kept). '
             'Trains are matched by headcode, first timing point and a start within 5 minutes. A VPT in the same '
             "folder as the XML is used without being chosen (the one with the XML's name, else the only one there, "
             'else the '
             'newest) unless you chose one by hand; clear the box to stop using it.'),
            ("• Loading: while the Attune XML is read (a few seconds for a large one), and while the network's "
             'railway, background map and trains are made, the bar above the map fills and says what it is loading. '
             "While anything else loads (a track diagram, other operators' trains, the page as drawn, a Section 4 "
             "check, today's timetable for Live trains), the bar beside the status line shows how far it has got "
             'and names what is still to come.'),
        ]),
        ('Locations and pages', [
            ('Type or pick the station or siding in the Location box: it lists the locations units stand at in the '
             'XML, A to Z, and suggests names as you type (any part of the name: victoria finds London Victoria). '
             'The page showing most of its platforms and roads is found in every book added and drawn, zoomed to '
             'the location.'),
            ('• The Page box lists the other pages that show the location, best first, e.g. Sussex 39 – HORSHAM: 10 '
             'of 12 here (the book is named too when more than one is kept). A page drawn twice (in two books, '
             'twice in one book, or again with its track circuits numbered) is listed once: the copy showing most '
             'of the location, else the clearest.'),
            ('• Units on a platform or road not on the page shown are listed beside the map with the page they are '
             'on (on Page 47 – CAMBRIDGE SIDINGS): click it to go there.'),
            ('• One view of each location: the sides of a station the XML names apart (London Victoria, platforms '
             '1-8, and London Victoria (C), 9-19) are one location, so every unit at Victoria is drawn on the one '
             'diagram. Where no single page shows every platform and road the XML uses at a location but two or '
             'three pages do together, they are joined into one view at the top of the Page box (Sussex 25 + Sussex '
             '27 – BRIGHTON). The pages are lined up by the names and codes both write, and joined only where their '
             'tracks then lie exactly on each other, so nothing is drawn twice.'),
            ("• Right-click a location's name for Show the page as drawn..., Show it on the network, Details..., "
             'Live trains here (on Realtime Trains, OpenTrainTimes or Traksy), Copy its name and Copy its TIPLOC.'),
            ('• Depots (Settings > Depots) are not drawn road by road, because their roads are not planned: a badge '
             'on the depot shows how many units are there at the time shown.'),
            ('• A location no map draws (a junction trains reverse at, such as Stewarts Lane Jn) is shown as a '
             "marker on a page of the locations its trains call at either side, counted like a depot's units."),
        ]),
        ('Moving around the map', [
            ('• Moving around: drag the map to pan it, and turn the mouse wheel (or two fingers on a touchpad) to '
             'zoom about the pointer. + and - zoom, the arrow keys pan (Ctrl with Left and Right), and Home (Fit '
             "the location in view) or the fit button in the map's corner shows the whole location again. The zoom "
             'eases, and a drag let go while moving coasts on and slows to a stop (a click catches it); with '
             "Windows' animation effects turned off, both happen at once."),
            ("• Overview and zoom buttons: in the map's bottom right corner, zoom in, zoom out and fit beside the "
             'whole page drawn small, with the part in view outlined; click or drag on it to move there. Show > '
             'Overview and zoom buttons turns them off.'),
            ('• List: the List tab beside the map has the trains at the location in a table that sorts by any '
             'column and filters as you type.'),
            ("• Room for the map: the Attune XML, VPT and other operators' files fold away once the XML is read "
             '(Files shows them again). The side panel button (or F9) hides the Trains and List panel, and is '
             'remembered. The full screen button (or F11) fills the screen with the map and its time bar; F11 or '
             'Esc brings everything back.'),
            ('• Drawing: the map is drawn by the graphics card, with smooth lines and names that stay sharp at '
             'every zoom. If the card cannot draw it, it is drawn without it from the next start.'),
        ]),
        ('Through the day and overnight', [
            ('• Choose the day (it opens on today, or the next day the XML has unit diagrams for) and the view: '
             'Through the day or Overnight berthing.'),
            ('• Through the day: drag the time slider, step from one arrival or departure to the next (Previous and '
             'Next, or the Left and Right keys), type a time in the box beside the slider (07:30, or 01:10 +1 for '
             'after midnight) and press Enter, or press Play (Space) at the speed chosen beside it: Real time (a '
             'second of the day each second, from the time shown) or 1, 5 or 15 minutes a second. Choosing another '
             "speed while it plays carries on at that speed. The day before's trains still running after midnight "
             'are shown too, on the track diagrams and the network, and a unit on one is drawn at its berth only once '
             'it has arrived.'),
            ('• At midnight Play goes on into the next day the XML has trains on (Sunday runs on to Monday), and '
             "waits a moment while that day's trains are read. Days with no trains between are left out: the last "
             'trains run to 06:00 the next morning first. With one day only, or two versions of a train compared, '
             'Play stops at the end, and pressing it again starts the day again.'),
            ('• Trains between stations (Show menu, on by default) draws every train running over the page on its '
             'way between stations, on the drawn tracks and through the points and crossovers, placed by the times '
             'between its timing points. Trains glide (drawn about 30 times a second in Real time and 60 at the '
             'faster speeds), pick up speed from a stop and slow into the next, and are kept apart: one never runs '
             'through another, or through a unit standing in a platform. An arrow ahead of each shows the way it '
             'goes. Hover over one for where it is going and its next stop.'),
            ('• Off the page: a train whose next stop or timing point is on another page runs off along its line, '
             'by the edge the page points to it by (To Battersea Park, See 2) or, in the strip books, the side its '
             'next page lies beyond, for up to two and a half minutes. One arriving runs in from the edge it comes '
             'by, and one passing over the page is drawn crossing it.'),
            ("• Lines: where the Attune XML gives no line, the line Network Rail's BPLAN says the train most likely "
             "runs on is used. A train from a VPT (another operator's, or two versions compared from Side by side) "
             'keeps to the line its line code books it on (FL, SL, DBF, UML...) where the map names that line, and '
             "to its route's lines where the code names a route (DBF, the Down Brighton Fast, is never drawn on the "
             'Down Chatham Fast beside it).'),
            ("• Overnight berthing: the units berthed after the day's last trains, each labelled with the train it "
             "came in on and its next day's working: the headcode, the time it leaves and the diagram each unit "
             "works next (from Attune's next-day notes, as on the berthing charts; when the next day is not in the "
             'XML, from the note itself).'),
            ('• A unit stands on the platform or road it came in on until it leaves (as on the berthing charts), '
             'and in the morning where it was berthed the night before; a unit whose next train leaves from another '
             'road says so. With Trains between stations ticked, a train runs in to just where its units then stand '
             'and leaves from there, so it never jumps as it stops or starts.'),
            ("• A day with no trains now: when nothing is running at the time shown, the map says when the day's "
             'trains run.'),
        ]),
        ('The Show menu, labels and colours', [
            ('• The Show menu has a section for each part of the map (Every map, Track diagram pages, Network, Live '
             'trains). Headcodes, Diagrams, Unit types and Times choose what is written beside each train; Cars, '
             'not units draws one bar and 8 cars (2x387/2) instead of each unit; Larger trains makes trains bigger; '
             "All map text brings back the drawing's own text; Signals, points and crossings marks, zoomed in, each "
             'one the page names on its track (hover one for its number and line), and on the network the signals, '
             "points and level crossings among the railway's details; The page as drawn, under the map lays the PDF "
             'page itself under the map. The choices are remembered. A choice that cannot be drawn now is grey, and '
             'pointing at it says what it needs, such as the Attune XML.'),
            ("• Operator colours draws each unit in its GTR operator's colour (Southern green, Gatwick Express red, "
             'Thameslink pink, Great Northern dark blue), with its headcode in that colour; a unit longer than its '
             'platform or road then has a red edge. The operator comes from the unit type (700 Thameslink, 717 '
             "Great Northern, 387/2 Gatwick Express, 377 and 171 Southern), else the diagram's depot (Brighton, "
             'Selhurst, Stewarts Lane: Southern; Three Bridges: Thameslink; Hornsey: Great Northern; a Southern '
             'class 9 train is Gatwick Express), else the operator code in Settings > Fleet data. Other units keep '
             'the usual blue.'),
            ("• The key under the map has a tick box for each operator with trains on the map, in its colour: GTR's "
             'four first, then the other passenger operators, charter and heritage operators, freight companies '
             "(told apart by the train's service code, since Network Rail's timetable gives every freight company "
             'the same code) and Network Rail and engineering trains. Untick one to hide its trains on the track '
             'diagram and the network, in the plan and in Live trains; right-click one for Show only that operator. '
             'What does not fit on two lines is under More. Show all brings every one back. The choice is '
             'remembered.'),
            ('• What the map shows: station, platform, siding, depot and line names. Signal and points numbers, '
             'trap points, buffer stops and level crossings show only beside a platform or road a train stands on, '
             'so you can see what protects it. Mileages, phone numbers, page references, grid references and the '
             "publisher's notes are left out (Show > All map text shows them). Zoomed well out, the smaller names "
             'are left out until you zoom in. Lines the book draws dashed or dotted are drawn dashed.'),
        ]),
        ('Train labels, details and lengths', [
            ('• Labels: each train has one label, beside it and clear of the other trains and labels (with a line '
             'back to the train when it had to move further away): its headcodes once for the whole formation '
             '(1W86BS > 1W51BS), then its units with their type written once (387/2 BI57+BI58). Train labels keep '
             "clear of the map's names where they can."),
            ("• Click a train (or its line in the List tab beside the map) for every unit's details; it stays "
             'picked as the time moves. Hover over it for a card saying where it goes next and its next stop, where '
             'it stands and from when to when, what it came in as, and its units and length. Right-click it to '
             'follow it or to pick the track its road is on.'),
            ('• Lengths: a train stands on its own platform or road, against the buffer stop at a terminus or in a '
             'bay and in the middle of the platform at a through station, its units in the order they stand. With '
             "the TPR added, a train takes its true share of the platform (its units' lengths from Settings > Fleet "
             "data against the platform's usable length, or a siding's capacity in cars); a train longer than its "
             'platform or siding is shown in red, says (too long) in its label and has a note.'),
            ('Without the TPR, a train is drawn at a fixed length per car, but never past the end of the platform. '
             "A siding whose length is known (from the TPR, else the built-in berthing chart's capacity, else its "
             'name on the map, e.g. NO.2 SIDING 8 CARS) is drawn to that length, however long the book draws it.'),
        ]),
        ('Following a train and finding things', [
            ("Type a headcode in the Follow a train box under the map (or pick one of the day's trains from its "
             'list) and press Follow. Or right-click a train and choose Follow ... through its journey, or press '
             'that button under a picked train.'),
            ('• The map shows the location the train is at. Between stations the train moves along the line on the '
             'page (with Trains between stations ticked), and the map stays on the page while the train is on it, '
             'moving on to the next page or location only when the train leaves. The train stays picked, in the '
             'picked colour, and the line beside Stop following says where it is (Between Brighton (dep 05:22) and '
             '...; next stop ...).'),
            ('• The time moves by the slider, Previous and Next, or Play. Choose Real time as the speed to follow '
             'at real speed. Following from Side by side with Real time ticked starts the map playing in Real time. '
             'Picking another location by hand stops following.'),
            ('• On the network the map stays on the network: it moves to the train, marks it and keeps it in view. '
             'Leave the network to follow it on the track diagrams.'),
            ('• Find (Ctrl+F): type a headcode (e.g. 2C08) or a location in the Find box above the map. A train at '
             'the location now is picked and the map glides to it; a train elsewhere, or not here yet, is followed '
             'through its journey; a name on the page is glided to; another location is shown. On the network it '
             'also takes a unit diagram (BI104, or its number alone), and moves the time for a train not running '
             'now.'),
        ]),
        ("Other operators' trains", [
            ("The Other operators' files menu (beside the VPT box) draws other operators' trains as well. Add... "
             'takes their Attune XML, VPT, Network Rail CIF or Attune Single Train Report (F3) print, read the way '
             'the station book and berthing chart read them; Remove ... takes one off and Remove all takes them all '
             "off. It is the app's one list of other operators' files, the same as the other tools show, and the "
             'map draws the kinds of file it reads from it.'),
            ('• Their trains are drawn while they run over the page and while they stand at a stop, labelled with '
             'the operator code and headcode (SE 2T80 to London Victoria). Their files carry no unit diagrams the '
             'map can use, so they are not drawn standing at a location between trains, nor listed beside the map.'),
            ('• With Operator colours ticked each operator has a colour of its own, the same every time, added to '
             'the key; otherwise they are grey. Show > Other operators hides or shows them all (Trains between '
             'stations does not hide them).'),
            ("• Use Network Rail's timetable when no files are added (in the same menu) takes other operators' "
             "trains from the day's timetable that Live trains fetches, so Live trains must have been on once that "
             "day, with your Network Rail open data account. It is a real day's timetable, not the plan's, so its "
             "trains are drawn only on the same day of the week, and only those running through the plan's "
             "locations; GTR's own trains are left out. The choice is remembered."),
        ]),
        ('How the map is read', [
            'These rules explain where the app puts a unit, for when one is drawn somewhere unexpected.',
            ('• Each drawn track is one platform or road: two sidings, or two platforms along the same stretch, '
             "never share one, and a siding is never put on a platform's track. Two platforms along one track with "
             "no platform drawn (Cambridge's 1 and 4) each take their own end. A platform's front and rear parts "
             "(7F, 7R) share platform 7, the front part's train first. Units waiting at a signal (Horsham T1401) "
             'are drawn at the signal.'),
            ('• Platform labels are read however the book writes them: Plat 7, P1, P 3, Platform 9, Platform A, '
             "Platform 4a (platform 4A, not 4), and an island's two platforms in one label (P3 P4: the first on the "
             'track above). A signal the map writes by its number alone (167 for Crystal Palace Vc167) is found '
             "too. A station's platforms are taken only from a page that names the station itself (its heading, "
             'name or code), the labels nearest that name: a page that only points to it (To Horsham, see 39) is '
             'not its page.'),
            ('• Sidings are matched by their whole name (Spital Sidings, not Spital Tamper Sidings; Up Siding W is '
             'UP SIDING WEST), never by a bare number or the word siding alone. A numbered road the map names only '
             'as part of a group (Streatham Hill Sidings road 3, under CARRIAGE SIDINGS) is found by the numbers '
             'written beside its roads, else counted across the sidings from the running line (shown with a small '
             'Rd 3 tag and a note to check it against the map). A road always stays on its own track; a road the '
             'map does not draw is listed beside the map, never put on another road.'),
            ('• Names are matched as maps write them (London Victoria (C) is Victoria, Dn Sdgs is Down Sidings, '
             "C.H.S. is a carriage siding), and the XML's short forms are written out (Dn Sdg Nth, C.S.), including "
             'names it cuts short (Selhurst Depot Field Sidin). A siding is listed under its station even where the '
             'XML shortens its name (3Bdgs Down Thameslink Sdgs at Three Bridges). Junctions, signals and stations '
             "that only share a name (Streatham Common at Streatham) are not counted as part of a location. A book's "
             'overview map or index page is never taken for the page of a location.'),
            ('• Where the XML gives no platform at a station the map draws two or more platforms for (West '
             'Worthing, Polegate), the unit is drawn on the platform of the line its train runs in on; empty stock '
             'in from a siding goes by the train it leaves as, and where neither tells, it is not guessed. A timing '
             "point with no platform (half of a VPT's) is the platform the train can run to and on from."),
            ('• A train runs over the drawn track as a train can: through a junction or crossover the way it leads, '
             'never turning back through a set of points, through tunnels drawn dashed, across lines drawn broken '
             'where they cross others (Peckham Rye), and from strip to strip by the letters written where one '
             'leaves off and the next starts (A, B). Crossovers drawn in two halves, or ending just beside the '
             'lines they join, are read as joining them.'),
        ]),
        ('Track map names and drawing fixes', [
            ("The XML and Network Rail's maps do not always use the same name (Streatham Hill Shed in the XML is "
             'the UP SIDINGS on Sussex 85). The app takes a shed, depot or C.S. that the map does not name as the '
             "map's carriage sidings, and has its own list of GTR sidings checked against the maps (Streatham Hill, "
             'Littlehampton, Selhurst, Eastbourne, Three Bridges, Horsham, Brighton, London Victoria and many '
             'more). For any other:'),
            ('• Settings > Track map names (or Maps > Track map names...): the XML location (its name or TIPLOC) '
             'and the label the map writes for it. A numbered road (S3) is then that road of the sidings the label '
             "names; a # in the label stands for the road's number (NO. # ROAD is NO. 3 ROAD for road S3). A row "
             'for one road of a location (the TIPLOC and the road, REIGATE DPL) names just that road, and given a '
             'platform (Plat 2) it is drawn on that platform.'),
            ('• A label followed by @ and a station (Up Goods Loop @ Southampton Central) puts the location at that '
             'station, for a town with several stations; @ and the station alone makes it that station, on its own '
             'platforms (Ashford International ASHF). A siding the map draws without a name may be named by the '
             'signal standing on it (Dorking Down Siding is the siding under signal CBK27).'),
            ("• Where a row's label is on the page but no track the page reads is beside it, the location is marked "
             "there, counted like a depot's units. A row of your own for the same location replaces the built-in "
             'row, and a built-in row you delete, or give the label - (a hyphen), stays off.'),
            ('• Pick the track by hand: click pick its track here beside a road listed as not drawn, or right-click '
             'a train drawn on the wrong track and choose Wrong track? Pick the track for ..., then click the track '
             '(Esc cancels). It is kept for that page of that map, in the settings folder; right-click a train on '
             'it and choose Forget the track picked for ... to undo it.'),
            ('• Faults in the drawings: the app ships a list of corrections to the books (a line drawn short, a '
             'join only a break line shows). Your own go in map_fixes.csv in the settings folder, with the columns '
             "Book (a word in the PDF's name), Page (its title, e.g. Kent 57), Fix (running or siding to add a line "
             'through the points, remove to take out the track inside the box they span), Points (x y pairs on the '
             'page) and What was wrong. They are used as soon as the file is saved. A row that cannot be used is '
             'left out, and the line under the map list says which, with its line in the file and why.'),
        ]),
        ('Keeping the maps up to date', [
            ('• Maps > Read maps again... reads every kept map again from its PDF (after an update, or if a map '
             'looks wrong), with a progress bar, and reads the XMLs afresh too. A map whose PDF has moved is kept '
             'as it is and named, so you can drop it again. Stop, beside the bar, finishes the maps being read and '
             'keeps the rest as they were.'),
            ('• Maps read by an older version: on opening, the map offers to read them again from their PDFs where '
             'they still are; any whose PDF has moved are listed under the files, to drop again.'),
            ("• Maps > Trim maps > Trim to the pages this XML's trains use... keeps only the pages that draw or "
             "name a location the XML's trains (and the VPT's, when one is chosen) call at on any day, the pages "
             'each location they stand at is found on, pages with a track picked by hand, and the next page each '
             'way (trains run off the edge there). Of a page two books draw the same, only the copy finding most of '
             'the platforms and roads is kept.'),
            ('It says how many pages it would keep before it does. The maps then take less space and locations are '
             'found quicker. Maps > Trim maps > Include all pages again reads the trimmed maps again with every '
             'page.'),
            ('• Reports > Track map coverage report lists every location units stand at between trains on the day, '
             'with the page that shows it and any platforms or roads that page does not show, naming the other page '
             'where one shows them. It is saved as a workbook in the folder set in Settings > General > Save '
             'outputs to (Downloads if blank).'),
        ]),
        ('Exporting, printing and more windows', [
            ('• Export and print: Export... saves the map as shown as a PNG picture or a PDF page in the folder set '
             'in Settings > General > Save outputs to (Downloads if blank), under a new name if one is there '
             'already; Print... prints it. Each has the location, day and time over the map and a key to its colours '
             'and marks under it.'),
            ('• More maps: New window opens another map, as many as you like. Move to the main window shows that '
             'map in the main window at the same location, page, time and zoom, and closes its window.'),
        ]),
    ]),
    ('The network and Live trains', [
        ('The network view', [
            ('• Network (N): every train of the day on a map of the network at the time shown, in place of the '
             'track diagram page. It covers the whole railway of Great Britain and opens before an Attune XML is '
             'chosen (the railway alone, or the real trains with Live trains on). Zoomed in it draws every track, '
             'platform, signal and crossing; zoomed out the same tracks, with tracks side by side drawn as one line.'),
            ("Stations are at their real places (the Department for Transport's NaPTAN data), and a depot or siding "
             "past the last station where Network Rail's list of timing points has it (to about 100 m). The lines "
             "follow the real railway (Network Rail's track model, the tracks the trains follow), each drawn as wide "
             'as it is busy. Lines out of use, heritage lines joined to the railway and track owned mostly by others '
             '(a port, a depot owner) are drawn faint; lines lifted, now tram lines or in France are left out. Help > '
             'About says how new each kind of map data is.'),
            ("• Under it is a background map (Ordnance Survey's: coast, towns, lakes, rivers, motorways, main roads "
             "and place names) in the theme's colours. Untick Show > Background map (coast, towns, rivers, roads, "
             'place names) to take it away; it is off in high contrast.'),
            ("• Each train is a dot in its operator's colour (and other operators' trains in theirs, when Show > "
             "Other operators is ticked) with a short tail showing which way it is going (Show > Trains' tails "
             '(where each has just been)). An XML of the whole of GTR shows it all; where SNGX and TLGN are '
             'separate files, Plans > Add an Attune XML... shows the other one too (a train in both is shown once).'),
            ('• Play, the time bar, Previous and Next (a minute at a time) and Find work on it. Hover a train for '
             "where it runs, where it is and its next stop, and click it to pick it. To open a location's track "
             'diagram, right-click it; zoom well out of that page to come back to the network. Network again, or '
             'choosing a location, goes back to the track diagram.'),
            ('• Right-click a train for Show its route, Follow ... through its journey (it stays on the network), '
             "Show diagram ...'s day or Copy its train ID; a location for Open its track diagram, Details... (the "
             "routes it is on with its mileage in miles and chains, the day's trains through it, its platforms and "
             'service groups, and the distance along the rails to each next location), Zoom in here, Seats from '
             'here to..., Live trains here, Copy its name or Copy its TIPLOC; anywhere for Show the whole network, '
             'Export... or Back to the track diagram (and Take off the Side by side marks while locations from Side '
             'by side are marked; the status line then counts them, Side by side: ...).'),
        ]),
        ('The key and the railway close in', [
            ("• The key, in the map's top left corner, says what the colours and marks drawn now mean: the layer "
             'colouring the lines, the data shown, and closer in the platforms, bridges, tunnels, signals and level '
             'crossings. Click its heading to close it to one line or open it again; untick Show > Key to the '
             'colours and marks to take it away. It is not shown while there is nothing to explain.'),
            ('• Where stations are close together, as round London, only those with room for their name have a ring; '
             'the rest are small dots until you zoom in.'),
            ('• Show > Railway details when zoomed in draws every track faint under the lines the trains use, and '
             'closer in the points, buffer stops, quarter-mile posts (each mileage written once well zoomed in, '
             'whole miles before), signals, level crossings, platforms, tunnels and bridges. Each signal is one '
             "dot, on the track of the way it faces: Network Rail's numbered signals (TPS), OpenStreetMap's where "
             "TPS has none, red or green where Live trains knows its aspect. Untick Show > The plan's lines (wide "
             'where busy) to draw every track plainly at any zoom.'),
            ("Show > Colour the lines by > Trains in their busiest hour colours them by the plan's trains. Zoomed "
             "in, hover over a track for its name from Network Rail's track ID (Up main, Down slow...), its ELR and "
             "track ID, the mileage there and any share a third party owns; further in, the platforms' numbers are "
             'written on them where there is room.'),
        ]),
        ('Speeds, every route and unit diagrams on the network', [
            ("• Train speeds: hover or click a train for its speed (a planned train's average between the two "
             "locations it is running between, a real train's through its last signal berth), with the line speed "
             'where it is. Planned trains run on the tracks the timetable books where TPS knows them, keeping left: '
             'a stopping train on the outer line, a fast one on the inner.'),
            ('• Every route: the network has every station of Great Britain (one no train of the plan calls at '
             "shows once zoomed in). Once Live trains has fetched Network Rail's timetable for the day, Show > "
             "Colour the lines by > Trains in their busiest hour, every operator (Network Rail's timetable) colours "
             "every route by all operators' trains, and any station's card says how many trains call there today; "
             "its Details add Network Rail's timetable (calls and passes, operators, first and last, the busiest "
             'hour, platforms and the next departures).'),
            ('• Stabling and diagrams: Show > Units stabled overnight counts, at each location, the unit diagrams '
             'whose last train of the day ends there (hover a count for the diagrams). Right-click a train for Show '
             "diagram ...'s day: every train that diagram works is drawn, the one it is on is picked as the time "
             'moves, and the map keeps it in view, so Play shows its whole day.'),
            ("• Sunrise and sunset: every location's card and Details give today's times there, worked out in the "
             'app, for trains running in the dark in the autumn railhead season.'),
        ]),
        ('Line speeds, gradients and other overlays', [
            ('• Line speeds and gradients: Show > Line speeds colours every running line by its line speed from '
             "Network Rail's Train Planning System (TPS, built in), for most trains (Line speeds for EMUs and Line "
             'speeds for tilting trains (EPS) for those); Show > Gradients colours them by gradient instead. One is '
             'shown at a time. The key gives the colours, and the fastest or steepest lines are also drawn widest; '
             'zoomed out, where tracks side by side differ, the widest is shown. Hover a line for its line speed, any '
             'differential speeds with the kinds of train they are for, and its gradient. Where TPS cannot be '
             'matched to a drawn track (a few short stretches at junctions), that piece is left plain.'),
            ('• Other overlays, one at a time like line speeds: Electrified lines (overhead line or third rail), '
             'with the voltage where OpenStreetMap gives it; Lines signalled both ways (orange) or one way (blue), '
             'from the numbered signals in TPS; Signals by the distance to the next one (hover one for its number '
             'and the distance); and Tight curves, by radius. Curves are worked out from the shape of the tracks, '
             'so treat a radius as a guide, not a survey figure.'),
            ('• Sectional Appendix: Maps > Add Sectional Appendix PDFs... (or dropping a PDF whose name says '
             "Sectional Appendix on the map) reads Network Rail's Sectional Appendix for each route you add, about "
             "half a minute a book. A location's Details... then also shows its Table A entry: the line of route "
             'and mileage, the speed on each running line, junction speeds nearby, the signalling, the signal box '
             'or control centre, electrification, route availability and remarks. Check platform workings uses the '
             "platform lengths of the Kent, Sussex and Wessex book where the TPRs give none."),
            ("Table A's pages are scans, read with Windows' own text recognition, so a figure can be misread: Show "
             'Table A page... shows the page it came from. What is read stays in the settings folder on this PC and '
             'is never shared; add a book again when a new edition comes out, and Maps > Forget the Sectional '
             'Appendix... removes it.'),
        ]),
        ('Seats, crowding and possessions', [
            ('• Seats: right-click a location for Seats from here to..., then another location for Seats between... '
             '(Reports > Seats on a stretch... shows the network and says the same): the trains, seats and standing '
             'room each way in each hour between the times you choose, saved to Excel, PDF or Word where outputs go '
             "(seats from each train's units and Settings > Fleet data). Show > Colour the lines by > Seats through "
             'the day colours the network by them.'),
            ("• Crowding: Show > Colour the lines by > How full the plan's trains are colours each train by the "
             'last Check crowding and performance (under Timing Tools): red 90% full or more, orange 75%, blue '
             "50%, pale blue under that, grey where it was not counted. Only each train's share of its capacity is "
             'kept on this PC for it, never the counts.'),
            ('• Possessions: Show > Section 4 possessions draws the possessions of the rule set in use (Settings > '
             'Section 4 rules): amber while one is in force at the time shown, red while a train runs through it. '
             "With Live trains on, or no Attune XML chosen, it draws today's possessions, amber while in force now. "
             "These are Section 4's planned possessions, not those actually taken: Network Rail publishes no live "
             'possession feed.'),
        ]),
        ('Data on the network', [
            ('Show > Data on the network, at the end of the Show menu, adds layers read from other data, and takes '
             'each one off again.'),
            ("• Delays: Show delays from Network Rail's delay files... reads Network Rail's historic delay "
             'attribution files (CSV, or a zip of them: Historic Delay Attribution on the Rail Data Marketplace, '
             'one file a rail period) and colours each stretch of the network by its delay minutes, pale yellow to '
             'deep red, the worst on top. Cancellations are left out. Hover a stretch for its minutes, its worst '
             'hour and the main causes. Delays shown (in the same menu) counts only a peak or the night, or one '
             "operator's trains, and takes them off. Only the totals are kept, on this PC."),
            ("• Punctuality: Show punctuality from Live trains' kept times colours each location by its average "
             'lateness, from the real times kept on this PC while Live trains was on (the same times as the late '
             'running report). A location needs at least 10 reports to be shown.'),
            ("• Engineering works and disruption: Show engineering works and disruption fetches National Rail's "
             'incidents for the next week with your own Rail Data Marketplace key (subscribe to Knowledgebase '
             'Incidents, then add its address and key in Settings > Accounts and keys); Show engineering works from '
             "a saved file... reads a copy saved from the Marketplace. Each 'between X and Y' is drawn along the "
             "rails in purple, deeper while the works are on; a disruption is the deepest, and one 'at' a station "
             'is a disc. Hover one for its times, operators and details. Locations are found by name, so check the '
             'details before relying on one.'),
            ("• Flood warnings: Show flood warnings near the railway fetches the Environment Agency's flood "
             'warnings in force in England (no account needed) and draws those within 3 km of a station or timing '
             'point as blue discs, darker the more severe. Hover one for the area, the nearest station and the '
             "Agency's message. This uses Environment Agency flood and river level data from the real-time data API "
             "(Beta); it is not for safety-critical use, so act on the Agency's own warnings."),
            ('• Weather warnings: Show Met Office weather warnings draws a disc in each region of Great Britain '
             'with a severe weather warning, yellow, amber or red. Hover one for the warnings; right-click it to '
             "open the Met Office's full warning on its website. Heat, wind, snow and ice warnings often bring "
             'blanket speed restrictions.'),
            ("• Operators' service status... shows each operator's status from National Rail (Knowledgebase "
             "National Service Indicator), GTR's operators first."),
            ("• Station details: Fetch station details from National Rail keeps each station's staffing and "
             'step-free access on this PC (Knowledgebase Stations on the Rail Data Marketplace, with its address '
             "and key in Settings > Accounts and keys). They show on a station's card and in its Details."),
            ('• Station usage: Add station usage from the Office of Rail and Road... reads its Table 1410, '
             'Passenger entries and exits and interchanges by station (download it from dataportal.orr.gov.uk as '
             "CSV, OpenDocument or Excel). Zoomed in, busier stations have larger rings, and each station's card "
             "gives its latest year's entries and exits."),
            ('• The late running report and the TPR check are on the Reports menu: Late running report (see Speed '
             'restrictions and real times kept) and Check the trains against the Timetable Planning Rules..., which '
             "marks on the network where trains break the TPRs' headways or run faster than BPLAN's running times."),
        ]),
        ('Setting up Live trains', [
            ("• Live trains shows the real trains now, from Network Rail's own feeds: the train describer (each "
             "train's headcode stepping from signal to signal) and train movements (each train's real time at each "
             'location, and so its lateness). It needs your own free Network Rail open data account '
             '(publicdatafeeds.networkrail.co.uk), with the TD, train movements, VSTP and SCHEDULE feeds switched '
             'on for it.'),
            ('• Settings > Accounts and keys: in the Network Rail open data account card, type the email and '
             'password (the password is kept protected for your Windows login and only ever sent to Network Rail), '
             'press Save, then Test the connection. The same card sets how many days of real times to keep and the '
             "signalling tables, which apply at once. Live trains fetches Network Rail's SMART and CORPUS files "
             '(where each signal berth and each location is) with your account each week; to use your own copies '
             'instead, choose them in Help > Data updates under Your own copies (clear a box to go back to the kept '
             'list).'),
            ('• The Live trains button shows every train Network Rail reports across Great Britain, with or without '
             "an Attune XML (with one, tick Show > The plan's trains too, faint under the real ones, to see the "
             "plan's trains as well). Once a day Live trains fetches Network Rail's whole timetable (the SCHEDULE "
             'feed) to match each train to its booked journey; short-notice trains (VSTP) are added as they are '
             'planned. Live trains connects only while it is on, and switching it off goes back to the plan.'),
        ]),
        ('Reading Live trains', [
            ('• Each train is shown where it was last reported, and moves when the next report comes: at the signal '
             'it is waiting at (its train describer berth), else at the location it last passed. Show > Move '
             'smoothly between reports (estimated) runs each train along the rails towards its next signal, or '
             'where its timetable and lateness put it, at about the pace it has kept over the last 20 seconds, '
             'never faster than the line speed and braking in good time for the signal ahead. Those places are '
             'estimates, so a train can be drawn a little ahead of or behind where it really is.'),
            ('• Trains are markers pointing the way they go: blue on time, amber up to 5 minutes late, red later, '
             "pale blue early. On a track diagram the edge of the headcode's box has the colour. Show > Colour the "
             "trains by operator (not lateness) gives the operators' colours instead; the key "
             'under the map says which is which. They grow as you zoom in, and Show > Larger trains makes them '
             "bigger still. A train's card and panel say what Network Rail's timetable books it as (its class and "
             'the speed it is timed at); the open feeds do not say which units work it.'),
            ("• Each train is named by its service: the panel, and the card of another operator's train, show its "
             'train service code and what Network Rail calls it (Service 24747000: LONDON - BRIGHTON (SOUTHERN), or '
             'DBC UK: TUNSTEAD - WASHWOOD HEATH for a freight train that is only ZZ otherwise). The app has its own '
             "copy of Network Rail's list (CORPUS Train Service Codes)."),
            ('• Click a real train for its panel on the right: its operator, lateness and last report, then every '
             'timing point of its journey with its planned time, the reported time and how late. Times reported '
             'earlier today, while Live trains was on, are read back when it is switched on again. Keep in view '
             'follows it; Close puts the panel away. Hover for a short card; right-click to show its planned route, '
             "keep it in view, or Show it on its track diagram (the page that draws its berth's signal). Type a "
             'headcode in Find to go straight to that train; Find suggests the headcodes running now.'),
            ('• On the track diagrams: switching Live trains on keeps the page you are looking at, and a real train '
             'is shown at the signal its berth is named after. No Attune XML is needed: type any station in the '
             'Location box, or right-click a location on the network and choose Open its track diagram.'),
            ('• Punctuality today: with Live trains on, right-click the network and choose Punctuality today for '
             "Network Rail's live figures in the panel: the share of trains reaching their destination on time "
             "today (PPM) for the country and each operator, with GTR's service groups, the last hour's figure and "
             'the trains late or cancelled. It refreshes each minute while shown.'),
        ]),
        ('How real trains are placed and matched', [
            ('• Matching: headcodes repeat across the country, so two trains with the same headcode in different '
             'parts of Great Britain are two trains; a train crossing into the next signalling area stays one '
             "train, as does one out of the train describers' reach for up to an hour where its booked journey "
             'passes both locations. A train that set off before Live trains was turned on is matched by its '
             'headcode, the time and where it was reported. Trains Network Rail starts elsewhere, diverts, cancels '
             'part way or reinstates follow what it reports; a train that has finished goes after 2 minutes.'),
            ('• Platforms and lines: a train stands at the platform its timetable books and runs on its booked '
             'line, from TPS. Between timing points it follows the tracks TPS routes it along: the way the signals '
             'face, straight on rather than over a crossover, onto the next booked platform or line. Where TPS does '
             'not know them, the train keeps to the track nearest its timing points.'),
            ('• Berths at their signals: a train in a train describer berth runs from the signal it last passed '
             "towards the signal the berth is named after (berth 0273 in Three Bridges' area is signal T273) and "
             'waits just before it until it steps on: the berth is where the train really is. A berth is matched to '
             "the signal of its number nearest the place Network Rail's SMART file gives it; one with no signal "
             "found, or more than 3 km from where the train's timetable puts it, is not used."),
        ]),
        ('Speed restrictions and real times kept', [
            ("• Speed restrictions: Network Rail's temporary speed restrictions in force are drawn in red along the "
             'rails with their speed; hover one for its line, mileages, dates and reason (Show > Temporary speed '
             'restrictions). Each is drawn at its own mileages where they are held, else as a dashed line '
             'between the locations Network Rail names for it, and its card then says so. Where the mileages are '
             "not held, Network Rail's comment is read for them: two mileages there place it as its own would; "
             'the mileage it starts at, or a location the comment names within the stretch, narrows the dashed line '
             'to there. What a comment says of warning and other boards is not used. Network Rail sends '
             'them once a week, on Friday at 06:00, to those connected then; the '
             "project's own job on GitHub listens every week and publishes what it hears, and Live trains fetches "
             'that file when it starts. The last ones are kept on this PC. The status line names the route groups '
             "held (Network Rail sends each its own batch), and says when a group's are over a week old, as "
             'restrictions elsewhere are not shown.'),
            ('• Real times kept: while Live trains is on, the train movements are kept on this PC, one file a day, '
             'for the days set in Settings > Accounts and keys (90 by default). Reports > Late running report saves '
             'an Excel report of late running by location, hour, train, service group and day of the week, as '
             'evidence for a timetable change (Timing Tools > Report late running gives it for chosen dates), in the '
             'folder set in Settings > General > Save outputs to (Downloads if blank).'),
        ]),
        ('Reports on speed restrictions and waits at signals', [
            ("Both are on the track map's Reports menu, use the Attune XML chosen on the map and save an Excel "
             'workbook where the map saves its reports. Each has a Notes tab saying how it was made.'),
            ('• Trains passing speed restrictions: the trains planned to pass each temporary speed restriction Live '
             "trains holds, if it is in force within the timetable's dates. Where a restriction's own mileages are "
             'held, the trains are those whose way covers them, and Matched by names the route (with "from the '
             'comment" where the two mileages are those in Network Rail\'s comment); otherwise they are '
             "found by the two locations it lies between and Network Rail's route mileage, so a train not timed at "
             'an end is still listed. Passes says whether a train runs over all or only part of it.'),
            ('• Time lost, at most: where a restriction\'s mileages and the line speed there are both held, the '
             'most a passenger train would lose, as one that would run at the line speed all the way, slows for '
             'the restriction and gets back to speed. A train that stops nearby loses less. It is blank where the '
             'restriction was matched by its location names, and the Notes tab says how it is worked out.'),
            ('• Where a restriction is on the Fast or Slow line, the line each train is '
             "likely to be on comes from BPLAN's running times: Not known means it may not pass the restriction. A "
             'restriction at a junction, or at a location not found by name, is on No Trains Listed with the reason.'),
            ('• Where trains wait at signals: the signals where trains took a minute or more over the usual time to '
             "clear the berth, by hour, on the routes the XML's trains run over. It is worked out from the train "
             'describer recordings kept while Live trains is on, and takes a few seconds for each day kept.'),
            ('• Read it with care: a recording does not say why a train was slow, so a booked wait counts like a red '
             'signal. A berth with a station in it is left out, as a wait there looks the same as the stop: the '
             'Coverage tab says how many berths that leaves, about a fifth. With fewer than 10 days recorded the '
             'report says so, and shows only what happened on those days.'),
        ]),
        ('Signals and track sections', [
            ("• Signals and track circuits: the train describer also sends each area's signalling as numbered bits, "
             'but Network Rail does not say what each bit means, and it differs from area to area. Live trains '
             'learns it on this PC: a bit that changes just after a train steps past a signal, and back before the '
             'next train does, is taken to be that signal; one that changes as a train steps into a berth, and back '
             'as it leaves, its track circuit.'),
            ("Once a meaning fits most of a bit's changes it is shown: on a track diagram page a learned signal is "
             'a red (on) or green (off) dot at the signal, and an occupied track circuit a red stretch of track by '
             'the signal its berth is named after. Hover over a signal for its state, when it last changed and how '
             'sure the meaning is. A route set from a signal shows as that signal.'),
            ('• Show > Signals on the network (red or green, where learned), on at first, and Show > Occupied track '
             'circuits in red (track diagrams and network, where learned), off at first, show or hide each, on the '
             "track diagrams and the network alike. What is learned is kept in Live trains' folder in the settings "
             'folder and grows each time Live trains is on, so a busy area shows after an hour or two and a quiet '
             'one may take days. A meaning that stops fitting (after resignalling, say) is learned again.'),
            ("• Recordings: while Live trains is on, the train describer's messages are recorded on this PC (one "
             'file a day, kept for 8 weeks, about 2.7 GB). With two copies of the app open, the first to turn Live '
             'trains on records, and the other takes over when it is turned off there.'),
        ]),
        ('Signalling tables and what is shared', [
            ("• Signalling tables: for some areas Network Rail's own definitions of each bit are known (the Open "
             'Rail Data wiki lists them for over 50 areas, among them TB for Three Bridges, VC for Victoria, XA and '
             'XB for the Sussex WestCAD, X8 and CH for Chichester).'),
            ("Save the area's wiki page from the browser (File > Save as, a web page), or copy its table into a "
             'text file, and add it in Settings > Accounts and keys > Add tables...; a text file can also be typed, '
             "one line a bit as the wiki writes it (XA0D:3 R505A(M)). The wiki's pages are under a Creative Commons "
             'licence (CC BY-SA). The app already has the tables of 96 areas; a table you add stays on this PC and '
             'is used in their place for its area.'),
            ("A table's signals show at once, without learning, their card names any route set from them, and bits "
             "a table does not cover are still learned. Tables can be old: if an area's signals do not match its "
             'trains, remove the tables (Remove all tables..., which asks first).'),
            ("• Where a table's signals and track sections show: a table's signal is placed at the signal of its "
             "own plate (S(TW)103 is TW103) from Network Rail's list of signals, else from OpenStreetMap's numbered "
             "signals, else near its berth's timing point or between the signals numbered either side of it, and "
             'its card says so. A signal or track circuit whose berth still has no place goes where the trains '
             'stepping through it say: between the berths they pass through it between, or just past or before the '
             'one berth placed beside it.'),
            ("A table's track sections (TCEN) are placed in the berth a train has just entered whenever the section "
             'occupies: counted the first time from the recordings kept on this PC (a minute or two, in the '
             'background), and after that as Live trains hears them.'),
            ('• Shared signalling: every copy of the app starts with what has already been learned elsewhere: the '
             "meanings of thousands of signalling bits, where the tables' track sections are, the order trains step "
             "through each area's berths, and the tables themselves. Three times a week a job on GitHub listens to "
             'the train describers for five and a half hours (a weekday morning peak, a weekday evening peak and a '
             'Saturday) and adds what it learns, and Live trains fetches the result while it is on (once every six '
             'hours at most; nothing of yours is sent). Only meanings are shared, never the messages heard. What '
             'this PC learns, and the tables you add, always win over what is shared.'),
        ]),
    ]),
    ('Timetable editor', [
        ('Change a VPT', [
            ('The Timetable editor opens an Attune VPT export, shows its trains in a table and lets you change them, '
             'one at a time or many at once. The file you open is never changed: Save a copy makes a new VPT to import '
             'into Attune. For unit diagrams, press Unit diagrams (XML) at the top: see Change an '
             "XML's unit diagrams."),
            '1. Choose the Attune VPT, or drop it on the page. Its trains are listed.',
            ("2. Find the trains: type part of a headcode, a location or a detail, several words together if you like "
             "(1A Brighton SX lists the 1A trains to or from Brighton that run SX). Click a heading to sort; a third "
             "click puts the file's own order back."),
            ('3. Type in a cell to change it. Select a train to see its times under the table, and change its times, '
             'platforms, lines, activities and allowances there. Grey cells cannot be changed: a train\'s origin, '
             'destination and end times come from its calls.'),
            '4. Look at the Changes and To check tabs, then press Save a copy... and choose which trains go in it.',
            ('• Later times follow (over the times): changing a time moves every later time of that train by as much. '
             'A change that would make a train go back in time is not made, and the page says why.'),
            ('• What cannot be done here: adding or taking out trains or calls, and anything the VPT does not hold, '
             'such as next workings, units and associations.'),
        ]),
        ('Change many trains at once', [
            ('Each of these lists its changes before they are made (the first 500, when there are more), for the '
             'trains selected or for every train listed. '
             'If one train cannot take the change, none are changed and the page says which train and why.'),
            ('• Change a detail...: sets a detail such as the service code, category, timing load or dates, or finds '
             'and replaces part of it.'),
            '• Retime...: moves every time of the trains earlier or later, in half minutes.',
            '• Change platforms...: changes the platform at a location, from any platform or from one of them.',
            ('• From Excel: copy cells there, select the first cell here and press Ctrl+V. One value pasted with '
             'several cells selected goes in each of them. Ctrl+D copies the top cell selected down to the rest.'),
            '• Undo and Redo (Ctrl+Z and Ctrl+Y) take back or repeat a whole change, however many trains it was to.',
        ]),
        ('Fill in and check details', [
            ('• Fill in and check... compares each train with the others on the same route with the same kind of '
             'headcode. Where nearly all of those agree (at least 98 in 100, and at least five trains), a train with '
             'something else is listed. Blank details are ticked to be filled in. The rest are for you to look at, as '
             'some will be right: tick the ones to change.'),
            ("• Fill in RSIDs... gives each GTR passenger train its RSID, as the RSID check's Save a copy of the VPT "
             'with the RSIDs filled in does. Give the earlier timetable to keep its numbers: without it a range can '
             "run out. An STP change takes its LTP train's number, a Q path its base path's, and a train added in "
             'place of a cancelled one takes that one\'s. The page says how many trains were left with none and how '
             'many portions have no partner; Details lists them.'),
            ("• To check tab: trains changed so that they run on no day, run outside the timetable's dates or run on "
             'the same date as another train with the same ID, and trains whose service code also changes on the way, '
             'where that later code is left as it was. Double-click one to go to it.'),
        ]),
        ("Change an XML's unit diagrams", [
            ('Press Unit diagrams (XML) at the top of the Timetable editor and choose the Attune XML. Its diagrams are '
             'listed, a row for each version, with the timetable period each runs in. The VPT side keeps its own '
             'file, changes and undo, so both can be open.'),
            ('1. Find the diagrams: type part of a number, unit type, location or days (BI 377/4 SX). Select one to '
             'see its trains and activities under the table, with the units coupled on each.'),
            ('2. Type in a cell to change its number, unit type, days, dates, next-day number or notes. A next-day '
             'number can be typed on its own (19): when it leaves, the days and the place in the train are filled in '
             'from that diagram.'),
            '3. Look at the Changes and To check tabs, then press Save a copy...',
            ('• What follows by itself: when a number, day or date changes, the units coupled on every diagram that '
             'shares its trains are listed again, and the next-day notes that name it take its new number. These are '
             'on the Changes tab too.'),
            ('• To check tab: two versions of a number on one date, dates outside the timetable, trains that do not '
             'run on a date the diagram does, two units sent to the same diagram, and next-day notes whose diagram, '
             'time, place in the train or location does not fit, or whose train changes part way. Tick Every diagram, '
             'not only those changed to check the file as it came.'),
            ('• What cannot be done here: changing the trains a diagram works, or adding a new diagram. The trains '
             'and locations in the XML are left as they are.'),
            ('• Import the copy into a copy of the timetable first. An edited XML has not yet been tried in Attune, '
             'so check a few diagrams there, and look for old versions left beside the new ones.'),
        ]),
        ('Split, merge and renumber diagrams', [
            ('Each of these is for the diagrams selected or for every one listed, lists what it would do first, and '
             'is one step to undo. Merge and Next-day numbers take every diagram listed unless two or more are '
             'selected.'),
            ('• Split...: makes a version for each part of the timetable. Press the timetable\'s own periods, type '
             'other start dates with commas between them, or both. Split by day makes a version for each group of '
             'days (MTWThO, FO), and days left out go in one more. Each version keeps the next-day number for its '
             'own days.'),
            ('• Merge...: lists the versions that could be one: the same number, unit type, trains and notes, '
             'and between them running on every date the merged version would. Those that are identical are ticked. '
             'Those that differ only in a next-day number or a coupled unit\'s number are listed with the numbers, '
             'and a merged version keeps each day\'s own next-day number. Days are merged Monday to Friday only.'),
            ('• Next-day train differs: the number is the same, but its diagram works another train on some of the '
             'days, as the list shows. Leave those apart.'),
            ('• To merge versions yourself, weekends included, select them (Ctrl+click) and press Merge... If they '
             'cannot be one, the page says what differs.'),
            ('• Renumber...: numbers diagrams in order from the one you type, every version of a diagram keeping one '
             'number.'),
        ]),
        ('Renumber and merge into the fewest diagrams', [
            ('Renumber and merge... makes as few diagrams as it can find. Diagrams of the same work often have other '
             'numbers on other days, so they cannot be one: this changes numbers where that lets more versions merge, '
             'and as few of them as it can.'),
            ('1. Open the XML in the Timetable editor, or press Renumber and merge in the Timetable editor after a '
             'Merge check, which brings its XML and VPT across.'),
            ('2. Press Renumber and merge... and choose the diagrams: those selected, or every one listed. No other '
             'diagram is renumbered or merged.'),
            ('3. Give the VPT of the same timetable. No days are then merged where it has a train split between '
             'them. Without it, only the train splits in the XML are known.'),
            ('4. Look through the list. Each row is one diagram made from several, with its new number, the versions '
             'it is made from, its days and dates, and How alike. Untick any you do not want: those versions stay '
             'apart, with the numbers given.'),
            '5. Press Renumber and merge, look at the To check tab, then press Save a copy...',
            ('• What is merged: only versions the merge check calls Identical, or Identical after renumbering: the '
             'same trains, notes, coupled units and next-day number, Monday to Friday, with that number leading to '
             'the same train each day.'),
            ('• What stays as it was: every train is worked on the same dates, and each diagram goes on to the same '
             'work the next day. Next-day notes and coupled units take the new numbers.'),
            ('• Kept apart by a train split: tick the box under the list to see the diagrams that would be one but '
             'for a split train, with the train and what differs in it. Where nothing else differs in the VPT, merge '
             'the train in Attune first, export both files again and run this again. The same list has those with '
             'one next-day number that leads to different trains.'),
            ('• Numbers stay within a depot and unit type. A number with an STP version is never changed, as the STP '
             'diagram stands in for the LTP one of the same number.'),
            ('• A whole timetable takes about 15 seconds. The merge check\'s Suggested numbering tab gives the same '
             'numbers for the same files, for when you would rather make the changes in Attune.'),
        ]),
        ('Next-day numbers in an XML', [
            ('Next-day numbers... works out which diagram each unit works next, for the diagrams selected or listed. '
             'It goes date by date, not by a standard week, so a number that is right before the summer and wrong '
             'during it is found.'),
            ('• How: for each night it finds which units stand on each road, in what order they came in, and which '
             'end they leave by. The unit that can get out first gets the first diagram to leave there. When that '
             'diagram leaves, its days and the place in the train go in the note as well.'),
            ('• What is ticked: diagrams with no next-day number where the answer is certain, and notes that name '
             'the right diagram with the wrong time, days or place.'),
            ('• What is listed for you to look at: where the note names another diagram than the one worked out, '
             'where the road or the end units leave by is not known, and where none was found. The reason is beside '
             'each. A note already there may be right for something the XML does not hold, such as a planned shunt.'),
            ('• Diagrams that end at a depot are hidden until you tick the box for them, as they often want no '
             'next-day number.'),
            ('• Where the next diagram changes part way through the timetable, tick the box to split the diagram '
             'there, so each version has its own number.'),
            'A whole timetable takes about half a minute. Stop ends it with nothing changed.',
        ]),
        ('Choose what to save', [
            ('Save a copy... asks which trains go in the new VPT, or which diagrams go in the new XML, and says how '
             'many that is before you save. A train or diagram has to meet everything you set to go in.'),
            ('• Trains: all of them, only those changed, those listed on the page (after a search) or those '
             'selected on the page.'),
            ('• Running from and to: trains that run on any date in the range. Leave either blank for no limit. To '
             'find trains whose own dates start or end in a period, add a filter on From or To instead.'),
            '• Running on: trains that run on any of the days chosen.',
            ('• Add a filter: any detail in the table, such as Train, Service code or Departs, or the locations a '
             'train calls at or runs through, with a comparison such as is, contains, is before or is blank. Commas '
             'separate several values, any of which will do. With more than one filter, choose whether to match all '
             'or any.'),
            ('Each train is saved whole, with all its own days and dates: a Monday to Friday train chosen for one '
             'week still has its full dates in the copy. How Attune treats the trains that are not in the file has '
             'not been checked, so import one of these into a copy of the timetable first.'),
        ]),
        ('Saving and importing', [
            ('• Save a copy puts two files in your output folder: the VPT or XML with the changes, and an Excel '
             'workbook that lists each one with what it was before. The copy is read back and compared before the page '
             'says it is saved. Everything you did not change is as it was in the file you opened.'),
            '• Closing the app or opening another file asks first if there are changes not saved.',
            ('• Import the copy into a copy of the timetable in Attune first, and check a few of the trains changed, '
             'before you use it on the timetable itself.'),
            ('• Voyager Plan matches a train by its headcode, days and dates. A train with any of these changed may '
             'come in as a new train, or be refused if its dates overlap the old one. The result\'s Details and the '
             'workbook say how many were changed.'),
        ]),
    ]),
    ('Settings', [
        ('How Settings saves', [
            ("• The line under each page's name says how it saves: at once, or when you press Save (the lists, the "
             'berthing notes, and the account and keys on Accounts and keys). If you close Settings with typing not '
             'yet saved, it asks first.'),
            ('• Search Settings (above the list of pages) finds a page by its name or by the words of the settings on '
             'it: dark finds General, and passphrase finds Accounts and keys. Enter opens the first page found, and '
             'clearing the box shows every page again.'),
            '• Settings opens at the size you left it, made smaller if the screen is smaller.',
            ('• Lists saved in Excel as well: A list saved in Excel while Settings is open is shown as it is now '
             'when you come back to Settings.'),
            "• A page's help: F1 in Settings opens this guide at the section for the page shown.",
        ]),
        ('Appearance and text size', [
            ("• Theme (Settings > Theme, or Settings > General): Follow Windows uses Windows' light or dark mode "
             'and its accent colour, and High contrast while Windows is in high contrast; Light and Dark keep that '
             'look whatever Windows uses; High contrast is white on black with yellow for the focus and the main '
             "buttons, cyan for what is chosen, and green for a control that is not available, as Windows' own High "
             'Contrast Black draws them. The hint in an empty box (Drop a file here, Downloads) is grey, or silver '
             'italics in high contrast.'),
            ('• Text size (Settings > Text size, or Settings > General): Small, Normal, Large or Extra large. '
             'Ctrl++ and Ctrl+- step it up and down and Ctrl+0 goes back to Normal. Every window follows it, Side '
             "by side, the guide and the track map's Trains list included; the track maps themselves keep their own "
             'size (zoom them with the mouse wheel).'),
            ("• Display scaling: the app follows Windows' scaling (100%, 150%, 200% and the rest). Moved to a "
             'display with other scaling, the window redraws itself for it. The window opens where it was last '
             'closed, and on the screen it was on if that screen is still there.'),
            ('• Desktop shortcut: Add a desktop shortcut (Settings > General, under Opening the app) puts a shortcut '
             'to the app on your desktop, also where OneDrive keeps it. An update keeps it working. After moving '
             "the app's folder, press the button again."),
            ('• Start menu: right-click TrainPlanningTools.exe in its folder and choose Pin to Start, so the app can '
             "be found by typing its name in Start. Do it again after moving the app's folder."),
            ('• Small windows: the window can be made as small as 880 by 530, with nothing cut off at any text '
             'size. Where a page does not fit, it scrolls.'),
        ]),
        ('Outputs and notifications', [
            ('• Save outputs to: the one folder every tool saves to; left blank, your Downloads folder. See Where '
             'outputs are saved and how they are named (Getting started).'),
            ('• Open outputs when finished: opens what a run saved as soon as it ends. The same tick is on each '
             "page's Open arrow."),
            '• Show a notification when a run finishes in the background: untick it for no Windows notifications.',
            "• Show full paths in the file boxes' lists: shows each file's whole path in place of its name.",
            ('• Keep a copy of each file brought in: the copies in Imported files (see What the app remembers, and '
             'Saved settings, under Getting started).'),
            '• Clear remembered inputs...: empties every box the app filled in from earlier runs.',
        ]),
        ('Backups', [
            ('• Backups (Settings > General): choose a folder (for example one in OneDrive) and, once a day while '
             'the app is open, your settings and lists (the review notes, berthing notes and track map names among '
             'them), the signalling Live trains has learned and the running record are copied there as one zip; the '
             "last 7 are kept. Passwords, keys and the file exchange's set-up are never copied, nor the raw train "
             'movements Live trains keeps, nor copies of your input files.'),
            ('A folder that is not there yet is made when you say so. The first backup is made as soon as the folder '
             'is chosen, and Back up now makes one at any time. The page '
             'says when the last one was made; a backup that fails is said there, in a banner at the top of the main '
             'window '
             'and in the error log.'),
            ('Restore from a backup... brings back all or chosen parts, on this PC or your other one (which also '
             'moves your settings between home and work); each file it replaces is kept beside it, ending '
             '.before-restore, and the app then closes so it opens with what was restored. Undo the last restore... '
             'puts the replaced files back.'),
        ]),
        ('File limits', [
            ("• File size limits: to stop a damaged or hostile file filling the PC's memory, the app refuses files "
             'far larger than any real one: an Attune XML over 4 GB, a VPT over 1 GB, a Network Rail CIF over 2 GB, '
             'a PDF over 500 MB or 20,000 pages, an Office file over 1 GB, or one that unpacks to over 2 GB (or 512 '
             'MB in one part) or holds over 50,000 parts. A password-protected Office file is refused with a '
             'message saying so.'),
            ('XML with a document type declaration (<!DOCTYPE / <!ENTITY, never in Attune or Office files), in an '
             'Attune XML or in any part of an Excel or Word file, is refused too, so it cannot expand or pull in '
             'other files. If a genuine file is ever refused, raise its limit in Settings > File limits (sizes in '
             'MB): a new limit applies as soon as you leave its box, with no Save. The common limits are always '
             'shown. Show every limit, under More limits, shows the rest with a search box, and any you have changed '
             'stay in view. A limit too small to be of use (under 1 MB for most files) is refused, and the box goes '
             'back to the last good value. Back to built-in asks, then undoes every change. The limits are kept in '
             'limits.json in the settings folder.'),
        ]),
        ('The lists you can edit', [
            ('• Settings lists (Fleet data, Depots, Stabling locations, Corridors, Berthing locations, Track map '
             'names): the search box above each table shows only the rows with that text in any column, with a '
             'count. Click a column heading to sort what is shown (the file keeps its own order). Add row clears '
             'the search so the new row shows, and Remove rows removes only rows that are shown. Save names any row '
             'that cannot be kept, such as one in the list twice or with a number that makes no sense. Point to a '
             'cell that is cut short to read all of it, or drag its column wider.'),
            ('• Rows from Excel: copy them in Excel, select a row in the list and press Ctrl+V or Paste rows (also '
             'in the right-click menu). They go in as new rows below the row selected, or at the end when none is; '
             'an empty row is filled first, and nothing in the list is written over. Copy the headings too and each '
             'column goes in its own place, in any order and with some left out. Without headings the columns go in '
             'order from the cell selected. One cell alone replaces the cell selected. Rows with a column the list '
             'does not have are refused, with none of them put in. Undo paste (Ctrl+Z) takes the rows out again '
             'until you change something else. Save checks and keeps them.'),
            '• Fleet data: seats, standing room, vehicles and lengths for each fleet (Stats Pack, Fleet data).',
            ('• Depots, Stabling locations and Corridors: which locations count as a depot, where units stable, and '
             'the corridors of the capacity report and the delay check (Stats Pack).'),
            ('• Berthing locations and Berthing notes: the sheets, berths, capacities and notes of the berthing '
             'charts (Berthing charts). The charts keep the order of the Berthing locations rows: Insert row adds '
             'one above the row selected, and Move up and Move down move the rows selected.'),
            "• Track map names: the names the maps use for the XML's locations (Track map).",
            '• Section 4 rules: the Section 4 rule sets, and which one the check uses (Timing Tools).',
            '• Crew rules: what was read from your crew compendiums and crew prints (Crew).',
        ]),
        ('Accounts and keys', [
            ('Everything here is optional. Passwords and keys are kept protected for your Windows login, and each '
             'is sent only to the service it is for.'),
            ('• Network Rail open data account: for Live trains and Help > Data updates. See Setting up Live trains '
             '(The network and Live trains).'),
            ('• HSP key: for the delay, crowding and robustness checks and the change check. See Check delays '
             'between two stations (Timing Tools).'),
            ('• Knowledgebase keys: for engineering works, disruption, service status and station details on the '
             'network. See Data on the network (The network and Live trains).'),
            '• File exchange and Share what Live trains learns: see the next two sections.',
        ]),
        ('File exchange with your other PC', [
            ('• File exchange with your other PC (Settings > Accounts and keys): sends files between your home and '
             'work copies of the app through a private GitHub repository of your own. Each file is encrypted on the '
             'PC that sends it, with a passphrase only your two PCs know, and its name is hidden too, so GitHub '
             'holds only scrambled copies.'),
            ('While the app is open it looks for new files every minute (or at once with Check now); a file that '
             'arrives is saved in From my other PC beside your outputs, a Windows notification says so, and a small '
             'window offers to open the folder and to delete the file from GitHub (Delete fetched files... on that '
             'page does so later).'),
            ("Send a file with Recent outputs > Send to my other PC..., Send to my other PC on a tool's Open menu, "
             "or the button in Help > Check this PC... Until you tick My employer's rules allow work files on the "
             'exchange, only check reports and error logs can be sent. GitHub does not say a deleted file is erased '
             'from its systems, but what it held was encrypted.'),
            ('• Setting up the file exchange, once: (1) on github.com, create a new private repository (for example '
             'tpt-exchange), ticking Add a README file. Never switch on immutable releases for it. (2) Under your '
             'GitHub Settings > Developer settings > Personal access tokens > Fine-grained tokens, generate a new '
             'token: Only select repositories, choose the exchange repository, and under Repository permissions '
             'give Contents Read and write and nothing else; set an expiry (a year is sensible) and note the date.'),
            ('(3) In Settings > Accounts and keys on each PC, enter the repository as owner/name, choose whether '
             'this PC is Home or Work, paste the token and type the same passphrase on both, then Save. Use at '
             'least 12 characters, a few unrelated words being best; if it is lost, files already sent cannot be '
             'opened. (4) Send a check report to try it. When the token expires, make a new one the same way and '
             'paste it in.'),
        ]),
        ('Sharing what Live trains learns', [
            ('• Share what Live trains learns (Settings > Accounts and keys, off until you tick it): once a day '
             'while the app is open, what Live trains has learned on this PC of the signalling (what each '
             'signalling bit means, where track sections are, and the signalling tables you added) goes to a public '
             'GitHub repository of yours, one file for each PC, and the weekly signalling update adds it for every '
             'copy of the app, checking each line first. No train, message or file of yours is sent. It uses the '
             "file exchange's key unless you give one of its own; the key needs Contents read and write on that "
             'repository.'),
        ]),
    ]),
    (HELP, [
        ('Updating the app', [
            ('• How to update: Help > Check for updates... finds the latest release, says what is new and installs '
             'it. The app closes and opens again on the new version. The check at start-up can be turned off in '
             'Settings > Updates.'),
            ('• What is kept: your settings, lists and saved settings are never touched. If anything goes wrong, '
             'the version you had is kept as it was. Stop download, or closing that window, stops an update while '
             'it downloads; it can be tried again at any time.'),
            ('• A copy on a shared drive: this is never updated in place, as others may be using it. The update is '
             'saved to your Downloads folder, for whoever looks after that copy to put in place when nobody has the '
             'app open.'),
            ('• After an update: what is new is in the version history on the project page (Help > Project page on '
             'GitHub). It says when something should be made or read again, such as crew prints or the STP macro '
             'workbook.'),
        ]),
        ('Data updates', [
            ("• Help > Data updates keeps Network Rail's reference lists up to date on this PC without waiting for "
             "a new version of the app: location codes (CORPUS: Live trains' location names and the capacity report's "
             'station codes) and train describer berths (SMART), fetched with your account, and train service '
             'codes, from the newest TSCyyyymmdd.xml.gz file in your Downloads folder (the Marketplace lets its '
             'files be downloaded only from its website: Train service codes on the Marketplace opens the page).'),
            ('About once a day at start-up the app checks; a newer list is mentioned at the top of the window and '
             'marked on the Help menu, and Update puts it in place, then lists what changed. Each PC keeps its own '
             'lists. Turn the check at start-up off in Settings > Updates. Under Your own copies (optional) a file '
             'chosen for a list is used in place of the kept one, at once, if it is that list (another file is '
             'refused); clear the box to go back.'),
        ]),
        ('Check this PC', [
            ('• Help > Check this PC...: checks the app on a PC where nobody can watch it run, such as a work PC, '
             'in a few minutes while you wait.'),
            ('It runs the sample files built into the app through every tool and compares each output with the '
             'result expected; opens each workbook in Excel and each Word file in Word, out of sight, noting any '
             "repair prompt and how long the berthing chart with every option on takes to open; times the app's "
             'start, a save to the output folder and the map (leave the mouse still while the map plays, moves and '
             'zooms: always the network view over London and the South East, at the same zoom on every PC, so two '
             'reports compare); tries the addresses Live trains, updates and the delay check use; and sums up the '
             'error log.'),
            ('Your own files can be added (an Attune XML, its VPT and TRENT print, two CWNs): the report then gives '
             'only pass or fail, counts, times and a fingerprint of each output. The report is saved where outputs '
             'go as Train Planning Tools – PC check – YYYY-MM-DD.txt, with no user name, PC name, file name or file '
             'contents in it, so it can be sent by email or OneDrive.'),
            ('The command line can compare two reports (check-pc in COMMANDS.md): it lists the outputs whose '
             'fingerprints differ, such as the same files run at work and at home. Excel and Word are left alone if '
             'a work PC blocks automation; the report says so.'),
        ]),
        ('The error log', [
            ('• Help > Error log...: the log of unexpected errors, to send with a support request. It opens as a '
             'preview with file paths, your user and computer names (and any email address) and text quoted from '
             'your files hidden; untick any of these to show it. Only what the preview shows is copied (Copy) or '
             'saved (Export..., as error log YYYY-MM-DD.txt on this PC, never over an existing file). Clear log... '
             'empties it.'),
            ('The log only ever holds error details, never the contents of your XML, workbook or PDF files: a line '
             'long enough to be file contents is cut short when it is written. The list at the top shows each kind '
             'of error once, the latest first, with how many times it happened, when and in which version; choose '
             'one to see what it means (a fault in the app, or a network, account or file problem with what to do) '
             'and its latest entry in the log below.'),
            'The Help menu says how many entries are new since you last opened the log, as in Error log (2 new)...',
        ]),
        ('A file will not open or cannot be read', [
            ('• It is open in Excel or Word: close it there and run again. A file being saved by OneDrive can be '
             'held for a moment as well.'),
            '• It could not be found: it has been moved or renamed. Choose it again.',
            '• It is damaged: open it in Excel or Word, save it and try again.',
            '• It is password-protected: save a copy without the password.',
            ('• It is a scanned PDF: a picture of a page has no text to read. Save it as a PDF or Word file from '
             'the planning system.'),
            ('• It is the wrong kind: the message says which kind the box takes. A TRENT unit print must be in the '
             'VehicleLayout29 layout.'),
            '• It is too large: see File limits (Settings).',
        ]),
        ('A result is amber, or says nothing was checked', [
            ('• Read the first line of the result bar: it says what needs looking at. Details (Ctrl+D) lists all of '
             'it.'),
            ('• Nothing was compared or matched: the two files are most often for different plans, dates or days of '
             'the week. Check the dates the result gives for each.'),
            ('• A Not Checked sheet: it lists what was left out and why. Amber is right even where the rest is '
             'clean, because those things were not looked at.'),
            ('• Roads or links guessed: they are marked in the output (amber cells, or inferred), so check them '
             'there.'),
        ]),
        ('Trains, days or units are missing', [
            ('• Days: look at the days ticked, and at the days each file covers. An export of part of a week has no '
             'diagrams for the other days, and the run says so.'),
            ('• Operators and fleets: one that is not ticked is left out. A fleet new to a print comes up ticked; '
             'one you left out before stays left out.'),
            ('• STP: an STP version replaces the LTP one only on its own dates, so give the STP XML beside the LTP '
             'one.'),
            ('• Date splits: a task that shows one timetable uses the main part, the one that runs on the most '
             'days. Split tabs by date, or a chart for chosen dates, shows the rest.'),
            ("• Maintenance diagrams: MAINT units are left off berthing charts and out of the Stats Pack's fleets "
             'unless you ask for them.'),
        ]),
        ('An output is not where you expected', [
            ("• The result bar names the file: Open's arrow has Open folder, and Recent outputs lists the latest "
             'from every tool.'),
            ("• Where it goes: the page's own Save to folder, else Settings > General > Save outputs to, else "
             'Downloads.'),
            ('• Its name: an output never replaces an earlier one, so a second run is saved with a number after its '
             'name.'),
        ]),
        ('A network folder is refused', [
            ('Outputs are only ever saved on your own PC, so a \\\\server\\share path or a mapped drive is refused '
             'as the output folder. Save to a folder on the PC and copy the file from there. Files to read can be '
             'on a shared drive.'),
        ]),
        ('Windows warns about the app', [
            ('• Windows protected your PC: Windows says this of any downloaded program that is not signed. '
             'Right-click the zip before unpacking it, choose Properties, tick Unblock and press OK. Updates '
             'installed from the Help menu do not show it.'),
            ('• The app will not start from the folder it is in: unpack the whole zip, and keep '
             'TrainPlanningTools-app beside the exe.'),
        ]),
        ("A new timetable's files look different", [
            ("When an Attune XML or VPT, a Network Rail CIF, a TRENT crew print, a compendium or GTR's loadings has "
             'something this version does not read (a new part or record, a renamed column, a section laid out '
             "another way), the end of the run's Details has a Note: naming it. The rest of the file is read as "
             'usual; check the output by hand where the new parts matter.'),
            ('• Tell whoever looks after the app, with the Note: line and the error log if there is an entry. '
             'Nothing from your files is in either beyond the name of the new part.'),
        ]),
        ('The map is slow', [
            ('• Map speed: if the map is slow on a PC, show the location or the network that is slow and choose '
             'Reports > Check map speed. For about 15 seconds the map plays, moves and zooms by itself; then a '
             'short report, saved where outputs go, says what the PC is, how the map is drawn, how smoothly it kept '
             'up and what slows it. Send it with a support request.'),
            ('• What helps: a smaller window, Show > Railway details when zoomed in unticked, and the background '
             'map turned off.'),
        ]),
        ('Live trains shows nothing', [
            ('• The account: use Test the connection in Settings > Accounts and keys. The feeds have to be switched '
             'on for the account at Network Rail.'),
            ('• Just started: trains appear as Network Rail reports them, so give it a minute or two. The first '
             "time in a day it also fetches the day's timetable."),
            ("• A blocked network: a work network may not allow the feed's connection. Help > Check this PC... "
             'tries the address and says so.'),
            '• Hidden trains: look at the operators unticked in the key under the map, and at Show.',
        ]),
    ]),
    ('Glossary and command line', [
        ('Glossary', [
            'ACWN – Amended Carriage Working Notice: a CWN with only the trains that changed.',
            'Allowance – Time added to a running time: engineering, pathing, performance or adjustment.',
            "AM and PM – The CWN's columns for where a unit starts its day and where it berths at the end of it.",
            'Association – Two trains tied together in TPS where one joins the other or leaves it (JJ and VV).',
            'Attach and detach – Coupling a unit to a train, and uncoupling it.',
            'Attune – The planning system the XMLs, VPTs and changes reports come from.',
            ('Berth – Where a unit stands overnight or between trains. In signalling, the stretch of track up to '
             'one signal.'),
            'Berthing chart – The workbook showing which unit stands on each road, night by night.',
            "BPLAN – Network Rail's planning geography: its locations, lines and sectional running times.",
            'Captive unit – A unit that never starts or ends a diagram at a depot all week.',
            "CET – Controlled emission toilet: the emptying of a unit's toilet tanks.",
            "CIF – Network Rail's timetable file format.",
            'Compendium – The crew diagram compendium: walking times, allowances and other crew rules.',
            "CORPUS – Network Rail's list of locations and their codes.",
            'Corridor – A route named as a list of its stations, for the capacity report and the delay check.',
            "CRS code – A station's three-letter code, such as BTN for Brighton.",
            "CWN – Carriage Working Notice: each location's trains with the units that work them.",
            'Date split – A part of a timetable that runs only between some dates, such as a leaf-fall timetable.',
            'Day variant – One of several versions of a train that run on different days, such as MO and FO.',
            "Diagram – A day's work for a unit (unit diagram) or for a member of crew (crew diagram, or turn).",
            'Dwell – The time a train stands at a station.',
            'Earlier and New timetable – One timetable and the one that follows it, such as May and December.',
            'ECS – Empty coaching stock: a train running without passengers.',
            'Fleet – Units of one kind, such as 377/4.',
            'Formation – The units that make up a train, front first.',
            ("Headcode – A train's four characters, such as 1A23. The two letters after it in GTR's plans tell "
             'apart trains that share one.'),
            'Headway – The least time allowed between two trains on the same line.',
            'HSP – Historical Service Performance: how past trains ran, from the Rail Data Marketplace.',
            'Inward working – The train a unit arrived on before the one it leaves on.',
            ('LTP and STP – Long-term and short-term planning: the standing timetable, and changes to it for '
             'certain dates.'),
            'Main part – The date split that runs on the most days. The other parts are compared with it.',
            'MAINT – A diagram that takes a unit to or from maintenance.',
            'Next-day working – The diagram a unit works the day after the one it has finished.',
            'Original and Updated – Two versions of the same plan, such as Proof 1 and Proof 2.',
            'Outberth – A location away from a depot where units stand overnight.',
            'PASS – Crew travelling as passengers to or from their work.',
            "Platform workings – A station's workbook of its platforms' trains, a tab for each day.",
            'Portion – A part of a train that divides or joins. RP is the rear portion and FP the front one.',
            'Possession – A line closed to trains so that work can be done on it.',
            ('PPM – Public performance measure: the share of trains reaching their destination less than five '
             'minutes late.'),
            'Prep and dispose – Getting a unit ready for service, and putting it away after it.',
            'PTAC – Passenger Train Allocation and Consist: which units formed each train as it ran.',
            'Relief – One member of crew taking a train over from another.',
            'Road – One track of a set of sidings or a depot.',
            'RSID – Retail Service ID: the brand and number a train is sold under, with a portion code.',
            'Running line – A track trains run along, as opposed to a siding.',
            ('Section 4 – The part of the Engineering Access Statement that lists the possessions Network Rail may '
             'take.'),
            "SMART – Network Rail's list of the signal berths where trains are reported.",
            'SNGX and TLGN – Southern and Gatwick Express, and Thameslink and Great Northern.',
            'Stabled – Standing out of use at the end of a diagram (STABLD in TRENT).',
            "Stats pack – The workbook of a plan's trains, miles and units, day by day.",
            ('SX, SO and SuO – Monday to Friday, Saturdays only and Sundays only. MO is Mondays only, and MSX is '
             'Tuesday to Friday.'),
            'Tight turnaround – A turnaround shorter than the rules allow, or often too short on the day.',
            'TIPLOC – The code of a timing point, such as BRGHTN for Brighton.',
            "TPR – Timetable Planning Rules: Network Rail's running times, headways, margins and platform rules.",
            "TPS – Network Rail's Train Planning System.",
            'TRACS-RS – The older system whose stats pack and station book layouts this app follows.',
            ("Train describer – The signalling system that reports each train's headcode as it moves from signal to "
             'signal.'),
            'TRENT – The system that makes CWNs, unit prints and crew prints.',
            "TRUST – Network Rail's record of trains' real times and cancellations.",
            'Turnaround – The time between a unit arriving and its next departure.',
            "VPT – Attune's Voyager plan train export: every train's times, lines, allowances and activities.",
            ("Working time – The planners' time for a train, to the half minute. The public time is the one "
             'passengers see.'),
        ]),
        ('Appendix: the command line', [
            ('Every task that makes an output can also be run from a Command Prompt, PowerShell or a script, with '
             'TrainPlanningTools-cli.exe beside the app. It prints as it runs, Ctrl+C stops it, and it ends with 0 '
             'when the run finished, 1 when it failed and 2 when the command was given wrongly.'),
            ('• Every command and option: COMMANDS.md on the project page (Help > Project page on GitHub). '
             "TrainPlanningTools-cli COMMAND --help lists one command's options."),
            '• Outputs: saved in Downloads unless --out names another folder on this PC.',
            ('• File names with spaces go in quotation marks. Dates on the command line are written year first '
             '(2026-12-01).'),
            'An example of each command, the first with no command name being the comparison of two CWNs:',
            ('TrainPlanningTools-cli --original "SX Dec 26.xlsx" --updated "SX May 27.xlsx" --name "SX May 27 '
             'comparison"'),
            'TrainPlanningTools-cli reorder "SX May 27.xlsx" --by-time',
            'TrainPlanningTools-cli cwn-split "SX May 27.xlsx" --xml "May 27.xml"',
            'TrainPlanningTools-cli cwn-build "May 27.xml" --vpt "May 27.vpt" --days SX --week 2027-05-17',
            'TrainPlanningTools-cli cwn-check "SX May 27.xlsx" "May 27.xml" --vpt "May 27.vpt"',
            'TrainPlanningTools-cli cwn-periods "SX Dec 26.xlsx" "SX Feb 27.xlsx" --layout merged',
            'TrainPlanningTools-cli date-splits "May 27.xml" --operators SNGX,TLGN',
            'TrainPlanningTools-cli merge-check "May 27.xml" --vpt "May 27.vpt"',
            'TrainPlanningTools-cli change-summary --old "Dec 26.xml" --new "May 27.xml" --operators SNGX,TLGN',
            ('TrainPlanningTools-cli change-check --summary "Change summary.docx" --old "Dec 26.xml" --new "May '
             '27.xml" --before 2027-04-12:2027-05-14 --after 2027-05-17:2027-06-18 --days SX'),
            'TrainPlanningTools-cli crowding --xml "May 27.xml" --loadings "Loadings.xlsx" --days SX --source none',
            'TrainPlanningTools-cli robustness --check turnarounds --xml "May 27.xml" --days SX',
            ('TrainPlanningTools-cli statspack --xml "May 27.xml" --trent "Vehicle layout.docx" --days '
             'MO,TO,WO,THO,FO'),
            'TrainPlanningTools-cli timetable --prints "Dec 26.pdf" --vs "May 27.pdf" --passenger-only',
            'TrainPlanningTools-cli section4 --xml "May 27.xml" --pdf "Section 4.pdf"',
            'TrainPlanningTools-cli stationbook --xml "May 27.xml" --station "London Kings Cross" --platforms 9-11',
            'TrainPlanningTools-cli berthing --xml "May 27.xml" --layout "Berthing chart.xlsx" --issue "Proof 1"',
            'TrainPlanningTools-cli workings-berthing --workings "Workings.xlsx" --xml "May 27.xml"',
            'TrainPlanningTools-cli workings-check "Workings.xlsx" --margin 3',
            'TrainPlanningTools-cli other-trains --file "Workings.xlsx" --others "Other operator.cif"',
            'TrainPlanningTools-cli associations --base "Tracker.xlsx" --xml "May 27.xml" --vpt "May 27.vpt"',
            'TrainPlanningTools-cli changes-sheet --report "Changes.pdf" --vpt "May 27.vpt"',
            ('TrainPlanningTools-cli running --from BTN --to VIC --times 0700-1000 --dates 2026-11-02:2026-11-27 '
             '--days weekday'),
            'TrainPlanningTools-cli delays "Dec 26.xml" --trains "1F23, 2H" --dates 2026-11-02:2026-11-27 --days SX',
            'TrainPlanningTools-cli trains-at "May 27.xml" --places "Brighton; HHE" --dates 2027-05-17',
            'TrainPlanningTools-cli late-running --dates 2026-11-02:2026-11-27 --days SX',
            'TrainPlanningTools-cli map-coverage --xml "May 27.xml" --day Sat',
            ('TrainPlanningTools-cli stretch-seats --xml "May 27.xml" --from Brighton --to "Haywards Heath" --between '
             '07:00-09:59'),
            'TrainPlanningTools-cli speed-restrictions --xml "May 27.xml"',
            'TrainPlanningTools-cli signal-waits --xml "May 27.xml" --days SX',
            'TrainPlanningTools-cli live-learn --hours 2',
            'TrainPlanningTools-cli crew-rules --prints "Crew print.docx" --xml "May 27.xml"',
            'TrainPlanningTools-cli crew-changes --old "Dec 26.xml" --new "May 27.xml" --prints "Crew print.docx"',
            'TrainPlanningTools-cli crew-reliefs --xml "May 27.xml" --days SX --least 5',
            'TrainPlanningTools-cli crew-check --xml "May 27.xml" --prints "Crew print.docx"',
            'TrainPlanningTools-cli schedule-check --xml "May 27.xml" --date 2027-06-16',
            'TrainPlanningTools-cli crew-cancellations --dates 2026-11-02:2026-11-27 --days SX',
            'TrainPlanningTools-cli timetable-work "Dec 26.xml" "May 27.xml" --prints "Crew print.docx"',
            'TrainPlanningTools-cli rsid-check "May 27.vpt" --earlier "Dec 26.vpt"',
            'TrainPlanningTools-cli check-pc --samples-only',
            'TrainPlanningTools-cli stp-macro --name "STP macro"',
            'TrainPlanningTools-cli timetable-set save "May 27" --xml "May 27.xml" --vpt "May 27.vpt"',
            'TrainPlanningTools-cli exchange send "SX May 27.xlsx"',
        ]),
    ]),
]

# the chapter F1 opens on each tab, where the task shown has no section of its own
TAB_CHAPTERS = {"Timetables": "Timetables", "Stock Tools": "CWNs", "Stats Pack": "Stats Pack",
                "Timing Tools": "Timing Tools", "Side by side": "Side by side", "Track map": "Track map",
                "Timetable editor": "Timetable editor"}

# the section F1 opens for the task chosen on a tab (IMP-42): (tab, task mode) -> (chapter, section).
# tests/test_overhaul_words.py checks every task has one and every entry names a real section. The track map has
# views, not tasks: its keys are TRACKMAP_VIEWS (place_for('Track map', view)).
TASK_SECTIONS: Dict[Tuple[str, str], Tuple[str, str]] = {
    (tab, mode): (chapter, section)
    for tab, chapter, tasks in (
        ("Stock Tools", "CWNs", {
            "compare": "Compare two CWNs or platform workings", "batch": "Compare two folders of CWNs",
            "cumulative": "Add a new round to an earlier comparison", "cwn_build": "Create a CWN from the XML",
            "cwn_check": "Check a CWN against the XML",
            "cwn_periods": "Combine the CWNs of timetable periods",
            "reorder": "Put day variants in order", "date_check": "Check the date splits", "merges": "Merge check"}),
        ("Stock Tools", "Platform workings and station lists", {
            "work_check": "Check platform workings", "work_berth": "Add berthing arrangements",
            "add_others": "Add other operators' trains", "stp_macro": "The STP macro workbook",
            "station": "Station working book", "places": "List the trains at chosen locations"}),
        ("Stock Tools", "Berthing charts", {
            "berth_make": "Create a berthing chart", "berth_dated": "Create a chart for chosen dates",
            "berth_next": "Next-day diagram numbers", "berth_blank": "Create a blank chart",
            "berth_round": "Add a round of changes", "berth_compare": "Compare two berthing charts"}),
        ("Stats Pack", "Stats Pack", {
            "create": "Create a stats pack", "mileage": "Mileage for a period", "plans": "Compare two stats packs",
            "packs": "Compare two stats packs", "units": "Unit reports", "seats": "Capacity report",
            "units_compare": "Compare unit or capacity reports", "seats_compare": "Compare unit or capacity reports",
            "summary": "Timetable summary", "summaries": "Timetable summary"}),
        ("Timing Tools", "Crew", {
            "crewcheck": "Check crew prints against the timetable",
            "crewreliefs": "Relief points, walks and travel by PASS or taxi", "crewcancels": "Crew cancellations"}),
        ("Timing Tools", "Timing Tools", {
            "timetables": "Check the GTR timetable against Network Rail",
            "schedule": "Check an Attune XML against Network Rail's timetable",
            "print_tt": "Check a timetable against train prints or an Attune train list",
            "associations": "Check associations and RSIDs against the tracker",
            "rsids": "Check every passenger train's RSID",
            "prints": "Compare two sets of train prints or VPT exports", "lists": "Compare two Attune train lists",
            "section4": "Check an Attune XML against Section 4 possessions",
            "tprcheck": "Check an Attune XML against the Timetable Planning Rules",
            "s4docs": "Compare two sets of Section 4 PDFs", "tprs": "Compare two sets of Timetable Planning Rules",
            "delays": "Check delays for chosen services",
            "crowding": "Check crowding and performance", "robustness": "Check how robust the plan is",
            "laterunning": "Report late running",
            "tovr": "Create a changes sheet from an Attune changes report",
            "changesum": "Summarise the changes between two timetables",
            "changecheck": "Check whether timetable changes worked",
            "work": "Measure the work of each timetable change"}),
        ("Side by side", "Side by side", {
            **dict.fromkeys(("cwn", "cwn_round", "cwn_check", "sp_merges", "sp_plans", "sp_packs", "units", "capacity",
                             "sp_summaries", "timetables", "schedule", "print_tt", "associations", "prints",
                             "lists", "tprcheck", "s4docs", "tprs"),
                            "Compare side by side"),                                    # (one section for them all)
            "berth_next": "Next-day diagram numbers", "date_check": "Date splits",
            "berthing": "Berthing charts and the Section 4 check",
            "berth_round": "Berthing charts and the Section 4 check",
            "s4check": "Berthing charts and the Section 4 check",
            "changes": "The changes sheet"}),
        ("Track map", "Track map", {"place": "Locations and pages"}),
        ("Timetable editor", "Timetable editor", {"": "Change a VPT", "xml": "Change an XML's unit diagrams"}),
        ("Track map", "The network and Live trains", {"network": "The network view", "live": "Reading Live trains"}),
    )
    for mode, section in tasks.items()}
TRACKMAP_VIEWS = ("place", "network", "live")       # what the track map shows: a place's page, the network, Live trains

# the section F1 opens on each Settings page: page -> (chapter, section)
SETTINGS_SECTIONS: Dict[str, Tuple[str, str]] = {
    "General": ("Settings", "Appearance and text size"), "Updates": (HELP, "Updating the app"),
    "Accounts and keys": ("Settings", "Accounts and keys"), "File limits": ("Settings", "File limits"),
    "Fleet data": ("Stats Pack", "Fleet data"), "Depots": ("Stats Pack", "Depots and stabling locations"),
    "Stabling locations": ("Stats Pack", "Depots and stabling locations"), "Corridors": ("Stats Pack", "Corridors"),
    "Berthing locations": ("Berthing charts", "Berthing locations and the berth list"),
    "Berthing notes": ("Berthing charts", "Location notes"),
    "Track map names": ("Track map", "Track map names and drawing fixes"),
    "Section 4 rules": ("Timing Tools", "Check an Attune XML against Section 4 possessions"),
    "Crew rules": ("Crew", "Read a crew compendium")}


def place_for(tab: str, mode: str = "") -> Tuple[Optional[str], Optional[str]]:
    """(chapter, section) F1 opens on `tab` with task `mode` chosen (section None: the chapter's first)."""
    return TASK_SECTIONS.get((tab, mode)) or (TAB_CHAPTERS.get(tab), None)


def lead_in(paragraph: str) -> Tuple[str, str]:
    """('BULLET Station:', ' the rest') for a bullet that starts with a short name and a colon, shown in bold by the
    guide window (C13); ('', paragraph) for any other paragraph."""
    if not paragraph.startswith(BULLET):
        return "", paragraph
    head, sep, _rest = paragraph.partition(": ")
    if not sep or len(head) > 35 or ". " in head or head.count("(") != head.count(")"):
        return "", paragraph
    return head + ":", paragraph[len(head) + 1:]


BULLET = "• "


def dash_lead(paragraph: str) -> Tuple[str, str]:
    """('Task', ' – the rest') for a paragraph of the guide's tables (a short name, then an en dash), shown with
    the name in bold; ('', paragraph) for any other."""
    head, sep, _rest = paragraph.partition(DASH)
    if not sep or paragraph.startswith(BULLET) or len(head) > 30 or ". " in head or not head[:1].isupper():
        return "", paragraph
    return head, paragraph[len(head):]


def sections(chapter: str) -> List[Tuple[str, List[str]]]:
    return next((s for name, s in GUIDE if name == chapter), [])
