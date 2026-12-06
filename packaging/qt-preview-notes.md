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

**0.1** (first preview)
- The main window's frame: the tools rail, with Stats Pack, Timing Tools and Live View greyed out as they are not in
  the preview yet.
- Windows 11's own controls, light or dark as Windows is set.
- A first test of the GPU-drawn track map: a made-up busy page pans, zooms and plays at the screen's full refresh
  rate.
