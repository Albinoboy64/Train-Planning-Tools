"""The Timetables page (stage 11 of the plan to 5.0, Q-022 as drawn): a period's files chosen once as a timetable
set, its date split parts worked out once (named and coloured here, as every tool then shows them), its last check,
and Check everything for this timetable. The sets, parts and checks are rstools.ttset's and rstools.checkall's;
this is only their window."""
from __future__ import annotations

import os
from functools import partial
from typing import Dict, List, Optional, Sequence, cast

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QInputDialog, QListWidget, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from rstools import run_texts, ttset
from rstools.filetypes import dialog_filter, exts
from tpt_qt import APP_TITLE, ttline, workers
from tpt_qt.runpage import RUN_GOING, RunPage
from tpt_qt.widgets import (ActionBar, FileBox, Form, LabelColumn, LogView, OpenButton, RunBar, StatusLine,
                            TwoColumns, card, fit_table, note, open_actions, open_many, page_header, set_enabled,
                            set_warn, sure, typing_in)

ABOUT = ("Choose a period's files once. Every tool fills its boxes from the set chosen at the top of its page; a box "
         "you change applies to that run only.")
RUN_TEXT = "Check everything for this timetable"         # (all ticked: checkall.run_words)
OFF_TIPS = {"rsids": "Off until you tick it: most trains have no RSID before the December 2027 timetable.",
            "crew-prints": "Off until you tick it: a timetable's crew prints are finished only after its trains."}
NO_EARLIER = "None"
NOT_CHECKED = "Not checked yet."
NO_SET = "Make a timetable set first: New timetable set..."
START = ("Keep a period's files together, and every tool fills its boxes from them.\n"
         "1. Press New timetable set... and give it a name (May 27 Proof 1).\n"
         "2. Add its files: the Attune XML is enough to start with.\n"
         "3. Run the ticked checks, or go to a tool: the set's files are in its boxes.\n"
         "You can also use any tool without a set, by choosing its files on its own page.")
PARTS_NOTE = ("Worked out once when the XML was added. Rename or recolour a part here and every tool uses the new "
              "name.")
NO_CHECKS = "Tick at least one check."
SET_LOCKED = "A run is in progress. Stop it, or let it finish, to choose another set."
PARTS_MOST = 8              # rows of the parts table shown at once (more scroll)


def _lay(box) -> QVBoxLayout:
    """A card's own column (widgets.card(..., 'v'))."""
    return cast(QVBoxLayout, box.layout())


def _paths(text: str) -> List[str]:
    from rstools.fsutil import split_paths
    return [p for p in split_paths(text) if p.strip()]


class TimetablesPage(RunPage, QWidget):
    LOCKED_WHY = SET_LOCKED

    def __init__(self, window) -> None:
        super().__init__()
        self.window_ = window
        self.setAccessibleName("Timetables")
        self.running = False
        self._title = "Check everything"           # what the run is called in its result (checkall.run_title)
        self._shown_set = ""                       # the set on show (its last result is forgotten with it)
        self._showing = False                  # the boxes being filled from a set (not the planner's change)
        self.sets, self.parts = ttset.load()
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {
            "parts": self._parts_in, "prog": self._progress, "log": self.log_line, "checked": self._checked,
            "stopped": self._stopped, "error": self._failed}, self)
        self._build()
        self._fill_list()

    # ------------------------------------------------------------------------------------------------ layout
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(page_header("Timetables", ABOUT, None, self))
        cols = TwoColumns(self)
        outer.addWidget(cols, 1)
        self.labels = LabelColumn()
        self.start_card = card("Start here", "v")        # (until the first set is made)
        _lay(self.start_card).addWidget(note(START))
        self.start_button = QPushButton("New timetable set...")
        self.start_button.setAccessibleName("Make the first timetable set")
        self.start_button.clicked.connect(self.new_set)
        _lay(self.start_card).addWidget(self.start_button, 0, Qt.AlignmentFlag.AlignLeft)
        cols.left.addWidget(self.start_card)
        self.sets_card = sets = card("Timetable sets", "v")
        self.list = QListWidget()
        self.list.setAccessibleName("Timetable sets")
        self.list.currentRowChanged.connect(lambda _r: self._show_set())
        _lay(sets).addWidget(self.list)
        row = QHBoxLayout()
        self.new_button = QPushButton("New timetable set...")
        self.new_button.clicked.connect(self.new_set)
        self.rename_button = QPushButton("Rename...")
        self.rename_button.clicked.connect(self.rename_set)
        self.remove_button = QPushButton("Remove...")
        self.remove_button.setToolTip("Forget the set. Its files are left where they are.")
        self.remove_button.clicked.connect(self.remove_set)
        for b in (self.new_button, self.rename_button, self.remove_button):
            row.addWidget(b)
        row.addStretch(1)
        _lay(sets).addLayout(row)
        cols.left.addWidget(sets)
        from rstools import checkall
        checks = card("Checks", "v")
        ticks = QGridLayout()
        self.ticks: Dict[str, QCheckBox] = {}
        for i, c in enumerate(checkall.CHECKS):
            tick = QCheckBox(c.name)
            tick.toggled.connect(lambda _on: self._ticked())
            ticks.addWidget(tick, i // 2, i % 2)
            if c.key in checkall.OFF:
                tick.setToolTip(OFF_TIPS[c.key])
            self.ticks[c.key] = tick
        _lay(checks).addLayout(ticks)
        self.needs = note("")
        self.needs.setAccessibleName("Files the checks need")
        _lay(checks).addWidget(self.needs)
        self.checks_card = checks
        cols.left.addWidget(checks)
        cols.left.addStretch(1)
        self.files_card = card("Files")
        form = self.form = Form(self.files_card, self.labels)
        self.boxes: Dict[str, FileBox] = {}
        for key, label in ttset.FILES:
            box = FileBox(label, partial(self._recent, key),
                          open_many(f"Choose the {label.lower()}", dialog_filter(*ttset.KINDS[key])), multi=True)
            box.changed.connect(partial(self._edited, key))
            box.edit.editingFinished.connect(partial(self._edited, key, None, True))
            box.dropped.connect(partial(self._dropped, key))
            form.add_row(label, box, key=key)                   # ('(optional)' after it: _show_needs)
            self.boxes[key] = box
        self.earlier = QComboBox()
        self.earlier.setAccessibleName("Earlier timetable")
        self.earlier.setToolTip("The set this one is compared with: the change summary and crew changes in Check "
                                "everything, and Compare with... on a train's menu.")
        self.earlier.activated.connect(lambda _i: self._earlier_picked())
        form.add_row("Earlier timetable", self.earlier, key="earlier")
        cols.right.addWidget(self.files_card)
        parts = card("Date split parts", "v")
        self.parts_table = QTableWidget(0, 3)
        self.parts_table.setHorizontalHeaderLabels(["Part", "Dates", "Likely cause"])
        self.parts_table.setAccessibleName("Date split parts")
        self.parts_table.verticalHeader().hide()
        self.parts_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        _lay(parts).addWidget(self.parts_table)
        self.parts_note = note(PARTS_NOTE)
        _lay(parts).addWidget(self.parts_note)
        self.name_parts = QPushButton("Name the date splits...")
        self.name_parts.clicked.connect(self.name_and_colour)
        _lay(parts).addWidget(self.name_parts, 0, Qt.AlignmentFlag.AlignLeft)
        cols.right.addWidget(parts)
        last = card("Last check", "v")
        self.last = note(NOT_CHECKED)
        _lay(last).addWidget(self.last)
        self.open_checklist = QPushButton("Open checklist")
        self.open_checklist.clicked.connect(self._open_checklist)
        _lay(last).addWidget(self.open_checklist, 0, Qt.AlignmentFlag.AlignLeft)
        cols.right.addWidget(last)
        cols.right.addStretch(1)
        self.run_bar = RunBar(RUN_TEXT)
        self.run_bar.run.clicked.connect(self.run)
        self.run_bar.stop.clicked.connect(self.stop_run)
        self.status = StatusLine(run_texts.READY)
        self.status.setAccessibleName("Status")
        self.log = LogView(self.window_.colours())
        self.open_button = OpenButton(self.window_)
        self.action_bar = ActionBar(self.run_bar, self.status, self.log, [self.open_button], self)
        self.task_box = self.list                       # (RunPage greys it while a run goes: one set at a time)
        outer.addWidget(self.action_bar)

    # ------------------------------------------------------------------------------------------------ the sets
    def current(self) -> Optional[ttset.TimetableSet]:
        row = self.list.currentRow()
        return self.sets[row] if 0 <= row < len(self.sets) else None

    def _fill_list(self, name: str = "") -> None:
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems([s.name for s in self.sets])
        names = [s.name for s in self.sets]
        self.list.setCurrentRow(names.index(name) if name in names else 0 if names else -1)
        self.list.blockSignals(False)
        self._show_set()

    def _save(self) -> None:
        if not ttset.save(self.sets, self.parts):
            self.status.setText("The timetable sets could not be saved. Check the settings folder can be written "
                                "to, then try again.")

    def _ask_name(self, title: str, text: str = "") -> Optional[str]:
        """The name typed ('' when left blank, which _put says), or None when cancelled."""
        name, ok = QInputDialog.getText(self, title, "Name (e.g. May 27 Proof 1):", text=text)
        return name.strip() if ok else None

    def _recent(self, key: str) -> List[str]:
        """The recent files a box offers: its file type's (an Attune XML used on any page) and its own."""
        return self.window_.recent_files("ttset_" + key, exts(*ttset.KINDS[key]))

    def new_set(self) -> None:
        name = self._ask_name("New timetable set")
        while name is not None and not self._put(ttset.TimetableSet(name)):
            name = self._ask_name("New timetable set", name)   # (blank, too long or taken: said, and asked again)

    def rename_set(self) -> None:
        tset = self.current()
        if tset is None:
            return
        name = self._ask_name("Rename the timetable set", tset.name)
        while name is not None and name != tset.name:
            from dataclasses import replace
            was = tset.name
            moved = was in self.parts and name not in self.parts
            if moved:                            # (moved first: the set shown again keeps its parts, its XML not
                self.parts[name] = self.parts.pop(was)      # read again for nothing)
            if self._put(replace(tset, name=name), was):
                return
            if moved:
                self.parts[was] = self.parts.pop(name)
            name = self._ask_name("Rename the timetable set", name)

    def _put(self, new: ttset.TimetableSet, was: str = "") -> bool:
        try:
            self.sets = ttset.put(self.sets, new, was)
        except ttset.SetError as exc:
            QMessageBox.warning(self, APP_TITLE, str(exc))
            return False
        self._save()
        if was and self._shown_set == was:         # (renamed: the same set, so its last result stays)
            self._shown_set = new.name
        self._fill_list(new.name)
        if was:
            self._line_follows(was, new.name)
        return True

    def _line_follows(self, was: str, now: str) -> None:
        """The Timetable line of every page shows a renamed set under its new name, and None for one removed."""
        opts = self.window_.opts
        if opts.timetable_set.casefold() == was.casefold():
            opts.timetable_set = now
            self.window_.save_app_settings()
        self.window_.option_changed.emit(ttline.SETS)

    def remove_set(self) -> None:
        tset = self.current()
        if tset is None or not sure(
                self, f"Remove the timetable set {tset.name}?\n\nIts list of files, date split parts and last check "
                      "are forgotten. The files themselves are left where they are."):
            return
        self.sets = ttset.remove(self.sets, tset.name)
        self.parts.pop(tset.name, None)
        self._save()
        self._fill_list()
        self._line_follows(tset.name, "")
        self.status.setText(f"Removed the timetable set {tset.name}. Its files are left as they are.")

    def forget_run(self, status: str = run_texts.READY) -> None:
        super().forget_run(self._ready() if status == run_texts.READY else status)

    def _ready(self) -> str:
        """The status line before a run: ready, or what is needed first."""
        from rstools import checkall
        tset = self.current()
        return NO_SET if tset is None else run_texts.READY if checkall.chosen(tset) else NO_CHECKS

    def _show_set(self) -> None:
        tset = self.current()
        have = tset is not None
        if (tset.name if tset is not None else "") != self._shown_set or not have:
            self._shown_set = tset.name if tset is not None else ""
            self.forget_run()                      # (the last run was another set's)
        self.start_card.setVisible(not self.sets)
        self.sets_card.setVisible(bool(self.sets))
        self._grey()
        self.files_card.setTitle(f"Files – {tset.name}" if tset is not None else "Files")
        from rstools import checkall
        checked = checkall.chosen(tset if tset is not None else ttset.TimetableSet(""))
        self._showing = True
        for key, box in self.boxes.items():
            box.set_text("; ".join(tset.files(key)) if tset is not None else "")
        self.earlier.clear()
        self.earlier.addItem(NO_EARLIER)
        self.earlier.addItems([s.name for s in self.sets if tset is not None and s.name != tset.name])
        self.earlier.setCurrentText(tset.earlier if tset is not None and tset.earlier else NO_EARLIER)
        for key, tick in self.ticks.items():
            tick.setChecked(key in checked)
        self._showing = False
        self._show_needs()
        self.last.setText(tset.checked if tset is not None and tset.checked else NOT_CHECKED)
        set_enabled(self.open_checklist, bool(tset is not None and tset.checklist and os.path.isfile(tset.checklist)))
        self._show_parts()
        if tset is not None and (tset.xmls or tset.stp_xmls):
            self._work_out_parts(tset)

    def _grey(self) -> None:
        """What changes the sets greyed while a run goes (it reads them, and keeps its result under the set's name),
        and what changes the set on show while there is none."""
        why = RUN_GOING if self.running else ""
        set_enabled(self.new_button, not why, why)
        why = why or ("" if self.current() is not None else NO_SET)
        for w in (self.files_card, self.checks_card, self.rename_button, self.remove_button):
            set_enabled(w, not why, why)
        self._grey_names()

    def _grey_names(self) -> None:
        why = RUN_GOING if self.running else ""
        set_enabled(self.name_parts, not why and self.parts_table.rowCount() > 1, why)

    def begin_run(self, status: str = "") -> None:
        super().begin_run(status)
        self._grey()

    def _finish(self, how: str = "done") -> None:
        super()._finish(how)
        self._grey()

    def _ticked(self) -> None:
        """A check ticked or cleared: kept with the set, and the files it needs shown."""
        tset = self.current()
        if tset is None or self._showing:
            return
        from rstools import checkall
        checkall.choose(tset, [k for k, tick in self.ticks.items() if tick.isChecked()])
        self._save()
        self._show_needs()

    def _show_needs(self) -> None:
        """The files the ticked checks need without '(optional)' after them, the rest with it, and the note under
        the ticks saying what they need and what is still to choose."""
        from rstools import checkall
        tset = self.current()
        keys = checkall.chosen(tset if tset is not None else ttset.TimetableSet(""))
        needs, _uses, earlier = checkall.needed(keys)
        for key, label in ttset.FILES:
            lab = self.form.rows[key][0]
            lab.optional = key not in needs                                         # type: ignore[attr-defined]
            lab.setText(label)
        lab = self.form.rows["earlier"][0]
        lab.optional = not earlier                                                  # type: ignore[attr-defined]
        lab.setText("Earlier timetable")
        before = next((s for s in self.sets if tset is not None and s.name == tset.earlier), None)
        gone = ttset.missing_words(tset) if tset is not None else ""
        self.needs.setText("\n".join(t for t in (gone, checkall.needs_text(tset, before)) if t)
                           if tset is not None else "")
        set_warn(self.needs, bool(gone))
        have = tset is not None
        if not self.running:
            self.run_bar.set_run_text(checkall.run_words(keys))
            if self.status.text() in (run_texts.READY, NO_SET, NO_CHECKS):
                self.status.setText(self._ready())
        set_enabled(self.run_bar.run, have and bool(keys) and not self.running,
                    "" if have and keys else NO_SET if not have else NO_CHECKS)

    def _edited(self, key: str, _text: Optional[str] = None, finished: bool = False) -> None:
        """A box changed: kept at once when chosen, dropped or cleared; typed, when the typing ends."""
        tset = self.current()
        if tset is None or self._showing or (not finished and typing_in(self.boxes[key].edit)):
            return
        files, wrong = ttset.fitting(key, _paths(self.boxes[key].text()))
        if wrong:                                  # (kept out of the set, and said: they cannot be what the box asks)
            self._showing = True
            self.boxes[key].set_text("; ".join(files))
            self._showing = False
            if not self.running:
                self.say_problem(wrong)
        if files == tset.files(key):
            return
        added = [p for p in files if p not in tset.files(key)]
        setattr(tset, key, files)
        self._save()
        if added:
            self.window_.add_recent("ttset_" + key, *added)
            self.window_.save_app_settings()
        self._show_needs()
        if key in ("xmls", "stp_xmls"):
            self._work_out_parts(tset)

    def take_files(self, paths: Sequence[str], target=None) -> None:
        """Files dropped anywhere on the page: each added to the box it belongs in (ttset.place)."""
        if self.running:
            self.status.setText("Files can be dropped once the run has finished.")
            return
        if self.current() is None:
            self.status.setText(NO_SET)
            return
        placed, left = ttset.place([os.path.normpath(p) for p in paths])
        self._add(placed, left)

    def _dropped(self, key: str, paths: List[str]) -> None:
        """Files dropped on a box: added to it, as Add... does (those it cannot take are said: ttset.fitting)."""
        found, wrong = ttset.fitting(key, paths)
        self._add({key: found} if found else {})
        if wrong:
            self.say_problem(wrong)

    def _add(self, placed: Dict[str, List[str]], left: Sequence[str] = ()) -> None:
        """Files put in their boxes after those already there, and what was added said in the status line."""
        new: Dict[str, List[str]] = {}
        there = 0
        for key, found in placed.items():
            have = _paths(self.boxes[key].text())
            held = {os.path.normcase(p) for p in have}
            fresh = [p for p in dict.fromkeys(found) if os.path.normcase(p) not in held]
            there += len(found) - len(fresh)
            if fresh:
                new[key] = fresh
                self.boxes[key].set_text("; ".join(have + fresh))
                self._edited(key, None, True)
        said = ttset.placed_words(new, left, there)
        if said:
            self.status.setText(said)

    def _earlier_picked(self) -> None:
        tset = self.current()
        if tset is None:
            return
        text = self.earlier.currentText()
        tset.earlier = "" if text == NO_EARLIER else text
        self._save()
        self._show_needs()

    # ------------------------------------------------------------------------------------------------ parts
    def _work_out_parts(self, tset: ttset.TimetableSet) -> None:
        """The parts, worked out on a helper thread unless kept for these XMLs."""
        kept, name = self.parts.get(tset.name), tset.name
        if ttset.up_to_date(tset, kept):
            return
        self.parts_note.setText("Working out the date split parts...")

        def work() -> None:
            try:
                self.q.put(("parts", name, ttset.parts_for(tset, kept), ""))
            except ttset.SetError as exc:
                self.q.put(("parts", name, None, str(exc)))
            except Exception as exc:          # said on the page, and in the error log
                from rstools import errorlog
                self.q.put(("parts", name, None, errorlog.describe(exc)))
        workers.start(work)

    def _parts_in(self, name: str, parts, error: str) -> None:
        if parts is not None:
            self.parts[name] = parts
            self._save()
        tset = self.current()
        if tset is not None and tset.name == name:
            self._show_parts(error)

    def _show_parts(self, error: str = "") -> None:
        from rstools import datesplit
        tset = self.current()
        parts = self.parts.get(tset.name) if tset is not None else None
        spans = datesplit.name_all(parts.spans(), datesplit.load_names()) if parts is not None else []
        self.parts_table.setRowCount(len(spans))
        main = datesplit.main(spans) if spans else None
        for row, span in enumerate(spans):
            cause = (parts.causes.get(span.dates(), "") if parts is not None else "") or "–"
            name = span.name or ("Main" if span == main else span.dates())
            for col, text in enumerate((name, span.dates(), "–" if span == main else cause)):
                self.parts_table.setItem(row, col, QTableWidgetItem(text))
        fit_table(self.parts_table)
        self._fit_parts()
        self.parts_note.setText(error or (PARTS_NOTE if len(spans) > 1 else
                                          "No date splits." if spans else
                                          "Add the Attune XML to work out the date split parts."))
        self._grey_names()

    def _fit_parts(self) -> None:
        """The parts table as tall as the parts it lists (hidden with none): at Qt's own height, ten rows, an empty
        table pushed Last check and Open checklist off the page."""
        table, rows = self.parts_table, self.parts_table.rowCount()
        table.setVisible(rows > 0)
        tall = sum(table.rowHeight(r) for r in range(min(rows, PARTS_MOST)))
        table.setFixedHeight(table.horizontalHeader().sizeHint().height() + tall + 2 * table.frameWidth() + 2)

    def refont(self) -> None:
        """After a change of text size: the parts table fitted to its rows again."""
        fit_table(self.parts_table)
        self._fit_parts()

    def name_and_colour(self) -> None:
        """The parts named and coloured as Stock Tools' Name the date splits... does (the same lists)."""
        from rstools import datesplit
        from tpt_qt.stock.nextday_dialogs import DateSplitsDialog
        tset = self.current()
        parts = self.parts.get(tset.name) if tset is not None else None
        if parts is None:
            return
        spans = parts.spans()
        kept, colours = datesplit.load_names(), datesplit.load_colours()
        dlg = DateSplitsDialog(self, spans, datesplit.carried(spans, kept), None,
                               datesplit.colours_for(spans, colours))
        typed = dlg.result_ if dlg.exec() else None
        chosen = dlg.colours_
        dlg.deleteLater()
        if typed is None:
            return
        if not (datesplit.save_names(datesplit.merge_names(kept, typed, spans))
                and datesplit.save_colours(datesplit.merge_names(colours, chosen or {}, spans))):
            self.status.setText("The names and colours could not be saved. Check the settings folder can be written "
                                "to, then try again.")
        self._show_parts()

    # ------------------------------------------------------------------------------------------------ the check
    def run(self) -> None:
        tset = self.current()
        if self.running or tset is None:
            return
        earlier = None
        if tset.earlier:
            try:
                earlier = ttset.find(self.sets, tset.earlier)
            except ttset.SetError:
                earlier = None
        folder = self.window_.opts.save_folder()
        from rstools import checkall
        problem = checkall.cannot_run(tset, earlier)
        if problem:                                # (nothing it could check: no folder and no checklist are made)
            self.refused(problem)
            return
        self._title = checkall.run_title(checkall.chosen(tset))
        self.action_bar.result.hide()
        self.begin_run(f"Checking {tset.name}...")
        q = self.q

        def progress(fraction: float, message: str = "") -> None:
            if not q.stopping:
                q.put(("prog", fraction, message))

        def work() -> None:
            from rstools import cancel, checkall, errorlog
            from rstools.errors import own_words
            cancel.reports_to(q)              # (a Stop before the first message is answered as well)
            try:
                done = checkall.run(tset, earlier, folder, log=lambda m: q.put(("log", m)), progress=progress,
                                    stop=lambda: q.stopping)
                q.put(("checked", tset.name, done))
            except Exception as exc:          # said on the page (and in the error log if unexpected)
                q.put(("error", str(exc) if isinstance(exc, own_words()) else errorlog.describe(exc)))
        workers.start(work)

    def _checked(self, name: str, done) -> None:
        self._finish("stopped" if done.stopped else "failed" if done.failed else "done")
        summary = done.summary()
        ttset.record_check(name, summary, done.checklist)
        self.sets, self.parts = ttset.load()
        self._fill_list(name)
        for o in done.outcomes:
            self.log_line(o.line())
            if o.look and o.look not in o.found:
                self.log_line(f"Warning: {o.check}: {o.look}")
        self.log_line(summary, "ok" if not done.look() else None)
        self.log_line("Saved: " + done.checklist)
        self.open_button.set_files([done.checklist])
        self.window_.open_outputs([done.checklist])
        ended = "stopped" if done.stopped else "finished"
        self.tell(f"{self._title} {ended}" + (": some checks failed" if done.failed else ""), summary, done.look(),
                  failed=done.failed, actions=open_actions([done.checklist], self.window_))
        if done.stopped:
            self.status.setText("Stopped: the checklist lists what was checked.")

    def _stopped(self, saved: Sequence[str] = ()) -> None:
        self.stopped_run(saved)
        self._show_needs()

    def _failed(self, text: str) -> None:
        self._finish("failed")
        self._show_needs()
        self.log_line("Error: " + text, "error")
        title = f"{self._title} failed"
        self.window_.notify_done(title, (text.splitlines() or ["Failed"])[0], False)
        self.action_bar.result.fail(title, text)

    def _open_checklist(self) -> None:
        tset = self.current()
        if tset is not None and tset.checklist:
            self.window_.open_outputs([tset.checklist], force=True, remember=False)

    def close_page(self) -> None:
        if self.running:
            self.q.stop()
