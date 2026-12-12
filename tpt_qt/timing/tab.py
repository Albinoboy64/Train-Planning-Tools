"""The Timing Tools page: its header (with the task), the input card (two files to compare, the Section 4 check's
files, the associations check's, the TOVR sheet's or the days to merge) beside the output card, and the action bar
at its foot.
Every rule is the shared one (rstools.timetable.choices) and every run calls the same engines as the command line
(engine.run, section4.run_check, associations.engine.run, tovr.run, daymerge.run), so the files it makes are the
same.

Its choices are kept in timetable.json in the settings folder."""
from __future__ import annotations

import os
import time
from functools import partial
from typing import Any, Dict, List, Optional, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QGridLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QVBoxLayout, QWidget)

from rstools import run_texts
from rstools.fsutil import split_paths
from rstools.naming import file_label, first_lower, plural
from rstools.timetable import choices
from tpt_qt import APP_TITLE, workers
from tpt_qt.widgets import ActionBar, card as _card, note as _small, open_when_done_tick, page_header
from tpt_qt.widgets import FileBox, LogView, Pills, RunBar, TaskBox, TwoColumns, folder_ready, start_folder
from tpt_qt.widgets import StatusLine, recent_present, remote

TITLE = f"{APP_TITLE} - Timing Tools"

ABOUT = ("Check GTR timetables against Network Rail, train prints and Attune train lists; run the Section 4 "
         "and associations checks; make TOVR sheets from Attune's changes reports; and find day-only trains and "
         "diagrams that could be merged.")

def _filters(types) -> str:
    return ";;".join(f"{name} ({patterns})" for name, patterns in types)




class TimingTab(QWidget):
    def __init__(self, window) -> None:
        super().__init__()
        self.window_ = window
        self.setAccessibleName("Timing Tools")
        self.running = False
        self.outputs: List[str] = []
        self._mode = "timetables"
        self._last_cmp = "timetables"
        self._last_dir = ""
        self._started = 0.0
        self._quiet = True
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {
            "prog": self._progress, "log": self.log_line, "dropped": self._pdfs_read, "listed": self._take_found,
            "done": self._done,
            "s4done": self._s4_done, "asdone": self._as_done, "tvdone": self._tv_done, "dmdone": self._dm_done,
            "rndone": self._rn_done,
            "stopped": self._stopped,
            "error": self._failed}, self)
        self._build()
        self._apply(self._load_settings())
        self._quiet = False
        self._mode_changed()

    # ================================================================================================ layout
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.task_box = TaskBox(choices.TASK_GROUPS)
        self.task_box.activated.connect(lambda _i: self._task_picked())
        outer.addWidget(page_header("Timing Tools", ABOUT, self.task_box, self))
        self.page_scroll = TwoColumns(self)
        outer.addWidget(self.page_scroll, 1)
        left, right = self.page_scroll.left, self.page_scroll.right
        self._build_compare(left)
        self._build_section4(left)
        self._build_associations(left)
        self._build_tovr(left)
        self._build_daymerge(left)
        self._build_running(left)
        left.addStretch(1)
        self._build_output(right)
        right.addStretch(1)
        outer.addWidget(self._build_run())

    def _build_compare(self, left: QVBoxLayout) -> None:
        self.cmp_card = _card("Input")
        grid = QGridLayout(self.cmp_card)
        self.cmp_labels: Dict[str, QLabel] = {}
        self.cmp_boxes: Dict[str, FileBox] = {}
        self.cmp_clears: Dict[str, QPushButton] = {}
        for r, key in enumerate(("a", "b")):
            side = r
            label = QLabel("")
            box = FileBox(key, self._recent(f"tt_{key}"), partial(self._choose_side, side=side))
            box.changed.connect(lambda _t: self._update_name_hint())
            box.dropped.connect(lambda paths, k=key: self.take_files(paths, k))
            clear = QPushButton("Clear")
            clear.setAccessibleName(f"Clear the {'first' if key == 'a' else 'second'} box")
            clear.clicked.connect(lambda _c=False, b=box: b.set_text(""))
            grid.addWidget(label, r, 0)
            grid.addWidget(box, r, 1)
            grid.addWidget(clear, r, 2)
            self.cmp_labels[key], self.cmp_boxes[key], self.cmp_clears[key] = label, box, clear
        self.swap = QPushButton("Swap the two files")
        self.swap.clicked.connect(self._swap)
        grid.addWidget(self.swap, 2, 1, Qt.AlignmentFlag.AlignLeft)
        self.pax = QCheckBox(choices.PAX_TEXT)
        self.pax.setToolTip(choices.PAX_TIP)
        grid.addWidget(self.pax, 3, 0, 1, 3)
        self.hl = QCheckBox(choices.HL_TEXT)
        self.hl.setToolTip(choices.HL_TIP)
        grid.addWidget(self.hl, 4, 0, 1, 3)
        grid.setColumnStretch(1, 1)
        left.addWidget(self.cmp_card)

    def _build_section4(self, left: QVBoxLayout) -> None:
        self.s4_card = _card("Input")
        grid = QGridLayout(self.s4_card)
        self.s4_boxes: Dict[str, FileBox] = {}
        for r, (key, text, btn_text) in enumerate(choices.S4_BOXES):
            multi = btn_text == "Add..."
            box = FileBox(text, self._recent(f"s4_{key}"), partial(self._choose_s4, key=key),
                          multi=multi)
            box.browse.setText(btn_text)
            box.changed.connect(lambda _t: self._update_name_hint())
            box.dropped.connect(lambda paths, k=key: self.take_files(paths, f"s4_{k}"))
            grid.addWidget(QLabel(text), r, 0)
            grid.addWidget(box, r, 1)
            if key in choices.S4_CLEARABLE:
                clear = QPushButton("Clear")
                clear.setAccessibleName(f"Clear {first_lower(text.rstrip(':'))}")
                clear.clicked.connect(lambda _c=False, b=box: b.set_text(""))
                grid.addWidget(clear, r, 2)
            self.s4_boxes[key] = box
        self.s4_boxes["pdf"].changed.connect(lambda _t: self.show_rule_set())
        self.rule_note = _small("")
        self.rule_note.setAccessibleName("Section 4 rules used")
        grid.addWidget(self.rule_note, len(choices.S4_BOXES), 0, 1, 3)
        grid.setColumnStretch(1, 1)
        left.addWidget(self.s4_card)

    def _build_associations(self, left: QVBoxLayout) -> None:
        self.as_card = _card("Input")
        grid = QGridLayout(self.as_card)
        self.as_boxes: Dict[str, FileBox] = {}
        for r, (key, text, _exts, ft) in enumerate(choices.ASSOC_BOXES):
            box = FileBox(text, self._recent(f"as_{key}"),
                          partial(self._choose_assoc, text=text, types=ft))
            box.changed.connect(lambda _t: self._update_name_hint())
            box.dropped.connect(lambda paths, k=key: self.take_files(paths, f"as_{k}"))
            grid.addWidget(QLabel(text), r, 0)
            grid.addWidget(box, r, 1)
            self.as_boxes[key] = box
        grid.addWidget(_small(choices.ASSOC_NOTE), len(choices.ASSOC_BOXES), 0, 1, 2)
        grid.setColumnStretch(1, 1)
        left.addWidget(self.as_card)

    def _build_tovr(self, left: QVBoxLayout) -> None:
        self.tv_card = _card("Input")
        grid = QGridLayout(self.tv_card)
        self.tv_boxes: Dict[str, FileBox] = {}
        for r, (key, text, _exts, ft) in enumerate(choices.TOVR_BOXES):
            box = FileBox(text, self._recent(f"tv_{key}"),
                          partial(self._choose_assoc, text=text, types=ft))
            box.changed.connect(lambda _t: self._update_name_hint())
            box.dropped.connect(lambda paths, k=key: self.take_files(paths, f"tv_{k}"))
            grid.addWidget(QLabel(text), r, 0)
            grid.addWidget(box, r, 1)
            if key in choices.TOVR_OPTIONAL:
                clear = QPushButton("Clear")
                clear.setAccessibleName("Clear the VPT" if key == "vpt" else "Clear the tracker")
                clear.clicked.connect(lambda _c=False, b=box: b.set_text(""))
                grid.addWidget(clear, r, 2)
            self.tv_boxes[key] = box
        n = len(choices.TOVR_BOXES)
        self.tv_other = QLineEdit()
        self.tv_other.setAccessibleName("Other information")
        self.tv_other.setPlaceholderText("e.g. TOVR 5 or Signaller request")
        self.tv_other.setToolTip(choices.TOVR_OTHER_TIP)
        grid.addWidget(QLabel(choices.TOVR_OTHER_TEXT), n, 0)
        grid.addWidget(self.tv_other, n, 1, 1, 2)
        self.tv_merge = QCheckBox(choices.TOVR_MERGE_TEXT)
        self.tv_merge.setToolTip(choices.TOVR_MERGE_TIP)
        grid.addWidget(self.tv_merge, n + 1, 0, 1, 3)
        grid.addWidget(_small(choices.TOVR_NOTE), n + 2, 0, 1, 3)
        grid.addWidget(_small(choices.TOVR_ABOUT), n + 3, 0, 1, 3)
        grid.setColumnStretch(1, 1)
        left.addWidget(self.tv_card)

    def _build_daymerge(self, left: QVBoxLayout) -> None:
        self.dm_card = _card("Input")
        grid = QGridLayout(self.dm_card)
        self.dm_boxes: Dict[str, FileBox] = {}
        for r, (key, text, _exts, ft) in enumerate(choices.DM_BOXES):
            box = FileBox(text, self._recent(f"dm_{key}"),
                          partial(self._choose_assoc, text=text, types=ft))
            box.changed.connect(lambda _t: self._update_name_hint())
            box.dropped.connect(lambda paths, k=key: self.take_files(paths, f"dm_{k}"))
            grid.addWidget(QLabel(text), r, 0)
            grid.addWidget(box, r, 1)
            if key == "vpt":
                clear = QPushButton("Clear")
                clear.setAccessibleName("Clear the VPT")
                clear.clicked.connect(lambda _c=False, b=box: b.set_text(""))
                grid.addWidget(clear, r, 2)
            self.dm_boxes[key] = box
        grid.addWidget(_small(choices.DM_NOTE), len(choices.DM_BOXES), 0, 1, 3)
        grid.setColumnStretch(1, 1)
        left.addWidget(self.dm_card)

    def _build_running(self, left: QVBoxLayout) -> None:
        """Check running against the plan: two stations, the booked departure times, the dates and the day type."""
        from PySide6.QtWidgets import QComboBox
        self.rn_card = _card("Input")
        grid = QGridLayout(self.rn_card)
        self.rn_boxes: Dict[str, QLineEdit] = {}

        def box(key: str, name: str, hint: str, width: int = 0) -> QLineEdit:
            b = QLineEdit()
            b.setAccessibleName(name)
            b.setPlaceholderText(hint)
            if width:
                b.setMaximumWidth(width)
            b.textChanged.connect(lambda _t: self._update_name_hint())
            self.rn_boxes[key] = b
            return b
        rows = (("From station:", ("rn_from", "From station", "e.g. BTN", 90), None),
                ("To station:", ("rn_to", "To station", "e.g. VIC", 90), None),
                ("Booked departures from:", ("rn_t1", "First departure time", "e.g. 0700", 90),
                 ("rn_t2", "Last departure time", "e.g. 1000", 90)),
                ("Dates from:", ("rn_d1", "First date", "DD/MM/YYYY", 120), ("rn_d2", "Last date", "DD/MM/YYYY", 120)))
        for r, (label, first, second) in enumerate(rows):
            grid.addWidget(QLabel(label), r, 0)
            grid.addWidget(box(*first), r, 1)
            if second:
                grid.addWidget(QLabel("to"), r, 2)
                grid.addWidget(box(*second), r, 3)
        for key in ("rn_from", "rn_to"):
            self.rn_boxes[key].setToolTip(choices.RUN_TIP)
            self.rn_boxes[key].setMaxLength(3)
        self.rn_days = QComboBox()
        self.rn_days.setAccessibleName("Days")
        for key, text in choices.RUN_DAYS:
            self.rn_days.addItem(text, key)
        grid.addWidget(QLabel("Days:"), len(rows), 0)
        grid.addWidget(self.rn_days, len(rows), 1, 1, 3)
        grid.addWidget(QLabel("Operators (optional):"), len(rows) + 1, 0)
        tocs = box("rn_tocs", "Operators", "All, or e.g. GX, SN")
        tocs.setToolTip("Darwin's two-letter operator codes: GTR's trains are GX (Gatwick Express and Brighton fast "
                        "trains), SN (Southern) and TL (Thameslink), for example.")
        grid.addWidget(tocs, len(rows) + 1, 1, 1, 3)
        grid.addWidget(_small(choices.RUN_NOTE), len(rows) + 2, 0, 1, 5)
        grid.setColumnStretch(4, 1)
        left.addWidget(self.rn_card)

    def _build_output(self, left: QVBoxLayout) -> None:
        self.out_card = _card("Output")
        grid = QGridLayout(self.out_card)
        grid.addWidget(QLabel("Save to folder:"), 0, 0)
        self.out_dir = QLineEdit()
        self.out_dir.setAccessibleName("Save to folder")
        self.out_dir.setPlaceholderText("Downloads")
        grid.addWidget(self.out_dir, 0, 1)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse_dir)
        grid.addWidget(browse, 0, 2)
        grid.addWidget(QLabel("Output name:"), 1, 0)
        self.out_name = QLineEdit()
        self.out_name.setAccessibleName("Output name")
        grid.addWidget(self.out_name, 1, 1, 1, 2)
        self.fmt_label = QLabel("Save as:")
        grid.addWidget(self.fmt_label, 2, 0)
        self.fmt = Pills(choices.FORMATS, exclusive=True, label="Save as")
        grid.addWidget(self.fmt, 2, 1, 1, 2)
        grid.setColumnStretch(1, 1)
        left.addWidget(self.out_card)

    def _build_run(self) -> ActionBar:
        """The action bar: run, Stop, progress, the status line, the open buttons and the run's details."""
        self.run_bar = RunBar(choices.MODE_TEXT["timetables"][1])
        self.run_bar.run.clicked.connect(self.run)
        self.run_bar.stop.clicked.connect(self.stop_run)
        self.run_bar.stop.setToolTip(choices.STOP_TIP)
        self.status = StatusLine(run_texts.READY)
        self.status.setAccessibleName("Status")
        self.log = LogView(self.window_.colours())
        self.open_out, self.open_dir = QPushButton("Open output"), QPushButton("Open folder")
        self.open_out.clicked.connect(lambda: self.window_.open_outputs(self.outputs, force=True, remember=False))
        self.open_dir.clicked.connect(lambda: self.window_.open_outputs([os.path.dirname(self.outputs[0])],
                                                                        force=True, remember=False))
        for b in (self.open_out, self.open_dir):
            b.setEnabled(False)
        self.open_when_done = open_when_done_tick(self.window_)
        self.action_bar = ActionBar(self.run_bar, self.status, self.log,
                                    [self.open_out, self.open_dir, self.open_when_done], self)
        return self.action_bar

    def _recent(self, kind: str):
        def get() -> List[str]:          # (network files are looked at on a helper thread: widgets.present_now)
            return recent_present(self.window_.opts.recent.get(kind, []), bool(self.window_.opts.recent_full_path))
        return get

    def _choose_side(self, parent: QWidget, side: int):
        cmp = choices.layout(self._mode, self._last_cmp).cmp
        if self._mode in choices.SPECIAL:
            self.set_mode(cmp)
        exts = choices.EXTS[cmp][side]
        title = choices.choose_title(cmp, side)
        start = start_folder(parent, self._last_dir)
        got: Any
        if choices.MULTI.get(cmp, (False, False))[side]:
            got = QFileDialog.getOpenFileNames(parent, title, start, _filters(choices.FILETYPES[exts]))[0]
        else:
            got = QFileDialog.getOpenFileName(parent, title, start, _filters(choices.FILETYPES[exts]))[0]
        first = got[0] if isinstance(got, list) and got else got if isinstance(got, str) else ""
        if first:
            self._last_dir = os.path.dirname(first)
        return got

    def _choose_assoc(self, parent: QWidget, text: str, types) -> str:
        got = QFileDialog.getOpenFileName(parent, "Choose the " + file_label(text),
                                          start_folder(parent, self._last_dir), _filters(types))[0]
        if got:
            self._last_dir = os.path.dirname(got)
        return got

    def _choose_s4(self, parent: QWidget, key: str):
        from rstools.dropping import filetypes
        start = start_folder(parent, self._last_dir)
        if key == "xml":
            got: Any = QFileDialog.getOpenFileName(parent, "Choose the Attune XML", start,
                                                   "Attune diagram XML (*.xml);;All files (*.*)")[0]
        elif key == "others":
            got = QFileDialog.getOpenFileNames(parent, "Choose other operators' VPTs or F3 prints", start,
                                               _filters(filetypes(("Attune VPT export", ".vpt"),
                                                                  ("Attune F3 print", ".pdf", ".docx", ".docm"))))[0]
        elif key == "vpt":
            got = QFileDialog.getOpenFileName(parent, "Choose the GTR VPT", start,
                                              _filters(filetypes(("Attune VPT export", ".vpt"))))[0]
        else:
            got = QFileDialog.getOpenFileNames(parent, "Choose the Section 4 PDFs", start,
                                               "PDF (*.pdf);;All files (*.*)")[0]
        first = got[0] if isinstance(got, list) and got else got if isinstance(got, str) else ""
        if first:
            self._last_dir = os.path.dirname(first)
            self.set_mode(choices.S4)
        return got

    # ================================================================================================ state
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        if mode in choices.MODES_ALL and mode != self._mode:
            self._mode = mode
            self._mode_changed()

    def _state(self) -> Dict[str, Any]:
        return {"mode": self._mode, "a": self.cmp_boxes["a"].text(), "b": self.cmp_boxes["b"].text(),
                **{f"s4_{k}": b.text() for k, b in self.s4_boxes.items()},
                **{f"as_{k}": b.text() for k, b in self.as_boxes.items()},
                **{f"tv_{k}": b.text() for k, b in self.tv_boxes.items()}, "tv_merge": self.tv_merge.isChecked(),
                "tv_other": self.tv_other.text(),
                **{f"dm_{k}": b.text() for k, b in self.dm_boxes.items()},
                "fmt": self.fmt.value() or "xlsx", "output_dir": self.out_dir.text(),
                "output_name": self.out_name.text(), "last_dir": self._last_dir,
                "passenger_only": self.pax.isChecked(), "highlight_pdfs": self.hl.isChecked(),
                **{k: b.text() for k, b in self.rn_boxes.items()},
                "rn_days": self.rn_days.currentData() or "WEEKDAY"}

    def _apply(self, st: Dict[str, Any]) -> None:
        quiet, self._quiet = self._quiet, True
        try:
            self._mode = st["mode"]
            if self._mode not in choices.SPECIAL:
                self._last_cmp = self._mode
            self.cmp_boxes["a"].set_text(st["a"])
            self.cmp_boxes["b"].set_text(st["b"])
            for k, b in self.s4_boxes.items():
                b.set_text(st[f"s4_{k}"])
            for k, b in self.as_boxes.items():
                b.set_text(st[f"as_{k}"])
            for k, b in self.tv_boxes.items():
                b.set_text(st.get(f"tv_{k}", ""))
            self.tv_merge.setChecked(bool(st.get("tv_merge")))
            self.tv_other.setText(st.get("tv_other", ""))
            for k, b in self.dm_boxes.items():
                b.set_text(st.get(f"dm_{k}", ""))
            self.fmt.set_chosen([st["fmt"]])
            self.out_dir.setText(st["output_dir"])
            self.out_name.setText(st["output_name"])
            self._last_dir = st["last_dir"]
            self.pax.setChecked(bool(st["passenger_only"]))
            self.hl.setChecked(bool(st["highlight_pdfs"]))
            for k, line in self.rn_boxes.items():
                line.setText(st.get(k, ""))
            self.rn_days.setCurrentIndex(max(0, self.rn_days.findData(st.get("rn_days", "WEEKDAY"))))
        finally:
            self._quiet = quiet

    def _load_settings(self) -> Dict[str, Any]:
        """timetable.json (the defaults when there is none or it cannot be read)."""
        for path in (choices.settings_path(),):
            try:
                from rstools.fsutil import read_json
                return choices.from_settings(read_json(path, "SETTINGS_MAX_BYTES"))
            except (OSError, ValueError, TypeError, AttributeError):
                continue
        return choices.defaults()

    def save_settings(self) -> None:
        from rstools.fsutil import write_json
        write_json(choices.settings_path(), choices.settings_of(self._state()))

    def get_state(self) -> dict:
        return choices.saved_state(self._state())

    def set_state(self, s: dict) -> None:
        self._apply(choices.from_saved(s, self._state()))
        self._mode_changed()

    @staticmethod
    def files_in_state(s: dict) -> List[str]:
        return choices.files_in_state(s)

    def clear_inputs(self) -> None:
        self._apply(choices.cleared(self._state()))
        self._mode_changed()
        self.save_settings()

    # ================================================================================================ the task
    def _task_picked(self) -> None:
        self.action_bar.result.hide()             # (the last run's result is another task's)
        mode = self.task_box.mode()
        if mode:
            self.set_mode(mode)
        self.task_box.show_mode(self._mode)

    def _mode_changed(self) -> None:
        if self._quiet:
            return
        look = choices.layout(self._mode, self._last_cmp)
        self.cmp_card.setVisible(look.section == "compare")
        self.s4_card.setVisible(look.section == "s4")
        self.as_card.setVisible(look.section == "assoc")
        self.tv_card.setVisible(look.section == "tovr")
        self.dm_card.setVisible(look.section == "daymerge")
        self.rn_card.setVisible(look.section == "running")
        self.fmt_label.setVisible(look.formats)
        self.fmt.setVisible(look.formats)
        if self._mode not in choices.SPECIAL:
            self._last_cmp = self._mode
        for side, key in enumerate(("a", "b")):
            box = self.cmp_boxes[key]
            self.cmp_labels[key].setText(look.labels[side])
            box.set_label(look.labels[side])
            many = look.multi[side]
            box.multi = many
            box.browse.setText("Add..." if many else "Browse...")
            box.edit.setPlaceholderText("Drop files here" if many else "Drop a file here")
            self.cmp_clears[key].setVisible(many)
            if box.text() and not choices.fits(look.cmp, side, box.text()):
                box.set_text("")
        self.pax.setVisible(look.pax)
        self.swap.setVisible(look.swap)
        self.hl.setVisible(look.highlight)
        self.run_bar.set_run_text(look.run_text)
        self.task_box.show_mode(self._mode)
        if not self.running:
            self.status.setText(run_texts.READY)
        self.show_rule_set()
        self._update_name_hint()

    def show_rule_set(self) -> None:
        self.rule_note.setText(choices.rule_set_text(self.s4_boxes["pdf"].text()))

    def _update_name_hint(self) -> None:
        if self._quiet:
            return
        st = self._state()
        self.out_name.setPlaceholderText(choices.name_hint(self._mode, st["a"], st["b"], st["s4_xml"], st["as_xml"],
                                                           st))

    def _swap(self) -> None:
        a, b = self.cmp_boxes["a"].text(), self.cmp_boxes["b"].text()
        self.cmp_boxes["a"].set_text(b)
        self.cmp_boxes["b"].set_text(a)

    def _browse_dir(self) -> None:
        from rstools.fsutil import output_folder
        path = QFileDialog.getExistingDirectory(self, "Choose the output folder", output_folder(self.out_dir.text()))
        if path:
            self.out_dir.setText(os.path.normpath(path))

    # ================================================================================================ drops
    def take_files(self, paths: Sequence[str], target=None) -> None:
        """Files dropped on a box (`target`: 'a', 'b', 's4_pdf'...) or anywhere on the tab: where the shared rules say
        (choices.drop_route; PDFs are read first, off the window's thread, to tell Section 4 ones from prints)."""
        if self.running:
            self.window_.statusBar().showMessage("Files can be dropped once the run has finished.")
            return
        from rstools.dropping import expand_folders
        key = target if isinstance(target, str) else None
        if any(remote(p) for p in paths):
            # from a network drive: a folder is listed (and each file looked at) on a helper thread, as a server
            # that is slow to answer would hold the window up
            q, dropped = self.q, list(paths)
            workers.start(lambda: q.put(("listed", [os.path.normpath(p) for p in expand_folders(dropped)], key)))
            return
        self._take_found([os.path.normpath(p) for p in expand_folders(list(paths))], key)

    def _take_found(self, found: List[str], key: Optional[str]) -> None:
        """Dropped files, folders opened (take_files): placed where the shared rules say."""
        if self.running:
            self.window_.statusBar().showMessage("Files can be dropped once the run has finished.")
            return
        route = choices.drop_route(found, self._mode, bool(key and key.startswith("s4_")))
        if route == "tovr":
            self._place_tovr(found)
        elif route == "daymerge":
            self._place_daymerge(found)
        elif route == "assoc":
            self._place_associations(found)
        elif route == "s4":
            self._place_section4(found, key[3:] if key and key.startswith("s4_") else "")
        elif route == "pdfs":
            q = self.q
            workers.start(lambda: q.put(("dropped", found, key, choices.all_section4(found))))
        else:
            self._place_files(found, key)

    def _pdfs_read(self, paths: List[str], key: Optional[str], s4: bool) -> None:
        if s4 and self._mode != "s4docs":
            self._place_section4(paths)
        else:
            self._place_files(paths, key if key in ("a", "b") else None)

    def _place_section4(self, paths: Sequence[str], key: str = "") -> None:
        placed = choices.place_section4(paths, {k: b.text() for k, b in self.s4_boxes.items()}, key)
        if placed.warning:
            QMessageBox.warning(self, TITLE, placed.warning)
            return
        self.set_mode(choices.S4)
        for k, text in placed.files.items():
            self.s4_boxes[k].set_text(text)

    def _place_associations(self, paths: Sequence[str]) -> None:
        placed = choices.place_associations(paths)
        if placed.warning:
            QMessageBox.warning(self, TITLE, placed.warning)
            return
        for k, text in placed.files.items():
            self.as_boxes[k].set_text(text)
        self.set_mode(choices.ASSOC)

    def _place_tovr(self, paths: Sequence[str]) -> None:
        placed = choices.place_tovr(paths)
        if placed.warning:
            QMessageBox.warning(self, TITLE, placed.warning)
            return
        for k, text in placed.files.items():
            self.tv_boxes[k].set_text(text)
        self.set_mode(choices.TOVR)

    def _place_daymerge(self, paths: Sequence[str]) -> None:
        placed = choices.place_daymerge(paths)
        if placed.warning:
            QMessageBox.warning(self, TITLE, placed.warning)
            return
        for k, text in placed.files.items():
            self.dm_boxes[k].set_text(text)
        self.set_mode(choices.DAYMERGE)

    def _place_files(self, paths: Sequence[str], key: Optional[str]) -> None:
        if self._mode in choices.SPECIAL:
            self.set_mode(self._last_cmp)
        placed = choices.place_files(paths, self._mode, {k: b.text() for k, b in self.cmp_boxes.items()}, key)
        if placed.warning:
            QMessageBox.warning(self, TITLE, placed.warning)
            return
        self.set_mode(placed.mode)
        for k, text in placed.files.items():
            self.cmp_boxes[k].set_text(text)
        if placed.status:
            self.status.setText(placed.status)

    # ================================================================================================ the run
    def run(self) -> None:
        if self.running:
            return
        state = self._state()
        mode = state["mode"]
        if mode == choices.S4:
            xml, pdfs, vpt, others = choices.section4_inputs(state)
            problem = choices.check_section4(xml, pdfs, vpt, others)
        elif mode == choices.ASSOC:
            files = choices.associations_inputs(state)
            problem = choices.check_associations(files)
        elif mode == choices.TOVR:
            files = choices.tovr_inputs(state)
            problem = choices.check_tovr(files)
        elif mode == choices.DAYMERGE:
            files = choices.daymerge_inputs(state)
            problem = choices.check_daymerge(files)
        elif mode == choices.RUNNING:
            from rstools.livefeed import account
            key = account.hsp_key()
            problem = choices.check_running(state, bool(key))
        else:
            problem = choices.check_compare(mode, state["a"], state["b"])
        if problem:
            QMessageBox.warning(self, TITLE, problem)
            return
        if not folder_ready(self, TITLE, state["output_dir"].strip().strip('"')):
            return
        from rstools.fsutil import output_folder
        from rstools.naming import output_stem
        out_dir, name, fmt = output_folder(state["output_dir"]), output_stem(state["output_name"]), state["fmt"]
        q = self.q
        if mode == choices.S4:
            self.window_.add_recent("s4_xml", xml)
            if pdfs:
                self.window_.add_recent("s4_pdf", pdfs[0])

            def work() -> None:
                from rstools.timetable.section4 import run_check
                try:
                    path, res, st, start = run_check(xml, pdfs, out_dir, name, fmt, vpt=vpt, others=others,
                                                     progress=lambda f, m: q.put(("prog", f, m)),
                                                     log=lambda m: q.put(("log", m, None)))
                    lines, summary, nwarn = choices.section4_summary(res, st)
                    q.put(("s4done", path, lines, summary, nwarn, start))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc, readers=False)))
        elif mode == choices.RUNNING:
            query = choices.running_inputs(state)

            def work() -> None:
                from rstools.livefeed.hsp import HspError
                from rstools.livefeed.running import run as run_running
                try:
                    path, summary, warning = run_running(key, query["frm"], query["to"], query["t1"], query["t2"],
                                                         query["d1"], query["d2"], query["days"], out_dir, name,
                                                         query["tocs"], progress=lambda f, m: q.put(("prog", f, m)),
                                                         log=lambda m: q.put(("log", m, None)),
                                                         stop=lambda: q.stopping)
                    q.put(("rndone", path, summary, warning))
                except HspError as exc:
                    q.put(("stopped",) if q.stopping else ("error", str(exc)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.TOVR:
            for key, p in files.items():
                if p:
                    self.window_.add_recent(f"tv_{key}", p)
            merge, other = bool(state["tv_merge"]), state["tv_other"]

            def work() -> None:
                from rstools.timetable.tovr import run as run_tovr
                try:
                    res = run_tovr(files["report"], files["vpt"], out_dir, name,
                                   log=lambda m: q.put(("log", m, "warn" if m.startswith("WARNING") else None)),
                                   progress=lambda f, m: q.put(("prog", f, m)), tracker=files["tracker"],
                                   merge=merge, other=other)
                    q.put(("tvdone", res.path, res.summary,
                           len(res.warnings) + sum(c.startswith("No entry") for c in res.checked)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.DAYMERGE:
            for key, p in files.items():
                if p:
                    self.window_.add_recent(f"dm_{key}", p)

            def work() -> None:
                from rstools.timetable.daymerge import run as run_daymerge
                try:
                    res = run_daymerge(files["xml"], files["vpt"], out_dir, name,
                                       log=lambda m: q.put(("log", m, None)),
                                       progress=lambda f, m: q.put(("prog", f, m)))
                    q.put(("dmdone", res.path, res.summary))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        elif mode == choices.ASSOC:
            for key, p in files.items():
                self.window_.add_recent(f"as_{key}", p)

            def work() -> None:
                from rstools.associations.engine import run as run_assoc
                try:
                    res = run_assoc(files["base"], files["xml"], files["vpt"], out_dir, name,
                                    log=lambda m: q.put(("log", m, None)),
                                    progress=lambda f, m: q.put(("prog", f, m)))
                    q.put(("asdone", res.path, res.summary, choices.associations_issues(res)))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        else:
            first, second = choices.unique(split_paths(state["a"])), choices.unique(split_paths(state["b"]))
            for key, side in (("a", first), ("b", second)):
                self.window_.add_recent(f"tt_{key}", *side[:1])
            pax = mode == "prints" and state["passenger_only"]
            hl = mode in ("s4docs", "tprs") and state["highlight_pdfs"]

            def work() -> None:
                from rstools.timetable.engine import run as run_compare
                try:
                    res = run_compare(mode, first, second, out_dir, name, fmt,
                                      progress=lambda f, m: q.put(("prog", f, m)),
                                      log=lambda m: q.put(("log", m, "warn" if m.startswith("WARNING") else None)),
                                      passenger_only=pax, highlight_pdfs=hl)
                    q.put(("done", res))
                except Exception as exc:          # noqa: BLE001 - shown (choices.readable_error)
                    q.put(("error", choices.readable_error(exc)))
        self.save_settings()
        self.window_.save_app_settings()
        self._begin()
        workers.start(work)

    def _begin(self) -> None:
        self.running = True
        self.outputs = []
        for b in (self.open_out, self.open_dir):
            b.setEnabled(False)
        self.run_bar.run.setEnabled(False)
        self.task_box.setEnabled(False)                 # (no task change while a run goes)
        self.run_bar.stop.setEnabled(True)
        self.run_bar.bar.setValue(0)
        self.log.clear()
        self.q.reset()
        self._started = time.monotonic()
        self.status.setText("Working...")
        self.window_.host.running(True)
        self.window_.host.progress(0.0)

    def _progress(self, fraction, message: str = "") -> None:
        f = min(max(float(fraction or 0.0), 0.0), 1.0)
        self.run_bar.bar.setValue(round(f * 1000))
        self.window_.host.progress(f)
        if message:
            self.status.setText(message)

    def log_line(self, msg: str, tag: Optional[str] = None) -> None:
        self.log.add(msg, tag)

    def stop_run(self) -> None:
        if self.running and not self.q.stopping:
            self.q.stop()
            self.run_bar.stop.setEnabled(False)
            self.status.setText("Stopping...")

    def _finish(self, how: str) -> None:
        self.running = False
        self.run_bar.run.setEnabled(True)
        self.task_box.setEnabled(True)                 # (no task change while a run goes)
        self.run_bar.stop.setEnabled(False)
        if how == "done":
            self.run_bar.bar.setValue(1000)
        self.window_.host.running(False)
        self.window_.host.clear(keep_failed=how == "failed")
        self.status.setText({"done": run_texts.took(time.monotonic() - self._started), "stopped": run_texts.STOPPED,
                             "failed": run_texts.FAILED}[how])

    def _finished(self, outputs: List[str], summary: str, title: str, note: str = "") -> None:
        self.outputs = outputs
        self.open_out.setEnabled(bool(outputs))
        self.open_dir.setEnabled(bool(outputs))
        self.window_.open_outputs(outputs)
        self.window_.notify_done(title, summary)
        self.action_bar.result.say(summary, "\n".join(outputs[:1]) + note, bool(note))

    def _done(self, res) -> None:
        from rstools.fsutil import excel_warning
        self._finish("done")
        for line in res.lines:
            self.log_line(line)
        summary = res.summary or choices.compare_summary(res.differences)
        self.log_line(summary, "ok")
        self.log_line(f"Saved: {res.path}", "ok")
        note = f"\n\n{plural(len(res.warnings), 'warning')} - see the log." if res.warnings else ""
        long_warn = excel_warning([res.path])
        if long_warn:
            self.log_line("WARNING: " + long_warn, "warn")
            note += f"\n\n{long_warn}"
        self._finished([res.path] + list(res.extra), summary, "Timing Tools finished", note)

    def _s4_done(self, path: str, lines: List[str], summary: str, nwarn: int, start) -> None:
        self._finish("done")
        for line in lines:
            self.log_line(line, "warn" if line.startswith("WARNING") else None)
        self.log_line(summary, "ok")
        self.log_line(f"Saved: {path}", "ok")
        self._finished([path], summary, "Section 4 check finished",
                       f"\n\n{plural(nwarn, 'warning')} - see the log." if nwarn else "")
        self.window_.rules_reminder(start)

    def _as_done(self, path: str, summary: str, _issues: int) -> None:
        self._finish("done")
        self.log_line(summary, "ok")              # (the check's own log already said where it saved)
        self._finished([path], summary, "Associations check finished")

    def _tv_done(self, path: str, summary: str, nwarn: int) -> None:
        self._finish("done")
        self.log_line(summary, "ok")              # (the run's own log already said where it saved)
        self._finished([path], summary, "Changes saved",
                       f"\n\n{plural(nwarn, 'warning')} - see the log." if nwarn else "")

    def _dm_done(self, path: str, summary: str) -> None:
        self._finish("done")
        self.log_line(summary, "ok")              # (the run's own log already said where it saved)
        self._finished([path], summary, "Days to merge check finished")

    def _rn_done(self, path: str, summary: str, warning: str = "") -> None:
        self._finish("done")
        self.log_line(summary, "ok")
        if warning:
            self.log_line("WARNING: " + warning, "warn")
        self.log_line("Saved: " + path)
        self._finished([path], summary, "Running check finished", f"\n\n{warning}" if warning else "")

    def _stopped(self, saved: Sequence[str] = ()) -> None:
        self._finish("stopped")
        if saved:                                 # (the stop came after the run had saved these)
            self.status.setText(run_texts.stopped(saved))
            for path in saved:
                self.log_line("Saved before the stop: " + path, "warn")
        else:
            self.log_line("Stopped: nothing was saved.", "warn")

    def _failed(self, text: str) -> None:
        self._finish("failed")
        self.log_line("ERROR: " + text, "error")
        self.window_.notify_done("Timing Tools failed", (text.splitlines() or ["Failed"])[0], False)
        if self.window_.isActiveWindow():
            QMessageBox.warning(self, TITLE, text)

    def close_page(self) -> None:
        if self.running:
            self.q.stop()
        self.save_settings()
