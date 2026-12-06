"""The user guide's chapter for what only the Qt 6 preview has, shown after the guide's own chapters
(rstools.guide is the Tk window's and stays as it is)."""

from rstools.guide import BULLET

CHAPTERS = [
    ("Qt 6 preview", [
        ("What is in this preview", [
            "This preview is Train Planning Tools' window rebuilt with Qt 6. It has Stock Tools and the track map; "
            "Stats Pack, Timing Tools and Live View are greyed in the tools list until they are added. Everything it "
            "saves is made by the same code as Train Planning Tools, so the outputs are the same.",
            "It keeps its own window settings in settings-qt.json, which starts as a copy of your settings.json. "
            "Lists, track maps and imported files are shared with Train Planning Tools when both are in the same "
            "folder.",
            "The preview does not update itself: each new preview is a separate download. Help > Check for updates "
            "says so.",
        ]),
        ("The track map in the preview", [
            BULLET + "Moving around: drag the map to pan it, and turn the mouse wheel to zoom about the pointer. "
            "The arrow keys pan, + and - zoom, Home shows the whole page.",
            BULLET + "Smooth drawing: the map is drawn by the graphics card, with smooth lines and text that stays "
            "sharp at every zoom.",
        ]),
    ]),
]
