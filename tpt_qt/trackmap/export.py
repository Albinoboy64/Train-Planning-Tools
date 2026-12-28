"""Saving, exporting and printing the map.

Part of the track map page (`tpt_qt.trackmap.window.MapPage`): each function here is one of its methods,
set on the class there, so `self` is the page."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Optional

from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QFileDialog

from rstools.days import DAY_NAMES
from tpt_qt.trackmap.renderer import software_renderer

if TYPE_CHECKING:
    from tpt_qt.trackmap.window import MapPage


def picture(self: MapPage) -> QImage:
    """The map as shown: the network when it is shown, else the track diagram page, without what sits over it
    (the overview corner and zoom buttons, the key, the hover card)."""
    if self.network_shown():
        quick = self.network.quick
        over: tuple = (self.network.corner, self.network.card, self.network.key)
    else:
        quick, over = self.quick, (self.minimap, self.card)
    shown = [item for item in over if item.isVisible()]
    for item in shown:
        item.setVisible(False)
    try:
        from tpt_qt.trackmap import scene
        return scene.grab_scene(quick)
    finally:
        for item in shown:
            item.setVisible(True)


def key_sections(self: MapPage) -> list:
    """The key under an exported or printed map: the network's colours and marks now, then the trains' colours (the
    operators shown, or lateness in Live)."""
    from rstools.trackmap.mapkey import page_sections, train_section
    self._legend()                                       # (the operators shown now: train_key)
    if self.network_shown():
        out = self.network.key_sections()
        crowding = self.network.crowding and not self.network.live
    else:
        out, crowding = page_sections(self.colours()), False
    trains = train_section(self.train_key) if not crowding else None
    return out + ([trains] if trains is not None else [])


def sheet_colours(self: MapPage) -> dict:
    return self.network.colours if self.network_shown() else self.colours()


def heading(self: MapPage) -> str:
    return self.title_text().replace(" – ", ", ")


SHEET_WIDE = 1100.0                  # a PDF or printed map this many pixels wide or less has its title and key at
#                                      their size on the screen; a wider one has them larger, to read once it is fitted


def _paint_page(self: MapPage, painter: QPainter, image: QImage) -> None:
    """A PDF or printed page: the map's title (place, day and time), the map and its key, fitted to the page."""
    from tpt_qt.trackmap import mapkey
    sections, target = self.key_sections(), painter.viewport()
    px = mapkey.PX * max(1.0, image.width() / (image.devicePixelRatio() or 1.0) / SHEET_WIDE)
    w, h, _title, _key = mapkey.sheet_size(image, sections, px)
    k = min(target.width() / w, target.height() / h)
    painter.save()
    painter.translate((target.width() - w * k) / 2, 0)
    painter.scale(k, k)
    mapkey.paint_sheet(painter, image, self.heading(), sections, self.sheet_colours(), px)
    painter.restore()


def sheet(self: MapPage, image: QImage) -> QImage:
    """An exported picture: the map under its title, over its key."""
    from tpt_qt.trackmap import mapkey
    return mapkey.sheet(image, self.heading(), self.key_sections(), self.sheet_colours())


def default_stem(self: MapPage) -> str:
    """The map's name for a file: its title with the time written without its colon (08:30 as 0830)."""
    return self.title_text(for_file=True)


def title_text(self: MapPage, for_file: bool = False) -> str:
    """What the map shows: the place (or the network), the day and the time, as a printed page is headed."""
    from rstools.trackmap.engine import clock_day
    when = clock_day(self.t).replace(":", "") if for_file else clock_day(self.t)
    if self.network_shown():
        return f"Network – {DAY_NAMES[self.day.currentIndex()][:3]} {when}"
    v = self.view
    if v is None:
        return "Track map"
    return f"Track map – {v.place} – {DAY_NAMES[v.day][:3]} {'night' if v.night else when}"


def export(self: MapPage) -> Optional[str]:
    """The map as shown, saved as a PNG picture or a PDF page in the output folder (never over a file there)."""
    from rstools.fsutil import output_folder, unique_stem
    if self.view is None and not self.network_shown():
        self.tell("Show a location or the network first, then export it.")
        return None
    folder = output_folder(self.save_folder())
    start = os.path.join(folder, unique_stem(folder, self.default_stem(), (".png",)) + ".png")
    path, _chosen = QFileDialog.getSaveFileName(self, "Export the map", start, "PNG picture (*.png);;PDF (*.pdf)")
    if not path:
        return None
    from rstools.fsutil import NETWORK_REFUSED, is_network_path
    if is_network_path(path):
        self.tell(NETWORK_REFUSED)
        return None
    try:
        return self.save_picture(path)
    except OSError as exc:
        from rstools import errorlog
        errorlog.note_once("Map export", exc)
        self.tell(errorlog.file_problem(exc) or "The map could not be saved there. Check the folder can be "
                  "written to, then try again.")
        return None


def save_picture(self: MapPage, path: str) -> Optional[str]:
    from rstools.fsutil import atomic_new_path, unique_stem
    folder, name = os.path.split(path)
    stem, ext = os.path.splitext(name)
    asked, ext = ext, ext.lower() if ext.lower() in (".png", ".pdf") else ".png"
    final = os.path.join(folder, unique_stem(folder, stem, (ext,)) + ext)
    image = self.picture()
    if image.isNull():
        self.tell("The map could not be drawn to save it. Try again in a moment.")
        return None
    with atomic_new_path(final) as tmp:
        if ext == ".pdf":
            from PySide6.QtGui import QPageSize, QPdfWriter
            writer = QPdfWriter(tmp)
            writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            writer.setPageOrientation(writer.pageLayout().orientation().Landscape)
            painter = QPainter(writer)
            if not painter.isActive():                 # (the PDF could not be started: nothing is saved)
                raise OSError(f"The PDF could not be saved: {final}")
            self._paint_page(painter, image)
            painter.end()
        elif not self.sheet(image).save(str(tmp), "PNG"):  # type: ignore[call-overload]  # (its stub says bytes)
            raise OSError(f"The picture could not be saved: {final}")
    self.window_.open_outputs([final])
    other = f"Saved as a PNG picture, not {asked}: " if asked and asked.lower() != ext else "Saved: "
    self.say_saved(final, other + final)
    return final


def print_map(self: MapPage) -> None:
    if self.view is None and not self.network_shown():
        self.tell("Show a location or the network first, then print it.")
        return
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    from PySide6.QtGui import QPageLayout
    printer.setPageOrientation(QPageLayout.Orientation.Landscape)      # (as the PDF is)
    dialog = QPrintDialog(printer, self)
    chosen = dialog.exec()
    dialog.deleteLater()                       # (each print leaves no hidden dialog behind)
    if chosen:
        image = self.picture()
        if image.isNull():
            self.tell("The map could not be drawn to print it. Try again in a moment.")
            return
        painter = QPainter(printer)
        if not painter.isActive():                     # (the printer could not start: said, not passed over)
            self.tell("The map could not be printed. Check the printer, then try again.")
            return
        self._paint_page(painter, image)
        painter.end()


def _graphics_failed(self: MapPage, _error, message: str) -> None:
    """Direct3D 11 could not draw the map (a broken driver, or no GPU): the map is drawn by Qt's software renderer
    from the next start, said once, and the cause kept in the error log."""
    from rstools import errorlog
    errorlog.write(f"Track map: the graphics card could not draw the map ({message}); Qt's software renderer is "
                   "used from the next start.")
    if software_renderer(True):
        self.tell("The graphics card could not draw the map, so it will be drawn without it from the next start "
                  "(a little slower). The cause is in the error log.")
