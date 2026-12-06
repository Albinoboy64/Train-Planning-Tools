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
