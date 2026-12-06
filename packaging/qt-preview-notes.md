# Train Planning Tools Qt 6 (preview)

This is a trial of the app's window rebuilt with Qt 6. It is not a release: planners keep using
Train Planning Tools as before, and this preview is only for trying the new window beside it.

## Trying it

1. Unzip this folder anywhere you can write to. No admin rights are needed and nothing is installed.
2. Double-click `TrainPlanningTools-qt.exe`.

To share settings, lists, track maps and imported files with your Train Planning Tools copy, put
`TrainPlanningTools-qt.exe` and its `TrainPlanningTools-qt-app` folder in the same folder as
`TrainPlanningTools.exe`. The preview keeps its own window settings in `settings-qt.json`, which starts as a copy of
your `settings.json`, so trying it never changes how the Tk app opens.

Run it on the PC itself, not over Remote Desktop.

## What is in each version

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
