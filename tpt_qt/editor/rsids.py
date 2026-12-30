"""The Timetable editor's Fill in RSIDs... window: the earlier timetable whose numbers are kept."""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QLabel, QWidget

from rstools.filetypes import dialog_filter, exts
from tpt_qt import APP_TITLE
from tpt_qt.widgets import FileBox, Form, dialog_buttons, dialog_layout, fit_window, open_files

INTRO = ("Gives each GTR passenger train its RSID by the rules the RSID check uses. A train found in the earlier "
         "timetable keeps its number from there; one already in the file stays unless the earlier timetable has "
         "another. The rest get a free number in their service group's range, the same one for all of a train's days "
         "and dates (on Sundays, the matching number where the group has a Sunday range). Choose the earlier "
         "timetable if you can: without it most numbers are new and a range can run out. Undo takes them all out "
         "again.")


class RsidDialog(QDialog):
    def __init__(self, page: QWidget, window) -> None:
        super().__init__(page)
        self.setWindowTitle(f"{APP_TITLE} - Fill in RSIDs")
        lay = dialog_layout(self)
        text = QLabel(INTRO)
        text.setWordWrap(True)
        lay.addWidget(text)
        top = QWidget()
        form = Form(top)
        kinds = ("vpt", "train_list")
        self.earlier = FileBox("Earlier timetable", lambda: window.recent_files("rs_earlier", exts(*kinds)),
                               open_files("Choose the earlier timetable's VPT or RSID list", dialog_filter(*kinds)))
        form.add_row("Earlier timetable", self.earlier, optional=True)
        lay.addWidget(top)
        lay.addWidget(dialog_buttons(self, "Fill in the RSIDs"))
        fit_window(self, width=620)
