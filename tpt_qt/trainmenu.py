"""One menu for any train (stage 11 of the plan to 5.0, Q-022 as drawn): the window's side of rstools.trainmenu.
`menu_for` makes the whole menu (its heading, then the items in the owner's order); `add_items` adds them to a menu
a page already has (Side by side's list, the track map's network), leaving out what that menu has already. Menus are
made, not shown, so the tests can read them. The unit diagram and crew turns are read on a helper thread and shown
in a small window."""
from __future__ import annotations

from typing import Optional, Sequence, Tuple

from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QMenu, QTableWidget, QTableWidgetItem, QWidget

from rstools import trainmenu as M
from tpt_qt import workers


def train_for(window, headcode: str, xml: str = "", day: Optional[int] = None) -> M.Train:
    """The train with the files around it: the XML of the page it was clicked on, else the timetable set chosen on
    the pages' Timetable line (opts.timetable_set) and its earlier set."""
    from rstools import ttset
    sets, _parts = ttset.load()
    name = getattr(window.opts, "timetable_set", "")
    try:
        tset = ttset.find(sets, name) if name else None
    except ttset.SetError:
        tset = None
    made = getattr(window, "made", {})
    page = made.get("trackmap")
    live_on = bool(page is not None and page._live_on())
    return M.for_set(headcode, tset, sets, xml, day, live_on, _crew_read())


_CREW_SEEN: dict = {}                      # the crew work list's (path, time, size) -> whether it has rows


def _crew_read() -> bool:
    """Whether crew prints have been read under Settings > Crew rules: the lists are read again only when the crew
    work list changed, not on every right-click (they can run to thousands of rows)."""
    import os
    try:
        from rstools.crew import compendium
        path = os.path.join(compendium.folder(), "crew_work.csv")
        try:
            st = os.stat(path)
        except OSError:
            return False
        key = (path, st.st_mtime_ns, st.st_size)
        if key not in _CREW_SEEN:
            from rstools.berthing.splitcrew import load_crew
            _CREW_SEEN.clear()
            _CREW_SEEN[key] = load_crew().read
        return bool(_CREW_SEEN[key])
    except Exception:                       # only greys an item
        return False


def add_items(menu: QMenu, window, train: M.Train, skip: Sequence[str] = ()) -> None:
    for entry in M.entries(train):
        if entry.action in skip:
            continue
        act = menu.addAction(entry.label)
        act.setEnabled(entry.enabled)
        if entry.why:
            act.setToolTip(entry.why)
        act.triggered.connect(lambda _c=False, a=entry.action: run(window, train, a))
    menu.setToolTipsVisible(True)


def menu_for(window, train: M.Train, parent: Optional[QWidget] = None) -> QMenu:
    menu = QMenu(parent)
    head = menu.addAction(M.heading(train))
    head.setEnabled(False)
    menu.addSeparator()
    add_items(menu, window, train)
    return menu


# ---------------------------------------------------------------------------------------------------- the actions
def run(window, t: M.Train, action: str) -> None:
    from tpt_qt.trackmap.window import open_view
    if action == M.MAP:
        open_view(window).show_train(t.xml, t.headcode, t.day)
    elif action == M.LIVE:
        page = open_view(window)
        if not page.find_live_train(t.headcode):
            page.tell(f"{t.headcode} is not running now, or Live trains has not heard of it yet.")
    elif action == M.COMPARE:
        now = getattr(window.opts, "timetable_set", "") or "This one"       # (the set's own name, as Earlier's)
        open_view(window).compare_train(t.earlier_xmls[0], t.xml, t.headcode, t.day, None, (t.earlier, now))
    elif action == M.RUNNING:
        if window.open_task("timing", "delays", {"dl_xml": t.xml}):
            window.page("timing").dl_trains.setText(t.headcode)
    elif action == M.COPY:
        from PySide6.QtWidgets import QApplication
        board = QApplication.clipboard()
        if board is not None:
            board.setText(t.headcode)
    elif action in (M.DIAGRAM, M.CREW):
        _jobs(window).read(t, action)


class _Jobs(QObject):
    """The unit diagram or crew turns read on a helper thread, then shown (one reader for the window)."""

    def __init__(self, window) -> None:
        super().__init__(window)
        self.window_ = window
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"table": self._show}, self)

    def read(self, t: M.Train, action: str) -> None:
        sets_prints = _set_prints(self.window_)

        what = "unit diagram" if action == M.DIAGRAM else "crew turns"
        task_title = f"{t.headcode}'s {what}"

        def work() -> None:
            try:
                if action == M.DIAGRAM:
                    title, rows = M.diagram_rows(t.xml, t.headcode, t.day)
                    self.q.put(("table", task_title, title or
                                f"The Attune XML gives {t.headcode} no unit diagram.", M.DIAGRAM_HEADS, rows))
                    return
                work_rows, read = _crew_work(sets_prints, t.xml)
                rows = M.crew_rows(work_rows, t.headcode, [t.day] if t.day is not None else [])
                from rstools.naming import plural
                said = (f"{plural(len(rows), 'crew turn')} {'works' if len(rows) == 1 else 'work'} {t.headcode}."
                        if rows else f"No crew turn in the crew prints works {t.headcode}.")
                self.q.put(("table", task_title, f"{said} {read}".strip(), M.CREW_HEADS, rows))
            except Exception as exc:          # said in the window, and in the error log
                from rstools import errorlog
                self.q.put(("table", task_title, f"The {what} could not be read: {errorlog.describe(exc)}", (), []))
        workers.start(work)

    def _show(self, title: str, text: str, heads, rows) -> None:
        TableWindow(self.window_, title, text, heads, rows).open()


def _jobs(window) -> _Jobs:
    jobs = getattr(window, "_train_jobs", None)
    if jobs is None:
        jobs = window._train_jobs = _Jobs(window)
    return jobs


def _set_prints(window) -> list:
    from rstools import ttset
    name = getattr(window.opts, "timetable_set", "")
    sets, _p = ttset.load()
    try:
        return ttset.find(sets, name).files("crew_prints") if name else []
    except ttset.SetError:
        return []


def _crew_work(prints: Sequence[str], xml: str) -> Tuple[list, str]:
    """The crew work rows: the set's crew prints, with what of them was not linked to the XML ('' when all
    was), else those read under Settings > Crew rules."""
    if prints:
        from rstools.crew import reliefs
        _rows, work, _turns, said = reliefs.read_prints(list(prints), [xml] if xml else [])
        return work, reliefs.not_linked(said)
    from rstools.berthing.splitcrew import load_crew
    return load_crew().work, ""


class TableWindow(QDialog):
    """A train's unit diagram or crew turns: a line, then a table."""

    def __init__(self, parent, title: str, text: str, heads, rows) -> None:
        from tpt_qt import APP_TITLE
        from tpt_qt.widgets import dialog_layout, fit_table
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)      # (each one leaves nothing behind once closed)
        self.setWindowTitle(f"{APP_TITLE} - {title}")
        lay = dialog_layout(self)
        said = QLabel(text)
        said.setWordWrap(True)
        lay.addWidget(said)
        self.table = QTableWidget(len(rows), len(heads))
        self.table.setAccessibleName(title)
        self.table.setHorizontalHeaderLabels(list(heads))
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                self.table.setItem(r, c, QTableWidgetItem(str(value)))
        fit_table(self.table)
        self.table.setVisible(bool(rows))
        lay.addWidget(self.table)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.resize(640, 360 if rows else 120)
