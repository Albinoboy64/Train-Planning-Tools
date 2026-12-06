"""The user guide's chapter for what only the Qt 6 preview has, shown after the guide's own chapters
(rstools.guide is the Tk window's and stays as it is)."""

from rstools.guide import BULLET

CHAPTERS = [
    ("Qt 6 preview", [
        ("What is in this preview", [
            "This preview is Train Planning Tools' window rebuilt with Qt 6. It has every tool: Stock Tools, Stats "
            "Pack, Timing Tools, Live View and the track map. Live View's train route, its track map view and its "
            "window of its own come in a later version. Everything it "
            "saves is made by the same code as Train Planning Tools, so the outputs are the same.",
            "It keeps its own window settings in settings-qt.json, which starts as a copy of your settings.json, and "
            "its Stats Pack and Timing Tools choices in statspack-qt.json and timetable-qt.json, copies of "
            "statspack.json and timetable.json. "
            "Lists, track maps and imported files are shared with Train Planning Tools when both are in the same "
            "folder.",
            "The preview does not update itself: each new preview is a separate download. Help > Check for updates "
            "says so.",
        ]),
        ("The track map in the preview", [
            BULLET + "Moving around: drag the map to pan it, and turn the mouse wheel to zoom about the pointer. "
            "The zoom eases, and a drag let go while moving coasts on and slows to a stop (a click catches it); "
            "with Windows' animation effects turned off, both happen at once. The arrow keys pan (Ctrl with Left "
            "and Right), + and - zoom, Home shows the place again.",
            BULLET + "Smooth drawing: the map is drawn by the graphics card, with smooth lines and names that stay "
            "sharp at every zoom. If the card cannot draw it, it is drawn without it from the next start.",
            BULLET + "Trains: hover over a train for its details, click it to pick it (its units are listed in "
            "full), right-click to follow it or to pick the track its road is on.",
            BULLET + "List: the List tab beside the map has the trains at the place in a table that sorts by any "
            "column and filters as you type.",
            BULLET + "Minimap: the whole page small under the map, with the part in view outlined; click it to move "
            "there.",
            BULLET + "Export and print: Export... saves the map as shown as a PNG picture or a PDF page in the output "
            "folder (a new name if one is there already); Print... prints it.",
            BULLET + "Side by side: Open in a new window opens another map, as many as you like. Move to the main "
            "window shows that map in the main window at the same place, page, time and zoom, and closes its window.",
            BULLET + "Maps read by an older version: on opening, the map offers to read them again from their PDFs "
            "where they still are; any whose PDF has moved are listed under the files, to drop again.",
        ]),
    ]),
]
