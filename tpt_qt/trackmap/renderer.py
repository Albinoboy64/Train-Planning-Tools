"""Which renderer draws the map: chosen before the window opens, so start-up never loads the map's window code."""
from __future__ import annotations

import os

SOFTWARE_FLAG = "qt-software-renderer"         # in the data folder: the map is drawn without the graphics card


def software_renderer(set_it: bool = False) -> bool:
    """Whether the map is drawn by Qt's software renderer (after Direct3D 11 failed once). set_it: remember that it
    is from now on; True when it was not already."""
    from rstools.branding import settings_dir
    flag = os.path.join(settings_dir(), SOFTWARE_FLAG)
    if not set_it:
        return os.path.exists(flag)
    if os.path.exists(flag):
        return False
    try:
        with open(flag, "x", encoding="utf-8") as fh:
            fh.write("The track map is drawn without the graphics card. Delete this file to try the card again.\n")
    except OSError:
        pass
    return True


def use_renderer() -> None:
    """Before the first map: Qt's software renderer when Direct3D 11 failed before (software_renderer)."""
    if software_renderer():
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Software)
