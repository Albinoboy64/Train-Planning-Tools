"""Making and refreshing the track maps from track diagram PDFs.

Part of the track map page (`tpt_qt.trackmap.window.MapPage`): each function here is one of its methods,
set on the class there, so `self` is the page."""

from __future__ import annotations

from typing import TYPE_CHECKING, Sequence

from PySide6.QtWidgets import QMessageBox

from rstools.fsutil import there
from tpt_qt import workers
from tpt_qt.widgets import sure
from tpt_qt.trackmap.common import (
    TITLE, _UPKEEP, _stopped_text)

if TYPE_CHECKING:
    from tpt_qt.trackmap.window import MapPage


def _check_outdated(self: MapPage) -> None:
    """Kept maps read by an older version (which missed track on some pages): the user is asked whether to read
    them again from their PDF where it still is (it can take a while), else to drop it again."""
    def work() -> None:
        try:
            from rstools.trackmap.engine import can_refresh
            from rstools.trackmap.pdfmap import outdated_maps
            self.q.put(("outdated_ask", ([n for n, _s in can_refresh()], [n for n, _s in outdated_maps()]), ""))
        except Exception as exc:          # never stops the window; in the error log
            from rstools import errorlog
            errorlog.describe(exc)
    workers.start(work)


def _outdated_ask(self: MapPage, value, error: str) -> None:
    again, self._outdated = value
    self._fill_notes()
    if again and self.window().isVisible() and QMessageBox.question(      # (not once the window has closed)
            self, TITLE, "Read again, from their PDFs, the track maps an older version of the app read (they may "
                         "miss some track)? It can take a few minutes.\n\n" + "\n".join(again)) == \
            QMessageBox.StandardButton.Yes:
        from rstools.trackmap.engine import refresh_outdated
        self._maps_work("outdated", "Reading the older track maps again from their PDFs...",
                        lambda progress, stop: refresh_outdated(again, progress=progress, stop=stop))


def _maps_work(self: MapPage, kind: str, start: str, job) -> None:
    if _UPKEEP["busy"]:
        self.status.setText("Another track map job is still running: wait for it to finish, then try again.")
        return
    token = _UPKEEP["busy"] = object()      # (this job's: a page closed mid-job, the job still lets it go)
    self._maps_token = token
    q = self.maps_q
    q.reset()
    self.job.begin(q, start)

    def progress(fraction: float, msg: str) -> None:
        # ('maps_progress' is not one of the messages that end a stopped job where it is: a book under way is
        # always finished, and the job itself asks stop() between books)
        q.put(("maps_progress", (fraction, msg), ""))

    def work() -> None:
        from rstools.trackmap.trim import TrimStopped
        try:
            q.put(("done", (kind, job(progress, lambda: q.stopping)), ""))
        except TrimStopped:
            q.put(("done", (kind, None), ""))
        except Exception as exc:          # shown, and in the error log
            from rstools import errorlog
            q.put(("done", (kind, None), errorlog.describe(exc)))
        finally:
            if _UPKEEP["busy"] is token:  # (the page may have gone, so its 'done' is never handled)
                _UPKEEP["busy"] = False
    workers.start(work)


def _maps_stopped(self: MapPage, *_saved) -> None:
    """A Maps job stopped just as it saved a map (fsutil's before_save): it ends there, the rest kept."""
    self._maps_end()
    self.status.setText(_stopped_text(True).strip())


def _maps_end(self: MapPage) -> bool:
    """A Maps job has ended: the other maps may start one again. True if Stop was pressed during it."""
    if _UPKEEP["busy"] is self._maps_token:
        _UPKEEP["busy"] = False
    stopped = self.maps_q.stopping
    self.job.end()
    self.maps_q.reset()
    return stopped


def _maps_progress(self: MapPage, value, error: str) -> None:
    fraction, msg = value
    self.job.fraction(fraction)
    self.status.setText(f"{msg} ({fraction:.0%})" if msg else f"{fraction:.0%}")


def _ask_regenerate(self: MapPage) -> None:
    from rstools.naming import plural
    from rstools.trackmap.pdfmap import stored_maps
    maps = stored_maps()
    if not maps:
        self.tell("There are no track maps to read again yet: drop track diagram PDFs on the map, or use Maps > "
                  "Add PDFs...")
        return
    if QMessageBox.question(self, TITLE, f"Read {plural(len(maps), 'track map')} again from their PDFs, and the "
                                         "XMLs afresh? It can take a few minutes; the window can be used meanwhile."
                                         "\n\nA map whose PDF has moved is kept as it is (drop the PDF again to "
                                         "read it).") == QMessageBox.StandardButton.Yes:
        from rstools.trackmap.engine import regenerate_maps
        self._maps_work("regenerated", "Reading the track maps again...",
                        lambda progress, stop: regenerate_maps(progress, stop))


def _ask_trim(self: MapPage) -> None:
    xml = self.xml.text().strip()
    if not there(xml):
        self.tell("Choose the Attune XML first: the maps are trimmed to the pages its trains use.")
        return
    from rstools.trackmap.pdfmap import stored_maps
    if not stored_maps():
        self.tell("There are no track maps to trim yet: drop track diagram PDFs on the map, or use Maps > Add PDFs...")
        return
    vpt = [self._vpt] if self._vpt else []
    from rstools.trackmap.trim import plan_trim
    self._maps_work("trim_plan", "Finding the pages the trains use...",
                    lambda progress, stop: plan_trim(xml, vpt, progress, stop))


def _untrim(self: MapPage) -> None:
    if QMessageBox.question(self, TITLE, "Bring back every page of the trimmed track maps, reading their PDFs "
                                         "again? It can take a few minutes.") != QMessageBox.StandardButton.Yes:
        return
    from rstools.trackmap.trim import untrim_all
    self._maps_work("untrimmed", "Reading the trimmed track maps again...",
                    lambda progress, stop: untrim_all(progress, stop))


def _maps_done(self: MapPage, value, error: str) -> None:
    from rstools.naming import plural
    stopped = self._maps_end()
    kind, result = value
    if result is None and not error:                # plan_trim stopped: nothing changed
        self.status.setText("Stopped: nothing was changed.")
        return
    if error:
        self.tell(error)
        return
    if kind == "trim_plan":
        plan = result
        drop = plan.pages - plan.kept
        if drop <= 0:
            self.status.setText("Every page of the track maps is in use: nothing to trim.")
            return
        question = (f"Keep {plural(plan.kept, 'page')} of {plan.pages} (those the XML's trains use, and the next "
                    f"page each way) and drop {drop} from the kept track maps"
                    + (f" (including {plural(plan.copies, 'copy', 'copies')} of pages another book also draws)"
                       if plan.copies else "")
                    + "?\n\nA location another timetable uses may then not be found: Trim maps > Include all pages "
                      "again... brings every page back from the PDFs.")
        if sure(self, question, TITLE):
            from rstools.trackmap.trim import apply_trim
            self._maps_work("trimmed", "Trimming the track maps...", lambda _p, _s: apply_trim(plan))
        else:
            self.status.setText("Nothing was trimmed: every page is kept.")
        return
    if kind == "outdated":
        done, self._outdated = result
        self._fill_notes()
        self.status.setText(_stopped_text(stopped) + (f"{plural(len(done), 'track map')} read again." if done
                                                     else "No track map was read again."))
        if done and self.view is not None:
            self.show_place()
        return
    if kind == "appendix":
        done, problems = result
        self._appendix_cache = None
        self._fill_maps_menu()
        self.status.setText(_stopped_text(stopped) + (("Read: " + "; ".join(done) + ". Right-click a location on "
                                                       "the network for its Details...") if done
                                                      else "No Sectional Appendix was read."))
        if problems:
            self._add_problems(problems)
        return
    if kind == "trimmed":
        self.status.setText(("Trimmed: " + "; ".join(result)) if result else "Nothing was trimmed.")
    elif kind == "untrimmed":
        done, problems = result
        self.status.setText(_stopped_text(stopped) + f"{plural(len(done), 'track map')} read again with every "
                                                     "page.")
        if problems:
            self._add_problems(problems)
    elif kind == "regenerated":
        done, missing, failed = result
        from rstools.trackmap.pdfmap import outdated_maps
        self._outdated = [n for n, _s in outdated_maps()]
        self._fill_notes()
        self.status.setText(_stopped_text(stopped) + f"{plural(len(done), 'track map')} read again.")
        if missing or failed:
            self._add_problems(([f"Kept as they were, as their PDF is no longer where it was (drop it again to "
                                 f"read it): {', '.join(missing)}"] if missing else [])
                               + ([f"These could not be read again (see the error log): {', '.join(failed)}"]
                                  if failed else []))
    if self.view is not None:
        self._said_before_view = self.status.text().rstrip(".") + "."
        self._said_warn = self.status.warn
        self.show_place()


def _add_problems(self: MapPage, problems: Sequence[str]) -> None:
    """What a maps job could not do, said after what it did, in the warning colour."""
    said = self.status.text().rstrip()
    said = (said if said.endswith((".", ":")) else said + ".") if said else ""
    self.status.setText(" ".join([said] * bool(said) + [p.strip().rstrip(".") + "." for p in problems]),
                        warn=True)
